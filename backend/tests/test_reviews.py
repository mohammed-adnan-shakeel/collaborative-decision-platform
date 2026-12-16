import pytest
from sqlalchemy import select

from app.models import Decision, DecisionReview
from tests._helpers import auth, create_org, invite_and_accept, verified_user


def _payload(**kw) -> dict:
    base = {
        "title": "T", "context_md": "c", "options_md": "o",
        "decision_md": "d", "consequences_md": "x", "impact": "medium",
    }
    base.update(kw)
    return base


async def _setup(client, emails, slug):
    owner = await verified_user(client, emails, f"{slug}-o@example.com")
    org_id = await create_org(client, owner, slug)
    reviewer = await invite_and_accept(client, emails, owner, org_id, f"{slug}-r@example.com", "reviewer")
    member = await invite_and_accept(client, emails, owner, org_id, f"{slug}-m@example.com", "member")
    viewer = await invite_and_accept(client, emails, owner, org_id, f"{slug}-v@example.com", "viewer")
    return owner, org_id, reviewer, member, viewer


async def _submit_decision(client, token, org_id) -> tuple[str, int]:
    did = (await client.post(
        f"/api/v1/organizations/{org_id}/decisions", headers=auth(token), json=_payload()
    )).json()["id"]
    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{did}/submit", headers=auth(token)
    )
    return did, r.json()["current_version"]


async def test_reviewer_approves(client, emails):
    owner, org_id, reviewer, _, _ = await _setup(client, emails, "app")
    did, ver = await _submit_decision(client, owner, org_id)
    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{did}/reviews",
        headers=auth(reviewer),
        json={"decision_version": ver, "verdict": "approve", "comment": "LGTM"},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["review"]["verdict"] == "approve"
    assert body["decision"]["status"] == "accepted"
    assert body["decision"]["accepted_at"] is not None


async def test_reviewer_rejects_with_reason(client, emails):
    owner, org_id, reviewer, _, _ = await _setup(client, emails, "rej")
    did, ver = await _submit_decision(client, owner, org_id)
    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{did}/reviews",
        headers=auth(reviewer),
        json={"decision_version": ver, "verdict": "reject", "comment": "Out of scope"},
    )
    assert r.status_code == 200
    assert r.json()["decision"]["status"] == "rejected"
    assert r.json()["decision"]["rejection_reason"] == "Out of scope"


async def test_request_changes_then_revise_and_reapprove(client, emails):
    owner, org_id, reviewer, _, _ = await _setup(client, emails, "rc")
    did, ver = await _submit_decision(client, owner, org_id)

    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{did}/reviews",
        headers=auth(reviewer),
        json={"decision_version": ver, "verdict": "request_changes", "comment": "Expand context"},
    )
    assert r.status_code == 200
    assert r.json()["decision"]["status"] == "draft"

    lock = r.json()["decision"]["version_lock"]
    r = await client.patch(
        f"/api/v1/organizations/{org_id}/decisions/{did}",
        headers=auth(owner),
        json={"expected_version": lock, "context_md": "Expanded"},
    )
    assert r.status_code == 200

    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{did}/submit", headers=auth(owner)
    )
    assert r.json()["current_version"] == 2

    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{did}/reviews",
        headers=auth(reviewer),
        json={"decision_version": 2, "verdict": "approve", "comment": "Good now"},
    )
    assert r.status_code == 200
    assert r.json()["decision"]["status"] == "accepted"


async def test_self_approval_blocked_owner(client, emails):
    owner = await verified_user(client, emails, "sa-o@example.com")
    org_id = await create_org(client, owner, "sao")
    did, ver = await _submit_decision(client, owner, org_id)
    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{did}/reviews",
        headers=auth(owner),
        json={"decision_version": ver, "verdict": "approve", "comment": "self"},
    )
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "self_review"


async def test_self_approval_blocked_reviewer(client, emails):
    owner, org_id, reviewer, _, _ = await _setup(client, emails, "sar")
    did, ver = await _submit_decision(client, reviewer, org_id)  # reviewer authored it
    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{did}/reviews",
        headers=auth(reviewer),
        json={"decision_version": ver, "verdict": "approve", "comment": "self"},
    )
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "self_review"


async def test_member_cannot_review(client, emails):
    owner, org_id, _, member, _ = await _setup(client, emails, "mnr")
    did, ver = await _submit_decision(client, owner, org_id)
    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{did}/reviews",
        headers=auth(member),
        json={"decision_version": ver, "verdict": "approve"},
    )
    assert r.status_code == 403


async def test_viewer_cannot_review(client, emails):
    owner, org_id, _, _, viewer = await _setup(client, emails, "vnr")
    did, ver = await _submit_decision(client, owner, org_id)
    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{did}/reviews",
        headers=auth(viewer),
        json={"decision_version": ver, "verdict": "approve"},
    )
    assert r.status_code == 403


async def test_version_mismatch_rejected(client, emails):
    owner, org_id, reviewer, _, _ = await _setup(client, emails, "vm")
    did, ver = await _submit_decision(client, owner, org_id)
    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{did}/reviews",
        headers=auth(reviewer),
        json={"decision_version": ver + 5, "verdict": "approve"},
    )
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "version_mismatch"


async def test_review_rejected_when_not_in_review(client, emails):
    owner, org_id, reviewer, _, _ = await _setup(client, emails, "nir")
    did = (await client.post(
        f"/api/v1/organizations/{org_id}/decisions", headers=auth(owner), json=_payload()
    )).json()["id"]
    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{did}/reviews",
        headers=auth(reviewer),
        json={"decision_version": 1, "verdict": "approve"},
    )
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "invalid_state"


async def test_reject_and_request_changes_require_comment(client, emails):
    owner, org_id, reviewer, _, _ = await _setup(client, emails, "rcr")
    did, ver = await _submit_decision(client, owner, org_id)
    for verdict in ("reject", "request_changes"):
        r = await client.post(
            f"/api/v1/organizations/{org_id}/decisions/{did}/reviews",
            headers=auth(reviewer),
            json={"decision_version": ver, "verdict": verdict, "comment": "   "},
        )
        assert r.status_code == 400
        assert r.json()["error"]["code"] == "comment_required"


async def test_approve_without_comment_allowed(client, emails):
    owner, org_id, reviewer, _, _ = await _setup(client, emails, "an")
    did, ver = await _submit_decision(client, owner, org_id)
    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{did}/reviews",
        headers=auth(reviewer),
        json={"decision_version": ver, "verdict": "approve"},
    )
    assert r.status_code == 200
    assert r.json()["decision"]["status"] == "accepted"


async def test_second_reviewer_blocked_after_first_approve(client, emails):
    owner = await verified_user(client, emails, "sr-o@example.com")
    org_id = await create_org(client, owner, "sr")
    rev1 = await invite_and_accept(client, emails, owner, org_id, "sr-r1@example.com", "reviewer")
    rev2 = await invite_and_accept(client, emails, owner, org_id, "sr-r2@example.com", "reviewer")
    did, ver = await _submit_decision(client, owner, org_id)

    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{did}/reviews",
        headers=auth(rev1),
        json={"decision_version": ver, "verdict": "approve"},
    )
    assert r.status_code == 200

    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{did}/reviews",
        headers=auth(rev2),
        json={"decision_version": ver, "verdict": "approve"},
    )
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "invalid_state"


async def test_duplicate_review_prevented(client, emails, db_session):
    owner, org_id, reviewer, _, _ = await _setup(client, emails, "dup")
    did, ver = await _submit_decision(client, owner, org_id)

    # Fetch reviewer's user_id
    r = await client.get(
        f"/api/v1/organizations/{org_id}/members", headers=auth(owner)
    )
    rev_id = next(m["user_id"] for m in r.json()["members"] if m["role"] == "reviewer")

    # Insert a review manually for (decision, version, reviewer) without transitioning
    db_session.add(DecisionReview(
        decision_id=did, decision_version=ver, reviewer_id=rev_id,
        verdict="request_changes", comment="manual",
    ))
    await db_session.commit()

    # Reviewer tries to review the same version → duplicate
    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{did}/reviews",
        headers=auth(reviewer),
        json={"decision_version": ver, "verdict": "approve"},
    )
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "duplicate_review"


async def test_review_queue_and_history(client, emails):
    owner, org_id, reviewer, _, _ = await _setup(client, emails, "hist")
    did, ver = await _submit_decision(client, owner, org_id)

    # Queue shows the decision (authored by owner, not reviewer)
    r = await client.get(
        f"/api/v1/organizations/{org_id}/reviews/queue", headers=auth(reviewer)
    )
    assert r.status_code == 200
    items = r.json()["decisions"]
    assert len(items) == 1
    assert items[0]["decision"]["id"] == did
    assert items[0]["my_verdict_on_current_version"] is None

    # Queue excludes own decisions
    r = await client.get(
        f"/api/v1/organizations/{org_id}/reviews/queue", headers=auth(owner)
    )
    assert r.json()["decisions"] == []

    # Submit review
    await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{did}/reviews",
        headers=auth(reviewer),
        json={"decision_version": ver, "verdict": "approve", "comment": "ok"},
    )

    # My reviews
    r = await client.get(
        f"/api/v1/organizations/{org_id}/reviews/mine", headers=auth(reviewer)
    )
    assert len(r.json()["reviews"]) == 1
    assert r.json()["reviews"][0]["verdict"] == "approve"

    # Reviews on decision
    r = await client.get(
        f"/api/v1/organizations/{org_id}/decisions/{did}/reviews", headers=auth(reviewer)
    )
    assert len(r.json()["reviews"]) == 1
    assert r.json()["reviews"][0]["decision_version"] == ver


async def test_cross_tenant_review_blocked(client, emails):
    a = await verified_user(client, emails, "cx-a@example.com")
    b = await verified_user(client, emails, "cx-b@example.com")
    org_a = await create_org(client, a, "cxa")
    org_b = await create_org(client, b, "cxb")
    did_a, ver_a = await _submit_decision(client, a, org_a)

    r = await client.post(
        f"/api/v1/organizations/{org_b}/decisions/{did_a}/reviews",
        headers=auth(b),
        json={"decision_version": ver_a, "verdict": "approve"},
    )
    assert r.status_code == 404


async def test_supersede_via_review_approve(client, emails, db_session):
    """End-to-end: create successor referencing accepted original, approve it via
    the review endpoint, verify original flips to superseded atomically."""
    owner, org_id, reviewer, _, _ = await _setup(client, emails, "sup")

    # Original: create, submit, approve via reviewer
    orig_id, orig_ver = await _submit_decision(client, owner, org_id)
    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{orig_id}/reviews",
        headers=auth(reviewer),
        json={"decision_version": orig_ver, "verdict": "approve"},
    )
    assert r.status_code == 200

    # Successor referencing original
    succ_id = (await client.post(
        f"/api/v1/organizations/{org_id}/decisions",
        headers=auth(owner),
        json=_payload(title="v2", supersedes_decision_id=orig_id),
    )).json()["id"]
    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{succ_id}/submit",
        headers=auth(owner),
    )
    succ_ver = r.json()["current_version"]

    # Approve successor via review endpoint → original becomes superseded
    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{succ_id}/reviews",
        headers=auth(reviewer),
        json={"decision_version": succ_ver, "verdict": "approve"},
    )
    assert r.status_code == 200
    assert r.json()["decision"]["status"] == "accepted"

    # Verify original is superseded
    r = await client.get(
        f"/api/v1/organizations/{org_id}/decisions/{orig_id}", headers=auth(owner)
    )
    assert r.json()["status"] == "superseded"
    assert r.json()["superseded_by_id"] == succ_id