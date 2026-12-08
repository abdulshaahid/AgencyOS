"use client";

import { AirplaneTakeoffIcon } from "@phosphor-icons/react";
import { RequireCapability } from "@/components/shell/guard";
import { PageHeader } from "@/components/ui/misc";
import { VisaRegister } from "@/features/documents/visa-register";
import { SectionTabs } from "@/features/recruitment/nav";

export default function StudentVisasPage() {
  return (
    <RequireCapability cap="view_admissions">
      <PageHeader icon={<AirplaneTakeoffIcon />} title="Student visas" description="Study-abroad visa cases, from submission to travel. Open a case from the student's Student visa tab.">
        <SectionTabs section="admissions" />
      </PageHeader>
      <VisaRegister path="/admissions/visas" personHref={(c) => `/admissions/students/${c.applicant?.id}?tab=visas`} />
    </RequireCapability>
  );
}
