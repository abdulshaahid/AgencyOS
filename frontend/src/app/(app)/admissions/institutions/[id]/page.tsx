import { OpenInList } from "@/components/shell/open-in-list";

/** Links to one institution (search results, notifications, the audit log) open it in its list. */
export default function OpenInstitution() {
  return <OpenInList list="/admissions/institutions" />;
}
