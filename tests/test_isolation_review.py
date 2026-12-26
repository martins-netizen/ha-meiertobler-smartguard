"""Exercise the full inventory and external owner decision without network access."""

import hashlib
import json
import subprocess
import time
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import yaml

from scripts import check_dependency_advisories as scan
from scripts import check_isolation_review as review

NOW = datetime(2026, 12, 17, 10, tzinfo=UTC)
ROOT = Path(__file__).resolve().parents[1]
HEAD, BASE, MERGE, TREE = (c * 40 for c in "abcd")
REF = "refs/pull/7/merge"


@pytest.fixture(scope="module")
def inventory():
    """Replay the reviewed December inputs even when CI packages move on."""
    snapshot = review.read_json(
        ROOT / "tests/fixtures/isolation_review_2026_12.json"
    )
    packages = {(n, v): paths for n, v, paths in snapshot["packages"]}
    assert len(packages) == len(snapshot["packages"])

    def historical_packages(_root):
        return snapshot["lock_selections"], packages

    def metadata(name, version, now):
        findings = (
            [f"PYSEC-2026-{i}" for i in range(4403, 4407)]
            if (name, version) == ("orjson", "3.13.0")
            else []
        )
        return {"active_advisories": findings, "withdrawn_advisories": []}

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(scan, "locked_packages", historical_packages)
        mp.setattr(scan, "fetch_release", metadata)
        report = scan.audit(ROOT)
    report["checked_at_utc"] = NOW.isoformat()
    return report


def candidate(inventory, ref=REF):
    owner = {"login": review.OWNER, "id": review.OWNER_ID, "type": "User"}
    repository = {"id": review.REPOSITORY_ID, "owner": owner}
    pr = ref == REF
    target = HEAD if pr else MERGE
    name = "release" if ref.startswith("refs/tags/") else review.WORKFLOW
    event = {
        "repository": repository,
        "number": 7,
        "pull_request": {
            "user": dict(owner),
            "head": {"sha": HEAD, "repo": dict(repository)},
            "base": {"ref": review.BRANCH, "sha": BASE},
        },
        "ref": ref,
        "after": MERGE,
        "before": BASE,
    }
    env = {
        "GITHUB_SHA": MERGE,
        "CHECKED_SHA": MERGE,
        "CHECKED_TREE": TREE,
        "GITHUB_REPOSITORY": review.REPOSITORY,
        "GITHUB_REF": ref,
        "GITHUB_EVENT_NAME": "pull_request" if pr else "push",
        "GITHUB_WORKFLOW_REF": f"{review.REPOSITORY}/.github/workflows/{name}.yml@{ref}",
        "GITHUB_RUN_ID": "1234",
        "GITHUB_RUN_ATTEMPT": "2",
        "REVIEW_ACTOR": review.OWNER,
        "MATRIX_RESULT": "success",
    }
    for key, role in zip(
        ("MINIMUM_RECEIPT", "CURRENT_RECEIPT"), review.ROLES, strict=True
    ):
        env[key] = f"{role}:1234:2:{MERGE}:{TREE}:{int(NOW.timestamp()) - 30}"
    created = (NOW - timedelta(hours=1)).isoformat()
    comment = {
        "user": dict(owner),
        "body": review.statement(env, target, BASE, TREE, 2),
        "path": None,
        "commit_id": target,
        "created_at": created,
        "updated_at": created,
    }
    return env, event, deepcopy(inventory), [comment]


def test_decision_is_scoped_and_expires(inventory):
    for ref in (REF, f"refs/heads/{review.BRANCH}"):
        args = candidate(inventory, ref)
        assert review.evaluate(*args, NOW) == NOW + timedelta(hours=23)
    with pytest.raises(review.Blocked, match="review window"):
        review.evaluate(*args, review.STOP)
    with pytest.raises(review.Blocked, match="audit time"):
        review.evaluate(*args, NOW + review.DAY)


def test_tag_scope(inventory):
    args = candidate(inventory, "refs/tags/v1.0.0")
    if review.WORKFLOW == "validate":
        assert review.evaluate(*args, NOW) == NOW + timedelta(hours=23)
    else:
        with pytest.raises(review.Blocked):
            review.evaluate(*args, NOW)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("GITHUB_RUN_ATTEMPT", "1"),
        ("GITHUB_RUN_ATTEMPT", "3"),
        ("GITHUB_RUN_ID", "1235"),
        ("GITHUB_REF", "refs/heads/untrusted"),
        ("GITHUB_WORKFLOW_REF", "other"),
        ("GITHUB_EVENT_NAME", "workflow_dispatch"),
        ("GITHUB_EVENT_NAME", "schedule"),
        ("GITHUB_REPOSITORY", "other/project"),
        ("GITHUB_SHA", HEAD),
        ("CHECKED_SHA", BASE),
        ("CHECKED_TREE", BASE),
        ("MATRIX_RESULT", "failure"),
        ("MATRIX_RESULT", "skipped"),
        ("MINIMUM_RECEIPT", ""),
        ("CURRENT_RECEIPT", ""),
        ("REVIEW_ACTOR", "contributor"),
    ],
)
def test_event_and_both_roles_are_required(inventory, key, value):
    args = candidate(inventory)
    args[0][key] = value
    with pytest.raises(review.Blocked):
        review.evaluate(*args, NOW)


def test_receipts_cannot_be_replayed(inventory):
    args = candidate(inventory)
    env = args[0]
    original = env["CURRENT_RECEIPT"]
    for bad in [
        env["MINIMUM_RECEIPT"],
        original.replace(":2:", ":1:"),
        original.rsplit(":", 1)[0] + f":{int((NOW - review.DAY).timestamp())}",
    ]:
        env["CURRENT_RECEIPT"] = bad
        with pytest.raises(review.Blocked):
            review.evaluate(*args, NOW)


def test_no_implicit_authorization(inventory):
    env, event, report, rows = candidate(inventory)
    (row,) = rows
    changes = [
        {"user": dict(row["user"], id=1)},
        {"user": dict(row["user"], type="Bot")},
        {"body": row["body"].replace("120505", "unknown")},
        {"path": "inline"},
        {"updated_at": NOW.isoformat()},
        {"commit_id": BASE},
        {"body": row["body"].replace("1234/2", "1234/3")},
        {"created_at": NOW.isoformat(), "updated_at": NOW.isoformat()},
    ]
    old = (NOW - review.DAY).isoformat()
    changes.append({"created_at": old, "updated_at": old})
    for bad in [[], rows * 2, rows * 100, *[[row | patch] for patch in changes]]:
        with pytest.raises(review.Blocked):
            review.evaluate(env, event, report, bad, NOW)
    event["pull_request"]["head"]["repo"]["id"] = 1
    with pytest.raises(review.Blocked, match="fork"):
        review.evaluate(env, event, report, rows, NOW)


def test_exact_full_failed_audit_only(inventory):
    env, event, report, rows = candidate(inventory)
    for change in (
        {"unknown_results": 1},
        {"status": "passed"},
        {"active_advisories": 5},
        {"packages": report["packages"][1:]},
        {"checked_at_utc": (NOW + review.DAY).isoformat()},
    ):
        with pytest.raises(review.Blocked):
            review.evaluate(env, event, report | change, rows, NOW)
    original = next(p for p in report["packages"] if p["name"] == "orjson")
    original["active_advisories"][-1] = "OTHER"
    with pytest.raises(review.Blocked):
        review.evaluate(env, event, report, rows, NOW)


def test_decision_does_not_follow_a_package_upgrade(inventory):
    """A lock-only update invalidates a review even with identical findings."""
    env, event, report, rows = candidate(inventory)
    package = next(p for p in report["packages"] if p["name"] == "boto3")
    package["version"] = "1.45.99"
    with pytest.raises(review.Blocked, match="unreviewed inventory or findings"):
        review.evaluate(env, event, report, rows, NOW)


def test_new_pillow_finding_blocks_the_previous_decision(inventory):
    env, event, report, rows = candidate(inventory)
    pillow = next(p for p in report["packages"] if p["name"] == "pillow")
    pillow["active_advisories"].append("GHSA-rr9w-vmjp-9cg9")
    report["active_advisories"] += 1
    with pytest.raises(review.Blocked, match="unreviewed inventory or findings"):
        review.evaluate(env, event, report, rows, NOW)


def test_metadata_is_bound_before_checkout(tmp_path):
    path = tmp_path / "review.json"
    path.write_bytes(b"[]")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    assert review.read_json(path, digest) == []
    path.write_bytes(b"[{}]")
    with pytest.raises(review.Blocked, match="digest"):
        review.read_json(path, digest)
    path.write_text('{"a":1,"a":2}')
    with pytest.raises(review.Blocked, match="duplicate"):
        review.read_json(path)


def test_job_receipts_are_mandatory_after_the_suite():
    for name in (
        [review.WORKFLOW, "release"]
        if review.WORKFLOW == "validate"
        else [review.WORKFLOW]
    ):
        jobs = yaml.safe_load((ROOT / f".github/workflows/{name}.yml").read_text())[
            "jobs"
        ]
        matrix = jobs["compatibility"]
        assert matrix["steps"][-1]["id"] == "isolation"
        assert matrix["outputs"] == {
            "minimum": "${{ steps.isolation.outputs.minimum }}",
            "current": "${{ steps.isolation.outputs.current }}",
        }
        steps = jobs["advisories"]["steps"]
        assert steps[0]["id"] == "review" and "sha256sum" in steps[0]["run"]
        assert steps[-1]["env"]["REVIEW_DIGEST"] == "${{ steps.review.outputs.digest }}"
        assert (
            steps[-1]["env"]["CURRENT_RECEIPT"]
            == "${{ needs.compatibility.outputs.current }}"
        )
        assert (
            steps[-1]["env"]["MINIMUM_RECEIPT"]
            == "${{ needs.compatibility.outputs.minimum }}"
        )
        assert not steps[-1].get("if")
    runner = (ROOT / ".github/ha-isolation/run.sh").read_text()
    assert runner.index("bash /probe/suite.sh") < runner.index("GITHUB_OUTPUT")


def test_cli_validates_actual_document_bytes(tmp_path, monkeypatch, inventory):
    """Exercise the external receipt and its pinned digest through the production entry."""
    env, event, report, rows = candidate(inventory)
    paths = [
        tmp_path / name
        for name in (
            "event.json",
            "smartguard-dependency-audit.json",
            "commit-review.json",
        )
    ]
    for path, data in zip(paths, (event, report, rows), strict=True):
        path.write_text(json.dumps(data))
    env.update(
        GITHUB_EVENT_PATH=str(paths[0]),
        RUNNER_TEMP=str(tmp_path),
        REVIEW_DIGEST=hashlib.sha256(paths[2].read_bytes()).hexdigest(),
    )
    for key, value in env.items():
        monkeypatch.setenv(key, value)

    class FixedClock(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW.astimezone(tz)

    monkeypatch.setattr(review, "datetime", FixedClock)
    monkeypatch.setattr(review.sys, "argv", ["check_isolation_review"])
    assert review.main() == 0
    monkeypatch.setenv("GITHUB_RUN_ATTEMPT", "1")
    assert review.main() == 1
    monkeypatch.setenv("GITHUB_RUN_ATTEMPT", "2")
    paths[2].write_text("[]")
    assert review.main() == 1
    paths[2].unlink()
    assert review.main() == 1


def test_later_jobs_reject_an_expired_or_replayed_decision():
    """Even a manual rerun of only the release gate must revalidate freshness."""
    workflows = (
        {"ci": "tests"}
        if review.WORKFLOW == "ci"
        else {"validate": "quality", "release": "release-gate"}
    )
    now = int(time.time())
    for name, gate in workflows.items():
        jobs = yaml.safe_load((ROOT / f".github/workflows/{name}.yml").read_text())[
            "jobs"
        ]
        steps = jobs[gate]["steps"]
        check = steps[1]
        assert check["env"]["DECISION"] == "${{ needs.advisories.outputs.decision }}"
        assert "if" not in check and "continue-on-error" not in check
        if name == "release":
            for idx, step in enumerate(steps):
                if step["name"].startswith(("Build deterministic", "Upload gated")):
                    assert steps[idx - 1] == check
        for decision in (
            "",
            f"777:1:{MERGE}:{now + 300}",
            f"777:2:{BASE}:{now + 300}",
            f"777:2:{MERGE}:{now - 1}",
            f"777:2:{MERGE}:clean",
            f"777:2:{MERGE}:{now + 300}",
        ):
            env = {
                "GITHUB_RUN_ID": "777",
                "GITHUB_RUN_ATTEMPT": "2",
                "GITHUB_SHA": MERGE,
                "DECISION": decision,
            }
            result = subprocess.run(["bash", "-c", check["run"]], env=env, check=False)
            assert (result.returncode == 0) is (
                decision == f"777:2:{MERGE}:{now + 300}"
            )
