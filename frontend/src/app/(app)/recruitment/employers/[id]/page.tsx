import { OpenInList } from "@/components/shell/open-in-list";

/** Links to one employer (search results, notifications, the audit log) open it in its list. */
export default function OpenEmployer() {
  return <OpenInList list="/recruitment/employers" param="focus" />;
}
