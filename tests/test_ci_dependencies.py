"""Regression checks for portable CI dependency updates."""

from __future__ import annotations

import json
import os
import runpy
import shutil
import subprocess
import sys
import tomllib
from importlib.metadata import version
from pathlib import Path

import pytest
import yaml
from homeassistant.util.yaml import load_yaml_dict
from packaging.markers import default_environment
from packaging.requirements import Requirement

from scripts.check_release_ha import locked_current_ha

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def exported_requirements(tmp_path_factory: pytest.TempPathFactory) -> dict[str, str]:
    """CI must export the canonical lock offline without a warmed uv cache."""
    uv = shutil.which("uv")
    assert uv is not None, "The validation environment must supply uv"
    outputs = {}
    for group in ("ci", "ci-current", "build"):
        output = tmp_path_factory.mktemp("ci-exports") / f"{group}.txt"
        subprocess.run(
            [
                uv,
                "export",
                "--directory",
                str(ROOT / "ci"),
                "--locked",
                "--offline",
                "--python",
                sys.executable,
                "--no-python-downloads",
                "--only-group",
                group,
                "--no-emit-project",
                "--format",
                "requirements.txt",
                "--output-file",
                str(output),
            ],
            env={
                **os.environ,
                "UV_CACHE_DIR": str(tmp_path_factory.mktemp("uv-empty-cache")),
            },
            check=True,
            capture_output=True,
            text=True,
        )
        outputs[group] = output.read_text(encoding="utf-8")
    return outputs


@pytest.fixture(scope="module", params=["ci", "ci-current"])
def ci_group(request: pytest.FixtureRequest) -> str:
    return str(request.param)


@pytest.fixture(scope="module")
def ci_requirements(exported_requirements: dict[str, str], ci_group: str) -> list[Requirement]:
    """Read the resolved CI group rather than a second committed lockfile."""
    return [
        Requirement(line.removesuffix(" \\"))
        for line in exported_requirements[ci_group].splitlines()
        if line and not line.startswith(("#", " "))
    ]


@pytest.mark.parametrize(
    ("platform", "expected", "excluded"),
    [
        ("linux", {"dbus-fast"}, {"pyobjc-core", "winrt-runtime", "colorama"}),
        (
            "darwin",
            {"pyobjc-core", "pyobjc-framework-corebluetooth"},
            {"dbus-fast", "winrt-runtime", "colorama"},
        ),
        (
            "win32",
            {"winrt-runtime", "winrt-windows-foundation", "colorama"},
            {"dbus-fast", "pyobjc-core"},
        ),
    ],
)
def test_ci_requirements_preserve_platform_dependencies(
    ci_requirements: list[Requirement],
    platform: str,
    expected: set[str],
    excluded: set[str],
) -> None:
    """A Linux updater must retain the other platforms and their conditions."""
    environment = {key: str(value) for key, value in default_environment().items()}
    environment.update(
        {
            "sys_platform": platform,
            "platform_system": {
                "linux": "Linux",
                "darwin": "Darwin",
                "win32": "Windows",
            }[platform],
            "python_version": "3.14",
            "python_full_version": "3.14.10",
            "implementation_version": "3.14.10",
        }
    )
    selected = {
        requirement.name
        for requirement in ci_requirements
        if requirement.marker is None or requirement.marker.evaluate(environment)
    }
    assert expected <= selected
    assert not excluded & selected


@pytest.mark.parametrize("name", ["ci", "ci-current", "build"])
def test_requirements_pin_and_hash_every_package(
    name: str, exported_requirements: dict[str, str]
) -> None:
    """No dependency can bypass exact version and archive-integrity checks."""
    text = exported_requirements[name]
    requirements = [
        line
        for line in text.replace("\\\n", "").splitlines()
        if line and not line.startswith(("#", " "))
    ]
    assert requirements
    for line in requirements:
        raw_requirement, *hashes = line.split("--hash=sha256:")
        requirement = Requirement(raw_requirement.strip())
        specifiers = list(requirement.specifier)
        assert len(specifiers) == 1
        assert specifiers[0].operator == "=="
        assert "*" not in specifiers[0].version
        assert hashes
        for digest in hashes:
            assert len(digest.strip()) == 64
            assert all(character in "0123456789abcdef" for character in digest.strip())


@pytest.mark.parametrize("workflow", ["validate", "release"])
def test_fixture_jobs_match_their_roles(workflow: str) -> None:
    """Keep each job visible and bind it to its own Core pin."""
    data = yaml.safe_load(
        (ROOT / ".github/workflows" / f"{workflow}.yml").read_text(encoding="utf-8")
    )
    job = data["jobs"]["compatibility"]
    assert "${{ matrix.group }}" in job["name"]
    assert "${{ matrix.ha }}" in job["name"]
    assert job["env"]["CI_GROUP"] == "${{ matrix.group }}"
    assert job["env"]["HA_VERSION"] == "${{ matrix.ha }}"
    minimum = json.loads((ROOT / "hacs.json").read_text())["homeassistant"]
    assert job["strategy"]["matrix"]["include"] == [
        {"ha": minimum, "group": "ci"},
        {"ha": locked_current_ha(), "group": "ci-current"},
    ]


@pytest.mark.parametrize("workflow", ["validate", "release"])
def test_compatibility_always_runs_the_isolated_suite(workflow: str) -> None:
    """Both gates run the same script on the event checkout with no token or cache."""
    data = yaml.safe_load((ROOT / ".github/workflows" / f"{workflow}.yml").read_text())
    job = data["jobs"]["compatibility"]
    assert job["env"]["UV_OFFLINE"] == "true"
    assert job["runs-on"] == "ubuntu-24.04"
    checkout, python, bootstrap, setup, suite = job["steps"]
    for item in (job, *job["steps"]):
        assert "if" not in item and "continue-on-error" not in item
    assert checkout["uses"].startswith("actions/checkout@")
    assert checkout["with"] == {"persist-credentials": False}
    assert "cache" not in python["with"]
    assert bootstrap["run"] == "python scripts/check_ci_security.py bootstrap"
    assert setup["uses"].startswith("astral-sh/setup-uv@")
    assert setup["with"] == {"version-file": "ci/uv.lock", "enable-cache": False}
    assert suite["run"] == 'bash .github/ha-isolation/run.sh "$CI_GROUP"'


ISOLATION = ROOT / ".github/ha-isolation"


def test_ci_installation_enforces_hashes_and_source_allowlist() -> None:
    """Follow the actual export, acquisition, build and isolated install commands."""
    run = (ISOLATION / "run.sh").read_text()
    assert "git archive HEAD" in run
    assert run.count("uv export ") == run.count("--locked --offline --no-cache") == 2
    assert "--only-group build" in run and '--only-group "$1"' in run
    assert "--no-hashes" not in run
    fetch = (ISOLATION / "fetch.py").read_text()
    assert all(flag in fetch for flag in ("--require-hashes", "--no-deps", "--only-binary=:all:"))
    build = (ISOLATION / "build.sh").read_text().splitlines()
    install = next(line for line in build if line.startswith("install=("))
    for flag in ("--no-index", "--no-cache-dir", "--require-hashes", "--no-deps"):
        assert flag in install
    assert [line for line in build if line.startswith('"${install[@]}"')] == [
        '"${install[@]}" --only-binary=:all: -r /inputs/build.txt',
        '"${install[@]}" --only-binary=:all: --no-binary=pyric --no-build-isolation -r /packages/fixture.txt',
    ]
    original = (ISOLATION / "original.sh").read_text()
    assert "download(pillow, item, original)" in fetch
    assert "e91c2b1cbeae768c98752e67e717e283d68dae45717b41f2d91eaee648e37b7d" in original
    assert original.index("python -I -m pip install") < original.index("check.py quarantine")
    assert original.index("sha256sum -c -") < original.index("python -I -m pip install") < original.rindex("sha256sum -c -")
    assert "--only-binary :all: --no-index --no-deps --no-compile --no-cache-dir" in original


def test_isolation_and_full_coverage_bracket_the_suite() -> None:
    """Require negative controls and pre/post checks in the same offline test job."""
    run = (ISOLATION / "run.sh").read_text()
    assert 'offline=("${common[@]}" --network=none -e PIP_NO_INDEX=1)' in run
    assert 'testbox=("${offline[@]}" -v "$root/fixture:/fixture:ro"' in run
    assert 'mask=(-v "$root/empty:$site/orjson:ro")' in run
    assert '"${testbox[@]}" "${mask[@]}" -e HA_VERSION -v "$root/source:/source:ro"' in run
    for reason in ("original visible", "metadata missing", "hook", "staging or cache", "native copy", "ImageMath copy"):
        assert run.index(f'reject "{reason}"') < run.index("bash /probe/suite.sh")
    suite = (ISOLATION / "suite.sh").read_text()
    before, after = suite.split("python -m pytest -q")
    for section in (before, after):
        assert section.index("python -I -S /probe/check.py preflight") < section.index("python -I /probe/check.py runtime")
    assert "python -m pip check" in before and "uv pip check" in before
    assert 'python scripts/check_ci_security.py installed --ha-version "$HA_VERSION"' in before
    assert "python scripts/validate.py" in before
    assert "python -m ruff check ." in before and "python -m mypy" in before
    assert "--disable-socket --allow-hosts=127.0.0.1,::1" in after
    assert "--cov=custom_components/meiertobler_smartguard" in after
    assert after.index("--cov-fail-under=100") < after.index("python scripts/check_quality_coverage.py")


@pytest.mark.parametrize(
    ("group", "ha", "offline"),
    [
        ("build", "2026.12.2", "true"),
        ("ci", "2026.12.1", "true"),
        ("ci", "2026.12.4", "true"),
        ("ci-current", "2026.12.2", "true"),
        ("ci-current", "2026.12.3", "true"),
        ("ci-current", "2026.12.4", "false"),
    ],
)
def test_isolation_rejects_unreviewed_inputs(group: str, ha: str, offline: str) -> None:
    """Fail before export, network or Docker access, even without a runner workspace."""
    result = subprocess.run(
        ["bash", str(ISOLATION / "run.sh"), group],
        env={"HA_VERSION": ha, "UV_OFFLINE": offline},
        check=False,
    )
    assert result.returncode == 2


@pytest.mark.parametrize(
    ("ha", "core", "fixture", "reason"),
    [
        ("2026.12.1", "2026.12.1", "2026.12.1", "HA version"),
        ("2026.12.3", "2026.12.3", "2026.12.3", "HA version"),
        ("2026.12.2", "2026.12.4", "2026.12.2", "homeassistant"),
        ("2026.12.4", "2026.12.4", "2026.12.2", "pytest-homeassistant"),
    ],
)
def test_runtime_rejects_unreviewed_or_mixed_versions(
    monkeypatch: pytest.MonkeyPatch, ha: str, core: str, fixture: str, reason: str
) -> None:
    """Reject mismatched distributions before exercising the JSON imports."""
    probe = runpy.run_path(str(ISOLATION / "check.py"))
    versions = {"homeassistant": core, "pytest-homeassistant": fixture}
    monkeypatch.setenv("HA_VERSION", ha)
    monkeypatch.setattr(probe["metadata"], "version", versions.__getitem__)
    with pytest.raises(SystemExit, match=f"^BLOCK: {reason}$"):
        probe["runtime"]()


def test_home_assistant_lock_matches_minimum_and_fixture(
    ci_requirements: list[Requirement], ci_group: str,
) -> None:
    """Cover the advertised minimum and use matching fixtures for installed HA."""
    minimum = json.loads((ROOT / "hacs.json").read_text(encoding="utf-8"))[
        "homeassistant"
    ]
    pins = {
        requirement.name: str(requirement.specifier)
        for requirement in ci_requirements
    }
    expected = minimum if ci_group == "ci" else locked_current_ha()
    assert pins["homeassistant"] == pins["pytest-homeassistant"] == f"=={expected}"
    blueprint_path = (
        ROOT
        / "blueprints"
        / "automation"
        / "martins_netizen"
        / "smartguard_guarded_night_heating.yaml"
    )
    blueprint = load_yaml_dict(blueprint_path)
    assert blueprint["blueprint"]["homeassistant"]["min_version"] == minimum
    assert version("homeassistant") == version("pytest-homeassistant")


def test_both_ha_exports_keep_the_bluetooth_fixture_compatible(
    ci_requirements: list[Requirement], ci_group: str,
) -> None:
    """Both pytest-homeassistant fixtures patch habluetooth.util.recover_adapter."""
    project = tomllib.loads((ROOT / "ci/pyproject.toml").read_text())
    constraints = project["tool"]["uv"]["constraint-dependencies"]
    assert "habluetooth<10" in constraints
    pins = [req for req in ci_requirements if req.name == "habluetooth"]
    assert len(pins) == 1
    (pin,) = pins[0].specifier
    assert pin.operator == "=="
    assert pin.version in Requirement("habluetooth<10").specifier
    if ci_group == "ci-current":
        assert pin.version == "7.2.1"
        recovery = [req for req in ci_requirements if req.name == "bluetooth-auto-recovery"]
        assert recovery == [Requirement("bluetooth-auto-recovery==1.6.4")]


def test_updater_keeps_the_coordinated_home_assistant_baseline() -> None:
    """Routine updates must honor HA's constraints without hiding alerts."""
    project = tomllib.loads((ROOT / "ci/pyproject.toml").read_text())
    minimum = json.loads((ROOT / "hacs.json").read_text())["homeassistant"]
    ci = [Requirement(raw) for raw in project["dependency-groups"]["ci"]]
    fixture = next(req for req in ci if req.name == "pytest-homeassistant")
    assert str(fixture.specifier) == f"=={minimum}"
    assert not {"pytest", "pytest-asyncio", "uv", "aiohttp", "yarl"} & {
        req.name for req in ci
    }
    updates = yaml.safe_load((ROOT / ".github/dependabot.yml").read_text())["updates"]
    python = next(item for item in updates if item["package-ecosystem"] == "uv")
    assert python["directory"] == "/ci"
    assert python["versioning-strategy"] == "lockfile-only"
    assert python["allow"] == [{"dependency-type": "all"}]
    assert python["groups"] == {
        "python-ci": {"applies-to": "version-updates", "patterns": ["*"]},
        "python-ci-security": {"applies-to": "security-updates", "patterns": ["*"]},
    }
    assert not python.get("ignore")
    assert python["open-pull-requests-limit"] > 0
    assert not list((ROOT / ".github").glob("requirements-*.in"))
    assert not list((ROOT / ".github").glob("requirements-*.txt"))


def test_protected_quality_check_requires_compatibility() -> None:
    """A failed, absent or cancelled security/compatibility result blocks Quality."""
    data = yaml.safe_load((ROOT / ".github/workflows/validate.yml").read_text())
    jobs = data["jobs"]
    assert jobs["quality"]["name"] == "Quality"
    assert set(jobs["quality"]["needs"]) == {"compatibility", "advisories", "codeql"}
    assert jobs["quality"]["if"] == "${{ always() }}"
    gate = jobs["quality"]["steps"][0]
    keys = ["COMPATIBILITY_RESULT", "ADVISORIES_RESULT", "CODEQL_RESULT"]
    for key in keys:
        for result in ("success", "failure", "skipped", "cancelled", ""):
            env = dict.fromkeys(keys, "success")
            env[key] = result
            process = subprocess.run(["bash", "-c", gate["run"]], env=env, check=False)
            assert (process.returncode == 0) is (result == "success")
    step = jobs["compatibility"]["steps"][-1]
    assert step["run"] == 'bash .github/ha-isolation/run.sh "$CI_GROUP"'
    assert "if" not in step
    suite = (ROOT / ".github/ha-isolation/suite.sh").read_text()
    assert "python -m pytest" in suite and "--cov-fail-under=100" in suite
    assert jobs["codeql"]["name"] == "Analyze Python"
    assert jobs["codeql"]["permissions"] == {"contents": "read", "security-events": "write"}
    for name, job in jobs.items():
        if name != "codeql":
            assert not job.get("permissions")
        for step in job["steps"]:
            if "uses" in step:
                assert len(step["uses"].split("@",1)[1]) == 40
            assert not step.get("continue-on-error")


def test_release_cannot_build_without_both_hAs_and_clean_advisories() -> None:
    data=yaml.safe_load((ROOT / ".github/workflows/release.yml").read_text())
    jobs=data["jobs"]
    gate=jobs["release-gate"]
    assert set(gate["needs"]) == {"compatibility", "advisories"}
    assert gate["if"] == "${{ always() }}"
    command=gate["steps"][0]["run"]
    for key in ["COMPATIBILITY_RESULT", "ADVISORIES_RESULT"]:
        for result in ("success","failure","cancelled","skipped", ""):
            env=dict.fromkeys(["COMPATIBILITY_RESULT", "ADVISORIES_RESULT"],"success")
            env[key]=result
            p=subprocess.run(["bash","-c",command],env=env,check=False)
            assert (p.returncode==0) is (result=="success")
    steps=gate["steps"]
    guard=next(x for x in steps if "main ancestry" in x["name"])
    assert 'git merge-base --is-ancestor "$RELEASE_SHA" origin/main' in guard["run"]
    assert 'git cat-file -t' in guard["run"] and 'verify-tag' in guard["run"]
    freshness = next(step for step in steps if step.get("run") == "python scripts/check_release_ha.py")
    build = next(step for step in steps if "Build deterministic" in step["name"])
    assert not freshness.get("if") and not freshness.get("continue-on-error")
    assert steps.index(guard) < steps.index(freshness) < steps.index(build)
    assert data["permissions"]=={"contents":"read"}



def test_conflicting_fixture_groups_cannot_be_exported_together(tmp_path: Path) -> None:
    """The actual resolver must prevent a mixed minimum/current environment."""
    uv=shutil.which("uv")
    assert uv is not None
    process=subprocess.run([
        uv,"export","--directory",str(ROOT/"ci"),"--locked","--offline",
        "--no-default-groups","--group","ci","--group","ci-current","--no-emit-project",
        "--format","requirements.txt","--output-file",str(tmp_path/"invalid.txt"),
    ],capture_output=True,text=True,check=False)
    assert process.returncode != 0
    assert "conflict" in process.stderr.lower() or "incompatible" in process.stderr.lower()
    assert not (tmp_path/"invalid.txt").exists()
