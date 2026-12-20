import { humanStatus, statusTone } from "@/lib/format";

const TONES: Record<string, string> = {
  success: "bg-[color-mix(in_srgb,var(--success)_12%,transparent)] text-[var(--success)]",
  info: "bg-[color-mix(in_srgb,var(--info)_12%,transparent)] text-[var(--info)]",
  warning: "bg-[color-mix(in_srgb,var(--warning)_14%,transparent)] text-[var(--warning)]",
  danger: "bg-[color-mix(in_srgb,var(--danger)_12%,transparent)] text-[var(--danger)]",
  neutral: "bg-[var(--bg-canvas)] text-secondary border border-subtle",
};

export function StatusBadge({ status, label }: { status: string; label?: string }) {
  const tone = statusTone(status);
  return (
    <span className={`chip shrink-0 whitespace-nowrap ${TONES[tone]}`} data-tone={tone}>
      <span aria-hidden className="h-1.5 w-1.5 shrink-0 rounded-full bg-current" />
      {label ?? humanStatus(status)}
    </span>
  );
}
