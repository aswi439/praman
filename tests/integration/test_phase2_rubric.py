"""End-to-end Phase-2 rubric integration test (Steps 2, 4, 5, and 7).

Walks the complete role-based lifecycle:
- author: creates project, uploads source, generates deliverable, receives 403 on approve,
  false-flag, audit read, and style-guide writes.
- reviewer: inspects verification claims, marks a claim false_flag with note (preserving
  original automated status and writing audit event), receives 403 on supervisor CRUD,
  settings/security writes, and style-guide writes, then approves the version.
- admin: verifies audit log entries contain user/role/action/timestamp, confirms >=2 style
  guides exist and creates/updates one, and exports the approved version.
- rate limiting: triggers HTTP 429 with Retry-After while /api/v1/health stays 200.
- require_auth: rejects anonymous requests with HTTP 401 when DYNAMISM_REQUIRE_AUTH=true.
"""

from __future__ import annotations

import time

from fastapi.testclient import TestClient
from sqlalchemy import select

from dynamism.config import Settings
from dynamism.db.ces_models import Claim
from dynamism.db.models import EventRecord
from dynamism.db.session import transaction
from dynamism.main import create_app
from dynamism.paths import repo_root
from dynamism.services.auth.service import SESSION_COOKIE_NAME
from dynamism.services.deliverables.registry import load_deliverable_registry
from phase08_helpers import patched_router
from phase09_helpers import TERMINAL, DeliverableRouter, default_content


def _login(client, user_id: str, password: str, expected_role: str) -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/login",
        json={"user_id": user_id, "password": password, "expected_role": expected_role},
    )
    assert resp.status_code == 200, resp.text
    token = resp.json()["token"]
    # Clear cookie jar interference by sending explicit session token header per role call.
    client.cookies.pop(SESSION_COOKIE_NAME, None)
    return {"X-Session-Token": token}


def test_phase2_rubric_rbac_false_flag_style_guides_audit_and_export(client) -> None:
    from dynamism.worker import run_once

    client.app.state.rate_limiter.reset()

    # Ensure demo accounts exist and acquire explicit headers for each role.
    author_hdr = _login(client, "author", "author123", "author")
    reviewer_hdr = _login(client, "reviewer", "reviewer123", "reviewer")
    admin_hdr = _login(client, "admin", "admin123", "admin")

    # 1. Confirm >= 2 built-in organization style guides exist and read is allowed.
    guides_resp = client.get("/api/v1/style-guides", headers=author_hdr)
    assert guides_resp.status_code == 200, guides_resp.text
    guides = guides_resp.json()["items"]
    assert len(guides) >= 2
    guide_names = {g["name"] for g in guides}
    assert {"Formal Executive", "Concise Public Comms"}.issubset(guide_names)
    chosen_guide = next(g for g in guides if g["name"] == "Concise Public Comms")

    # 2. Author creates project, uploads synthetic source, runs understanding + CES + generation.
    proj_resp = client.post(
        "/api/v1/projects",
        json={"name": "Rubric Verification Project", "description": "Synthetic Phase-2 check"},
        headers=author_hdr,
    )
    assert proj_resp.status_code in {200, 201}, proj_resp.text
    project_id = proj_resp.json()["id"]

    src_text = (
        "Municipal Water Upgrade Q4 Summary. "
        "Revenue was 120 units at the close of March. "
        "Treatment plant capacity reached 420 million liters per day. "
        "Energy consumption dropped by 18 percent after pump retrofits."
    )
    up_resp = client.post(
        "/api/v1/uploads",
        data={"project_id": project_id},
        files={"file": ("water_upgrade.txt", src_text.encode("utf-8"), "text/plain")},
        headers=author_hdr,
    )
    assert up_resp.status_code == 201, up_resp.text
    up_meta = up_resp.json()

    task_resp = client.post(
        "/api/v1/tasks",
        json={
            "project_id": project_id,
            "title": "Water Upgrade Summary",
            "objective": "Summarize verified municipal water upgrade metrics",
            "inputs": [
                {
                    "kind": "file",
                    "filename": up_meta["filename"],
                    "sha256": up_meta["sha256"],
                    "size_bytes": up_meta["size_bytes"],
                    "mime_type": up_meta["mime_type"],
                }
            ],
        },
        headers=author_hdr,
    )
    assert task_resp.status_code in {200, 201}, task_resp.text
    task_id = task_resp.json()["id"]

    client.post(f"/api/v1/tasks/{task_id}/start", headers=author_hdr)
    for _ in range(8):
        if not run_once("wkr_rubric"):
            break
    sources = client.get(f"/api/v1/tasks/{task_id}/sources", headers=author_hdr).json()["items"]
    assert sources
    for src in sources:
        client.post(f"/api/v1/sources/{src['id']}/understand", headers=author_hdr)
    for _ in range(8):
        if not run_once("wkr_rubric"):
            break
    client.post(f"/api/v1/tasks/{task_id}/ces/build", headers=author_hdr)
    for _ in range(8):
        if not run_once("wkr_rubric"):
            break

    ev_resp = client.get(f"/api/v1/tasks/{task_id}/evidence", headers=author_hdr)
    assert ev_resp.status_code == 200, ev_resp.text
    evidence = ev_resp.json()["items"]
    assert evidence
    first_ev_id = evidence[0]["id"]

    registry = load_deliverable_registry(repo_root())
    brief_def = registry.get("writ.executive_brief").definition
    brief_content = default_content(brief_def, first_ev_id)
    router = DeliverableRouter(
        registry,
        {"writ.executive_brief": brief_content},
        evidence_id=first_ev_id,
    )
    with patched_router(router):
        tr_resp = client.post(
            "/api/v1/transformations",
            json={
                "project_id": project_id,
                "task_id": task_id,
                "request_text": "Generate executive brief using Concise Public Comms guide.",
                "deliverable_ids": ["writ.executive_brief"],
                "formats": ["md"],
                "output_constraints": {"style_guide_id": chosen_guide["id"]},
            },
            headers=author_hdr,
        )
        assert tr_resp.status_code in {200, 201, 202}, tr_resp.text
        created = tr_resp.json()
        deadline = time.monotonic() + 40.0
        finished = {}
        while time.monotonic() < deadline:
            run_once("wkr_rubric")
            poll = client.get(f"/api/v1/transformations/{created['id']}", headers=author_hdr)
            assert poll.status_code == 200, poll.text
            finished = poll.json()
            if finished["status"] in TERMINAL:
                break
            time.sleep(0.05)
    assert finished["status"] in {"GENERATED", "GENERATED_WITH_WARNINGS", "SUCCEEDED"}, finished

    arts = client.get(f"/api/v1/transformations/{created['id']}/artifacts", headers=author_hdr).json()["items"]
    assert arts
    version_id = arts[0]["content_version_id"]
    assert version_id

    # Verify selected style guide persisted on deliverable version metadata.
    ver_resp = client.get(f"/api/v1/deliverable-versions/{version_id}", headers=author_hdr)
    if ver_resp.status_code == 200:
        meta = ver_resp.json().get("metadata") or {}
        assert meta.get("style_guide_id") == chosen_guide["id"]
        assert meta.get("style_guide_name") == "Concise Public Comms"

    # 3. Author MUST receive HTTP 403 on approve, false flag, audit events, and style guide write.
    assert (
        client.post(
            f"/api/v1/reviews/{version_id}/approve",
            json={"note": "Author self-approve attempt"},
            headers=author_hdr,
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/reviews/{version_id}/claims/false-flag",
            json={
                "claim_key": "clm_author_attempt",
                "original_status": "UNSUPPORTED",
                "resolution": "false_flag",
                "note": "Should be rejected",
            },
            headers=author_hdr,
        ).status_code
        == 403
    )
    assert client.get("/api/v1/security/events", headers=author_hdr).status_code == 403
    assert (
        client.post(
            "/api/v1/style-guides",
            json={"name": "Unauthorized Guide"},
            headers=author_hdr,
        ).status_code
        == 403
    )

    # 4. Reviewer inspects review workspace, marks a claim false_flag, verifies persistence & audit.
    ws_resp = client.get(f"/api/v1/reviews/{version_id}", headers=reviewer_hdr)
    assert ws_resp.status_code == 200, ws_resp.text
    ws_data = ws_resp.json()
    assert ws_data["permissions"]["review_claims"] is True

    # Also confirm CES claim human_review_status="false_flag" keeps verification_status intact.
    with transaction() as session:
        ces_claim = session.execute(select(Claim).where(Claim.task_id == task_id).limit(1)).scalar_one_or_none()
        ces_claim_id = ces_claim.id if ces_claim else None
        orig_ver_status = ces_claim.verification_status if ces_claim else "UNSUPPORTED"

    flag_key = ces_claim_id or "clm_rubric_flag_1"
    ff_resp = client.post(
        f"/api/v1/reviews/{version_id}/claims/false-flag",
        json={
            "claim_key": flag_key,
            "original_status": orig_ver_status or "UNSUPPORTED",
            "resolution": "false_flag",
            "note": "Metric matches municipal source table row 2 after unit normalization.",
        },
        headers=reviewer_hdr,
    )
    assert ff_resp.status_code == 200, ff_resp.text
    overrides = ff_resp.json()["claim_flag_overrides"]
    assert any(o["claim_key"] == flag_key and o["resolution"] == "false_flag" for o in overrides)
    saved_override = next(o for o in overrides if o["claim_key"] == flag_key)
    assert saved_override["original_status"] == (orig_ver_status or "UNSUPPORTED")
    assert saved_override["reviewer_role"] == "reviewer"

    # Reload workspace to prove persistence in DB.
    ws_reload = client.get(f"/api/v1/reviews/{version_id}", headers=reviewer_hdr).json()
    assert any(o["claim_key"] == flag_key for o in ws_reload["claim_flag_overrides"])

    if ces_claim_id:
        ev_ff = client.post(
            f"/api/v1/claims/{ces_claim_id}/verify",
            json={"status": "false_flag", "reason": "Verified manually against source PDF"},
            headers=reviewer_hdr,
        )
        assert ev_ff.status_code == 200, ev_ff.text
        with transaction() as session:
            refreshed = session.get(Claim, ces_claim_id)
            assert refreshed is not None
            assert refreshed.verification_status == orig_ver_status
            assert refreshed.human_review_status == "false_flag"

    # Reviewer MUST receive HTTP 403 on supervisor CRUD, audit events, and style guide writes.
    assert client.get("/api/v1/supervisors", headers=reviewer_hdr).status_code == 403
    assert client.get("/api/v1/security/events", headers=reviewer_hdr).status_code == 403
    assert (
        client.post(
            "/api/v1/supervisors",
            json={"name": "Nope", "emp_id": "E-99", "user_id": "nope_sup", "password": "Password1!"},
            headers=reviewer_hdr,
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/style-guides",
            json={"name": "Reviewer Guide Attempt"},
            headers=reviewer_hdr,
        ).status_code
        == 403
    )

    # Reviewer approves the deliverable version.
    approve_resp = client.post(
        f"/api/v1/reviews/{version_id}/approve",
        json={"note": "Checked evidence and false flag override.", "acknowledge_security_alerts": True},
        headers=reviewer_hdr,
    )
    assert approve_resp.status_code == 200, approve_resp.text

    # 5. Admin verifies audit log entries, manages style guide, and exports approved version.
    events_resp = client.get("/api/v1/security/events?limit=100", headers=admin_hdr)
    assert events_resp.status_code == 200, events_resp.text
    events = events_resp.json()["items"]
    assert events
    for ev in events:
        assert "user" in ev and "role" in ev and "action" in ev and "timestamp" in ev
    actions = {ev["action"] for ev in events}
    assert any(a.startswith("auth.login") for a in actions)
    assert "review.claim_false_flag" in actions

    # Confirm event rows exist in DB too.
    with transaction() as session:
        ff_events = list(
            session.execute(select(EventRecord).where(EventRecord.type == "review.claim_false_flag")).scalars()
        )
        assert len(ff_events) >= 1

    # Admin creates and updates a custom style guide.
    sg_create = client.post(
        "/api/v1/style-guides",
        json={
            "name": "Engineering Spec Memo",
            "description": "Structured technical memo style.",
            "tone": "neutral",
            "detail_level": "detailed",
            "citation_style": "numbered",
        },
        headers=admin_hdr,
    )
    assert sg_create.status_code == 201, sg_create.text
    sg_id = sg_create.json()["style_guide"]["id"]
    sg_patch = client.patch(
        f"/api/v1/style-guides/{sg_id}",
        json={"description": "Updated technical memo style."},
        headers=admin_hdr,
    )
    assert sg_patch.status_code == 200, sg_patch.text
    assert sg_patch.json()["style_guide"]["description"] == "Updated technical memo style."

    # Admin exports the approved version.
    exp_resp = client.post(
        "/api/v1/exports",
        json={"version_ids": [version_id], "formats": ["md"], "acknowledge_security_alerts": True},
        headers=admin_hdr,
    )
    assert exp_resp.status_code == 201, exp_resp.text
    assert exp_resp.json()["status"] in {"EXPORT_READY", "READY", "SUCCEEDED", "COMPLETED"}


def test_rate_limiting_429_and_require_auth_401(tmp_path) -> None:
    strict_settings = Settings(
        data_dir=tmp_path / "strict_data",
        require_auth=True,
        rate_limit_enabled=True,
        rate_limit_requests=3,
        rate_limit_auth_requests=2,
        rate_limit_window_seconds=60,
    )
    strict_app = create_app(strict_settings)
    with TestClient(strict_app) as strict_client:
        # Anonymous call with require_auth=True MUST return 401.
        anon = strict_client.get("/api/v1/projects")
        assert anon.status_code == 401, anon.text

        # Failed login attempt MUST still persist auth.login_failed audit event despite HTTP 401 rollback.
        bad_login = strict_client.post(
            "/api/v1/auth/login",
            json={"user_id": "admin", "password": "wrong_password_test", "expected_role": "admin"},
        )
        assert bad_login.status_code == 401
        ok_login = strict_client.post(
            "/api/v1/auth/login",
            json={"user_id": "admin", "password": "admin123", "expected_role": "admin"},
        )
        assert ok_login.status_code == 200
        tok = ok_login.json()["token"]
        ev_res = strict_client.get("/api/v1/security/events?limit=20", headers={"X-Session-Token": tok})
        assert ev_res.status_code == 200
        assert any(item["type"] == "auth.login_failed" for item in ev_res.json()["items"])
        strict_client.app.state.rate_limiter.reset()

        # Trigger sliding-window 429 on /api/* bucket.
        statuses = [strict_client.get("/api/v1/projects").status_code for _ in range(4)]
        assert 429 in statuses, statuses
        limited = strict_client.get("/api/v1/projects")
        assert limited.status_code == 429
        assert "Retry-After" in limited.headers
        assert limited.json()["code"] == "RATE_LIMITED"

        # Health probe remains exempt and returns 200 even while rate-limited.
        health = strict_client.get("/api/v1/health")
        assert health.status_code == 200
