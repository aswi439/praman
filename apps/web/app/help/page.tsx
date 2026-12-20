import Link from "next/link";

import { HelpActions } from "@/components/help-actions";

const WORKFLOW = [
  {
    step: "1",
    title: "Create a project",
    body: "Open My Projects and create a project. Tasks, sources and outputs stay inside the project boundary.",
  },
  {
    step: "2",
    title: "Submit sources",
    body: "Use New Task to upload files or paste text. Submitted sources are processed locally into the Canonical Evidence State before generation starts.",
  },
  {
    step: "3",
    title: "Configure and start the transformation",
    body: "Choose a deliverable, audience, tone, language and formats from the actual registry. Start Transformation runs the local orchestration pipeline and shows real task status.",
  },
  {
    step: "4",
    title: "Review the generated version",
    body: "Every generated version starts as Awaiting human review. In Review & Approve inspect content, cited evidence, verification results and the security gate before deciding.",
  },
  {
    step: "5",
    title: "Edit, comment or regenerate",
    body: "Saving an edit creates a new version with fresh rendering and security checks. Regeneration creates a new transformation request through the same pipeline. Earlier approvals do not apply to changed content.",
  },
  {
    step: "6",
    title: "Approve and export",
    body: "Only the latest, security-eligible version can be approved. Approved versions can be exported per format or as a ZIP with MANIFEST.json. The browser saves the downloaded files.",
  },
];

const FAQ = [
  {
    q: "Why can I not approve this version?",
    a: "The backend blocks approval when a mandatory security check fails, is incomplete or stale, when verification is incomplete, when the version is not the latest, or when your role lacks the release-approve permission. The exact reasons are shown in the decision panel.",
  },
  {
    q: "Why did my approval stop applying?",
    a: "Approval is bound to one version and its content hash. An edit creates a new version. A change to evidence classification or policy can also revoke an existing approval.",
  },
  {
    q: "Why is export unavailable?",
    a: "Export requires an approved, latest version whose approval hash matches the content, whose artifacts passed the security gate, and a role with export permission. Drafts and blocked outputs are never exported as approved deliverables.",
  },
  {
    q: "Where do downloaded files go?",
    a: "Exports are delivered as normal browser downloads. DYNAMISM cannot choose an arbitrary folder on your computer.",
  },
  {
    q: "How do keyboard shortcuts work?",
    a: "Press Ctrl+K (or Cmd+K on macOS) to open global search. Press Escape to close search or dialogs.",
  },
];

export default function HelpPage() {
  return (
    <div className="space-y-4">
      <header>
        <p className="eyebrow">HELP &amp; TUTORIALS</p>
        <h1 className="page-title">Help &amp; Tutorials</h1>
        <p className="page-subtitle">
          Follow the DYNAMISM workflow from source submission to secure export, with answers to common review
          questions.
        </p>
        <HelpActions />
      </header>

      <section className="card p-4">
        <h2 className="panel-title">The complete workflow</h2>
        <ol className="mt-3 grid gap-3 md:grid-cols-2">
          {WORKFLOW.map((item) => (
            <li key={item.step} className="rounded-card border border-subtle p-3">
              <p className="text-xs font-semibold text-[var(--accent)]">STEP {item.step}</p>
              <p className="mt-1 text-sm font-semibold text-primary">{item.title}</p>
              <p className="mt-1 text-xs leading-relaxed text-secondary">{item.body}</p>
            </li>
          ))}
        </ol>
        <div className="mt-3 flex flex-wrap gap-2">
          <Link href="/tasks/new" className="btn-primary !py-1.5 text-xs">
            Start a transformation
          </Link>
          <Link href="/review" className="btn-secondary !py-1.5 text-xs">
            Open Review &amp; Approve
          </Link>
          <Link href="/library" className="btn-secondary !py-1.5 text-xs">
            Open Output Library
          </Link>
        </div>
      </section>

      <section className="card p-4">
        <h2 className="panel-title">Common questions</h2>
        <dl className="mt-3 space-y-3">
          {FAQ.map((item) => (
            <div key={item.q} className="rounded-card border border-subtle p-3">
              <dt className="text-sm font-semibold text-primary">{item.q}</dt>
              <dd className="mt-1 text-xs leading-relaxed text-secondary">{item.a}</dd>
            </div>
          ))}
        </dl>
      </section>

      <section className="card p-4">
        <h2 className="panel-title">Feature guides</h2>
        <div className="mt-2 grid gap-2 text-xs sm:grid-cols-2 lg:grid-cols-4">
          {[
            { href: "/projects", title: "Projects", body: "Group related tasks, sources and outputs." },
            { href: "/tasks", title: "Tasks", body: "Monitor execution, failures and generated outputs." },
            { href: "/deliverables", title: "Deliverables", body: "Run the deliverable engine and inspect outputs." },
            { href: "/skills", title: "Skills Library", body: "See registered skills and runtime state." },
            { href: "/templates", title: "Templates", body: "Browse registered templates." },
            { href: "/models", title: "Model Management", body: "See the local Model Router registry." },
            { href: "/assistant", title: "Chat Workspace", body: "Ask about features and request transformations." },
            { href: "/settings", title: "Settings", body: "Runtime status and preferences." },
          ].map((item) => (
            <Link key={item.href} href={item.href} className="rounded-card border border-subtle p-3 transition-colors hover:border-[var(--accent)]">
              <p className="font-semibold text-primary">{item.title}</p>
              <p className="mt-1 text-[11px] text-secondary">{item.body}</p>
            </Link>
          ))}
        </div>
      </section>
    </div>
  );
}
