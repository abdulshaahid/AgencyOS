"use client";

import { AirplaneTakeoffIcon } from "@phosphor-icons/react";
import { RequireCapability } from "@/components/shell/guard";
import { PageHeader } from "@/components/ui/misc";
import { VisaRegister } from "@/features/documents/visa-register";
import { SectionTabs } from "@/features/recruitment/nav";

export default function RecruitmentVisasPage() {
  return (
    <RequireCapability cap="view_recruitment">
      <PageHeader icon={<AirplaneTakeoffIcon />} title="Work visas" description="Overseas candidates' visa cases, from submission to travel. Open a case from the candidate's Visa tab.">
        <SectionTabs section="recruitment" />
      </PageHeader>
      <VisaRegister path="/recruitment/visas" personHref={(c) => `/recruitment/candidates/${c.candidate?.id}?tab=visas`} />
    </RequireCapability>
  );
}
