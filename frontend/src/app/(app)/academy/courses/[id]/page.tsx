import { redirect } from "next/navigation";

/** Links to one course (search results, notifications, the audit log) open the academy's course list. */
export default function OpenCourse() {
  redirect("/academy?tab=courses");
}
