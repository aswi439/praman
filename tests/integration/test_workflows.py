"""Phase 08 orchestration integration tests through the real API and worker threads."""

from __future__ import annotations

import json
import time

from sqlalchemy import select

from dynamism.db.session import transaction
from dynamism.services.security import audit
from phase07_helpers import make_project, make_task, seed_evidence
from phase08_helpers import (
    FULL_PLAN,
    GOVERNANCE_PLAN,
    PARALLEL_PLAN,
    SUMMARY_PLAN,
    ScriptedRouter,
    create_workflow,
    patched_router,
    research_output,
    standard_outputs,
    unavailable_error,
    wait_for,
)

NO_APPROVAL_PLAN = [
    *PARALLEL_PLAN,
    {"key": "t3", "agent_id": "content.summarisation", "depends_on": ["t1", "t2"]},
]


def _setup(client, *, texts: list[str] | None = None, name: str = "Phase 08 project") -> dict:
    project_id = make_project(client, name)
    task_id = make_task(client, project_id)
    evidence_ids = seed_evidence(
        project_id,
        task_id,
        texts or ["Revenue was 120 units at the close of March.", "Costs were 80 units in March."],
        claims=["Revenue was 120 units."],
    )
    return {"project_id": project_id, "task_id": task_id, "evidence_ids": evidence_ids}


def test_full_workflow_approval_execution_parallelism_result_and_checkpoints(client) -> None:
    fixture = _setup(client)
    evd = fixture["evidence_ids"][0]
    router = ScriptedRouter(
        plan=FULL_PLAN,
        outputs=standard_outputs(evd),
        delays={
            "research.source_analysis": 0.18,
            "evidence.analysis": 0.18,
            "governance.evidence_review": 0.05,
            "content.summarisation": 0.05,
        },
    )
    with patched_router(router):
        response = create_workflow(client, fixture["project_id"], fixture["task_id"], require_approval=True)
        assert response.status_code == 201, response.text
        workflow = response.json()
        wf_id = workflow["id"]
        assert workflow["status"] == "AWAITING_APPROVAL", workflow
        assert workflow["approval_required"] is True
        assert workflow["approval_state"] == "PENDING"
        assert workflow["planner_mode"] == "model"
        assert workflow["planner_is_mock"] is True
        plan = workflow["plan"]
        assert plan["version"] == 1
        assert len(plan["tasks"]) == 4
        assert plan["graph"]["parallel_groups"][0] == ["t1", "t2"]
        assert plan["graph"]["has_parallel_group"] is True
        roles = {task["key"]: task for task in plan["tasks"]}
        assert roles["t1"]["required"] is True and roles["t2"]["required"] is True
        assert roles["t3"]["required"] is False  # advisory governance review
        assert roles["t3"]["condition"]["when_task"] == "t1"
        assert roles["t4"]["required"] is False
        assert "input" in roles["t1"] and roles["t1"]["output_contract"]["schema"]
        assert "sku" not in json.dumps(plan).lower()

        # No tasks may run before approval; result is not available yet.
        result = client.get(f"/api/v1/workflows/{wf_id}/result")
        assert result.status_code == 409
        assert result.json()["code"] == "WORKFLOW_NOT_READY"
        blocked = client.post(f"/api/v1/workflows/{wf_id}/execute")
        assert blocked.status_code == 409
        assert blocked.json()["code"] == "APPROVAL_REQUIRED"
        assert router.task_calls == []

        approved = client.post(f"/api/v1/workflows/{wf_id}/approve")
        assert approved.status_code == 200, approved.text
        assert approved.json()["status"] == "READY"
        assert approved.json()["approval_state"] == "APPROVED"
        assert approved.json()["approved_by"] == "prf_local"

        started = client.post(f"/api/v1/workflows/{wf_id}/execute")
        assert started.status_code == 200, started.text
        assert started.json()["status"] in {"RUNNING", "SUCCEEDED"}
        final = wait_for(client, wf_id)
        assert final["status"] == "SUCCEEDED", (final.get("error_code"), final.get("error_detail"), final.get("task_counts"))
        assert final["finished_at"] is not None
        assert final["task_counts"].get("SUCCEEDED") == 4
        assert client.get(f"/api/v1/workflows/{wf_id}/execute").status_code in {405, 409}

        tasks = client.get(f"/api/v1/workflows/{wf_id}/tasks").json()["items"]
        by_key = {item["task_key"]: item for item in tasks}
        assert by_key["t1"]["execution_id"] and by_key["t1"]["output_sha256"]
        assert by_key["t1"]["attempts" if "attempts" in by_key["t1"] else "attempt"] == 1
        assert len(by_key["t1"]["executions"]) == 1
        assert by_key["t3"]["depends_on"] == ["t1", "t2"]

        # t1 and t2 ran in parallel: their execution windows overlap.
        t1 = router.calls_for("research.source_analysis")[0]
        t2 = router.calls_for("evidence.analysis")[0]
        assert t1["started"] < t2["ended"] and t2["started"] < t1["ended"], (t1, t2)
        assert router.max_concurrent >= 2
        assert router.max_concurrent <= 2  # default max_parallelism is 2
        # t3 started after both t1 and t2 ended.
        t3 = router.calls_for("governance.evidence_review")[0]
        assert t3["started"] >= max(t1["ended"], t2["ended"]) - 0.01

        body = client.get(f"/api/v1/workflows/{wf_id}/result").json()
        assert client.get(f"/api/v1/workflows/{wf_id}/result").status_code == 200
        assert body["result_kind"] == "internal_analysis"
        assert body["workflow_status"] == "SUCCEEDED"
        assert body["completeness"]["mandatory_total"] == 2
        assert body["completeness"]["mandatory_succeeded"] == 2
        assert body["completeness"]["all_mandatory_complete"] is True
        statements = [item["statement"] for item in body["findings"]]
        assert "Revenue was 120 units." in statements
        assert "Revenue will rise next quarter." in statements
        inference = [item for item in body["findings"] if item["kind"] == "ai_inference"]
        assert inference and inference[0]["support"] == "inference"
        assert any(item["kind"] == "governance_finding" for item in body["findings"])
        assert body["counts"]["duplicates_merged"] >= 1
        assert body["provenance"]["execution_ids"]
        assert all(task["execution_id"] for task in body["tasks"])
        assert body["unresolved_conflicts"] == len(body["conflicts"])
        # Provenance: every finding carries agent, version, execution id and citations.
        for finding in body["findings"]:
            assert finding["agent_id"] and finding["agent_version"] and finding["execution_id"]
            for citation in finding["citations"]:
                assert citation["evidence_id"].startswith("evd_")
                assert citation["text_hash"]

        checkpoints = client.get(f"/api/v1/workflows/{wf_id}/checkpoints").json()
        assert checkpoints["count"] >= 3
        version_numbers = [item["version"] for item in checkpoints["items"]]
        assert version_numbers == sorted(version_numbers)
        assert len(set(version_numbers)) == len(version_numbers)
        last = checkpoints["items"][-1]
        assert last["reason"] == "terminal"
        assert last["state"]["status"] == "SUCCEEDED"
        raw = json.dumps(checkpoints).lower()
        assert "revenue was 120" not in raw
        assert "costs were 80" not in raw

        # State-changing human actions were audited; audit chain stays valid.
        events = client.get(f"/api/v1/workflows/{wf_id}/events?after=0").text
        for event_name in [
            "workflow.plan.generated",
            "workflow.plan.approved",
            "workflow.started",
            "workflow.task.completed",
            "workflow.completed",
        ]:
            assert event_name in events, event_name

    with transaction() as session:
        from dynamism.db.models import AuditEvent

        valid, bad = audit.verify_chain(session)
        rows = session.execute(select(AuditEvent).order_by(AuditEvent.seq.asc())).scalars().all() if not valid else []
        assert valid, f"audit chain broken at {bad}: " + ", ".join(
            f"{row.seq}:{row.action}:{row.prev_hash[:8]}->{row.hash[:8]}({row.actor})" for row in rows[:16]
        )


def test_max_parallelism_one_runs_tasks_sequentially(client) -> None:
    fixture = _setup(client)
    evd = fixture["evidence_ids"][0]
    router = ScriptedRouter(
        plan=NO_APPROVAL_PLAN,
        outputs=standard_outputs(evd),
        delays={"research.source_analysis": 0.12, "evidence.analysis": 0.12, "content.summarisation": 0.02},
    )
    with patched_router(router):
        response = create_workflow(
            client, fixture["project_id"], fixture["task_id"], objective="Analyse sources and prepare a summary.", max_parallelism=1
        )
        assert response.status_code == 201, response.text
        workflow = response.json()
        assert workflow["status"] == "READY", workflow
        assert workflow["approval_state"] == "NOT_REQUIRED"
        assert workflow["max_parallelism"] == 1
        assert client.post(f"/api/v1/workflows/{workflow['id']}/execute").status_code == 200
        final = wait_for(client, workflow["id"])
        assert final["status"] == "SUCCEEDED", final
        assert router.max_concurrent == 1
        t1 = router.calls_for("research.source_analysis")[0]
        t2 = router.calls_for("evidence.analysis")[0]
        assert t2["started"] >= t1["ended"] or t1["started"] >= t2["ended"]


def test_model_plan_unavailable_falls_back_to_deterministic(client) -> None:
    fixture = _setup(client)
    evd = fixture["evidence_ids"][0]
    router = ScriptedRouter(
        plan=None,
        outputs=standard_outputs(evd),
        delays={"research.source_analysis": 0.01},
    )
    with patched_router(router):
        response = create_workflow(
            client,
            fixture["project_id"],
            fixture["task_id"],
            objective="Analyse the sources, review quality and prepare a management summary.",
        )
        assert response.status_code == 201, response.text
        workflow = response.json()
        assert workflow["planner_mode"] == "deterministic"
        assert any("MODEL_PLANNER_UNAVAILABLE" in item for item in workflow["planner_warnings"])
        assert "DETERMINISTIC_FALLBACK" in workflow["planner_warnings"]
        assert workflow["status"] in {"AWAITING_APPROVAL", "READY"}
        plan = workflow["plan"]
        assert plan["validation"]["valid"] is True
        task_agents = {task["agent_id"] for task in plan["tasks"]}
        assert "research.source_analysis" in task_agents
        assert "governance.evidence_review" in task_agents
        assert "content.summarisation" in task_agents
        # Deterministic DAG: governance/content depend on analysis tasks.
        analysis_keys = [task["key"] for task in plan["tasks"] if task["agent_id"] == "research.source_analysis"]
        gov = next(task for task in plan["tasks"] if task["agent_id"] == "governance.evidence_review")
        assert set(analysis_keys) <= set(gov["depends_on"])
        assert gov["required"] is False
        if workflow["status"] == "AWAITING_APPROVAL":
            assert workflow["approval_required"] is True
            client.post(f"/api/v1/workflows/{workflow['id']}/approve")
        assert client.post(f"/api/v1/workflows/{workflow['id']}/execute").status_code == 200
        final = wait_for(client, workflow["id"])
        assert final["status"] == "SUCCEEDED", final


def test_invalid_model_proposal_is_rejected_and_never_executed(client) -> None:
    fixture = _setup(client)
    evd = fixture["evidence_ids"][0]
    bad_plan = [
        {"key": "t1", "agent_id": "unknown.agent", "depends_on": []},
        {"key": "t2", "agent_id": "research.source_analysis", "depends_on": ["t1"]},
    ]
    router = ScriptedRouter(plan=bad_plan, outputs=standard_outputs(evd), delay=0.01)
    with patched_router(router):
        response = create_workflow(
            client, fixture["project_id"], fixture["task_id"], objective="Analyse the sources and prepare a summary."
        )
        assert response.status_code == 201
        workflow = response.json()
        assert workflow["planner_mode"] == "deterministic"
        assert any("MODEL_PLAN_REJECTED:AGENT_NOT_FOUND" in item for item in workflow["planner_warnings"])
        assert all(task["agent_id"] != "unknown.agent" for task in workflow["plan"]["tasks"])


def test_missing_capability_ends_blocked_without_tasks(client) -> None:
    fixture = _setup(client)
    router = ScriptedRouter(plan=[], outputs={})
    with patched_router(router):
        response = create_workflow(
            client, fixture["project_id"], fixture["task_id"], objective="Translate the document into French."
        )
        assert response.status_code == 201, response.text
        workflow = response.json()
        assert workflow["status"] == "BLOCKED", workflow
        assert workflow["error_code"] == "MISSING_CAPABILITY"
        assert workflow["task_counts"]["total"] == 0
        assert workflow["result_available"] is False
        assert workflow["plan"]["limitations"]
        assert router.task_calls == []
        result = client.get(f"/api/v1/workflows/{workflow['id']}/result")
        assert result.status_code == 409
        # Blocked workflows cannot be executed.
        assert client.post(f"/api/v1/workflows/{workflow['id']}/execute").status_code == 409


def test_unsupported_operation_part_is_reported_as_limitation(client) -> None:
    fixture = _setup(client)
    router = ScriptedRouter(plan=None, outputs={})
    with patched_router(router):
        response = create_workflow(
            client,
            fixture["project_id"],
            fixture["task_id"],
            objective="Analyse the sources and prepare a summary. Also create a PowerPoint deck.",
        )
        assert response.status_code == 201, response.text
        workflow = response.json()
        assert workflow["status"] in {"AWAITING_APPROVAL", "READY"}
        plan = workflow["plan"]
        assert any(item["operation"] == "deliverable_file_generation" for item in plan["unsupported_operations"])
        assert any("PowerPoint" in line or "deliverable_file_generation" in line or "no deliverable" in line.lower() for line in plan["limitations"])
        assert any("UNSUPPORTED_OPERATION_NOT_PLANNED" in item for item in workflow["planner_warnings"])


def test_retry_on_retryable_error_then_success(client) -> None:
    fixture = _setup(client)
    evd = fixture["evidence_ids"][0]
    outputs = standard_outputs(evd)
    outputs["research.source_analysis"] = [unavailable_error(), research_output(evd)]
    router = ScriptedRouter(plan=SUMMARY_PLAN, outputs=outputs, delay=0.01)
    with patched_router(router):
        response = create_workflow(
            client, fixture["project_id"], fixture["task_id"], objective="Analyse the sources and prepare a summary."
        )
        workflow = response.json()
        assert workflow["status"] == "READY", workflow
        assert client.post(f"/api/v1/workflows/{workflow['id']}/execute").status_code == 200
        final = wait_for(client, workflow["id"])
        assert final["status"] == "SUCCEEDED", final
        task = client.get(f"/api/v1/workflows/{workflow['id']}/tasks/t1").json()
        assert task["attempt"] == 2
        assert task["status"] == "SUCCEEDED"
        assert len(task["executions"]) == 2
        assert len(router.calls_for("research.source_analysis")) == 2
        events = client.get(f"/api/v1/workflows/{workflow['id']}/events").text
        assert "workflow.task.retried" in events


def test_non_retryable_failure_marks_mandatory_failed_and_blocks_dependent(client) -> None:
    fixture = _setup(client)
    evd = fixture["evidence_ids"][0]
    from dynamism.errors import DynamismError, ErrorCode

    outputs = standard_outputs(evd)
    outputs["research.source_analysis"] = [
        DynamismError(ErrorCode.SCHEMA_VALIDATION_FAILED, 422, "Invalid output", "The model output failed schema validation.")
    ]
    router = ScriptedRouter(plan=SUMMARY_PLAN, outputs=outputs, delay=0.01)
    with patched_router(router):
        response = create_workflow(
            client, fixture["project_id"], fixture["task_id"], objective="Analyse the sources and prepare a summary."
        )
        workflow = response.json()
        assert client.post(f"/api/v1/workflows/{workflow['id']}/execute").status_code == 200
        final = wait_for(client, workflow["id"])
        assert final["status"] == "FAILED", final
        tasks = {item["task_key"]: item for item in client.get(f"/api/v1/workflows/{workflow['id']}/tasks").json()["items"]}
        assert tasks["t1"]["status"] == "FAILED"
        assert tasks["t1"]["error_code"] == "SCHEMA_VALIDATION_FAILED"
        assert len(router.calls_for("research.source_analysis")) == 1  # not retried
        assert tasks["t2"]["status"] in {"BLOCKED", "SKIPPED"}
        assert tasks["t2"]["error_code"] in {"DEPENDENCY_FAILED", "DEPENDENCY_SKIPPED"}
        result = client.get(f"/api/v1/workflows/{workflow['id']}/result").json()
        assert result["workflow_status"] == "FAILED"
        assert result["completeness"]["mandatory_failed"] == 1
        assert result["blockers"]


def test_optional_governance_failure_gives_partial_not_success(client) -> None:
    fixture = _setup(client)
    evd = fixture["evidence_ids"][0]
    outputs = standard_outputs(evd)
    outputs["governance.evidence_review"] = [unavailable_error()]
    router = ScriptedRouter(plan=GOVERNANCE_PLAN, outputs=outputs, delay=0.01)
    with patched_router(router):
        response = create_workflow(
            client, fixture["project_id"], fixture["task_id"], objective="Analyse and review the sources.", require_approval=True
        )
        workflow = response.json()
        assert workflow["status"] == "AWAITING_APPROVAL"
        assert client.post(f"/api/v1/workflows/{workflow['id']}/approve").status_code == 200
        assert client.post(f"/api/v1/workflows/{workflow['id']}/execute").status_code == 200
        final = wait_for(client, workflow["id"])
        assert final["status"] == "PARTIALLY_SUCCEEDED", final
        tasks = {item["task_key"]: item for item in client.get(f"/api/v1/workflows/{workflow['id']}/tasks").json()["items"]}
        assert tasks["t1"]["status"] == "SUCCEEDED"
        assert tasks["t2"]["status"] == "FAILED"
        assert tasks["t2"]["attempt"] == 2  # retryable error retried once then failed
        result = client.get(f"/api/v1/workflows/{workflow['id']}/result").json()
        assert result["workflow_status"] == "PARTIALLY_SUCCEEDED"
        assert result["completeness"]["all_mandatory_complete"] is True
        assert result["completeness"]["optional_failed"] == 1


def test_pause_finishes_active_tasks_then_resume_and_cancel(client) -> None:
    fixture = _setup(client)
    evd = fixture["evidence_ids"][0]
    router = ScriptedRouter(
        plan=NO_APPROVAL_PLAN,
        outputs=standard_outputs(evd),
        delays={"research.source_analysis": 0.25, "evidence.analysis": 0.25, "content.summarisation": 0.25},
    )
    with patched_router(router):
        response = create_workflow(
            client, fixture["project_id"], fixture["task_id"], objective="Analyse sources and prepare a summary."
        )
        workflow = response.json()
        wf_id = workflow["id"]
        assert client.post(f"/api/v1/workflows/{wf_id}/execute").status_code == 200
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            tasks = {item["task_key"]: item for item in client.get(f"/api/v1/workflows/{wf_id}/tasks").json()["items"]}
            if tasks["t1"]["status"] == "RUNNING" and tasks["t2"]["status"] == "RUNNING":
                break
            time.sleep(0.01)
        paused_req = client.post(f"/api/v1/workflows/{wf_id}/pause")
        assert paused_req.status_code == 200, paused_req.text
        paused = wait_for(client, wf_id, {"PAUSED"})
        assert paused["status"] == "PAUSED"
        tasks = {item["task_key"]: item for item in client.get(f"/api/v1/workflows/{wf_id}/tasks").json()["items"]}
        assert tasks["t1"]["status"] == "SUCCEEDED"
        assert tasks["t2"]["status"] == "SUCCEEDED"
        assert tasks["t3"]["status"] == "PENDING"
        assert len(router.calls_for("content.summarisation")) == 0
        resumed = client.post(f"/api/v1/workflows/{wf_id}/resume")
        assert resumed.status_code == 200, resumed.text
        final = wait_for(client, wf_id)
        assert final["status"] == "SUCCEEDED", final
        assert len(router.calls_for("content.summarisation")) == 1
        checkpoints = client.get(f"/api/v1/workflows/{wf_id}/checkpoints").json()["items"]
        assert any(item["reason"] == "pause" for item in checkpoints)


def test_cancel_pending_and_running_workflow(client) -> None:
    fixture = _setup(client)
    router = ScriptedRouter(plan=FULL_PLAN, outputs={}, delay=1.0)
    with patched_router(router):
        response = create_workflow(client, fixture["project_id"], fixture["task_id"], require_approval=True)
        workflow = response.json()
        assert workflow["status"] == "AWAITING_APPROVAL"
        cancelled = client.post(f"/api/v1/workflows/{workflow['id']}/cancel")
        assert cancelled.status_code == 200, cancelled.text
        assert cancelled.json()["status"] == "CANCELLED"
        assert all(task["status"] == "CANCELLED" for task in cancelled.json()["tasks"])
        assert client.get(f"/api/v1/workflows/{workflow['id']}/result").json()["workflow_status"] == "CANCELLED"
        assert router.task_calls == []

    fixture2 = _setup(client, name="Phase 08 cancel project")
    router2 = ScriptedRouter(plan=NO_APPROVAL_PLAN, outputs={}, delay=2.0)
    with patched_router(router2):
        response = create_workflow(
            client, fixture2["project_id"], fixture2["task_id"], objective="Analyse sources and prepare a summary."
        )
        workflow = response.json()
        wf_id = workflow["id"]
        assert client.post(f"/api/v1/workflows/{wf_id}/execute").status_code == 200
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            tasks = client.get(f"/api/v1/workflows/{wf_id}/tasks").json()["items"]
            if any(item["status"] == "RUNNING" for item in tasks):
                break
            time.sleep(0.01)
        started_cancel = time.monotonic()
        cancelled = client.post(f"/api/v1/workflows/{wf_id}/cancel")
        assert cancelled.status_code == 200, cancelled.text
        final = wait_for(client, wf_id, {"CANCELLED"}, timeout=3)
        assert final["status"] == "CANCELLED"
        assert time.monotonic() - started_cancel < 2.5
        assert final["task_counts"].get("CANCELLED") == 3
        assert client.get(f"/api/v1/workflows/{wf_id}/result").json()["workflow_status"] == "CANCELLED"


def test_conflicts_preserved_between_agents(client) -> None:
    fixture = _setup(client, texts=["Revenue was 120 units.", "Revenue was 150 units."])
    evd1, evd2 = fixture["evidence_ids"][0], fixture["evidence_ids"][1]
    outputs = {
        "research.source_analysis": [
            {
                "summary": "Revenue was 120 units.",
                "findings": [
                    {"statement": "Revenue was 120 units.", "evidence_ids": [evd1], "kind": "direct_observation"}
                ],
                "limitations": [],
            }
        ],
        "evidence.analysis": [
            {
                "summary": "Revenue was 150 units.",
                "claims": [
                    {"statement": "Revenue was 150 units.", "evidence_ids": [evd2], "kind": "direct_observation"},
                    {"statement": "Revenue was 120 units.", "evidence_ids": [], "kind": "unsupported"},
                ],
                "gaps": ["Sources disagree on revenue."],
            }
        ],
    }
    router = ScriptedRouter(plan=PARALLEL_PLAN, outputs=outputs, delay=0.01)
    with patched_router(router):
        response = create_workflow(
            client, fixture["project_id"], fixture["task_id"], objective="Analyse the sources."
        )
        workflow = response.json()
        assert workflow["status"] == "READY", workflow
        assert client.post(f"/api/v1/workflows/{workflow['id']}/execute").status_code == 200
        final = wait_for(client, workflow["id"])
        assert final["status"] == "SUCCEEDED", final
        result = client.get(f"/api/v1/workflows/{workflow['id']}/result").json()
        types = {item["type"] for item in result["conflicts"]}
        assert "conflicting_values" in types, result["conflicts"]
        numeric = next(item for item in result["conflicts"] if item["type"] == "conflicting_values")
        assert numeric["resolution"] == "unresolved"
        assert set(numeric["task_keys"]) == {"t1", "t2"}
        statements = {item["statement"] for item in numeric["findings"]}
        assert statements == {"Revenue was 120 units.", "Revenue was 150 units."}
        assert all(item["execution_id"] for item in numeric["findings"])
        assert any(item["type"] == "support_disagreement" for item in result["conflicts"])
        # Both conflicting statements remain in findings: no silent winner.
        result_statements = [item["statement"] for item in result["findings"]]
        assert "Revenue was 120 units." in result_statements
        assert "Revenue was 150 units." in result_statements
        assert result["unresolved_conflicts"] == len(result["conflicts"])
        assert "Sources disagree on revenue." in " ".join(result["limitations"])


def test_revise_plan_before_execution_and_mock_planner_label(client) -> None:
    fixture = _setup(client)
    evd = fixture["evidence_ids"][0]
    router = ScriptedRouter(
        plan=SUMMARY_PLAN,
        outputs=standard_outputs(evd),
        delay=0.01,
        planner_delay=0.01,
    )
    with patched_router(router):
        response = create_workflow(
            client, fixture["project_id"], fixture["task_id"], objective="Analyse the sources and prepare a summary."
        )
        workflow = response.json()
        wf_id = workflow["id"]
        assert workflow["planner_is_mock"] is True
        assert any("MOCK_PLANNER_USED" in item for item in workflow["planner_warnings"])
        revised = client.post(
            f"/api/v1/workflows/{wf_id}/revise",
            json={"objective": "Analyse the sources, review quality and prepare a summary.", "require_approval": True},
        )
        assert revised.status_code == 200, revised.text
        body = revised.json()
        assert body["plan_version"] == 2
        assert body["plan"]["version"] == 2
        assert body["status"] == "AWAITING_APPROVAL"
        assert body["approval_required"] is True
        assert body["approval_state"] == "PENDING"
        # Revision is refused after execution starts.
        client.post(f"/api/v1/workflows/{wf_id}/approve")
        client.post(f"/api/v1/workflows/{wf_id}/execute")
        final = wait_for(client, wf_id)
        assert final["status"] in {"SUCCEEDED", "PARTIALLY_SUCCEEDED"}
        conflict = client.post(f"/api/v1/workflows/{wf_id}/revise", json={"objective": "New objective for analysis."})
        assert conflict.status_code in {409}
        assert conflict.json()["code"] in {"WORKFLOW_NOT_READY", "WORKFLOW_CONFLICT"}


def test_idempotent_create_and_chat_workflow_surface(client) -> None:
    fixture = _setup(client)
    evd = fixture["evidence_ids"][0]
    router = ScriptedRouter(plan=SUMMARY_PLAN, outputs=standard_outputs(evd), delay=0.01)
    with patched_router(router):
        first = create_workflow(
            client,
            fixture["project_id"],
            fixture["task_id"],
            objective="Analyse the sources and prepare a summary.",
            headers={"Idempotency-Key": "phase08-idem-1"},
        )
        assert first.status_code == 201, first.text
        second = create_workflow(
            client,
            fixture["project_id"],
            fixture["task_id"],
            objective="Analyse the sources and prepare a summary.",
            headers={"Idempotency-Key": "phase08-idem-1"},
        )
        assert second.status_code == 200
        assert second.json()["id"] == first.json()["id"]
        assert router.planner_calls == 1
        # Same key with a different request is a conflict.
        other = create_workflow(
            client,
            fixture["project_id"],
            fixture["task_id"],
            objective="A different objective to analyse sources.",
            headers={"Idempotency-Key": "phase08-idem-1"},
        )
        assert other.status_code == 409
        assert other.json()["code"] == "WORKFLOW_CONFLICT"

        conversation = client.post("/api/v1/assistant/conversations", json={}).json()
        chat_response = client.post(
            f"/api/v1/assistant/conversations/{conversation['id']}/workflows",
            json={
                "project_id": fixture["project_id"],
                "task_id": fixture["task_id"],
                "objective": "Analyse the sources and prepare a summary.",
                "auto_start": True,
            },
        )
        assert chat_response.status_code == 200, chat_response.text
        chat = chat_response.json()
        assert chat["started"] is True
        assert chat["user"]["role"] == "user"
        assert chat["assistant"]["role"] == "assistant"
        assert chat["assistant"]["provider"] == "workflow"
        assert chat["assistant"]["is_mock"] is True  # labelled mock planner runtime
        assert "Workflow plan" in chat["assistant"]["content"]
        final = wait_for(client, chat["workflow"]["id"])
        assert final["status"] in {"SUCCEEDED", "PARTIALLY_SUCCEEDED"}, final
        conversation_after = client.get(f"/api/v1/assistant/conversations/{conversation['id']}").json()
        contents = "\n".join(message["content"] for message in conversation_after["messages"])
        assert "Workflow" in contents
        assert final["status"] in contents
        assert "no deliverable file is generated" in contents


def test_chat_workflow_requires_approval_when_flagged(client) -> None:
    fixture = _setup(client)
    router = ScriptedRouter(plan=SUMMARY_PLAN, outputs={}, delay=0.01)
    with patched_router(router):
        conversation = client.post("/api/v1/assistant/conversations", json={}).json()
        chat_response = client.post(
            f"/api/v1/assistant/conversations/{conversation['id']}/workflows",
            json={
                "project_id": fixture["project_id"],
                "task_id": fixture["task_id"],
                "objective": "Analyse the sources and prepare a summary.",
                "require_approval": True,
                "auto_start": True,
            },
        )
        assert chat_response.status_code == 200, chat_response.text
        chat = chat_response.json()
        assert chat["started"] is False
        assert chat["workflow"]["status"] == "AWAITING_APPROVAL"
        assert "Approval is required" in chat["assistant"]["content"]
        assert router.task_calls == []
