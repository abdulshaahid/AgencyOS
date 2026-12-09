/** Notion settings section: title over a hairline, optional action on the right. */
export function Section({ title, description, action, children }: {
  title: string; description?: React.ReactNode; action?: React.ReactNode; children: React.ReactNode;
}) {
  return (
    <section>
      <div className="mb-4 flex flex-wrap items-end justify-between gap-3 pb-3 shadow-[inset_0_-1px_0_var(--border)]">
        <div className="min-w-0 flex-[1_1_16rem]">
          <h2 className="text-[16px] font-medium">{title}</h2>
          {description && <p className="mt-0.5 text-[13px] text-muted">{description}</p>}
        </div>
        {action && <div className="flex shrink-0 items-center gap-1">{action}</div>}
      </div>
      {children}
    </section>
  );
}
