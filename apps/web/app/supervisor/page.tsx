"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";

import { EmptyState, ErrorState, LoadingState } from "@/components/empty-state";
import { PlusIcon, UsersIcon } from "@/components/icons";
import {
  ProjectFoldersAndAwaitingReviewsRow,
  WorkspaceHeroBox,
} from "@/components/supervisors/portal-widgets";
import { useToast } from "@/components/toast";
import { ApiError, api } from "@/lib/api";
import type { ArtifactEntry } from "@/lib/deliverable-types";
import { formatDateTime } from "@/lib/format";
import type { AuthUser, Project, SupervisorReviewRequest, Task } from "@/lib/types";

export default function AdminSupervisorHubPage() {
  const { notify } = useToast();
  const [supervisors, setSupervisors] = useState<AuthUser[]>([]);
  const [projects, setProjects] = useState<Project[]>([]);
  const [tasks, setTasks] = useState<Task[]>([]);
  const [artifacts, setArtifacts] = useState<ArtifactEntry[]>([]);
  const [reviews, setReviews] = useState<SupervisorReviewRequest[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [formOpen, setFormOpen] = useState(true);
  const [name, setName] = useState("");
  const [empId, setEmpId] = useState("");
  const [userId, setUserId] = useState("");
  const [password, setPassword] = useState("");
  const [creating, setCreating] = useState(false);

  const load = useCallback(async (soft = false) => {
    if (!soft) setLoading(true);
    try {
      const [supRes, projRes, taskRes, artRes, revRes] = await Promise.all([
        api.listSupervisors(),
        api.listProjects(),
        api.listTasks().catch(() => ({ items: [] })),
        api.listArtifacts({ limit: 200 }).catch(() => ({ items: [] })),
        api.listSupervisorReviews({ limit: 100 }).catch(() => ({ items: [] })),
      ]);
      setSupervisors(supRes.items);
      setProjects(projRes.items);
      setTasks(taskRes.items);
      setArtifacts(artRes.items);
      setReviews(revRes.items);
      setError(null);
    } catch (cause) {
      if (!soft) setError(cause instanceof ApiError ? cause.message : "Could not load supervisor workspace.");
    } finally {
      if (!soft) setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
    const timer = window.setInterval(() => void load(true), 15000);
    return () => window.clearInterval(timer);
  }, [load]);

  const handleCreate = async (event: FormEvent) => {
    event.preventDefault();
    if (creating) return;
    setCreating(true);
    try {
      const res = await api.createSupervisor({
        name: name.trim(),
        emp_id: empId.trim(),
        user_id: userId.trim(),
        password,
      });
      setSupervisors((prev) => [res.supervisor, ...prev]);
      setName("");
      setEmpId("");
      setUserId("");
      setPassword("");
      notify(`Created supervisor account for ${res.supervisor.name} (${res.supervisor.emp_id}).`, "success");
    } catch (cause) {
      notify(cause instanceof ApiError ? cause.message : "Could not create supervisor account.", "danger");
    } finally {
      setCreating(false);
    }
  };

  const toggleStatus = async (sup: AuthUser) => {
    const next = sup.status === "active" ? "disabled" : "active";
    try {
      const res = await api.updateSupervisor(sup.id, { status: next });
      setSupervisors((prev) => prev.map((item) => (item.id === sup.id ? res.supervisor : item)));
      notify(`${sup.name} marked ${next}.`, "info");
    } catch (cause) {
      notify(cause instanceof ApiError ? cause.message : "Could not update supervisor.", "danger");
    }
  };

  if (loading && supervisors.length === 0 && projects.length === 0) {
    return (
      <div className="page-shell">
        <LoadingState label="Loading supervisor hub…" />
      </div>
    );
  }

  return (
    <div className="mx-auto flex w-full max-w-[1480px] flex-col gap-5">
      {error ? <ErrorState message={error} onRetry={() => void load()} /> : null}

      <WorkspaceHeroBox
        eyebrow="ADMIN · SUPERVISOR GOVERNANCE"
        description="Provision Supervisor accounts with Employee IDs, monitor single-row project folders, and inspect security-flagged exports awaiting Admin approval."
        ctaHref="/transformations/new"
        extraAction={
          <button
            type="button"
            onClick={() => setFormOpen((v) => !v)}
            className="btn-secondary !h-12 !border-[1.5px] !border-[#0a0a0a] !bg-white !px-5 font-semibold"
          >
            <PlusIcon size={15} />
            {formOpen ? "Hide Add Supervisor" : "Add Supervisor"}
          </button>
        }
      />

      {/* Row: 1st Half = Single-row Project Folders, 2nd Half = Awaiting Reviews from Supervisors */}
      <ProjectFoldersAndAwaitingReviewsRow
        mode="admin"
        projects={projects}
        tasks={tasks}
        artifacts={artifacts}
        reviewRequests={reviews}
      />

      {/* Add & List Supervisors */}
      <section className="grid gap-5 lg:grid-cols-[minmax(0,380px)_minmax(0,1fr)]">
        {formOpen ? (
          <div className="rounded-2xl border-[1.5px] border-[#0a0a0a] bg-white p-5 shadow-[4px_4px_0_#0a0a0a]">
            <div className="flex items-center gap-2 border-b border-[#e4e4e7] pb-3">
              <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#fb0000] text-white">
                <UsersIcon size={16} />
              </span>
              <div>
                <h2 className="panel-title !text-[16px]">Add Supervisor</h2>
                <p className="text-[11px] text-secondary">Create login credentials for a supervisor.</p>
              </div>
            </div>

            <form onSubmit={(e) => void handleCreate(e)} className="mt-4 space-y-3">
              <div>
                <label className="label" htmlFor="sup-name">
                  Supervisor Name
                </label>
                <input
                  id="sup-name"
                  type="text"
                  className="field"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="e.g. Priya Nair"
                  required
                />
              </div>
              <div>
                <label className="label" htmlFor="sup-emp-id">
                  Employee ID (Emp ID)
                </label>
                <input
                  id="sup-emp-id"
                  type="text"
                  className="field"
                  value={empId}
                  onChange={(e) => setEmpId(e.target.value)}
                  placeholder="e.g. EMP-104"
                  required
                />
              </div>
              <div>
                <label className="label" htmlFor="sup-create-user-id">
                  Login User ID
                </label>
                <input
                  id="sup-create-user-id"
                  type="text"
                  className="field"
                  value={userId}
                  onChange={(e) => setUserId(e.target.value)}
                  placeholder="e.g. priya_sup"
                  minLength={3}
                  required
                />
              </div>
              <div>
                <label className="label" htmlFor="sup-create-password">
                  Password
                </label>
                <input
                  id="sup-create-password"
                  type="password"
                  className="field"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Minimum 4 characters"
                  minLength={4}
                  required
                />
              </div>
              <button
                type="submit"
                disabled={creating}
                className="btn-primary mt-2 w-full !py-2.5"
              >
                <PlusIcon size={15} />
                {creating ? "Creating supervisor…" : "Create Supervisor Account"}
              </button>
            </form>
          </div>
        ) : null}

        <div className="rounded-2xl border border-[#d4d4d8] bg-white p-5 shadow-panel">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#e4e4e7] pb-3">
            <div>
              <h2 className="panel-title !text-[16px]">Supervisor Accounts ({supervisors.length})</h2>
              <p className="text-[11.5px] text-secondary">
                All registered supervisors able to sign in on the Supervisor Login Card.
              </p>
            </div>
          </div>

          {supervisors.length === 0 ? (
            <div className="mt-4">
              <EmptyState
                title="No supervisors created yet"
                description="Use the Add Supervisor form to create a supervisor account with Name, Emp ID, User ID, and Password."
              />
            </div>
          ) : (
            <div className="mt-4 overflow-x-auto">
              <table className="w-full min-w-[600px] text-left text-[13px]">
                <thead>
                  <tr className="border-b border-[#e4e4e7] font-mono text-[10.5px] uppercase tracking-wider text-tertiary">
                    <th className="pb-2.5 pr-3">Name</th>
                    <th className="pb-2.5 pr-3">Emp ID</th>
                    <th className="pb-2.5 pr-3">User ID</th>
                    <th className="pb-2.5 pr-3">Reviews</th>
                    <th className="pb-2.5 pr-3">Status</th>
                    <th className="pb-2.5 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#f4f4f5]">
                  {supervisors.map((sup) => (
                    <tr key={sup.id} className="hover:bg-[#fafafa]">
                      <td className="py-3 pr-3">
                        <p className="font-semibold text-[#0a0a0a]">{sup.name}</p>
                        <p className="text-[11px] text-tertiary">Created {formatDateTime(sup.created_at)}</p>
                      </td>
                      <td className="py-3 pr-3 font-mono text-xs font-semibold text-[#0a0a0a]">
                        {sup.emp_id}
                      </td>
                      <td className="py-3 pr-3 font-mono text-xs text-secondary">@{sup.user_id}</td>
                      <td className="py-3 pr-3 font-mono text-[11px] text-secondary">
                        {`${sup.review_counts?.pending ?? 0} pending · ${sup.review_counts?.approved ?? 0} approved`}
                      </td>
                      <td className="py-3 pr-3">
                        <span
                          className={`inline-block rounded-full border px-2 py-0.5 font-mono text-[10px] font-semibold uppercase ${
                            sup.status === "active"
                              ? "border-[#bbf7d0] bg-[#f0fdf4] text-[#15803d]"
                              : "border-[#fecaca] bg-[#fff1f2] text-[#b91c1c]"
                          }`}
                        >
                          {sup.status}
                        </span>
                      </td>
                      <td className="py-3 text-right">
                        <button
                          type="button"
                          onClick={() => void toggleStatus(sup)}
                          className="btn-secondary !px-3 !py-1 text-xs"
                        >
                          {sup.status === "active" ? "Disable" : "Enable"}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </section>
    </div>
  );
}
