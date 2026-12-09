"""Finance: GST invoices, receipts, bills with TDS, payment vouchers, the immutable ledger, period close, automatic
postings from the divisions, statements that reconcile, and finance scoping (SRS Module 9, criteria 12 and 17)."""

from datetime import date, timedelta
from decimal import Decimal

from django.db import DatabaseError, transaction

from apps.academy.models import Academy, Course, Enrolment
from apps.approvals import engine as approvals
from apps.approvals.models import ApprovalRequest
from apps.core.models import FeatureFlag, SystemSetting
from apps.finance import ledger
from apps.finance.models import Account, Bill, FinancialPeriod, Invoice, JournalEntry, JournalLine, Payment
from apps.orgs.models import Organisation
from apps.projects.models import ProjectPayment
from apps.projects.tests.fixtures import ITFixture

D = Decimal


class FinanceFixture(ITFixture):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        for key in ("finance", "academy", "it-projects"):
            FeatureFlag.objects.update_or_create(key=key, defaults={"name": key, "enabled": True})
        Organisation.objects.filter(pk=Organisation.default().pk).update(state_code="32", gstin="32AAACF1234A1Z5")
        ledger.ensure_chart()
        cls.client_co.gstin, cls.client_co.state_code = "32AABCB1234C1Z9", "32"
        cls.client_co.save()

    def ok(self, r, status=200):
        self.assertEqual(r.status_code, status, r.content[:800])
        return r.json()

    def invoice(self, by=None, issue=True, **kw):
        body = {"client_id": self.client_co.pk, "department_id": self.ft.pk, "business_unit_id": self.ftit.pk,
                "lines": kw.pop("lines", [{"description": "App development", "hsn_sac": "998314", "rate": "100000",
                                            "tax_rate": "18"}]), **kw}
        c = self.as_(by or self.finance_head)
        inv = self.ok(c.post("/api/finance/invoices", body, format="json"), 201)
        if issue:
            inv = self.ok(c.post(f"/api/finance/invoices/{inv['id']}/issue"))
        return inv

    def approve_all(self, req):
        for _ in range(6):
            req.refresh_from_db()
            if req.status != "PENDING":
                break
            approvals.decide(req, req.pending_approvers.order_by("pk").first(), "APPROVED")
        req.refresh_from_db()
        self.assertEqual(req.status, "APPROVED")

    def tb(self):
        return self.ok(self.as_(self.finance_head).get("/api/finance/reports/trial-balance"))

    def bal(self, key):
        return ledger.balance_of(ledger.account(key))


class InvoiceTests(FinanceFixture):
    def test_intra_state_invoice_splits_cgst_sgst_and_posts_balanced(self):
        inv = self.invoice()
        self.assertRegex(inv["number"], r"^INV/\d{4}-\d{2}/00001$")
        self.assertEqual((D(inv["cgst"]), D(inv["sgst"]), D(inv["igst"]), D(inv["total"])),
                         (D("9000"), D("9000"), D("0"), D("118000")))
        e = JournalEntry.objects.get(pk=inv["journal"]["id"])
        self.assertEqual(e.status, "POSTED")
        self.assertEqual(sum(ln.debit for ln in e.lines.all()), sum(ln.credit for ln in e.lines.all()))
        self.assertEqual(self.bal("ar"), D("118000"))
        self.assertEqual(self.bal("income_it"), D("100000"))
        self.assertEqual(self.bal("cgst_out"), D("9000"))
        self.assertTrue(e.lines.filter(department=self.ft, business_unit=self.ftit).exists())
        self.assertTrue(self.tb()["balanced"])

    def test_inter_state_invoice_uses_igst_and_rounds_to_the_rupee(self):
        inv = self.invoice(place_of_supply="29", lines=[{"description": "Retainer", "rate": "999.99",
                                                         "tax_rate": "18"}])
        self.assertEqual(D(inv["igst"]), D("180.00"))
        self.assertEqual(D(inv["cgst"]), 0)
        self.assertEqual(D(inv["total"]), D("1180"))
        self.assertEqual(D(inv["round_off"]), D("0.01"))
        self.assertTrue(self.tb()["balanced"])

    def test_issued_invoice_cannot_be_edited_or_deleted(self):
        inv = self.invoice()
        c = self.as_(self.finance_head)
        self.assertEqual(c.patch(f"/api/finance/invoices/{inv['id']}", {"notes": "x"}, format="json").status_code, 400)
        self.assertEqual(c.delete(f"/api/finance/invoices/{inv['id']}").status_code, 400)

    def test_credit_note_reduces_the_invoice_and_reverses_tax(self):
        inv = self.invoice()
        cn = self.invoice(kind="CREDIT_NOTE", against_id=inv["id"],
                          lines=[{"description": "Discount on milestone", "rate": "10000", "tax_rate": "18"}])
        self.assertRegex(cn["number"], r"^CN/")
        inv = self.ok(self.as_(self.finance_head).get(f"/api/finance/invoices/{inv['id']}"))
        self.assertEqual(D(inv["balance"]), D("106200"))
        self.assertEqual(self.bal("ar"), D("106200"))
        self.assertEqual(self.bal("cgst_out"), D("8100"))
        # The invoice now has a note against it, so it can't simply be cancelled.
        r = self.as_(self.finance_head).post(f"/api/finance/invoices/{inv['id']}/cancel", {"reason": "x"},
                                             format="json")
        self.assertEqual(r.status_code, 400)

    def test_cancel_posts_a_reversal_and_keeps_the_number(self):
        inv = self.invoice()
        r = self.ok(self.as_(self.finance_head).post(f"/api/finance/invoices/{inv['id']}/cancel",
                                                     {"reason": "Wrong client"}, format="json"))
        self.assertEqual((r["status"], r["number"]), ("CANCELLED", inv["number"]))
        self.assertEqual(self.bal("ar"), 0)
        self.assertEqual(JournalEntry.objects.filter(kind="REVERSAL").count(), 1)

    def test_pdf_renders(self):
        inv = self.invoice()
        r = self.as_(self.finance_head).get(f"/api/finance/invoices/{inv['id']}/pdf")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Content-Type"], "application/pdf")


class ReceiptTests(FinanceFixture):
    def test_receipt_with_tds_settles_the_invoice(self):
        inv = self.invoice()
        body = {"client_id": self.client_co.pk, "amount": "108000", "tds_deducted": "10000", "mode": "BANK",
                "allocations": [{"invoice_id": inv["id"], "amount": "118000"}]}
        key = {"HTTP_IDEMPOTENCY_KEY": "rcpt-1"}
        c = self.as_(self.finance_head)
        r1 = self.ok(c.post("/api/finance/receipts", body, format="json", **key), 201)
        r2 = c.post("/api/finance/receipts", body, format="json", **key)
        self.assertEqual(r2.json()["number"], r1["number"])
        inv = self.ok(c.get(f"/api/finance/invoices/{inv['id']}"))
        self.assertEqual(inv["status"], "PAID")
        self.assertEqual(self.bal("ar"), 0)
        self.assertEqual(self.bal("tds_receivable"), D("10000"))
        self.assertEqual(self.bal("bank"), D("108000"))

    def test_over_allocation_and_unallocated_advance(self):
        inv = self.invoice()
        c = self.as_(self.finance_head)
        r = c.post("/api/finance/receipts", {"client_id": self.client_co.pk, "amount": "200000",
                                             "allocations": [{"invoice_id": inv["id"], "amount": "150000"}]},
                   format="json")
        self.assertEqual(r.status_code, 400)
        self.ok(c.post("/api/finance/receipts", {"client_id": self.client_co.pk, "amount": "130000", "allocations": [
            {"invoice_id": inv["id"], "amount": "118000"}]}, format="json"), 201)
        self.assertEqual(self.bal("customer_advances"), D("12000"))

    def test_cancelled_receipt_reopens_the_invoice(self):
        inv = self.invoice()
        c = self.as_(self.finance_head)
        r = self.ok(c.post("/api/finance/receipts", {"client_id": self.client_co.pk, "amount": "50000",
                                                     "allocations": [{"invoice_id": inv["id"], "amount": "50000"}]},
                           format="json"), 201)
        self.ok(c.post(f"/api/finance/receipts/{r['id']}/cancel", {"reason": "Cheque bounced"}, format="json"))
        inv = self.ok(c.get(f"/api/finance/invoices/{inv['id']}"))
        self.assertEqual((inv["status"], D(inv["paid_amount"])), ("ISSUED", 0))
        self.assertEqual(self.bal("ar"), D("118000"))


class LedgerIntegrityTests(FinanceFixture):
    def test_posted_entries_and_lines_are_immutable_in_the_database(self):
        inv = self.invoice()
        e = JournalEntry.objects.get(pk=inv["journal"]["id"])
        for attempt in (lambda: JournalEntry.objects.filter(pk=e.pk).update(narration="edited"),
                        lambda: JournalEntry.objects.filter(pk=e.pk).delete(),
                        lambda: JournalLine.objects.filter(entry=e).update(debit=D("1")),
                        lambda: JournalLine.objects.filter(entry=e).delete(),
                        lambda: JournalLine.objects.create(entry=e, account=ledger.account("bank"), debit=D("5"))):
            with self.assertRaises(DatabaseError):
                with transaction.atomic():
                    attempt()

    def test_unbalanced_entry_cannot_be_posted(self):
        e = JournalEntry.objects.create(number="T-1", date=date.today(), narration="x")
        JournalLine.objects.create(entry=e, account=ledger.account("bank"), debit=D("100"))
        JournalLine.objects.create(entry=e, account=ledger.account("income_other"), credit=D("90"))
        with self.assertRaises(DatabaseError):
            with transaction.atomic():
                JournalEntry.objects.filter(pk=e.pk).update(status="POSTED")
        with self.assertRaises(DatabaseError):
            with transaction.atomic():
                JournalEntry.objects.create(number="T-2", date=date.today(), status="POSTED")

    def test_manual_journal_needs_approval_for_accountants_and_reversal_is_once(self):
        lines = [{"account_id": ledger.account("rent").pk, "debit": "25000"},
                 {"account_id": ledger.account("bank").pk, "credit": "25000"}]
        acc = self.as_(self.accounts)
        e = self.ok(acc.post("/api/finance/journals", {"narration": "Office rent", "lines": lines,
                                                      "department_id": self.fin.pk}, format="json"), 201)
        self.assertEqual(e["status"], "DRAFT")
        e = self.ok(acc.post(f"/api/finance/journals/{e['id']}/post"))
        self.assertEqual(e["status"], "DRAFT")  # sent for approval
        req = ApprovalRequest.objects.get(object_id=e["id"], kind="FINANCIAL_ADJUSTMENT")
        self.assertTrue(req.pending_approvers.filter(pk=self.finance_head.pk).exists())
        self.approve_all(req)
        self.assertEqual(JournalEntry.objects.get(pk=e["id"]).status, "POSTED")
        self.assertEqual(self.bal("rent"), D("25000"))
        fh = self.as_(self.finance_head)
        self.assertEqual(fh.post(f"/api/finance/journals/{e['id']}/reverse", {}, format="json").status_code, 400)
        self.ok(fh.post(f"/api/finance/journals/{e['id']}/reverse", {"reason": "Wrong month"}, format="json"), 201)
        self.assertEqual(self.bal("rent"), 0)
        self.assertEqual(fh.post(f"/api/finance/journals/{e['id']}/reverse", {"reason": "again"},
                                 format="json").status_code, 400)
        self.assertEqual(fh.delete(f"/api/finance/journals/{e['id']}").status_code, 400)

    def test_closed_period_blocks_posting_until_reopened(self):
        last = date.today().replace(day=1) - timedelta(days=1)
        fh = self.as_(self.finance_head)
        periods = self.ok(fh.get("/api/finance/periods"))
        p = next(x for x in periods if x["start"] == last.replace(day=1).isoformat())
        self.assertEqual(self.as_(self.accounts).post(f"/api/finance/periods/{p['id']}/close").status_code, 403)
        self.ok(fh.post(f"/api/finance/periods/{p['id']}/close"))
        r = fh.post("/api/finance/invoices", {"client_id": self.client_co.pk, "date": last.isoformat(),
                                              "lines": [{"description": "x", "rate": "100"}]}, format="json")
        inv = self.ok(r, 201)
        self.assertEqual(fh.post(f"/api/finance/invoices/{inv['id']}/issue").status_code, 400)
        self.assertEqual(fh.post(f"/api/finance/periods/{p['id']}/reopen", {}, format="json").status_code, 400)
        self.ok(fh.post(f"/api/finance/periods/{p['id']}/reopen", {"reason": "Late bill"}, format="json"))
        self.ok(fh.post(f"/api/finance/invoices/{inv['id']}/issue"))
        self.assertEqual(FinancialPeriod.objects.get(pk=p["id"]).status, "OPEN")


class PayablesTests(FinanceFixture):
    def vendor(self, **kw):
        body = {"name": "Cloudnine Hosting", "gstin": "29AACCC1234D1Z2", "tds_section": "194J", "tds_rate": "10",
                "department_id": self.ft.pk, **kw}
        return self.ok(self.as_(self.finance_head).post("/api/finance/vendors", body, format="json"), 201)

    def test_bill_needs_approval_then_posts_itc_and_tds_and_is_paid(self):
        v = self.vendor()
        self.assertEqual(v["state_code"], "29")
        fh = self.as_(self.finance_head)
        bill = self.ok(fh.post("/api/finance/bills", {"vendor_id": v["id"], "vendor_ref": "CN-881", "department_id":
                                                      self.ft.pk, "lines": [{"description": "Servers", "account_id":
                                                                             ledger.account("hosting").pk,
                                                                             "amount": "50000", "tax_rate": "18"}]},
                               format="json"), 201)
        self.assertEqual((D(bill["igst"]), D(bill["tds_amount"]), D(bill["payable"])),
                         (D("9000"), D("5000"), D("54000")))
        bill = self.ok(fh.post(f"/api/finance/bills/{bill['id']}/submit"))
        self.assertEqual(bill["status"], "PENDING")
        self.approve_all(ApprovalRequest.objects.get(pk=bill["approval_id"]))
        self.assertEqual(Bill.objects.get(pk=bill["id"]).status, "APPROVED")
        self.assertEqual(self.bal("igst_in"), D("9000"))
        self.assertEqual(self.bal("tds_payable"), D("5000"))
        self.assertEqual(self.bal("ap"), D("54000"))
        self.ok(fh.post("/api/finance/payments", {"kind": "VENDOR", "vendor_id": v["id"], "amount": "54000",
                                                  "allocations": [{"bill_id": bill["id"], "amount": "54000"}]},
                        format="json"), 201)
        self.assertEqual(Bill.objects.get(pk=bill["id"]).status, "PAID")
        self.assertEqual(self.bal("ap"), 0)
        self.assertTrue(self.tb()["balanced"])

    def test_large_petty_cash_expense_waits_for_approval(self):
        fh = self.as_(self.finance_head)
        small = self.ok(fh.post("/api/finance/payments", {"kind": "EXPENSE", "payee": "Stationery mart", "amount":
                                                          "800", "mode": "CASH", "pay_from_id":
                                                          ledger.account("petty_cash").pk, "expense_account_id":
                                                          ledger.account("office").pk}, format="json"), 201)
        self.assertEqual(small["status"], "POSTED")
        big = self.ok(fh.post("/api/finance/payments", {"kind": "EXPENSE", "payee": "Furniture world", "amount":
                                                        "40000", "expense_account_id": ledger.account("office").pk},
                              format="json"), 201)
        self.assertEqual((big["status"], big["journal"]), ("PENDING", None))
        self.approve_all(ApprovalRequest.objects.get(pk=big["approval_id"]))
        self.assertEqual(Payment.objects.get(pk=big["id"]).status, "POSTED")
        self.assertEqual(self.bal("office"), D("40800"))


class DivisionPostingTests(FinanceFixture):
    def test_academy_fee_and_refund_post_with_gst_to_the_academy(self):
        academy = Academy.objects.create(business_unit=self.fadac, department=self.fad, name="FyndAds Academy",
                                         code="FAA")
        course = Course(academy=academy, code="DM", name="Digital marketing", fee=D("11800"), pass_percentage=50)
        course._place(academy)
        course.save()
        r = self.as_(self.counsellor).post("/api/academy/admissions", {"course_id": course.pk, "name": "Asha",
                                                                         "phone": "98470 55555"}, format="json")
        enr = Enrolment.objects.get(student_id=r.json()["id"])
        self.ok(self.as_(self.counsellor).post(f"/api/academy/enrolments/{enr.pk}/pay", {"amount": "11800",
                                                                                         "mode": "UPI"},
                                               format="json"))
        e = JournalEntry.objects.get(source_type="academy.feepayment")
        self.assertEqual((e.department, e.business_unit), (self.fad, self.fadac))
        self.assertEqual(self.bal("income_academy"), D("10000"))
        self.assertEqual(self.bal("cgst_out") + self.bal("sgst_out"), D("1800"))
        self.assertEqual(self.bal("bank"), D("11800"))

    def test_project_receipt_books_income_or_settles_the_raised_invoice(self):
        pay = ProjectPayment.objects.create(project=self.project, label="Advance", amount=D("100000"),
                                            due_date=date.today())
        pay2 = ProjectPayment.objects.create(project=self.project, label="Beta", amount=D("50000"),
                                             due_date=date.today())
        acc = self.as_(self.accounts)
        self.ok(acc.post(f"/api/project-payments/{pay.pk}/receive", {"amount": "100000"}, format="json"), 201)
        self.assertEqual(self.bal("income_it"), D("100000"))
        inv = self.ok(self.as_(self.finance_head).post("/api/finance/invoices/from-project-payment",
                                                       {"payment_id": pay2.pk}, format="json"), 201)
        self.ok(self.as_(self.finance_head).post(f"/api/finance/invoices/{inv['id']}/issue"))
        self.ok(acc.post(f"/api/project-payments/{pay2.pk}/receive", {"amount": "50000"}, format="json"), 201)
        inv = Invoice.objects.get(pk=inv["id"])
        self.assertEqual((inv.status, inv.paid_amount), ("PAID", D("59000")))
        self.assertEqual(self.bal("ar"), 0)
        self.assertEqual(self.bal("income_it"), D("150000"))
        self.assertTrue(self.tb()["balanced"])

    def test_source_gst_rate_is_configurable(self):
        SystemSetting.objects.update_or_create(key="finance.source_gst", defaults={"value": {"academy": 0}})
        self.assertEqual(ledger.source_gst_rate("academy"), 0)
        self.assertEqual(ledger.inclusive_split(D("118"), 18), (D("100.00"), D("9.00"), D("9.00")))


class StatementTests(FinanceFixture):
    def test_statements_reconcile(self):
        inv = self.invoice()
        fh = self.as_(self.finance_head)
        self.ok(fh.post("/api/finance/receipts", {"client_id": self.client_co.pk, "amount": "59000",
                                                  "allocations": [{"invoice_id": inv["id"], "amount": "59000"}]},
                        format="json"), 201)
        self.ok(fh.post("/api/finance/payments", {"kind": "EXPENSE", "payee": "Landlord", "amount": "3000",
                                                  "expense_account_id": ledger.account("rent").pk,
                                                  "department_id": self.ft.pk}, format="json"), 201)
        pl = self.ok(fh.get("/api/finance/reports/profit-and-loss?by=department"))
        self.assertEqual(D(pl["net_profit"]), D("97000"))
        ft = next(d for d in pl["departments"] if d["id"] == self.ft.pk)
        self.assertEqual(D(ft["net"]), D("97000"))
        bs = self.ok(fh.get("/api/finance/reports/balance-sheet"))
        self.assertTrue(bs["balanced"], bs)
        cf = self.ok(fh.get("/api/finance/reports/cash-flow"))
        self.assertEqual(D(cf["closing"]), self.bal("bank") + self.bal("cash"))
        ar = self.ok(fh.get("/api/finance/reports/receivables"))
        self.assertEqual(D(ar["total"]), D("59000"))
        g1 = self.ok(fh.get("/api/finance/reports/gstr1"))
        self.assertEqual(len(g1["b2b"]), 1)
        self.assertEqual(g1["hsn"][0]["hsn_sac"], "998314")
        g3 = self.ok(fh.get("/api/finance/reports/gstr3b"))
        self.assertEqual(D(g3["output_tax"]["cgst"]), D("9000"))
        csv = fh.get("/api/finance/reports/profit-and-loss?export=csv")
        self.assertEqual(csv.status_code, 200)
        self.assertIn(b"Net profit", csv.content)

    def test_budget_vs_actual(self):
        fh = self.as_(self.finance_head)
        self.ok(fh.post("/api/finance/budgets", {"account_id": ledger.account("rent").pk, "amount": "120000",
                                                 "department_id": self.ft.pk}, format="json"), 201)
        self.ok(fh.post("/api/finance/payments", {"kind": "EXPENSE", "payee": "Landlord", "amount": "4000",
                                                  "expense_account_id": ledger.account("rent").pk,
                                                  "department_id": self.ft.pk}, format="json"), 201)
        r = self.ok(fh.get("/api/finance/reports/budget-vs-actual"))
        row = r["rows"][0]
        self.assertEqual(D(row["actual"]), D("4000"))
        self.assertTrue(row["favourable"])


class FinanceAccessTests(FinanceFixture):
    def test_non_finance_staff_are_refused_and_accountants_see_their_own(self):
        inv = self.invoice()
        self.assertEqual(self.as_(self.exec1).get("/api/finance/invoices").status_code, 403)
        self.assertEqual(self.as_(self.dev1).get(f"/api/finance/invoices/{inv['id']}").status_code, 403)
        acc = self.as_(self.accounts)
        self.assertEqual(acc.get("/api/finance/invoices").json()["count"], 0)  # not theirs
        self.assertEqual(acc.get(f"/api/finance/invoices/{inv['id']}").status_code, 404)
        mine = self.invoice(by=self.accounts)
        self.assertEqual([i["id"] for i in acc.get("/api/finance/invoices").json()["results"]], [mine["id"]])
        self.assertEqual(acc.get("/api/finance/reports/trial-balance").status_code, 403)
        self.assertEqual(acc.post(f"/api/finance/invoices/{mine['id']}/cancel", {"reason": "x"}).status_code, 403)

    def test_coo_reads_everything_but_cannot_post(self):
        self.invoice()
        coo = self.as_(self.coo)
        self.assertEqual(coo.get("/api/finance/invoices").json()["count"], 1)
        self.assertTrue(coo.get("/api/finance/reports/trial-balance").json()["balanced"])
        self.assertEqual(coo.post("/api/finance/invoices", {"client_id": self.client_co.pk, "lines": [
            {"description": "x", "rate": "1"}]}, format="json").status_code, 403)
        self.assertEqual(coo.post("/api/finance/accounts", {"code": "5999", "name": "X", "type": "EXPENSE"},
                                  format="json").status_code, 403)

    def test_finance_flag_hides_the_module(self):
        FeatureFlag.objects.filter(key="finance").update(enabled=False)
        self.assertEqual(self.as_(self.finance_head).get("/api/finance/invoices").status_code, 403)

    def test_chart_edits_protect_system_accounts(self):
        fh = self.as_(self.finance_head)
        bank = ledger.account("bank")
        self.assertEqual(fh.delete(f"/api/finance/accounts/{bank.pk}").status_code, 400)
        a = self.ok(fh.post("/api/finance/accounts", {"code": "1220", "name": "HDFC current", "type": "ASSET",
                                                      "kind": "BANK", "group": "Cash and bank",
                                                      "account_number": "50100012345678", "ifsc": "HDFC0001234"},
                            format="json"), 201)
        self.assertEqual(a["account_last4"], "5678")
        self.assertNotIn("account_number", a)
        from django.db import connection

        with connection.cursor() as cur:
            cur.execute("SELECT account_number FROM finance_account WHERE id = %s", [a["id"]])
            raw = cur.fetchone()[0]
        self.assertNotIn("50100012345678", raw)  # encrypted at rest
        self.assertEqual(Account.objects.get(pk=a["id"]).account_number, "50100012345678")
