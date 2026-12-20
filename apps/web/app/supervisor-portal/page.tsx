"use client";

import { useCallback, useEffect, useState } from "react";

import { useOptionalAuth } from "@/components/auth/auth-provider";
import { ErrorState, LoadingState } from "@/components/empty-state";
import {
  ProjectFoldersAndAwaitingReviewsRow,
  WorkspaceHeroBox,
} from "@/components/supervisors/portal-widgets";
import { ApiError, api } from "@/lib/api";
import type { ArtifactEntry } from "@/lib/deliverable-types";
import type { Project, SupervisorReviewRequest, Task } from "@/lib/types";

export default function SupervisorPortalDashboardPage() {
  const auth = useOptionalAuth();
  const [projects, setProjects] = useState<Project[]>([]);
  const [tasks, setTasks] = useState<Task[]>([]);
  const [artifacts, setArtifacts] = useState<ArtifactEntry[]>([]);
  const [reviews, setReviews] = useState<SupervisorReviewRequest[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async (soft = false) => {
    if (!soft) setLoading(true);
    try {
      const [projRes, taskRes, artRes, revRes] = await Promise.all([
        api.listProjects(),
        api.listTasks().catch(() => ({ items: [] })),
        api.listArtifacts({ limit: 200 }).catch(() => ({ items: [] })),
        api.listSupervisorReviews({ limit: 100 }).catch(() => ({ items: [] })),
      ]);
      setProjects(projRes.items);
      setTasks(taskRes.items);
      setArtifacts(artRes.items);
      setReviews(revRes.items);
      setError(null);
    } catch (cause) {
      if (!soft) setError(cause instanceof ApiError ? cause.message : "Could not reach local API.");
    } finally {
      if (!soft) setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
    const timer = window.setInterval(() => void load(true), 15000);
    return () => window.clearInterval(timer);
  }, [load]);

  if (loading && projects.length === 0) {
    return (
      <div className="page-shell">
        <LoadingState label="Loading supervisor dashboard…" />
      </div>
    );
  }

  const userLabel = auth?.user ? `${auth.user.name} (${auth.user.emp_id})` : "SUPERVISOR WORKSPACE";

  return (
    <div className="mx-auto flex w-full max-w-[1480px] flex-col gap-5">
      {error ? <ErrorState message={error} onRetry={() => void load()} /> : null}

      {/* Hero Box Only at Top (matching requested Supervisor dashboard layout) */}
      <WorkspaceHeroBox
        eyebrow={`SUPERVISOR · ${userLabel}`}
        description="Submit Inputs, define Goals, and Generate deliverables locally. If any security reason is detected, request Admin review to unlock PDF/output export."
        ctaHref="/supervisor-portal/create"
      />

      {/* Under the Hero Box: 1st half = single-row Project Folders, 2nd half = Awaiting Reviews requested by supervisors */}
      <ProjectFoldersAndAwaitingReviewsRow
        mode="supervisor"
        projects={projects}
        tasks={tasks}
        artifacts={artifacts}
        reviewRequests={reviews}
      />
    </div>
  );
}
