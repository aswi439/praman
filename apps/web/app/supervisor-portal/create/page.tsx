"use client";

import { Suspense } from "react";

import { CreateWorkflow } from "@/components/create/create-workflow";
import { LoadingState } from "@/components/empty-state";

export default function SupervisorPortalCreatePage() {
  return (
    <Suspense fallback={<div className="page-shell"><LoadingState label="Loading Supervisor Create…" /></div>}>
      <CreateWorkflow portalMode="supervisor" />
    </Suspense>
  );
}
