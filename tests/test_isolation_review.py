"""Prove the HA-only warning boundary without contacting a package service."""

import json
import shutil
import subprocess
import time
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import yaml

from scripts import check_dependency_advisories as scan
from scripts import check_isolation_review as review

NOW = datetime(2026, 12, 27, 12, tzinfo=UTC)
ROOT = Path(__file__).resolve().parents[1]
HEAD, MERGE, TREE, BASE = (c * 40 for c in "acdb")
REF = "refs/pull/123/merge"


@pytest.fixture(scope="module")
def inventory():
    def metadata(name, version, now):
        findings = {
            ("orjson", "3.13.0"): [
                "GHSA-8w9h-qcf8-jg86",
                "GHSA-gxwc-9pfr-x84p",
                "GHSA-x24x-6cph-g679",
                "GHSA-xx49-6mph-j9xm",
                *[f"PYSEC-2026-{i}" for i in range(4403, 4407)],
            ],
            ("pillow", "13.0.0"): ["GHSA-rr9w-vmjp-9cg9"],
        }.get((name, version), [])
        return {"active_advisories": findings, "withdrawn_advisories": []}

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(scan, "fetch_release", metadata)
        report = scan.audit(ROOT)
    report["checked_at_utc"] = NOW.isoformat()
    return report


@pytest.fixture
def sample(inventory):
    repo = {"id": review.REPOSITORY_ID, "owner": {"id": review.OWNER_ID}}
    event = {
        "repository": repo,
        "number": 123,
        "pull_request": {
            "number": 123,
            "user": {"id": review.OWNER_ID},
            "head": {"sha": HEAD, "repo": deepcopy(repo)},
            "base": {"ref": "main", "sha": BASE, "repo": deepcopy(repo)},
        },
    }
    env = {
        "GITHUB_SHA": MERGE,
        "CHECKED_SHA": MERGE,
        "CHECKED_TREE": TREE,
        "GITHUB_REPOSITORY": review.REPOSITORY,
        "GITHUB_REF": REF,
        "GITHUB_EVENT_NAME": "pull_request",
        "GITHUB_RUN_ID": "1234",
        "GITHUB_WORKFLOW_REF": f"{review.REPOSITORY}/.github/workflows/validate.yml@{REF}",
        "GITHUB_RUN_ATTEMPT": "1",
        "MATRIX_RESULT": "success",
        "MINIMUM_RECEIPT": f"ci:1234:1:{MERGE}:{TREE}:{int(NOW.timestamp()) - 35}",
        "CURRENT_RECEIPT": f"ci-current:1234:1:{MERGE}:{TREE}:{int(NOW.timestamp()) - 30}",
    }
    return env, event, deepcopy(inventory)


def test_pre_update_inventory_is_still_a_complete_historical_snapshot():
    snapshot = review.read_json(ROOT / "tests/fixtures/isolation_review_2026_12.json")
    assert len(snapshot["packages"]) == 149
    assert sum(snapshot["lock_selections"].values()) == 149
    for name, version in review.FINDINGS:
        assert [name, version, [review.CI_LOCK]] in snapshot["packages"]


def test_warning_only_for_complete_evidence(sample):
    _, event, _ = sample
    expires = NOW + review.DAY - timedelta(seconds=35)
    assert review.evaluate(*sample, NOW, ROOT) == expires
    event["pull_request"]["user"]["id"] = review.DEPENDABOT_ID
    assert review.evaluate(*sample, NOW, ROOT) == expires
    event["pull_request"]["head"]["repo"]["id"] = 1
    with pytest.raises(review.Blocked, match="fork"):
        review.evaluate(*sample, NOW, ROOT)
    with pytest.raises(review.Blocked, match="role time"):
        review.evaluate(*sample, expires, ROOT)


@pytest.mark.parametrize(
    "key,value",
    [
        ("GITHUB_RUN_ATTEMPT", "2"),
        ("GITHUB_RUN_ID", "1235"),
        ("GITHUB_REF", "refs/heads/untrusted"),
        ("GITHUB_WORKFLOW_REF", "other"),
        ("GITHUB_EVENT_NAME", "workflow_dispatch"),
        ("GITHUB_EVENT_NAME", "schedule"),
        ("GITHUB_EVENT_NAME", "pull_request_target"),
        ("GITHUB_REPOSITORY", "other/project"),
        ("GITHUB_SHA", HEAD),
        ("CHECKED_SHA", BASE),
        ("CHECKED_TREE", BASE),
        ("MATRIX_RESULT", "failure"),
        ("MATRIX_RESULT", "skipped"),
        ("MINIMUM_RECEIPT", ""),
        ("CURRENT_RECEIPT", ""),
    ],
)
def test_bad_context(sample, key, value):
    env, event, report = sample
    with pytest.raises(review.Blocked):
        review.evaluate(env | {key: value}, event, report, NOW, ROOT)


def test_no_release_or_tag(sample):
    env, event, _ = sample
    ref = "refs/tags/1.0.0"
    env.update(GITHUB_EVENT_NAME="push", GITHUB_REF=ref)
    event.update(ref=ref, after=MERGE, before=BASE)
    for name in ("validate", "release"):
        env["GITHUB_WORKFLOW_REF"] = (
            f"{review.REPOSITORY}/.github/workflows/{name}.yml@{ref}"
        )
        with pytest.raises(review.Blocked):
            review.evaluate(*sample, NOW, ROOT)


def test_push_requires_matching_verified_squash(sample, monkeypatch):
    env, event, _ = sample
    ref = "refs/heads/main"
    event.update(ref=ref, after=MERGE, before=BASE)
    env.update(
        GITHUB_EVENT_NAME="push",
        GITHUB_REF=ref,
        GITHUB_WORKFLOW_REF=f"{review.REPOSITORY}/.github/workflows/validate.yml@{ref}",
    )
    pr = event["pull_request"] | {
        "merged_at": NOW.isoformat(),
        "merge_commit_sha": MERGE,
    }
    pulls, source, merge = (
        f"commits/{MERGE}/pulls",
        f"git/commits/{HEAD}",
        f"git/commits/{MERGE}",
    )
    data = {
        pulls: [pr],
        source: {"sha": HEAD, "tree": {"sha": TREE}},
        merge: {
            "sha": MERGE,
            "tree": {"sha": TREE},
            "parents": [{"sha": BASE}],
            "verification": {"verified": True},
        },
    }
    monkeypatch.setattr(review, "public_metadata", data.__getitem__)
    assert review.evaluate(*sample, NOW, ROOT) == NOW + review.DAY - timedelta(
        seconds=35
    )
    for key, value in [
        (pulls, [pr | {"base": pr["base"] | {"sha": HEAD}}]),
        (pulls, []),
        (pulls, [pr, pr]),
        (pulls, [pr | {"merged_at": None}]),
        (pulls, [pr | {"merge_commit_sha": HEAD}]),
        (source, data[source] | {"sha": BASE}),
        (source, data[source] | {"tree": {"sha": HEAD}}),
        (merge, data[merge] | {"parents": [{"sha": HEAD}]}),
        (merge, data[merge] | {"parents": [{"sha": BASE}, {"sha": HEAD}]}),
        (merge, data[merge] | {"verification": {"verified": False}}),
    ]:
        monkeypatch.setattr(
            review, "public_metadata", (data | {key: value}).__getitem__
        )
        with pytest.raises(review.Blocked):
            review.check_context(env, event, TREE)


def test_full_report_and_lock_ownership(sample):
    env, event, report = sample
    for change in [
        {"unknown_results": 1},
        {"status": "passed"},
        {"withdrawn_advisories": 1},
        {"active_advisories": 5},
        {"packages": report["packages"][1:]},
        {"checked_at_utc": (NOW + review.DAY).isoformat()},
        {"checked_at_utc": (NOW - timedelta(minutes=1)).isoformat()},
    ]:
        with pytest.raises(review.Blocked):
            review.evaluate(env, event, report | change, NOW, ROOT)
    for name in ("pillow", "orjson", "boto3"):
        for patch in (
            {"active_advisories": ["NEW"]},
            {"unknown": "error"},
            {"version": "1.2.3"},
            {"locks": ["requirements_typing.txt"]},
        ):
            altered = deepcopy(report)
            next(row for row in altered["packages"] if row["name"] == name).update(
                patch
            )
            with pytest.raises(review.Blocked):
                review.check_audit(ROOT, altered, NOW)


def test_unrelated_updates_do_not_inherit_an_old_report(tmp_path, inventory):
    shutil.copytree(ROOT / "ci", tmp_path / "ci")
    old = next(
        row["version"] for row in inventory["packages"] if row["name"] == "boto3"
    )
    lock = tmp_path / review.CI_LOCK
    pin = f'name = "boto3"\nversion = "{old}"'
    lock.write_text(
        lock.read_text().replace(pin, 'name = "boto3"\nversion = "1.45.99"')
    )
    with pytest.raises(review.Blocked):
        review.check_audit(tmp_path, inventory, NOW)
    refreshed = deepcopy(inventory)
    next(row for row in refreshed["packages"] if row["name"] == "boto3")["version"] = (
        "1.45.99"
    )
    assert review.check_audit(tmp_path, refreshed, NOW) == NOW


@pytest.mark.parametrize(
    "code",
    [
        "from homeassistant.util import json as hj; hj.orjson.loads(data)",
        "from PIL import Image",
        "import orjson as codec",
        "from orjson import loads",
        "from importlib import import_module",
        "__import__('PIL')",
        "import external",
        "from homeassistant.util import orjson",
        "from builtins import __import__ as f",
    ],
)
def test_direct_or_unreviewed_use_blocks(code):
    with pytest.raises(review.Blocked):
        review.check_source(code)


def test_manifest_and_isolation_change_block(tmp_path, sample):
    for name in ("custom_components", ".github", "scripts", "ci"):
        shutil.copytree(ROOT / name, tmp_path / name)
    shutil.copyfile(ROOT / "pyproject.toml", tmp_path / "pyproject.toml")
    manifest = tmp_path / "custom_components/meiertobler_smartguard/manifest.json"
    original = manifest.read_bytes()
    manifest.write_text(json.dumps(json.loads(original) | {"requirements": ["other"]}))
    with pytest.raises(review.Blocked, match="requirements"):
        review.evaluate(*sample, NOW, tmp_path)
    manifest.write_bytes(original)
    probe = tmp_path / ".github/ha-isolation/check.py"
    probe.write_bytes(probe.read_bytes() + b"# changed")
    with pytest.raises(review.Blocked, match="isolation inputs"):
        review.evaluate(*sample, NOW, tmp_path)


def test_own_packages_and_protected_paths_need_review(tmp_path):
    shutil.copytree(ROOT / "ci", tmp_path / "ci")
    for name, before, after in (
        ("ci/pyproject.toml", '"mypy",', '"pillow",'),
        ("ci/pyproject.toml", '"habluetooth<10"', '"habluetooth<11"'),
        ("ci/uv.lock", 'specifier = "<10"', 'specifier = "<11"'),
        ("ci/uv.lock", '{ name = "orjson" }', '{ name = "extra-package" }'),
        ("ci/uv.lock", 'name = "meteorjson-orjson"', 'name = "another-package"'),
    ):
        path = tmp_path / name
        original = path.read_text()
        assert before in original
        path.write_text(original.replace(before, after, 1))
        with pytest.raises(review.Blocked):
            review.inventory(tmp_path)
        path.write_text(original)


@pytest.mark.parametrize("mode", ["release", "schedule", "workflow_dispatch"])
def test_strict_workflows_reject_warning_before_any_lookup(sample, mode, monkeypatch):
    env, _, _ = sample
    if mode == "release":
        env["GITHUB_WORKFLOW_REF"] = env["GITHUB_WORKFLOW_REF"].replace(
            "validate.yml", "release.yml"
        )
    else:
        env["GITHUB_EVENT_NAME"] = mode
    monkeypatch.setattr(
        review, "public_metadata", lambda _: pytest.fail("unexpected network")
    )
    with pytest.raises(review.Blocked, match="only regular"):
        review.evaluate(*sample, NOW, ROOT)


def test_cli_output_is_bounded(sample, tmp_path, monkeypatch, capsys):
    env, event, report = sample
    paths = [
        tmp_path / name for name in ("event.json", "smartguard-dependency-audit.json")
    ]
    for path, content in zip(paths, (event, report), strict=True):
        path.write_text(json.dumps(content))
    env.update(GITHUB_EVENT_PATH=str(paths[0]), RUNNER_TEMP=str(tmp_path))
    for key, value in env.items():
        monkeypatch.setenv(key, value)

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW.astimezone(tz)

    monkeypatch.setattr(review, "datetime", Clock)
    assert review.main() == 0
    output = capsys.readouterr()
    assert output.out.strip().isdigit() and "::warning" in output.err
    assert "ci_warning" in output.err and "release" in output.err
    paths[1].write_text('{"status":"passed","status":"failed"}')
    assert review.main() == 1 and not capsys.readouterr().out
    paths[1].unlink()
    assert review.main() == 1 and not capsys.readouterr().out


def test_job_receipts_are_mandatory_after_the_suite():
    for name in ("validate", "release"):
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


def test_later_jobs_reject_an_expired_or_replayed_decision():
    """Even a manual rerun of only the release gate must revalidate freshness."""
    workflows = {"validate": "quality", "release": "release-gate"}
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


@pytest.mark.parametrize(
    "status,body",
    [
        (200, b"{}"),
        (302, b"{}"),
        (403, b"{}"),
        (200, b"x" * 1048577),
        (200, b'{"x":1,"x":2}'),
    ],
)
def test_public_evidence_rejects_redirects_and_invalid_responses(
    monkeypatch, status, body
):
    from unittest.mock import Mock

    client = Mock()
    conn = client.return_value
    response = conn.getresponse.return_value
    response.status = status
    response.read.return_value = body
    monkeypatch.setattr(review, "HTTPSConnection", client)
    if status == 200 and body == b"{}":
        assert review.public_metadata("pulls/123") == {}
    else:
        with pytest.raises(review.Blocked):
            review.public_metadata("pulls/123")
    client.assert_called_once_with("api.github.com", timeout=10)
    assert conn.request.call_args.args == (
        "GET",
        "/repos/martins-netizen/ha-meiertobler-smartguard/pulls/123",
    )
    assert "Authorization" not in conn.request.call_args.kwargs["headers"]
    conn.close.assert_called_once()
