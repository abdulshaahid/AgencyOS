"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { GlobeHemisphereWestIcon } from "@phosphor-icons/react";
import { api, errorMessage } from "@/lib/api";
import { fmtDate, formatINR } from "@/lib/format";
import { ADMISSION_STATUS, type AdmissionsSummary, type AdmissionStatus } from "@/lib/admissions";
import { RequireCapability } from "@/components/shell/guard";
import { EmptyState, PageHeader, Skeleton } from "@/components/ui/misc";
import { Figure, Figures } from "@/features/it/common";
import { SectionTabs } from "@/features/recruitment/nav";

export default function AdmissionsPage() {
  return <RequireCapability cap="view_admissions"><Overview /></RequireCapability>;
}

const OPEN: AdmissionStatus[] = ["SHORTLISTED", "SUBMITTED", "CONDITIONAL_OFFER", "OFFER", "ACCEPTED", "FEE_PAID"];

function Overview() {
  const q = useQuery({ queryKey: ["admissions", "summary"], queryFn: () => api.get<AdmissionsSummary>("/admissions/summary") });
  const s = q.data;
  return (
    <div>
      <PageHeader icon={<GlobeHemisphereWestIcon />} title="Admissions" description="Study abroad and India admissions: counselling, applications, offers, student visas and service fees.">
        <SectionTabs section="admissions" />
      </PageHeader>
      {q.isError ? <EmptyState title="Couldn't load the summary" description={errorMessage(q.error)} /> : !s ? <Skeleton className="h-72" /> : (
        <div className="flex flex-col gap-8">
          <section>
            <h2 className="mb-2 text-[13px] font-medium text-muted">This month ({fmtDate(s.period.from, "d MMM")} – {fmtDate(s.period.to, "d MMM")})</h2>
            <Figures>
              <Figure label="Enquiries" value={s.kpis.enquiries} hint={`${s.kpis.registrations} registered`} />
              <Figure label="Counselling sessions" value={s.kpis.counselling_sessions} />
              <Figure label="Applications" value={s.kpis.applications} hint={`${s.kpis.offers} offers`} />
              <Figure label="Confirmed admissions" value={s.kpis.confirmed_admissions} hint={`${s.kpis.visas_approved} visas approved${s.kpis.visas_refused ? `, ${s.kpis.visas_refused} refused` : ""}`} />
              {s.kpis.fee_collections !== null && <Figure label="Fees collected" value={formatINR(s.kpis.fee_collections)} />}
            </Figures>
          </section>
          <section>
            <h2 className="mb-2 text-[13px] font-medium text-muted">Right now</h2>
            <Figures>
              <Link href="/admissions/students"><Figure label="Active students" value={s.now.active_students} hint={s.now.follow_ups_due ? `${s.now.follow_ups_due} follow-ups due` : undefined} /></Link>
              <Link href="/admissions/applications?status=CONDITIONAL_OFFER,OFFER"><Figure label="Offers expiring (14 days)" value={s.now.offers_expiring} tone={s.now.offers_expiring ? "danger" : undefined} /></Link>
              <Link href="/admissions/visas"><Figure label="Open student visas" value={s.now.open_visas} hint={s.now.documents_expiring ? `${s.now.documents_expiring} documents expiring` : undefined} /></Link>
              {s.now.fees_outstanding !== null && <Link href="/admissions/fees"><Figure label="Fees outstanding" value={formatINR(s.now.fees_outstanding)} /></Link>}
            </Figures>
          </section>
          <section>
            <h2 className="mb-2 text-[13px] font-medium text-muted">Application pipeline</h2>
            <div className="flex flex-wrap gap-2">
              {OPEN.map((st) => (
                <Link key={st} href={`/admissions/applications?status=${st}`} className="min-w-28 rounded-lg px-3 py-2 shadow-[inset_0_0_0_1px_var(--border)] hover:bg-hover">
                  <p className="text-[12px] text-muted">{ADMISSION_STATUS[st].label}</p>
                  <p className="text-[20px] font-semibold tabular">{s.now.pipeline[st] ?? 0}</p>
                </Link>
              ))}
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
