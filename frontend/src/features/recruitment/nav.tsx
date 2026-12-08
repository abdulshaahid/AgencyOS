"use client";

import { usePathname, useRouter } from "next/navigation";
import { Tabs } from "@/components/ui/misc";

const RECRUITMENT = [
  ["/recruitment", "Overview"], ["/recruitment/candidates", "Candidates"], ["/recruitment/vacancies", "Vacancies"],
  ["/recruitment/employers", "Employers"], ["/recruitment/interviews", "Interviews"], ["/recruitment/placements", "Placements"],
  ["/recruitment/visas", "Visas"], ["/recruitment/fees", "Charges"],
] as const;
const ADMISSIONS = [
  ["/admissions", "Overview"], ["/admissions/students", "Students"], ["/admissions/applications", "Applications"],
  ["/admissions/institutions", "Institutions"], ["/admissions/visas", "Visas"], ["/admissions/fees", "Service fees"],
] as const;

/** Section tabs shared by the recruitment / admissions pages. */
export function SectionTabs({ section }: { section: "recruitment" | "admissions" }) {
  const router = useRouter();
  const pathname = usePathname();
  const items = section === "recruitment" ? RECRUITMENT : ADMISSIONS;
  const active = [...items].reverse().find(([href]) => pathname === href || pathname.startsWith(href + "/"))?.[0] ?? items[0][0];
  return <Tabs value={active} onValueChange={(v) => router.push(v)} items={items.map(([value, label]) => ({ value, label }))} />;
}
