"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { api } from "@/lib/api";
import type { Capabilities } from "@/lib/types";

import { PageHeader, GapNotice } from "@/components/empty-state";

const CAPABILITIES = [
  { title: "Ingest", body: "Upload files, add URLs or paste text. Every source is validated, extracted and traced." },
  { title: "Understand", body: "Multimodal understanding and a Canonical Evidence State record claims, sources and contradictions." },
  { title: "Transform", body: "Convert source content into 165+ deliverable types: reports, briefings, presentations, tables and more." },
  { title: "Verify", body: "Content, evidence, privacy and artifact checks run before release. Security checks fail closed." },
  { title: "Review and export", body: "A human reviews, edits, regenerates, approves and exports. Approval is bound to the exact content hash." },
  { title: "Stay local", body: "All AI inference uses the local Model Router. No external AI inference API is called." },
];

export default function AboutPage() {
  const [capabilities, setCapabilities] = useState<Capabilities | null>(null);
  const [error, setError] = useState(false);

  useEffect(() => {
    api.capabilities().then(setCapabilities).catch(() => setError(true));
  }, []);

  return (
    <div className="page-shell max-w-[1080px]">
      <PageHeader
        eyebrow="ABOUT"
        title="DYNAMISM"
        description="A local-first AI content transformation and intelligence platform. It protects the truth while transforming information into useful deliverables."
        actions={<Link href="/transformations/new" className="btn-primary">Create a transformation</Link>}
      />
      <section className="panel">
        <h2 className="panel-title">How the product works</h2>
        <div className="mt-4 grid gap-3 md:grid-cols-2 lg:grid-cols-3">
          {CAPABILITIES.map((item, index) => (
            <div key={item.title} className="rounded-xl border border-subtle bg-[#fafafa] p-4">
              <p className="text-[10.5px] font-semibold tracking-[0.1em] text-[#fb0000]">0{index + 1}</p>
              <p className="mt-1 text-[14px] font-semibold text-primary">{item.title}</p>
              <p className="mt-1 text-[12.5px] leading-relaxed text-secondary">{item.body}</p>
            </div>
          ))}
        </div>
      </section>
      <div className="grid gap-5 md:grid-cols-2">
        <section className="panel">
          <h2 className="panel-title">Semantic transformation vs file conversion</h2>
          <p className="mt-2 text-[13px] leading-relaxed text-secondary">
            <strong className="text-primary">Semantic transformation</strong> changes the meaning and form. Examples: PDF to
            technical report, research paper to presentation, or several documents to a comparative report. It uses the local model.
          </p>
          <p className="mt-2 text-[13px] leading-relaxed text-secondary">
            <strong className="text-primary">File conversion</strong> keeps the same content in a different format. Examples:
            DOCX to PDF, PPTX to PDF, XLSX to CSV. It is deterministic and does not call a model.
          </p>
          <div className="mt-3 flex flex-wrap gap-2">
            <Link href="/transformations/new" className="btn-soft text-xs">Start a transformation</Link>
            <Link href="/transformations/new?mode=convert" className="btn-secondary text-xs">Convert a file</Link>
          </div>
        </section>
        <section className="panel">
          <h2 className="panel-title">Runtime</h2>
          {capabilities ? (
            <dl className="mt-3 grid gap-2 text-[13px]">
              <div className="flex justify-between gap-2"><dt className="text-secondary">Version</dt><dd className="font-mono text-xs">{capabilities.build.version}</dd></div>
              <div className="flex justify-between gap-2"><dt className="text-secondary">Database</dt><dd>{capabilities.runtime.database}</dd></div>
              <div className="flex justify-between gap-2"><dt className="text-secondary">Worker</dt><dd>{capabilities.runtime.worker}</dd></div>
              <div className="flex justify-between gap-2"><dt className="text-secondary">Model gateway</dt><dd>{capabilities.runtime.model_gateway}</dd></div>
              <div className="flex justify-between gap-2"><dt className="text-secondary">Inference</dt><dd>{capabilities.runtime.inference}</dd></div>
            </dl>
          ) : (
            <p className="mt-2 text-sm text-secondary">{error ? "The API is not reachable." : "Loading runtime…"}</p>
          )}
        </section>
      </div>
      <GapNotice title="What DYNAMISM is not">
        It is not a cloud AI wrapper. It is not a general-purpose chatbot. AI output never becomes approved or verified by
        itself: human review and approval are required before export.
      </GapNotice>
    </div>
  );
}
