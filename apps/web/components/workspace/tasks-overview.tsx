"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import { api } from "@/lib/api";
import type { TransformationRequest } from "@/lib/deliverable-types";
import { TERMINAL_TRANSFORMATION_STATUS } from "@/lib/deliverable-types";
import { formatDateTime } from "@/lib/format";
import type { Project, Task } from "@/lib/types";

import { EmptyState, LoadingState, PageHeader } from "../empty-state";
import { ArrowRightIcon, PlusIcon } from "../icons";
import { StatusBadge } from "../status-badge";

type View = "all" | "active" | "history" | "tasks";

export function TasksOverview() {
  const params = useSearchParams();
  const urlView = (params.get("view") as View) || "all";
  const [view, setView] = useState<View>(urlView);
  const [transformations, setTransformations] = useState<TransformationRequest[]>([]);
  const [tasks, setTasks] = useState<Task[]>([]);
  const [projects, setProjects] = useState<Project[]>([]);
  const [search, setSearch] = useState("");
  const [projectFilter, setProjectFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);

  useEffect(() => {
    setView(urlView);
  }, [urlView]);

  useEffect(() => {
    let active = true;
    const load = async (background = false) => {
      if (background && typeof document !== "undefined" && document.hidden) return;
      const trPromise = api.listTransformations({ limit: 50, compact: true }).then((res) => {
        if (active) {
          setTransformations(res.items);
          setLoading(false);
        }
        return res;
      });
      const pPromise = api.listProjects().then((res) => {
        if (active) setProjects(res.items);
        return res;
      });
      const tPromise = api.listTasks(undefined, { compact: true, limit: 50 }).then((res) => {
        if (active) setTasks(res.items);
        return res;
      });
      const results = await Promise.allSettled([trPromise, tPromise, pPromise]);
      if (!active) return;
      if (results.every((item) => item.status === "rejected")) setError(true);
      setLoading(false);
    };
    void load(false);
    const timer = window.setInterval(() => void load(true), 12000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, []);

  const projectNames = useMemo(() => Object.fromEntries(projects.map((item) => [item.id, item.name])), [projects]);

  const filtered = useMemo(() => {
    const term = search.trim().toLowerCase();
    return transformations.filter((item) => {
      if (projectFilter && item.project_id !== projectFilter) return false;
      if (view === "active" && TERMINAL_TRANSFORMATION_STATUS.includes(item.status)) return false;
      if (view === "history" && !TERMINAL_TRANSFORMATION_STATUS.includes(item.status)) return false;
      if (!term) return true;
      return (
        item.id.toLowerCase().includes(term) ||
        item.request_text.toLowerCase().includes(term) ||
        item.deliverable_ids.join(" ").toLowerCase().includes(term)
      );
    });
  }, [transformations, projectFilter, view, search]);

  const filteredTasks = useMemo(() => {
    const term = search.trim().toLowerCase();
    return tasks.filter((task) => {
      if (projectFilter && task.project_id !== projectFilter) return false;
      if (!term) return true;
      return task.title.toLowerCase().includes(term) || task.id.toLowerCase().includes(term);
    });
  }, [tasks, projectFilter, search]);

  const activeCount = transformations.filter((item) => !TERMINAL_TRANSFORMATION_STATUS.includes(item.status)).length;

  return (
    <div className="page-shell">
      <PageHeader
        eyebrow="WORKSPACE"
        title="Active work"
        description="Follow running transformations, inspect generated results and return to any earlier task."
        actions={
          <Link href="/transformations/new" className="btn-primary">
            <PlusIcon size={15} /> New transformation
          </Link>
        }
      />

      <div className="flex flex-col gap-3 rounded-card border border-subtle bg-white p-3 sm:flex-row sm:items-center">
        <nav className="flex flex-wrap gap-1" aria-label="Workspace views">
          {([
            ["all", "All transformations"],
            ["active", `Active (${activeCount})`],
            ["history", "History"],
            ["tasks", "Tasks"],
          ] as [View, string][]).map(([value, label]) => (
            <button
              key={value}
              type="button"
              onClick={() => setView(value)}
              className={`rounded-lg px-3 py-1.5 text-[12.5px] font-medium transition-colors ${
                view === value ? "bg-[#f4f4f5] text-[#0a0a0a]" : "text-secondary hover:bg-[#fafafa]"
              }`}
            >
              {label}
            </button>
          ))}
        </nav>
        <div className="flex flex-1 flex-col gap-2 sm:flex-row sm:justify-end">
          <input
            className="field mt-0 sm:w-[240px]"
            placeholder="Search by title or ID…"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            aria-label="Search workspace"
          />
          <select
            className="field mt-0 sm:w-[190px]"
            value={projectFilter}
            onChange={(event) => setProjectFilter(event.target.value)}
            aria-label="Filter by project"
          >
            <option value="">All projects</option>
            {projects.map((project) => (
              <option key={project.id} value={project.id}>{project.name}</option>
            ))}
          </select>
        </div>
      </div>

      {error ? (
        <div role="alert" className="rounded-card border border-[#f3c9ce] bg-[#fff7f8] px-4 py-3 text-sm text-[#a8434e]">
          The API is not reachable, so work cannot be loaded. Start the local stack and try again.
        </div>
      ) : null}

      {loading ? <LoadingState label="Loading your work…" /> : null}

      {!loading && view !== "tasks" ? (
        filtered.length === 0 ? (
          <EmptyState
            title={view === "active" ? "Nothing is running" : "No transformations yet"}
            description="Start a transformation from Create. Active work and generated outputs will appear here."
            action={<Link href="/transformations/new" className="btn-primary mt-1"><PlusIcon size={15} /> Create a transformation</Link>}
          />
        ) : (
          <ul className="grid gap-2.5">
            {filtered.map((item) => (
              <li key={item.id} className="panel !p-0">
                <div className="flex flex-col gap-3 p-4 sm:flex-row sm:items-center sm:justify-between">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <Link href={`/transformations/${item.id}/workspace`} className="truncate text-[14px] font-semibold text-primary hover:underline">
                        {item.request_text || item.deliverable_ids.join(", ") || item.id}
                      </Link>
                      <StatusBadge status={item.status} />
                    </div>
                    <p className="mt-1 text-[11.5px] text-tertiary">
                      {projectNames[item.project_id] ?? item.project_id} · {item.deliverable_ids.length} deliverable(s) ·{" "}
                      {item.artifact_count} artifact(s) · started {formatDateTime(item.created_at)}
                    </p>
                    {item.error_detail ? <p className="mt-1 text-[11.5px] text-[#a8434e]">{item.error_detail}</p> : null}
                  </div>
                  <div className="flex shrink-0 flex-wrap gap-2">
                    <Link href={`/transformations/${item.id}/workspace`} className="btn-soft !py-1.5 text-xs">
                      Open workspace
                    </Link>
                    <Link href={`/transformations/${item.id}/result`} className="btn-secondary !py-1.5 text-xs">
                      Result
                      <ArrowRightIcon size={13} />
                    </Link>
                  </div>
                </div>
              </li>
            ))}
          </ul>
        )
      ) : null}

      {!loading && view === "tasks" ? (
        filteredTasks.length === 0 ? (
          <EmptyState title="No tasks yet" description="A task groups sources, understanding and evidence for a transformation." />
        ) : (
          <ul className="grid gap-2">
            {filteredTasks.map((task) => (
              <li key={task.id}>
                <Link href={`/tasks/${task.id}`} className="panel flex items-center justify-between gap-3 !py-3.5 transition-colors hover:border-[#d4d4d8]">
                  <span className="min-w-0">
                    <span className="block truncate text-[13.5px] font-semibold text-primary">{task.title}</span>
                    <span className="mt-0.5 block truncate text-[11.5px] text-tertiary">
                      {projectNames[task.project_id] ?? task.project_id} · {task.inputs.length} input(s) · {formatDateTime(task.created_at)}
                    </span>
                  </span>
                  <StatusBadge status={task.status} />
                </Link>
              </li>
            ))}
          </ul>
        )
      ) : null}
    </div>
  );
}
