import { OpenInList } from "@/components/shell/open-in-list";

/** Links to one payment voucher (search results, notifications, the audit log) open it in its list. */
export default function OpenPayment() {
  return <OpenInList list="/finance/payments" />;
}
