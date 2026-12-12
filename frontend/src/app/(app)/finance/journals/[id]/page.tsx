import { OpenInList } from "@/components/shell/open-in-list";

/** Links to one journal entry (search results, notifications, the audit log) open it in its list. */
export default function OpenJournal() {
  return <OpenInList list="/finance/journals" />;
}
