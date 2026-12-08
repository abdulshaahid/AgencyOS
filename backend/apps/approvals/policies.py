"""Default delegation-of-authority matrix (editable in Settings → Approvals). Amounts in INR."""

# (kind, name, min, max, [step approver types or "role:<code>"])
DEFAULT_POLICIES = (
    ("LEAD_REASSIGNMENT", "Lead reassignment", 0, None, ["MANAGER"]),
    ("DISCOUNT", "Discount up to ₹5,000", 0, 5000, ["MANAGER"]),
    ("DISCOUNT", "Discount ₹5,000–25,000", 5000.01, 25000, ["MANAGER", "DEPT_HEAD"]),
    ("DISCOUNT", "Discount above ₹25,000", 25000.01, None, ["MANAGER", "DEPT_HEAD", "role:coo"]),
    ("REFUND", "Refund", 0, None, ["DEPT_HEAD", "role:finance_head"]),
    ("EXPENSE", "Expense up to ₹10,000", 0, 10000, ["MANAGER"]),
    ("EXPENSE", "Expense above ₹10,000", 10000.01, None, ["MANAGER", "DEPT_HEAD", "role:finance_head"]),
    ("PURCHASE", "Purchase up to ₹50,000", 0, 50000, ["DEPT_HEAD"]),
    ("PURCHASE", "Purchase above ₹50,000", 50000.01, None, ["DEPT_HEAD", "role:finance_head", "role:ceo"]),
    ("QUOTATION", "Quotation", 0, None, ["DEPT_HEAD"]),
    ("CONTRACT", "Contract", 0, None, ["DEPT_HEAD", "role:coo"]),
    ("SALARY", "Salary change", 0, None, ["DEPT_HEAD", "role:hr_executive", "role:ceo"]),
    ("FINANCIAL_ADJUSTMENT", "Financial adjustment", 0, None, ["role:finance_head", "role:ceo"]),
    ("LEAVE", "Leave", 0, None, ["MANAGER"]),
)
