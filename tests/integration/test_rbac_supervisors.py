from __future__ import annotations

from datetime import UTC, datetime

from fastapi.testclient import TestClient


def test_rbac_admin_creates_supervisors_and_approves_flagged_export(client: TestClient, data_dir) -> None:
    from dynamism.context import get_store
    from dynamism.db.deliverable_models import Artifact, TransformationOutput, TransformationRequest
    from dynamism.db.models import Deliverable, DeliverableVersion, ExtractedContent, IngestionSource, Project, Task
    from dynamism.db.session import transaction

    # 1. Admin login works; supervisor login card rejects admin account
    bad_card = client.post(
        "/api/v1/auth/login",
        json={"user_id": "admin", "password": "admin123", "expected_role": "supervisor"},
    )
    assert bad_card.status_code == 403

    admin_login = client.post(
        "/api/v1/auth/login",
        json={"user_id": "admin", "password": "admin123", "expected_role": "admin"},
    )
    assert admin_login.status_code == 200
    admin_token = admin_login.json()["token"]
    assert admin_login.json()["user"]["role"] == "admin"

    # 2. Admin creates multiple supervisors
    s1 = client.post(
        "/api/v1/supervisors",
        headers={"X-Session-Token": admin_token},
        json={
            "name": "Priya Nair",
            "emp_id": "EMP-104",
            "user_id": "priya_sup",
            "password": "secret104",
        },
    )
    assert s1.status_code == 201
    s2 = client.post(
        "/api/v1/supervisors",
        headers={"X-Session-Token": admin_token},
        json={
            "name": "Karthik Rao",
            "emp_id": "EMP-209",
            "user_id": "karthik_sup",
            "password": "secret209",
        },
    )
    assert s2.status_code == 201

    dup = client.post(
        "/api/v1/supervisors",
        headers={"X-Session-Token": admin_token},
        json={
            "name": "Duplicate Emp",
            "emp_id": "EMP-104",
            "user_id": "other_sup",
            "password": "secret999",
        },
    )
    assert dup.status_code == 409

    listed = client.get("/api/v1/supervisors", headers={"X-Session-Token": admin_token})
    assert listed.status_code == 200
    assert listed.json()["count"] == 2

    # 3. Supervisor signs in; cannot manage supervisors or sign in on admin card
    client.cookies.clear()
    wrong_portal = client.post(
        "/api/v1/auth/login",
        json={"user_id": "priya_sup", "password": "secret104", "expected_role": "admin"},
    )
    assert wrong_portal.status_code == 403

    sup_login = client.post(
        "/api/v1/auth/login",
        json={"user_id": "priya_sup", "password": "secret104", "expected_role": "supervisor"},
    )
    assert sup_login.status_code == 200
    sup_token = sup_login.json()["token"]
    assert sup_login.json()["user"]["emp_id"] == "EMP-104"

    client.cookies.clear()
    forbidden_sup_mgmt = client.get("/api/v1/supervisors", headers={"X-Session-Token": sup_token})
    assert forbidden_sup_mgmt.status_code == 403

    # 4. Seed one PASS artifact and one security-flagged BLOCKED artifact created by supervisor
    import hashlib
    import json

    pass_bytes = b"%PDF-1.4\n%%clean report\n"
    flagged_bytes = b"%PDF-1.4\n%%confidential restricted leak\n"
    store = get_store()
    pass_sha = hashlib.sha256(pass_bytes).hexdigest()
    flagged_sha = hashlib.sha256(flagged_bytes).hexdigest()
    pass_rel = "derived/rbac_pass.pdf"
    flagged_rel = "derived/rbac_flagged.pdf"
    store.derived_path(pass_rel).parent.mkdir(parents=True, exist_ok=True)
    store.derived_path(pass_rel).write_bytes(pass_bytes)
    store.derived_path(flagged_rel).write_bytes(flagged_bytes)

    now = datetime.now(UTC)
    with transaction() as session:
        proj = Project(id="prj_rbac_01", name="RBAC Project", description="Test", created_at=now, updated_at=now)
        task = Task(id="tsk_rbac_01", project_id=proj.id, title="Executive Brief", objective="Summary", created_at=now, updated_at=now)
        tr = TransformationRequest(
            id="trq_rbac_01",
            project_id=proj.id,
            task_id=task.id,
            request_text="Generate PDF brief",
            status="GENERATED",
            created_at=now,
            updated_at=now,
        )
        out = TransformationOutput(
            id="out_rbac_01",
            request_id=tr.id,
            project_id=proj.id,
            task_id=task.id,
            deliverable_id="writ.executive_brief",
            deliverable_name="Executive Brief",
            status="GENERATED",
            content_version_id="dvr_rbac_01",
            created_at=now,
        )
        deliv = Deliverable(
            id="del_rbac_01",
            project_id=proj.id,
            task_id=task.id,
            title="Executive Brief",
            deliverable_type="writ.executive_brief",
            created_at=now,
        )
        ver = DeliverableVersion(
            id="dvr_rbac_01",
            deliverable_id=deliv.id,
            version_number=1,
            content_json=json.dumps({"title": "Executive Brief", "sections": [{"heading": "Summary", "body": "Test"}]}),
            content_hash="abc123",
            status="AWAITING_HUMAN_REVIEW",
            created_at=now,
        )
        pass_art = Artifact(
            id="art_pass_01",
            project_id=proj.id,
            task_id=task.id,
            request_id=tr.id,
            output_id=out.id,
            deliverable_id="writ.executive_brief",
            format="pdf",
            filename="clean-brief.pdf",
            mime_type="application/pdf",
            content_sha256=pass_sha,
            storage_reference=pass_rel,
            size_bytes=len(pass_bytes),
            security_status="PASS",
            security_json=json.dumps({
                "gate_id": "gat_pass",
                "outcome": "PASS",
                "release_blocked": False,
                "policy_version": "10.0.0",
                "content_sha256": pass_sha,
                "blocking_reasons": [],
                "review_reasons": [],
            }),
            created_at=now,
        )
        flagged_art = Artifact(
            id="art_flag_01",
            project_id=proj.id,
            task_id=task.id,
            request_id=tr.id,
            output_id=out.id,
            deliverable_id="writ.executive_brief",
            format="pdf",
            version=2,
            content_version_id="dvr_rbac_01",
            filename="flagged-brief.pdf",
            mime_type="application/pdf",
            content_sha256=flagged_sha,
            storage_reference=flagged_rel,
            size_bytes=len(flagged_bytes),
            security_status="BLOCKED",
            security_json=json.dumps({
                "gate_id": "gat_flag",
                "outcome": "BLOCKED",
                "classification": "PERSONAL_DATA",
                "release_blocked": True,
                "policy_version": "10.0.0",
                "content_sha256": flagged_sha,
                "blocking_reasons": ["Sensitive confidential marker detected for PUBLIC audience."],
                "review_reasons": [],
            }),
            created_at=now,
        )
        src = IngestionSource(
            id="src_rbac_01",
            project_id=proj.id,
            task_id=task.id,
            source_type="text",
            source_name="Sensitive brief notes",
            ingestion_status="COMPLETED",
            extraction_status="COMPLETED",
            security_status="PASS",
            created_at=now,
        )
        ext = ExtractedContent(
            id="ext_rbac_01",
            source_id=src.id,
            content_type="text",
            text_content="Confidential quarterly revenue and partner contact notes.",
            extraction_method="inline_text",
            char_count=58,
            word_count=12,
            created_at=now,
        )
        session.add(proj)
        session.flush()
        session.add(task)
        session.flush()
        session.add_all([src, tr, deliv])
        session.flush()
        session.add_all([ext, out, ver])
        session.flush()
        session.add_all([pass_art, flagged_art])

    # Supervisor still sees the locked PERSONAL_DATA artifact card + assessment for their transformation
    listed_arts = client.get(
        "/api/v1/transformations/trq_rbac_01/artifacts",
        headers={"X-Session-Token": sup_token},
    )
    assert listed_arts.status_code == 200
    assert listed_arts.json()["count"] == 2
    flagged_listed = next(item for item in listed_arts.json()["items"] if item["id"] == "art_flag_01")
    assert flagged_listed["supervisor_assessment"]["needs_admin_review"] is True
    assert flagged_listed["supervisor_assessment"]["supervisor_can_download"] is False

    # Clean PASS artifact is directly downloadable by supervisor
    pass_dl = client.get("/api/v1/artifacts/art_pass_01/download", headers={"X-Session-Token": sup_token})
    assert pass_dl.status_code == 200
    assert pass_dl.content == pass_bytes

    # Flagged artifact is blocked for supervisor even with confirm_security=1
    flag_dl = client.get(
        "/api/v1/artifacts/art_flag_01/download?confirm_security=1",
        headers={"X-Session-Token": sup_token},
    )
    assert flag_dl.status_code == 403

    # Supervisor requests Admin review
    req_res = client.post(
        "/api/v1/supervisor-reviews",
        headers={"X-Session-Token": sup_token},
        json={"transformation_id": "trq_rbac_01", "artifact_id": "art_flag_01", "request_note": "Please review."},
    )
    assert req_res.status_code == 201
    review_req = req_res.json()["request"]
    assert review_req["status"] == "PENDING"
    assert review_req["supervisor_emp_id"] == "EMP-104"

    # Supervisor CANNOT approve their own request
    sup_approve = client.post(
        f"/api/v1/supervisor-reviews/{review_req['id']}/approve",
        headers={"X-Session-Token": sup_token},
        json={"note": "self"},
    )
    assert sup_approve.status_code == 403

    # Admin inspects deep review detail & approves
    detail = client.get(
        f"/api/v1/supervisor-reviews/{review_req['id']}",
        headers={"X-Session-Token": admin_token},
    )
    assert detail.status_code == 200
    assert detail.json()["request"]["supervisor_name"] == "Priya Nair"
    assert len(detail.json()["sources"]) == 1
    assert detail.json()["sources"][0]["status"] == "COMPLETED"
    assert detail.json()["sources"][0]["word_count"] == 12
    assert len(detail.json()["artifacts"]) == 2

    approved = client.post(
        f"/api/v1/supervisor-reviews/{review_req['id']}/approve",
        headers={"X-Session-Token": admin_token},
        json={"note": "Verified safe for release."},
    )
    assert approved.status_code == 200
    assert approved.json()["request"]["status"] == "APPROVED"

    # Now supervisor can download the previously flagged PDF directly!
    unlocked_dl = client.get(
        "/api/v1/artifacts/art_flag_01/download",
        headers={"X-Session-Token": sup_token},
    )
    assert unlocked_dl.status_code == 200
    assert unlocked_dl.content == flagged_bytes

    # Logout revokes session
    logout = client.post("/api/v1/auth/logout", headers={"X-Session-Token": sup_token})
    assert logout.status_code == 200
    stale = client.get("/api/v1/projects", headers={"X-Session-Token": sup_token})
    assert stale.status_code == 401
