import { OpenInList } from "@/components/shell/open-in-list";

/** Links to one receipt (search results, notifications, the audit log) open it in its list. */
export default function OpenReceipt() {
  return <OpenInList list="/finance/receipts" />;
}
