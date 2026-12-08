"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { IdentificationBadgeIcon } from "@phosphor-icons/react";
import { api, errorMessage } from "@/lib/api";
import { fmtDate } from "@/lib/format";
import { INTERVIEW_MODE, OPEN_STAGES, STAGE, type RecruitmentSummary } from "@/lib/recruitment";
import { RequireCapability } from "@/components/shell/guard";
import { EmptyState, PageHeader, Skeleton } from "@/components/ui/misc";
import { Figure, Figures } from "@/features/it/common";
import { SectionTabs } from "@/features/recruitment/nav";

export default function RecruitmentPage() {
  return <RequireCapability cap="view_recruitment"><Overview /></RequireCapability>;
}

function Overview() {
  const q = useQuery({ queryKey: ["recruitment", "summary"], queryFn: () => api.get<RecruitmentSummary>("/recruitment/summary") });
  const s = q.data;
  return (
    <div>
      <PageHeader icon={<IdentificationBadgeIcon />} title="Recruitment" description="Domestic and overseas placements: candidates, vacancies, interviews, visas and joining.">
        <SectionTabs section="recruitment" />
      </PageHeader>
      {q.isError ? <EmptyState title="Couldn't load the summary" description={errorMessage(q.error)} /> : !s ? <Skeleton className="h-72" /> : (
        <div className="flex flex-col gap-8">
          <section>
            <h2 className="mb-2 text-[13px] font-medium text-muted">This month ({fmtDate(s.period.from, "d MMM")} – {fmtDate(s.period.to, "d MMM")})</h2>
            <Figures>
              <Figure label="Registrations" value={s.kpis.registrations} hint={`${s.kpis.verified_profiles} profiles verified`} />
              <Figure label="Submissions" value={s.kpis.submissions} hint={`${s.kpis.interviews} interviews`} />
              <Figure label="Offers" value={s.kpis.offers} hint={`${s.kpis.placements} joined`} />
              <Figure label="Visas" value={s.kpis.visas_approved} hint={s.kpis.visas_refused ? `${s.kpis.visas_refused} refused` : "approved"} />
              <Figure label="Employer leads" value={s.kpis.employer_leads} />
              <Figure label="Vacancies opened" value={s.kpis.vacancies_opened} hint={`${s.kpis.verified_vacancies} open & verified`} />
            </Figures>
          </section>
          <section>
            <h2 className="mb-2 text-[13px] font-medium text-muted">Right now</h2>
            <Figures>
              <Link href="/recruitment/vacancies"><Figure label="Open vacancies" value={s.now.open_vacancies} hint={`${s.now.openings} openings`} /></Link>
              <Link href="/recruitment/candidates?available=1"><Figure label="Available candidates" value={s.now.available_candidates} /></Link>
              <Link href="/recruitment/placements?due=1"><Figure label="Check-ins due" value={s.now.check_ins_due} tone={s.now.check_ins_due ? "danger" : undefined} hint={s.now.replacements_due ? `${s.now.replacements_due} replacements owed` : undefined} /></Link>
              <Link href="/recruitment/visas"><Figure label="Open visa cases" value={s.now.open_visas} hint={s.now.documents_expiring ? `${s.now.documents_expiring} documents expiring` : undefined} /></Link>
            </Figures>
          </section>
          <section>
            <h2 className="mb-2 text-[13px] font-medium text-muted">Pipeline</h2>
            <div className="flex flex-wrap gap-2">
              {OPEN_STAGES.map((st) => (
                <div key={st} className="min-w-28 rounded-lg px-3 py-2 shadow-[inset_0_0_0_1px_var(--border)]">
                  <p className="text-[12px] text-muted">{STAGE[st].label}</p>
                  <p className="text-[20px] font-semibold tabular">{s.now.pipeline[st] ?? 0}</p>
                </div>
              ))}
            </div>
          </section>
          <section>
            <h2 className="mb-2 text-[13px] font-medium text-muted">Interviews in the next 7 days</h2>
            {s.upcoming_interviews.length === 0 ? <p className="text-[14px] text-subtle">None scheduled.</p> : (
              <ul className="divide-y divide-[var(--border)] rounded-lg shadow-[inset_0_0_0_1px_var(--border)]">
                {s.upcoming_interviews.map((i) => (
                  <li key={i.id} className="flex flex-wrap items-center gap-x-3 px-3 py-2 text-[14px]">
                    <span className="w-36 tabular text-muted">{fmtDate(i.scheduled_at, "EEE d MMM, h:mm a")}</span>
                    <Link href={`/recruitment/candidates/${i.candidate.id}`} className="font-medium hover:underline">{i.candidate.name}</Link>
                    <span className="text-muted">{i.vacancy.title} · {i.vacancy.employer}</span>
                    <span className="ml-auto text-[13px] text-subtle">{i.title} · {INTERVIEW_MODE[i.mode]}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
