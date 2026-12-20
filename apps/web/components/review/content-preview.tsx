"use client";

import { statusTone } from "@/lib/format";
import type {
  ReviewContentBlock,
  ReviewContentSection,
  ReviewWorkspaceResponse,
} from "@/lib/review-types";
import { reviewStatusLabel } from "@/lib/review-types";

export function isAcknowledgeableSecurityReason(reason: string): boolean {
  const lower = reason.toLowerCase();
  if (
    lower.includes("latest version") ||
    lower.includes("already approved") ||
    lower.includes("awaiting human review") ||
    lower.includes("no generated artefacts") ||
    lower.includes("clearance") ||
    lower.includes("may not approve") ||
    lower.includes("not authorised") ||
    lower.includes("outside the principal") ||
    lower.includes("credentials") ||
    lower.includes("approval_revoked")
  ) {
    return false;
  }
  return /(security|inspection|incomplete|stale|ceiling|review|blocked)/i.test(lower);
}

export function ReviewStatusChip({ status }: { status: string }) {
  const tone = statusTone(status);
  const tones: Record<string, string> = {
    success: "bg-[color-mix(in_srgb,var(--success)_12%,transparent)] text-[var(--success)]",
    info: "bg-[color-mix(in_srgb,var(--info)_12%,transparent)] text-[var(--info)]",
    warning: "bg-[color-mix(in_srgb,var(--warning)_14%,transparent)] text-[var(--warning)]",
    danger: "bg-[color-mix(in_srgb,var(--danger)_12%,transparent)] text-[var(--danger)]",
    neutral: "bg-[var(--bg-canvas)] text-secondary border border-subtle",
  };
  return (
    <span className={`chip ${tones[tone]}`} data-tone={tone}>
      <span aria-hidden className="h-1.5 w-1.5 rounded-full bg-current" />
      {reviewStatusLabel(status)}
    </span>
  );
}

export function BlockView({ block }: { block: ReviewContentBlock }) {
  const kind = block.type;
  if (kind === "table" && Array.isArray(block.columns)) {
    const rows = (block.rows ?? []).filter(Array.isArray);
    return (
      <div className="mt-2 overflow-x-auto">
        <table className="min-w-full border-collapse text-left text-xs">
          <thead>
            <tr>
              {block.columns.map((column, index) => (
                <th key={index} className="border border-subtle bg-[var(--bg-canvas)] px-2 py-1.5 font-semibold text-primary">
                  {column}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row, rowIndex) => (
              <tr key={rowIndex}>
                {(row as unknown[]).map((cell, cellIndex) => (
                  <td key={cellIndex} className="border border-subtle px-2 py-1.5 text-secondary">
                    {String(cell ?? "")}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  }
  if ((kind === "list" || kind === "checklist" || kind === "steps") && Array.isArray(block.items)) {
    const ListTag = kind === "steps" ? "ol" : "ul";
    return (
      <ListTag className={`mt-2 space-y-1 pl-5 text-sm text-secondary ${kind === "steps" ? "list-decimal" : "list-disc"}`}>
        {block.items.map((item, index) => (
          <li key={index}>
            {typeof item === "object" && item !== null ? String(item.text ?? item.value ?? "") : String(item)}
          </li>
        ))}
      </ListTag>
    );
  }
  if (kind === "key_values" && Array.isArray(block.items)) {
    return (
      <dl className="mt-2 grid gap-1 text-sm">
        {block.items.map((item, index) => {
          const entry = (typeof item === "object" && item !== null ? item : {}) as Record<string, unknown>;
          return (
            <div key={index} className="flex flex-wrap gap-2 border-b border-subtle py-1">
              <dt className="font-medium text-primary">{String(entry.key ?? "")}</dt>
              <dd className="text-secondary">{String(entry.value ?? "")}</dd>
            </div>
          );
        })}
      </dl>
    );
  }
  if (kind === "metrics" && Array.isArray(block.items)) {
    return (
      <div className="mt-2 grid gap-2 sm:grid-cols-3">
        {block.items.map((item, index) => {
          const entry = (typeof item === "object" && item !== null ? item : {}) as Record<string, unknown>;
          return (
            <div key={index} className="rounded-card border border-subtle bg-[var(--bg-canvas)] p-3">
              <p className="text-[11px] text-tertiary">{String(entry.label ?? "")}</p>
              <p className="text-lg font-semibold text-primary">
                {String(entry.value ?? "")} {entry.unit ? String(entry.unit) : ""}
              </p>
            </div>
          );
        })}
      </div>
    );
  }
  if (kind === "diagram" && Array.isArray(block.nodes)) {
    return (
      <div className="mt-2 space-y-1 rounded-card border border-subtle bg-[var(--bg-canvas)] p-3 text-xs text-secondary">
        {block.nodes.map((node, index) => (
          <span key={index} className="mr-2 inline-flex rounded-chip border border-subtle bg-surface px-2 py-1">
            {node.label ?? node.id}
          </span>
        ))}
        {(block.edges ?? []).map((edge, index) => (
          <p key={index} className="text-[11px] text-tertiary">
            {edge.from} → {edge.to} {edge.label ? `(${edge.label})` : ""}
          </p>
        ))}
      </div>
    );
  }
  if (kind === "timeline" && Array.isArray(block.events)) {
    return (
      <ul className="mt-2 space-y-1 border-l-2 border-[var(--accent)] pl-3 text-sm text-secondary">
        {block.events.map((event, index) => (
          <li key={index}>
            <span className="font-medium text-primary">{event.when}</span> {event.label}
            {event.detail ? <span className="text-tertiary"> — {event.detail}</span> : null}
          </li>
        ))}
      </ul>
    );
  }
  if (kind === "chart" && Array.isArray(block.labels)) {
    return (
      <div className="mt-2 space-y-1 text-xs text-secondary">
        {block.labels.map((label, index) => (
          <div key={index} className="flex items-center gap-2">
            <span className="w-28 truncate">{label}</span>
            <span
              className="h-2 rounded-full bg-[var(--accent)]"
              style={{ width: `${Math.min(100, Math.max(4, Number((block.values ?? [])[index] ?? 0) * 4))}%` }}
            />
            <span className="tabular-nums">{String((block.values ?? [])[index] ?? "")}</span>
          </div>
        ))}
      </div>
    );
  }
  if (kind === "quote" || kind === "code") {
    return (
      <pre className="mt-2 whitespace-pre-wrap rounded-card border border-subtle bg-[var(--bg-canvas)] p-3 text-xs text-secondary">
        {block.text}
      </pre>
    );
  }
  return <p className="mt-2 text-sm leading-relaxed text-secondary">{String(block.text ?? "")}</p>;
}

export function ContentPreview({ content }: { content: ReviewWorkspaceResponse["version"]["content"] }) {
  const sections = Array.isArray(content.sections) ? (content.sections as ReviewContentSection[]) : [];
  return (
    <article data-no-translate="true" className="space-y-4">
      <header>
        <h2 className="text-xl font-semibold text-primary">{content.title || "Untitled deliverable"}</h2>
        {content.subtitle ? <p className="mt-1 text-sm text-secondary">{content.subtitle}</p> : null}
      </header>
      {sections.length === 0 ? (
        <p className="text-sm text-tertiary">This content version has no sections.</p>
      ) : (
        sections.map((section, index) => (
          <section key={section.id || index} className="rounded-card border border-subtle p-3">
            <h3 className="text-sm font-semibold text-primary">{section.title || section.id || `Section ${index + 1}`}</h3>
            {(section.blocks ?? []).map((block, blockIndex) => (
              <BlockView key={blockIndex} block={block} />
            ))}
            {section.speaker_notes ? (
              <p className="mt-2 rounded-control bg-[var(--bg-canvas)] p-2 text-xs text-tertiary">Notes: {section.speaker_notes}</p>
            ) : null}
          </section>
        ))
      )}
      {Array.isArray(content.citations) && content.citations.length > 0 ? (
        <section className="rounded-card border border-subtle p-3">
          <h3 className="text-sm font-semibold text-primary">Evidence references</h3>
          <ul className="mt-2 list-decimal space-y-1 pl-5 text-xs text-secondary">
            {content.citations.map((citation, index) => (
              <li key={index}>{String(citation.evidence_id ?? citation.id ?? JSON.stringify(citation))}</li>
            ))}
          </ul>
        </section>
      ) : null}
      {Array.isArray(content.gaps) && content.gaps.length > 0 ? (
        <section className="rounded-card border border-subtle p-3">
          <h3 className="text-sm font-semibold text-primary">Gaps and limitations</h3>
          <ul className="mt-2 list-disc space-y-1 pl-5 text-xs text-secondary">
            {content.gaps.map((gap, index) => (
              <li key={index}>
                {String(gap.section ?? "")}: {String(gap.reason ?? "")}
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </article>
  );
}
