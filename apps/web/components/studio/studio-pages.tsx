"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { ApiError, api } from "@/lib/api";
import type { AgentEntry, AgentExecution, SkillEntry } from "@/lib/agent-types";
import { formatDateTime } from "@/lib/format";
import type { Workflow, WorkflowCheckpoint, WorkflowResult } from "@/lib/workflow-types";

import { EmptyState, ErrorState, LoadingState, PageHeader } from "../empty-state";
import { ArrowRightIcon } from "../icons";
import { StatusBadge } from "../status-badge";
import { useToast } from "../toast";

export function AgentsPage() {
  return (
    <div className="page-shell">
      <PageHeader
        eyebrow="AI STUDIO"
        title="Agents"
        description="Specialist agents with versioned contracts. Run one only by explicit choice on a task."
      />
      <AgentConsoleLazy />
    </div>
  );
}

import { AgentConsole } from "../agents/agent-console";
function AgentConsoleLazy() {
  return <AgentConsole />;
}

export function SkillsPage() {
  return (
    <div className="page-shell">
      <PageHeader
        eyebrow="AI STUDIO"
        title="Skills"
        description="Versioned reusable skills with declared permissions, tests and enable controls."
      />
      <SkillsLibraryLazy />
    </div>
  );
}

import { SkillsLibrary } from "../skills/skills-library";
function SkillsLibraryLazy() {
  return <SkillsLibrary />;
}

export function OrchestratorPage() {
  return (
    <div className="page-shell">
      <PageHeader
        eyebrow="AI STUDIO"
        title="Orchestrator"
        description="Plan, approve, run and inspect multi-agent workflows with real task states and checkpoints."
      />
      <WorkflowConsoleLazy />
    </div>
  );
}

import { WorkflowConsole } from "../workflows/workflow-console";
function WorkflowConsoleLazy() {
  return <WorkflowConsole />;
}

export function AgentDetail({ id }: { id: string }) {
  const [agent, setAgent] = useState<AgentEntry | null>(null);
  const [executions, setExecutions] = useState<AgentExecution[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    Promise.all([
      api.getAgent(id),
      api.listAgentExecutions({ agent_id: id, limit: 10 }).catch(() => ({ items: [], count: 0, note: "" })),
    ])
      .then(([agentResult, execResult]) => {
        if (!active) return;
        setAgent(agentResult);
        setExecutions(execResult.items);
      })
      .catch((cause) => { if (active) setError(cause instanceof ApiError ? cause.message : "Could not load this agent."); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [id]);

  if (loading) return <div className="page-shell"><LoadingState label="Loading agent…" /></div>;
  if (error || !agent) return <div className="page-shell"><ErrorState message={error ?? "Agent not found."} /><Link href="/agents" className="btn-secondary w-fit">Back to agents</Link></div>;

  return (
    <div className="page-shell">
      <PageHeader
        eyebrow={`AI STUDIO — AGENT ${agent.family}`}
        title={agent.name}
        description={agent.purpose}
        actions={<Link href="/agents" className="btn-primary">Run in Agents console</Link>}
      />
      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
        <div className="flex flex-col gap-5">
          <section className="panel">
            <h2 className="panel-title">Contract</h2>
            <dl className="mt-3 grid gap-2 text-[12.5px] sm:grid-cols-2">
              {[
                ["Version", agent.version], ["State", agent.state], ["Status", agent.status], ["Maintainer", agent.maintainer],
                ["Can execute", agent.can_execute ? "Yes" : "No"], ["Model capability", agent.model_requirements.capability],
                ["Min context", `${agent.model_requirements.min_context_tokens} tokens`], ["Human approval", agent.governance.human_approval_required ? "Required" : "Not required"],
              ].map(([label, value]) => (
                <div key={String(label)} className="flex justify-between gap-3 border-b border-subtle pb-1.5">
                  <dt className="text-secondary">{label}</dt><dd className="text-right text-primary">{String(value)}</dd>
                </div>
              ))}
            </dl>
            <h3 className="mt-4 text-[13px] font-semibold text-primary">Use cases</h3>
            <ul className="mt-1.5 list-disc space-y-1 pl-4 text-[12.5px] text-secondary">
              {agent.use_cases.map((item) => <li key={item}>{item}</li>)}
            </ul>
            {agent.limitations.length > 0 ? (
              <>
                <h3 className="mt-4 text-[13px] font-semibold text-primary">Limitations</h3>
                <ul className="mt-1.5 list-disc space-y-1 pl-4 text-[12.5px] text-[#8a6424]">
                  {agent.limitations.map((item) => <li key={item}>{item}</li>)}
                </ul>
              </>
            ) : null}
          </section>
          <section className="panel">
            <h2 className="panel-title">Skills and tools</h2>
            <p className="mt-1 text-[11.5px] text-tertiary">Required skills: {agent.skills.required.join(", ") || "none"} · optional: {agent.skills.optional.join(", ") || "none"}</p>
            <p className="mt-1 text-[11.5px] text-tertiary">Tools: {agent.tools.join(", ") || "none"}</p>
            <div className="mt-3 grid gap-2 sm:grid-cols-2">
              {(agent.skill_details ?? []).map((skill) => (
                <Link key={skill.id} href={`/skills/${encodeURIComponent(skill.id)}`} className="rounded-xl border border-subtle bg-[#fafafa] px-3 py-2.5 hover:border-[#d4d4d8]">
                  <span className="block text-[12.5px] font-semibold text-primary">{skill.name ?? skill.id}</span>
                  <span className="mt-0.5 block text-[11px] text-tertiary">{skill.id} · {skill.state}</span>
                </Link>
              ))}
            </div>
          </section>
        </div>
        <aside className="flex flex-col gap-5">
          <section className="panel">
            <h2 className="panel-title">Recent executions ({executions.length})</h2>
            {executions.length === 0 ? <p className="mt-2 text-[12.5px] text-secondary">No executions recorded for this agent yet.</p> : (
              <ul className="mt-3 space-y-2">
                {executions.map((execution) => (
                  <li key={execution.id} className="rounded-xl border border-subtle bg-[#fafafa] px-3 py-2.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate text-[12px] font-medium text-primary">{execution.input?.instruction || execution.id}</span>
                      <StatusBadge status={execution.status} />
                    </div>
                    <p className="mt-1 text-[10.5px] text-tertiary">task {execution.task_id} · {formatDateTime(execution.created_at)}</p>
                  </li>
                ))}
              </ul>
            )}
          </section>
          <section className="panel">
            <h2 className="panel-title">Governance</h2>
            <p className="mt-2 text-[12.5px] leading-relaxed text-secondary">
              Required permissions: {agent.governance.required_permissions.join(", ") || "—"}. Project access: {agent.governance.project_access}.
              Output validation: {agent.quality.output_validation}. Citations: {agent.quality.require_citations ? "required" : "optional"}.
            </p>
          </section>
        </aside>
      </div>
    </div>
  );
}

export function SkillDetail({ id }: { id: string }) {
  const { notify } = useToast();
  const [skill, setSkill] = useState<SkillEntry | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setSkill(await api.getSkill(id));
      setError(null);
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : "Could not load this skill.");
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => { void load(); }, [load]);

  const toggle = async () => {
    if (!skill) return;
    setBusy(true);
    try {
      const result = await api.setSkillEnabled(skill.id, !skill.enabled);
      setSkill(result.skill);
      notify(result.skill.enabled ? "Skill enabled." : "Skill disabled.", "success");
    } catch (cause) {
      notify(cause instanceof ApiError ? cause.message : "Could not change the skill.", "danger");
    } finally {
      setBusy(false);
    }
  };

  if (loading && !skill) return <div className="page-shell"><LoadingState label="Loading skill…" /></div>;
  if (error || !skill) return <div className="page-shell"><ErrorState message={error ?? "Skill not found."} /><Link href="/skills" className="btn-secondary w-fit">Back to skills</Link></div>;

  return (
    <div className="page-shell">
      <PageHeader
        eyebrow={`AI STUDIO — SKILL ${skill.category}`}
        title={skill.name}
        description={skill.description}
        actions={
          <>
            <Link href="/skills" className="btn-secondary text-xs">All skills</Link>
            <button type="button" className="btn-primary text-xs" onClick={() => void toggle()} disabled={busy}>
              {skill.enabled ? "Disable skill" : "Enable skill"}
            </button>
          </>
        }
      />
      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
        <div className="flex flex-col gap-5">
          <section className="panel">
            <h2 className="panel-title">Purpose and operations</h2>
            <p className="mt-2 text-[13px] leading-relaxed text-secondary">{skill.purpose}</p>
            <div className="mt-3 flex flex-wrap gap-1.5">
              {skill.operations.map((op) => <span key={op} className="rounded-full border border-[#e4e4e7] bg-[#f4f4f5] px-2.5 py-0.5 text-[11px] font-medium text-[#0a0a0a]">{op}</span>)}
            </div>
            <h3 className="mt-4 text-[13px] font-semibold text-primary">Behaviour</h3>
            <p className="mt-1 text-[12.5px] text-secondary">{skill.behaviour}</p>
            <h3 className="mt-3 text-[13px] font-semibold text-primary">Failure behaviour</h3>
            <p className="mt-1 text-[12.5px] text-secondary">{skill.failure_behaviour}</p>
          </section>
          <section className="panel">
            <h2 className="panel-title">Schemas</h2>
            <p className="mt-2 text-[11px] font-semibold text-secondary">Input schema</p>
            <pre className="mt-1 max-h-[200px] overflow-auto whitespace-pre-wrap rounded-lg bg-[#fafafa] p-3 font-mono text-[10.5px] text-secondary">{JSON.stringify(skill.input_schema, null, 2)}</pre>
            <p className="mt-3 text-[11px] font-semibold text-secondary">Output schema</p>
            <pre className="mt-1 max-h-[200px] overflow-auto whitespace-pre-wrap rounded-lg bg-[#fafafa] p-3 font-mono text-[10.5px] text-secondary">{JSON.stringify(skill.output_schema, null, 2)}</pre>
          </section>
        </div>
        <aside className="flex flex-col gap-5">
          <section className="panel">
            <h2 className="panel-title">Skill details</h2>
            <dl className="mt-3 grid gap-2 text-[12.5px]">
              {[
                ["State", skill.status], ["Enabled", skill.enabled ? "Yes" : "No"], ["Version", skill.version], ["Origin", skill.origin],
                ["Maintainer", skill.maintainer], ["Licence", skill.licence], ["Executions", skill.usage.executions],
                ["Compatible agents", skill.compatible_agents.join(", ") || "—"],
              ].map(([label, value]) => (
                <div key={String(label)} className="flex justify-between gap-3"><dt className="text-secondary">{label}</dt><dd className="text-right text-primary">{String(value)}</dd></div>
              ))}
            </dl>
            {skill.state_reason ? <p className="mt-3 rounded-lg bg-[#fffaf1] px-3 py-2 text-[11.5px] text-[#8a6424]">{skill.state_reason}</p> : null}
          </section>
          <section className="panel">
            <h2 className="panel-title">Validation</h2>
            <dl className="mt-3 grid gap-2 text-[12.5px]">
              <div className="flex justify-between gap-2"><dt className="text-secondary">Manifest</dt><dd className="text-primary">{skill.validation.manifest}</dd></div>
              <div className="flex justify-between gap-2"><dt className="text-secondary">Lifecycle</dt><dd className="text-primary">{skill.validation.lifecycle}</dd></div>
              <div className="flex justify-between gap-2"><dt className="text-secondary">Declared tests</dt><dd className="text-primary">{skill.validation.declared_tests}</dd></div>
              <div className="flex justify-between gap-2"><dt className="text-secondary">Test status</dt><dd className="text-primary">{skill.validation.test_status}</dd></div>
            </dl>
            {skill.compatible_agent_details ? (
              <div className="mt-3 flex flex-wrap gap-1.5">
                {skill.compatible_agent_details.map((agent) => (
                  <Link key={agent.id} href={`/agents/${encodeURIComponent(agent.id)}`} className="rounded-full border border-subtle px-2.5 py-1 text-[11px] text-secondary hover:border-[#d4d4d8]">
                    {agent.name}
                  </Link>
                ))}
              </div>
            ) : null}
          </section>
        </aside>
      </div>
    </div>
  );
}

export function OrchestratorDetail({ id }: { id: string }) {
  const { notify } = useToast();
  const [workflow, setWorkflow] = useState<Workflow | null>(null);
  const [result, setResult] = useState<WorkflowResult | null>(null);
  const [checkpoints, setCheckpoints] = useState<WorkflowCheckpoint[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const wf = await api.getWorkflow(id);
      setWorkflow(wf);
      setError(null);
      const [resultValue, checkpointValue] = await Promise.allSettled([
        wf.result_available ? api.getWorkflowResult(id) : Promise.resolve(null),
        api.getWorkflowCheckpoints(id),
      ]);
      if (resultValue.status === "fulfilled") setResult(resultValue.value);
      if (checkpointValue.status === "fulfilled") setCheckpoints(checkpointValue.value.items);
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : "Could not load this workflow.");
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => { void load(); }, [load]);

  const act = async (action: "approve" | "reject" | "execute" | "pause" | "resume" | "cancel") => {
    setBusy(true);
    try {
      if (action === "approve") await api.approveWorkflow(id);
      if (action === "reject") await api.rejectWorkflow(id);
      if (action === "execute") await api.executeWorkflow(id);
      if (action === "pause") await api.pauseWorkflow(id);
      if (action === "resume") await api.resumeWorkflow(id);
      if (action === "cancel") await api.cancelWorkflow(id);
      notify(`Workflow ${action} request accepted.`, "success");
      await load();
    } catch (cause) {
      notify(cause instanceof ApiError ? cause.message : `Could not ${action} the workflow.`, "danger");
    } finally {
      setBusy(false);
    }
  };

  if (loading && !workflow) return <div className="page-shell"><LoadingState label="Loading workflow…" /></div>;
  if (error || !workflow) return <div className="page-shell"><ErrorState message={error ?? "Workflow not found."} /><Link href="/orchestrator" className="btn-secondary w-fit">Back to orchestrator</Link></div>;

  const tasks =
    workflow.tasks && workflow.tasks.length > 0
      ? workflow.tasks.map((task) => ({
          key: task.task_key,
          title: task.title,
          status: task.status,
          agent_id: task.agent_id,
          agent_version: task.agent_version,
          required: task.required,
          attempts: task.attempt,
          error_code: task.error_code as string | null,
        }))
      : (workflow.plan?.tasks ?? []).map((task) => ({
          key: task.key,
          title: task.title,
          status: "planned",
          agent_id: task.agent_id,
          agent_version: task.agent_version,
          required: task.required,
          attempts: 0,
          error_code: null as string | null,
        }));

  return (
    <div className="page-shell">
      <PageHeader
        eyebrow="AI STUDIO — ORCHESTRATOR"
        title={workflow.objective || workflow.id}
        description={`Workflow ${workflow.id} · task ${workflow.task_id} · planner ${workflow.planner_mode}`}
        actions={
          <>
            <Link href="/orchestrator" className="btn-secondary text-xs">All workflows</Link>
            {workflow.approval_required && workflow.approval_state !== "approved" ? (
              <button type="button" className="btn-primary text-xs" onClick={() => void act("approve")} disabled={busy}>Approve plan</button>
            ) : null}
            {["planned", "approved"].includes(String(workflow.status)) ? (
              <button type="button" className="btn-primary text-xs" onClick={() => void act("execute")} disabled={busy}>Execute</button>
            ) : null}
            {workflow.status === "running" ? (
              <button type="button" className="btn-secondary text-xs" onClick={() => void act("pause")} disabled={busy}>Pause</button>
            ) : null}
            {workflow.status === "paused" ? (
              <button type="button" className="btn-secondary text-xs" onClick={() => void act("resume")} disabled={busy}>Resume</button>
            ) : null}
            {!["completed", "completed_with_warnings", "failed", "cancelled"].includes(String(workflow.status)) ? (
              <button type="button" className="btn-ghost text-xs" onClick={() => void act("cancel")} disabled={busy}>Cancel</button>
            ) : null}
          </>
        }
      />
      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
        <div className="flex flex-col gap-5">
          <section className="panel">
            <h2 className="panel-title">Workflow state</h2>
            <div className="mt-3 flex flex-wrap items-center gap-2">
              <StatusBadge status={String(workflow.status)} />
              <span className="chip bg-[#f4f4f5] text-[#0a0a0a]">Approval: {workflow.approval_state}</span>
              <span className="chip bg-[#fafafa] text-secondary">Plan version {workflow.plan_version}</span>
              <span className="chip bg-[#fafafa] text-secondary">Run {workflow.run_count}</span>
            </div>
            <p className="mt-2 text-[11.5px] text-tertiary">Created {formatDateTime(workflow.created_at)} · started {formatDateTime(workflow.started_at)} · finished {formatDateTime(workflow.finished_at)}</p>
            {workflow.error_detail ? <p className="mt-2 rounded-lg bg-[#fff1f2] px-3 py-2 text-[12px] text-[#a8434e]">{workflow.error_code}: {workflow.error_detail}</p> : null}
            <h3 className="mt-4 text-[13px] font-semibold text-primary">Tasks ({tasks.length})</h3>
            {tasks.length === 0 ? <p className="mt-1 text-[12.5px] text-secondary">No task state is available.</p> : (
              <ul className="mt-2 space-y-2">
                {tasks.map((task) => (
                  <li key={task.key} className="rounded-xl border border-subtle bg-[#fafafa] p-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <p className="text-[12.5px] font-semibold text-primary">{task.title} <span className="font-normal text-tertiary">({task.key})</span></p>
                      <StatusBadge status={task.status} />
                    </div>
                    <p className="mt-1 text-[11px] text-tertiary">
                      agent {task.agent_id}@{task.agent_version} · {task.required ? "required" : "optional"} · attempts {task.attempts}
                      {task.error_code ? ` · error ${task.error_code}` : ""}
                    </p>
                  </li>
                ))}
              </ul>
            )}
          </section>
          {result ? (
            <section className="panel">
              <h2 className="panel-title">Consolidated result</h2>
              <p className="mt-1 text-[11.5px] text-tertiary">{result.result_kind} · {result.reason}</p>
              <p className="mt-2 text-[12.5px] text-secondary">Mandatory complete: {result.completeness.all_mandatory_complete ? "Yes" : "No"} · conflicts {result.unresolved_conflicts}</p>
              {result.summaries.length > 0 ? (
                <ul className="mt-3 space-y-2">
                  {result.summaries.map((summary) => (
                    <li key={`${summary.task_key}-${summary.execution_id}`} className="rounded-xl border border-subtle bg-[#fafafa] p-3">
                      <p className="text-[11px] text-tertiary">{summary.agent_id} · {summary.task_key} · {summary.kind}</p>
                      <p className="mt-1 whitespace-pre-wrap text-[12.5px] leading-relaxed text-primary">{summary.text}</p>
                    </li>
                  ))}
                </ul>
              ) : null}
              {result.warnings.length > 0 ? (
                <ul className="mt-3 list-disc space-y-1 pl-4 text-[11.5px] text-[#8a6424]">{result.warnings.map((item) => <li key={item}>{item}</li>)}</ul>
              ) : null}
            </section>
          ) : null}
        </div>
        <aside className="flex flex-col gap-5">
          <section className="panel">
            <h2 className="panel-title">Plan</h2>
            {workflow.plan ? (
              <dl className="mt-3 grid gap-2 text-[12.5px]">
                <div className="flex justify-between"><dt className="text-secondary">Objective</dt><dd className="max-w-[65%] text-right text-primary">{workflow.plan.objective}</dd></div>
                <div className="flex justify-between"><dt className="text-secondary">Max parallelism</dt><dd className="text-primary">{workflow.max_parallelism}</dd></div>
                <div className="flex justify-between"><dt className="text-secondary">Tasks</dt><dd className="text-primary">{workflow.plan.tasks.length}</dd></div>
              </dl>
            ) : <p className="mt-2 text-[12.5px] text-secondary">No plan stored.</p>}
          </section>
          <section className="panel">
            <h2 className="panel-title">Checkpoints ({checkpoints.length})</h2>
            {checkpoints.length === 0 ? <p className="mt-2 text-[12.5px] text-secondary">No checkpoints yet.</p> : (
              <ul className="mt-2 space-y-1.5">
                {checkpoints.map((checkpoint) => (
                  <li key={checkpoint.id} className="flex items-center justify-between gap-2 rounded-lg border border-subtle px-2.5 py-2 text-[11.5px]">
                    <span className="text-secondary">v{checkpoint.version} · {checkpoint.reason}</span>
                    <span className="text-tertiary">{formatDateTime(checkpoint.created_at)}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>
          <section className="panel">
            <h2 className="panel-title">Related</h2>
            <div className="mt-2 flex flex-col gap-2">
              <Link href={`/tasks/${workflow.task_id}`} className="btn-secondary !py-1.5 text-xs">Open task</Link>
              <Link href={`/projects/${workflow.project_id}`} className="btn-ghost !py-1.5 text-xs">Open project <ArrowRightIcon size={12} /></Link>
            </div>
          </section>
        </aside>
      </div>
    </div>
  );
}
