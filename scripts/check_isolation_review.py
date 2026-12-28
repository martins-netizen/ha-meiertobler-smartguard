"""Classify isolated HA test findings. No release, tag or daily audit exceptions."""

from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import sys
import tomllib
from datetime import UTC, datetime, timedelta
from http.client import HTTPException, HTTPSConnection
from pathlib import Path

DEPENDABOT_ID = 49699333
OWNER_ID = 299523863
REPOSITORY = "martins-netizen/ha-meiertobler-smartguard"
REPOSITORY_ID = 1377199845
BRANCH = "main"
ROLES = ("ci", "ci-current")
DAY = timedelta(hours=24)
ROOT = Path(__file__).resolve().parents[1]
# Each of the four GitHub aliases describes one existing orjson finding.
FINDINGS = {
    ("orjson", "3.13.0"): [
        "GHSA-8w9h-qcf8-jg86",
        "GHSA-gxwc-9pfr-x84p",
        "GHSA-x24x-6cph-g679",
        "GHSA-xx49-6mph-j9xm",
        "PYSEC-2026-4403",
        "PYSEC-2026-4404",
        "PYSEC-2026-4405",
        "PYSEC-2026-4406",
    ],
    ("pillow", "13.0.0"): ["GHSA-rr9w-vmjp-9cg9"],
}
# Reassess changes to the isolation mechanism independently of ordinary lock updates.
ISOLATION = "7f38769f16a6dc066d3cebd5db23094e7855a5cbdd84033b987705df926dedc5"


class Blocked(ValueError):
    """A fixed diagnostic, never a comment body or raw event value."""


def require(condition, reason):
    if not condition:
        raise Blocked(reason)


def unique(items):
    result = dict(items)
    require(len(result) == len(items), "duplicate JSON field")
    return result


def read_json(path):
    require(path.is_file() and not path.is_symlink(), "missing regular input")
    with path.open("rb") as stream:
        raw = stream.read(1048577)
    require(len(raw) <= 1048576, "input too large")
    return json.loads(raw, object_pairs_hook=unique)


def checked_sha(value):
    require(re.fullmatch("[0-9a-f]{40}", value), "revision")
    return value


def public_metadata(path):
    """Read public merge evidence only. No token, redirect, or alternate origin."""
    conn = HTTPSConnection("api.github.com", timeout=10)
    try:
        conn.request(
            "GET",
            f"/repos/{REPOSITORY}/{path}",
            headers={
                "User-Agent": "ha-meiertobler-smartguard-merge-review",
                "Accept": "application/vnd.github+json",
            },
        )
        response = conn.getresponse()
        require(response.status == 200, "merge metadata unavailable")
        raw = response.read(1048577)
        require(len(raw) <= 1048576, "merge metadata too large")
        return json.loads(raw, object_pairs_hook=unique)
    finally:
        conn.close()


def check_roles(env, tree, now):
    require(env["MATRIX_RESULT"] == "success", "matrix")
    run, attempt = env["GITHUB_RUN_ID"], env["GITHUB_RUN_ATTEMPT"]
    require(
        all(re.fullmatch("[1-9][0-9]{0,19}", v) for v in (run, attempt)), "run identity"
    )
    times = []
    for key, role in zip(("MINIMUM_RECEIPT", "CURRENT_RECEIPT"), ROLES, strict=True):
        fields = env[key].split(":")
        require(
            fields[:-1] == [role, run, attempt, env["GITHUB_SHA"], tree],
            "role or run mismatch",
        )
        require(re.fullmatch("[0-9]{10}", fields[-1]), "role timestamp")
        stamp = datetime.fromtimestamp(int(fields[-1]), UTC)
        require(timedelta() <= now - stamp < DAY, "role time")
        times.append(stamp)
    return min(times), max(times)


def check_pr(pr):
    require(pr["user"]["id"] in (OWNER_ID, DEPENDABOT_ID), "unexpected PR author")
    require(pr["base"]["repo"]["id"] == REPOSITORY_ID, "base repository")
    require(pr["base"]["ref"] == BRANCH, "base branch")
    require(pr["head"]["repo"]["id"] == REPOSITORY_ID, "fork")
    checked_sha(pr["base"]["sha"])
    return checked_sha(pr["head"]["sha"])


def check_squash(sha, tree, before):
    """Only a verified squash of a matching in-repository PR qualifies."""
    pulls = public_metadata(f"commits/{sha}/pulls")
    require(isinstance(pulls, list) and len(pulls) == 1, "ambiguous merge")
    pr = pulls[0]
    require(pr["merged_at"] and pr["merge_commit_sha"] == sha, "different merge")
    require(pr["base"]["sha"] == before, "different PR base")
    head = check_pr(pr)
    source = public_metadata(f"git/commits/{head}")
    merge = public_metadata(f"git/commits/{sha}")
    require(source["sha"] == head and merge["sha"] == sha, "wrong commit metadata")
    require(source["tree"]["sha"] == tree == merge["tree"]["sha"], "changed merge tree")
    require([p["sha"] for p in merge["parents"]] == [before], "squash parent")
    require(merge["verification"]["verified"] is True, "unverified merge")


def check_context(env, event, tree):
    require(env["GITHUB_REPOSITORY"] == REPOSITORY, "repository")
    require(event["repository"]["id"] == REPOSITORY_ID, "repository id")
    require(event["repository"]["owner"]["id"] == OWNER_ID, "owner")
    sha = checked_sha(env["GITHUB_SHA"])
    require(env["CHECKED_SHA"] == sha, "different checkout")
    ref = env["GITHUB_REF"]
    if env["GITHUB_EVENT_NAME"] == "pull_request":
        pr = event["pull_request"]
        number = pr["number"]
        require(type(number) is int and number > 0, "PR number")
        require(
            event["number"] == number and ref == f"refs/pull/{number}/merge", "PR ref"
        )
        check_pr(pr)
    else:
        require(env["GITHUB_EVENT_NAME"] == "push", "event")
        require(event["ref"] == ref and event["after"] == sha, "push revision")
        require(ref == f"refs/heads/{BRANCH}", "branch")
        check_squash(sha, tree, checked_sha(event["before"]))


ALLOWED_ROOTS = sys.stdlib_module_names | {
    "homeassistant",
    "probatio",
    "aiohttp",
    "yarl",
}
REVIEW_NAMES = {
    "pil",
    "pillow",
    "imagemath",
    "orjson",
    "meteorjson",
    "importlib",
    "__import__",
    "import_module",
}


def check_import(node):
    names = [alias.name for alias in node.names]
    if isinstance(node, ast.ImportFrom):
        roots = [] if node.level else [node.module]
        if node.module:
            names.append(node.module)
    else:
        roots = names
    for name in roots:
        require(name.split(".")[0] in ALLOWED_ROOTS, "unreviewed import")
    for name in names:
        require(REVIEW_NAMES.isdisjoint(name.lower().split(".")), "library use")


def check_source(source):
    """Conservative tripwires for imports and common indirect access patterns."""
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            check_import(node)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            require(
                REVIEW_NAMES.isdisjoint(node.value.lower().split(".")),
                "library reference",
            )
        elif isinstance(node, ast.Name):
            require(
                node.id.lower() not in REVIEW_NAMES | {"exec", "eval"}, "indirect use"
            )
        elif isinstance(node, ast.Attribute):
            require(node.attr.lower() not in REVIEW_NAMES, "library attribute")


def check_component(root):
    parent = root / "custom_components"
    package = parent / "meiertobler_smartguard"
    require(not parent.is_symlink() and not package.is_symlink(), "component path")
    project = read_toml(root / "pyproject.toml")["project"]
    require(
        project["dependencies"] == [] and not project.get("optional-dependencies"),
        "project dependencies",
    )
    manifest = read_json(package / "manifest.json")
    require(
        manifest["domain"] == "meiertobler_smartguard"
        and manifest["requirements"] == [],
        "requirements",
    )
    require(manifest.get("dependencies", []) == [], "dependencies")
    require(manifest.get("after_dependencies", []) == [], "after dependencies")
    require((package / "__init__.py").is_file(), "missing integration")
    for folder, dirs, files in package.walk(on_error=raise_error):
        for name in dirs + files:
            require(not (folder / name).is_symlink(), "component symlink")
        for name in files:
            if name.endswith(".py"):
                check_source((folder / name).read_bytes())


def raise_error(error):
    raise error


def isolation_fingerprint(root):
    paths = [
        ".github/workflows/validate.yml",
        "scripts/check_dependency_advisories.py",
        "scripts/check_ci_security.py",
        ".github/workflows/release.yml",
        ".github/workflows/dependency-audit.yml",
        *[
            f".github/ha-isolation/{f}"
            for f in (
                "build.sh",
                "check.py",
                "fetch.py",
                "original.sh",
                "run.sh",
                "suite.sh",
            )
        ],
    ]
    digest = hashlib.sha256()
    for name in paths:
        path = root / name
        require(path.is_file() and not path.is_symlink(), "isolation input")
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


# SmartGuard uv inventory
CI_LOCK = "ci/uv.lock"
PROTECTED = {
    "homeassistant",
    "pytest-homeassistant",
    "hass-nabucasa",
    "webrtc-models",
    "orjson",
    "pillow",
    "meteorjson",
    "meteorjson-orjson",
    "smartguard-validation",
}
# Bind all reviewed HA pins, incoming edges, artifacts and direct CI declarations.
FIXTURE_DIGEST = "9d7ac16803414359fe1821bb918f36f48df7e3b694a7416e15c0a733bd6349e4"


def read_toml(path):
    require(path.is_file() and not path.is_symlink(), "regular TOML input")
    with path.open("rb") as stream:
        data = stream.read(4_194_305)
    require(len(data) <= 4_194_304, "oversized TOML input")
    return tomllib.loads(data.decode("utf-8"))


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def incoming(record):
    """Retain all parents of reviewed packages, including optional and dev groups."""
    groups = {"dependencies": record.get("dependencies", [])}
    for kind in ("optional-dependencies", "dev-dependencies"):
        for group, deps in record.get(kind, {}).items():
            groups[f"{kind}/{group}"] = deps
    return [
        (record["name"], group, dep)
        for group, deps in groups.items()
        for dep in deps
        if re.sub(r"[-_.]+", "-", dep["name"].lower()) in PROTECTED
    ]


def fixture_digest(header, records, project):
    protected = [r for r in records if r["name"] in PROTECTED]
    edges = [edge for r in records for edge in incoming(r)]
    return hashlib.sha256(
        canonical([header, protected, edges, project]).encode()
    ).hexdigest()


def registry_pin(record):
    require(
        record["source"] == {"registry": "https://pypi.org/simple"}, "unknown registry"
    )
    name, version = record["name"], record["version"]
    require(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name), "noncanonical package")
    require(re.fullmatch(r"[a-z0-9][a-z0-9.!+]*", version), "invalid version")
    artifacts = list(record.get("wheels", []))
    if "sdist" in record:
        artifacts.append(record["sdist"])
    require(
        artifacts
        and all(re.fullmatch(r"sha256:[0-9a-f]{64}", a["hash"]) for a in artifacts),
        "artifact hashes",
    )
    return name, version


def inventory(root):
    """Check every registry pin, including both HA groups and all other platforms."""
    require(not (root / "ci").is_symlink(), "CI path")
    project = read_toml(root / "ci/pyproject.toml")
    lock = read_toml(root / CI_LOCK)
    records = lock.pop("package")
    require(isinstance(records, list) and 1 < len(records) <= 513, "package records")
    pins = {}
    for record in records:
        if record["source"] == {"virtual": "."}:
            require(
                record["name"] == "smartguard-validation", "unknown virtual project"
            )
            continue
        key = registry_pin(record)
        require(key not in pins, "duplicate registry pin")
        pins[key] = [CI_LOCK]
    require(len(pins) == len(records) - 1, "virtual project count")
    require(FINDINGS.keys() <= pins.keys(), "affected versions")
    require(
        fixture_digest(lock, records, project) == FIXTURE_DIGEST, "HA fixture changed"
    )
    return {CI_LOCK: len(pins)}, pins


def check_audit(root, report, now):
    stamp = datetime.fromisoformat(report["checked_at_utc"])
    require(timedelta() <= now - stamp < DAY, "audit time")
    counts, owners = inventory(root)
    rows = [
        {
            "name": name,
            "version": version,
            "locks": owners[name, version],
            "active_advisories": FINDINGS.get((name, version), []),
            "withdrawn_advisories": [],
        }
        for name, version in sorted(owners)
    ]
    expected = {
        "checked_at_utc": report["checked_at_utc"],
        "source": "https://pypi.org/pypi/<project>/<version>/json",
        "status": "failed",
        "lock_selections": counts,
        "package_versions_checked": len(rows),
        "active_advisories": 9,
        "unknown_results": 0,
        "withdrawn_advisories": 0,
        "packages": rows,
    }
    require(
        canonical(report) == canonical(expected), "unreviewed inventory or findings"
    )
    return stamp


def evaluate(env, event, report, now, root):
    tree = checked_sha(env["CHECKED_TREE"])
    require(
        env["GITHUB_EVENT_NAME"] in {"pull_request", "push"}
        and env["GITHUB_WORKFLOW_REF"]
        == f"{REPOSITORY}/.github/workflows/validate.yml@{env['GITHUB_REF']}"
        and not env["GITHUB_REF"].startswith("refs/tags/"),
        "only regular PR or main validation can warn",
    )
    earliest, latest = check_roles(env, tree, now)
    checked = check_audit(root, report, now)
    require(latest <= checked, "audit precedes matrix")
    require(isolation_fingerprint(root) == ISOLATION, "isolation inputs changed")
    check_component(root)
    check_context(env, event, tree)
    return earliest + DAY


def main():
    try:
        env = os.environ
        event = read_json(Path(env["GITHUB_EVENT_PATH"]))
        report = read_json(
            Path(env["RUNNER_TEMP"]) / "smartguard-dependency-audit.json"
        )
        expires = evaluate(env, event, report, datetime.now(UTC), ROOT)
    except Blocked as err:
        print(f"Isolation review blocked: {err}", file=sys.stderr)
        return 1
    except (
        HTTPException,
        OSError,
        ValueError,
        IndexError,
        TypeError,
        KeyError,
        OverflowError,
        RecursionError,
        AttributeError,
        SyntaxError,
    ):
        print(
            "Isolation review blocked: incomplete or invalid evidence", file=sys.stderr
        )
        return 1
    print(
        "::warning title=Isolated HA test dependencies::Five findings remain active "
        "in orjson 3.13.0 and Pillow 13.0.0 (nine IDs). Both HA test roles verified. "
        "CI only. Review the exact commit separately before any release.",
        file=sys.stderr,
    )
    print("CI classification: ci_warning", file=sys.stderr)
    print(int(expires.timestamp()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
