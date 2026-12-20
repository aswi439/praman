import type { ReactNode } from "react";

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center gap-2.5 rounded-2xl border border-dashed border-[#d4d4d8] bg-[#fafafa] px-6 py-12 text-center">
      <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#0a0a0a] text-white">
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" aria-hidden>
          <path d="M4 7a2 2 0 0 1 2-2h4l2 2h6a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2Z" strokeLinejoin="round" />
        </svg>
      </span>
      <h3 className="panel-title !text-[16px]">{title}</h3>
      <p className="max-w-md text-[13px] text-secondary">{description}</p>
      {action}
    </div>
  );
}

export function PageHeader({
  title,
  description,
  actions,
  eyebrow,
}: {
  title: string;
  description?: string;
  actions?: ReactNode;
  eyebrow?: string;
}) {
  return (
    <div className="flex flex-col gap-3 border-b border-[#e4e4e7] pb-4 sm:flex-row sm:items-end sm:justify-between">
      <div className="min-w-0">
        {eyebrow ? (
          <p className="eyebrow">{eyebrow}</p>
        ) : null}
        <h1 className="page-title mt-0.5">{title}</h1>
        {description ? <p className="mt-1 max-w-2xl text-[13.5px] leading-relaxed text-secondary">{description}</p> : null}
      </div>
      {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
    </div>
  );
}

export function LoadingState({ label = "Loading…" }: { label?: string }) {
  return (
    <div className="flex flex-col gap-3" role="status" aria-live="polite">
      <div className="skeleton h-5 w-48" />
      <div className="skeleton h-24 w-full" />
      <p className="text-xs text-tertiary">{label}</p>
    </div>
  );
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="rounded-card border border-[#f3c9ce] bg-[#fff7f8] px-4 py-3 text-sm text-[#a8434e]">
      <p>{message}</p>
      {onRetry ? (
        <button type="button" className="btn-secondary mt-2 !py-1.5 text-xs" onClick={onRetry}>
          Try again
        </button>
      ) : null}
    </div>
  );
}

export function GapNotice({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="rounded-card border border-[#f0dcb8] bg-[#fffaf1] px-4 py-3">
      <p className="text-[13px] font-semibold text-[#8a6424]">{title}</p>
      <div className="mt-1 text-[12.5px] leading-relaxed text-[#7b653f]">{children}</div>
    </div>
  );
}
