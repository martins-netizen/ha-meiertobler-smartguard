"""Check the workflow's actual audit step against a synthetic release event."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
SHA = "a" * 40
TREE = "b" * 40


@pytest.mark.parametrize("name", ["release", "dependency-audit"])
def test_advisories_use_event_checkout(name):
    """The same event supplies the revision tested by the matrix and scanner."""
    jobs = yaml.safe_load((ROOT / f".github/workflows/{name}.yml").read_text())["jobs"]
    job = jobs["advisories"]
    (checkout,) = [
        s for s in job["steps"] if s.get("uses", "").startswith("actions/checkout@")
    ]
    assert checkout["with"] == {"persist-credentials": False}
    assert not checkout.get("if")
    assert "continue-on-error" not in job
    last = job["steps"][-1]
    assert "python -m scripts.check_dependency_advisories --json" in last["run"]
    assert "continue-on-error" not in last and "if" not in last
    if name == "dependency-audit":
        assert "check_isolation_review" not in last["run"]
    else:
        assert job["needs"] == "compatibility"
        assert jobs["compatibility"]["steps"][0]["with"] == checkout["with"]


@pytest.mark.parametrize("status", [0, 1, 2])
def test_tag_audit_cannot_emit_a_decision_on_findings_or_errors(tmp_path, status):
    """Only simulate the scanner exit status and the absent CI Git metadata."""
    jobs = yaml.safe_load((ROOT / ".github/workflows/release.yml").read_text())["jobs"]
    audit = jobs["advisories"]["steps"][-1]["run"]
    output = tmp_path / "outputs"
    event = tmp_path / "event.json"
    event.write_text(json.dumps({"ref": "refs/tags/v1.2.3", "after": SHA}))
    env = {
        "PATH": os.environ["PATH"],
        "PYTHON": sys.executable,
        "GITHUB_RUN_ID": "888",
        "GITHUB_RUN_ATTEMPT": "3",
        "GITHUB_SHA": SHA,
        "GITHUB_REF": "refs/tags/v1.2.3",
        "GITHUB_EVENT_NAME": "push",
        "GITHUB_EVENT_PATH": str(event),
        "GITHUB_WORKFLOW_REF": "martins-netizen/ha-meiertobler-smartguard/.github/workflows/release.yml@refs/tags/v1.2.3",
        "GITHUB_OUTPUT": str(output),
        "RUNNER_TEMP": str(tmp_path),
        "AUDIT_EXIT": str(status),
        "TREE": TREE,
    }
    # Hosted tests run in a git archive. Run the real classification code.
    fixture = """
    git() {
      case "$*" in
        'rev-parse HEAD') echo "$GITHUB_SHA" ;;
        'rev-parse HEAD^{tree}') echo "$TREE" ;;
        *) return 3 ;;
      esac
    }
    python() {
      if [[ "$*" == '-m scripts.check_dependency_advisories --json' ]]; then
        echo '{}'
        return "$AUDIT_EXIT"
      fi
      "$PYTHON" "$@"
    }
    """
    result = subprocess.run(
        ["bash", "-c", fixture + audit],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    if status == 0:
        assert result.returncode == 0
        assert output.read_text().startswith(f"decision=888:3:{SHA}:")
    else:
        assert result.returncode != 0
        assert not output.exists()
        if status == 1:
            assert "only regular PR or main validation can warn" in result.stderr
