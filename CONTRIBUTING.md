# Contributing

The project is public and uses controlled development after its first release.
Changes use a feature, fix, or documentation branch and a pull request into
`main`. The active repository ruleset blocks direct changes to `main` and
requires the Quality, Hassfest, and HACS checks.

Before opening a pull request:

1. run `python3 scripts/validate.py`;
2. run Ruff, MyPy, and the complete test suite as documented in the
   [development checks](docs/TECHNICAL_REFERENCE.md#development-checks);
3. update the README and affected guides with compatibility, upgrade steps, and
   release scope when those change;
4. verify that no private installation data are present;
5. describe any security impact in the pull-request template.

Do not include credentials, internal network details, real device identifiers,
or exported diagnostics. Use synthetic identifiers and addresses from the
documentation ranges such as `192.0.2.0/24`.

Dependency updates are reviewed through normal pull requests. They are never
merged automatically.

## CI dependency updates

The CI and Release Gate environment uses the official
[`pytest-homeassistant`](https://github.com/home-assistant/core/tree/2026.12.4/packages/pytest-homeassistant)
package. Keep the minimum fixture at the version advertised in `hacs.json`.
Pin `ci-current` to the latest stable [Home Assistant Core release](https://github.com/home-assistant/core/releases/latest)
and use its matching `pytest-homeassistant` version. Update the pin in
`ci/pyproject.toml`, refresh `ci/uv.lock` with `uv lock --directory ci`, and
update both workflow matrices in the same reviewed pull request. Keep the
approved role/version pairs in `.github/ha-isolation/run.sh` and the runtime
allowlist in `.github/ha-isolation/check.py` in sync. Run the full
Validate workflow on the release candidate. The protected **Quality** check
requires both complete suites, CodeQL and the full dependency advisory audit.
Keep both jobs when the versions match. Their names include the group so
each run remains identifiable. When a newer stable Core ships, update only
`ci-current` unless the minimum is also changing.

Core 2026.12.2 and 2026.12.4 [redirect imports of `orjson` to `meteorjson`](https://github.com/home-assistant/core/pull/197772)
but still install `orjson`. The lock audit checks all three distributions,
including `meteorjson-orjson`. The [CI classification](#isolated-ha-findings-in-validation)
describes the only result eligible for a warning.

The canonical validation project is [`ci/pyproject.toml`](ci/pyproject.toml)
and its universal [`ci/uv.lock`](ci/uv.lock). The `ci` group contains the minimum
fixture and tools; `ci-current` contains the matching current fixture and the
same tools. The groups are explicitly mutually exclusive using uv's
[documented conflicts](https://docs.astral.sh/uv/concepts/resolution/#conflicting-dependencies).
Export and install each in a separate environment; do not use `--all-groups`.
The shared `build` group contains preinstalled build tools. HA supplies compatible versions of
pytest, pytest-asyncio, aiohttp, yarl and uv through its dependency graph.
Security constraints retain the certifi, multidict and uv minimums.

Both `pytest-homeassistant` fixtures (2026.12.2 and 2026.12.4) patch
`habluetooth.util.recover_adapter`, which is absent in habluetooth 10.0.1.
The [2026.12.4 fixture](https://github.com/home-assistant/core/blob/2026.12.4/packages/pytest-homeassistant/pyproject.toml)
pins habluetooth 7.2.1 and bluetooth-auto-recovery 1.6.4 directly. The minimum
fixture still needs the CI constraint `habluetooth<10` and retains habluetooth
9.0.0 and bluetooth-auto-recovery 1.7.2 in its export. Dependabot and the
advisory scan cover both selections.
Revisit the constraint when both fixtures use the updated API from
[Home Assistant Core #199287](https://github.com/home-assistant/core/pull/199287).
Before removing it, refresh the lock and verify both complete HA suites.

Dependabot checks both direct and transitive dependencies in `ci/uv.lock`.
It groups weekly version updates under `python-ci` and eligible security
updates separately under `python-ci-security`. The `lockfile-only` strategy
preserves the reviewed HA fixture pins in `ci/pyproject.toml`.
No dependency is excluded. If a fix requires a different HA version, update
the HA and test fixture pins together in a separate review. Review each changed package and verify the
new full audit. The classifier independently checks the protected dependencies,
their incoming edges and the isolation inputs.

Keep the validation manifest and lockfile together in `ci/`. Workflow YAML and
`dependabot.yml` retain their standard locations under `.github/`. The separate
CI project uses this layout as a compatibility workaround for the hosted
PR-creation rejection reported for dependency projects under `.github/` in
[Dependabot issue #15721](https://github.com/dependabot/dependabot-core/issues/15721).
A [comparable uv project](https://github.com/davisbuilds/skilleval/pull/2) produced
a [real Dependabot PR after relocation](https://github.com/davisbuilds/skilleval/pull/3).
The repository-specific workaround was verified after
[PR #59](https://github.com/martins-netizen/ha-meiertobler-smartguard/pull/59):
[hosted uv run 43717927120](https://github.com/martins-netizen/ha-meiertobler-smartguard/actions/runs/43717927120)
received HTTP 204 when creating
[PR #60](https://github.com/martins-netizen/ha-meiertobler-smartguard/pull/60).
That reviewed update was merged with all checks passing. This result does not
identify GitHub's internal rejection rule or establish a general upstream fix.
After future updater-layout changes, require another actual update PR;
repository CI alone cannot prove hosted PR creation. If an update job fails,
use the focused lock-update procedure below through a normal reviewed PR.
Keep alerts and existing permissions intact.

Validate and Release Gate install uv through the full-SHA-pinned official
`setup-uv` action, reading its exact version from the CI lock. They export the
`build` and the selected `ci`/`ci-current` group with `uv export --locked --offline` into runner-temporary
requirements files. Exported requirements include hashes and platform markers.
No second requirements lockfile is committed or independently maintained.

Creating a lock after changing constraints needs registry access for every
supported platform, even on a different host OS. Do not force this resolution
offline. Once the canonical lock is current, CI consumes it offline; regression
tests verify those exports with an empty uv cache.

Both workflows install wheels by default. The source-build exception is
`pyric`, whose pinned version provides a source archive. It must match the
exported SHA-256 hashes. Builds use `--no-build-isolation` and `--no-deps`, so
pip does not automatically fetch additional build tools or dependencies.
The build group is installed first, and `pip check` verifies the final set.
Review the source-build exception whenever the pyric pin changes.

For a focused tool update, use `uv lock --directory ci --upgrade-package
ruff` (or the relevant package). Review the lock diff and run the usual checks;
unrelated versions should stay pinned. Use `uv lock --directory ci --check`
to verify manifest/lock consistency. Do not run `uv sync` from the repository
root: the root project and root `uv.lock` retain integration release metadata.

Run only a reviewed commit in a disposable Linux x86-64 checkout with Docker,
a non-root user and patched Python 3.14.11. The runner exports the committed
tree from `HEAD`. Uncommitted changes are excluded. Check the working tree
before starting. The Docker daemon is a privileged host resource. Never use
this recipe to run untrusted changes on a workstation with credentials.

The runner and the acquisition container need network access to pull the
digest-pinned Python image and fetch hash-pinned files. The source builds
run offline without the original orjson and Pillow wheels. A separate offline
interpreter installs both wheels, verifies the original files and moves the
ImageMath files out of the test fixture. A read-only mount hides the original
orjson package before site initialization. Its distribution metadata remains
visible. Each job runs seven negative controls. Before and after each suite
it checks the mask, package records, import identities and Home Assistant
JSON operations. It also verifies basic Pillow operations and the absence
of ImageMath. The fixture is read-only throughout testing. The test container
has loopback only.

A Python patch change stops both roles until the image, digest and fixtures
are reviewed. Review changes to the archive, tools and isolation scripts
against the tested Git tree independently. Isolation is one prerequisite
for the CI classification. The scanner always reports all active findings and
fails on unknown results. These controls concern only the test environment.

Use the uv version from `ci/uv.lock` to reproduce both roles.

```shell
export UV_OFFLINE=true
python scripts/check_ci_security.py bootstrap
(
  set -eu
  export RUNNER_TEMP="$(mktemp -d)"
  trap 'rm -rf -- "$RUNNER_TEMP"' EXIT
  HA_VERSION=2026.12.2 bash .github/ha-isolation/run.sh ci
  HA_VERSION=2026.12.4 bash .github/ha-isolation/run.sh ci-current
)
```

Both workflows require Python **3.14.10 or a later 3.14 patch** and check for
the latest available patch, including when an older runner cache exists. The
dependency inputs require at least **pip 26.2.2** and **certifi 2026.10.19**.
The current environment and lockfile tooling require **uv 0.13.4**
or newer following the
[Python security guidance for the eMudhra incident](https://discuss.python.org/t/information-for-python-users-regarding-emudhra-emsign-ca-certificate-security-incident/109576).
Both HA environments require uv 0.13.8 and the CI project constrains
multidict to 6.9.1 or newer. The isolated suite runs `python -m pip check`,
`uv pip check` and the installed security baseline before tests. Compatibility jobs enforce `UV_OFFLINE=true` throughout; sockets are
allowed only to the local test server. The separate advisory job queries fixed
PyPI HTTPS metadata for every registry package/version pair, including both
fixtures and all platforms. The scanner fails on any active advisory or
unknown result.
See [the full baseline](docs/CI_SECURITY_BASELINE.md) for scope and review steps.

The test and coverage steps run inside each isolated container.

```shell
UV_OFFLINE=true python -m pytest -q --disable-socket --allow-hosts=127.0.0.1,::1 \
  --cov=custom_components/meiertobler_smartguard \
  --cov-report=term-missing --cov-report=json:coverage.json --cov-fail-under=100
python scripts/check_quality_coverage.py
```

Configuration forms use Home Assistant's probatio schema types. Keep the saved
host suggestion covered when updating the test baseline.

## Inspecting a failed pull request audit

The advisory job logs the normalized report for a failed pull request scan.
Use the job for the exact tested revision and attempt. Read the `PR-AUDIT header`
JSON object, then append the `PR-AUDIT package` records in order as its
`packages` array. Check the count and compare every entry with the locks.
The SHA-256 at `PR-AUDIT sha256` covers the exact scanner output, including
the timestamp, two-space JSON indentation and final newline. It serves only
to check the reconstruction. The classifier compares the complete
report with the current universal lock. Missing, incomplete or oversized
evidence blocks the warning path.

Both HA roles must reject the original orjson files, missing metadata, a
startup hook, a staging mount and a copied native binary. They must also
reject separate copies of Pillow's ImageMath wrapper and native extension.
Verify that basic Pillow operations work and ImageMath remains unavailable
before and after each suite. The audit still counts every advisory ID.

## Isolated HA findings in validation

The scanner returns failure on every active finding. Regular Validate runs
can classify one exact report as a visible CI warning. It contains nine IDs
for five findings in the HA test environment.

- orjson 3.13.0 has PYSEC-2026-4403 through PYSEC-2026-4406 and their four
  corresponding GitHub aliases, as listed in `scripts/check_isolation_review.py`.
- Pillow 13.0.0 has [GHSA-rr9w-vmjp-9cg9](https://github.com/python-pillow/Pillow/security/advisories/GHSA-rr9w-vmjp-9cg9)
  in ImageMath.

Both isolated HA suites must pass for the same tree, run and attempt. Each
receipt must precede the audit and be less than 24 hours old. The classifier
checks the isolation inputs, HA pins, protected dependency paths, integration
imports and requirements. It compares every audited package with the lock.
Any additional, missing, withdrawn or unknown finding, new integration use
or missing evidence blocks this path. An unrelated package update still
requires a complete matching scan. Reassess the policy when HA changes.

Only in-repository owner or Dependabot pull requests targeting `main` and
the corresponding verified squash pushes to `main` qualify. For a push,
GitHub must associate exactly one merged pull request with the commit. Its
base must match the parent, and the reviewed source and merged trees must
match. Unavailable metadata blocks classification. Commit comments cannot
authorize an exception. A warning gives no permission to merge or publish.

Scheduled and manual checks, the daily dependency audit and the tagged
Release Gate require a clean scan. Review the exact release commit separately
before tagging. An unresolved finding stops release preparation.

## Release candidates

Release metadata must use the same stable version in `manifest.json` and
`pyproject.toml`. A release candidate is created only from an annotated
`vMAJOR.MINOR.PATCH` tag whose commit is part of `main`.

Before tagging, run `python3 scripts/check_release_ha.py` on the selected
commit and follow the [release checklist](docs/RELEASE_CHECKLIST.md). Pushing
the tag runs the read-only Release Gate. After both test suites and the
advisory job succeed, the Gate checks the official Core release again. A stale pin or an
unavailable or invalid response stops packaging. A successful run uploads a
deterministic ZIP and SHA-256 checksum. Publication requires separate review.

Release artifacts may only be written inside the repository's `dist` directory.
Relative `--output-directory` paths are interpreted from the repository root,
regardless of the working directory. Paths and directory symlinks that escape
`dist` are rejected before any output is created. Existing artifact symlinks
are replaced without writing to their targets.
