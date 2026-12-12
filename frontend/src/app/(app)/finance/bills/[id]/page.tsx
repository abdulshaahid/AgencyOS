import { OpenInList } from "@/components/shell/open-in-list";

/** Links to one supplier bill (search results, notifications, the audit log) open it in its list. */
export default function OpenBill() {
  return <OpenInList list="/finance/bills" />;
}
