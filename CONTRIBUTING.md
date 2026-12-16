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
[`pytest-homeassistant`](https://github.com/home-assistant/core/tree/2026.12.2/packages/pytest-homeassistant)
package. Keep the minimum fixture at the version advertised in `hacs.json`.
Pin `ci-current` to the latest stable [Home Assistant Core release](https://github.com/home-assistant/core/releases/latest)
and use its matching `pytest-homeassistant` version. Update the pin in
`ci/pyproject.toml`, refresh `ci/uv.lock` with `uv lock --directory ci`, and
update both workflow matrices in the same reviewed pull request. Run the full
Validate workflow on the release candidate. The protected **Quality** check
requires both complete suites, CodeQL and the full dependency advisory audit.
Keep both jobs when the versions match. Their names include the group so
each run remains identifiable. When a newer stable Core ships, update only
`ci-current` unless the minimum is also changing.

Core 2026.12.2 [redirects imports of `orjson` to `meteorjson`](https://github.com/home-assistant/core/pull/197772)
but still installs `orjson`. The lock audit checks all three distributions,
including `meteorjson-orjson`. An active advisory still blocks Quality.

The canonical validation project is [`ci/pyproject.toml`](ci/pyproject.toml)
and its universal [`ci/uv.lock`](ci/uv.lock). The `ci` group contains the minimum
fixture and tools; `ci-current` contains the matching current fixture and the
same tools. The groups are explicitly mutually exclusive using uv's
[documented conflicts](https://docs.astral.sh/uv/concepts/resolution/#conflicting-dependencies).
Export and install each in a separate environment; do not use `--all-groups`.
The shared `build` group contains preinstalled build tools. HA supplies compatible versions of
pytest, pytest-asyncio, aiohttp, yarl and uv through its dependency graph.
Security constraints retain the certifi, multidict and uv minimums.

Dependabot uses native uv lockfile updates with `versioning-strategy:
lockfile-only`. Weekly update PRs stay inside the reviewed manifest constraints;
the exact HA fixture pins therefore change only with a coordinated baseline
review. Alerts remain enabled and no dependency is ignored. A security fix that
requires relaxing an HA pin needs a reviewed HA/fixture baseline change; this
policy cannot make an incompatible version safe to install.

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
run offline without the original orjson wheel. A separate offline interpreter
installs that wheel and checks its native file. Before the test interpreter
initializes site packages, a read-only empty mount hides the original package.
Its distribution metadata stays visible. Each job exercises five negative
controls and verifies the mask, package records, import identity and Home
Assistant JSON round trip before and after the suite. The fixture is read-only
throughout testing. The test container has loopback only.

A Python patch change stops both roles until the image, digest and fixtures
are reviewed. Review changes to the archive, tools and isolation scripts
against the tested Git tree independently. A passing isolation check grants
no advisory exception. The full audit still blocks on active or unknown
results. This mechanism is confined to the test fixture.

Use the uv version from `ci/uv.lock` to reproduce both roles.

```shell
export UV_OFFLINE=true HA_VERSION=2026.12.2
python scripts/check_ci_security.py bootstrap
(
  set -eu
  export RUNNER_TEMP="$(mktemp -d)"
  trap 'rm -rf -- "$RUNNER_TEMP"' EXIT
  bash .github/ha-isolation/run.sh ci
  bash .github/ha-isolation/run.sh ci-current
)
```

Both workflows require Python **3.14.10 or a later 3.14 patch** and check for
the latest available patch, including when an older runner cache exists. The
dependency inputs require at least **pip 26.2.2** and **certifi 2026.10.19**.
The current environment and lockfile tooling require **uv 0.13.4**
or newer following the
[Python security guidance for the eMudhra incident](https://discuss.python.org/t/information-for-python-users-regarding-emudhra-emsign-ca-certificate-security-incident/109576).
The HA 2026.12.2 environment requires uv 0.13.8 and the CI project constrains
multidict to 6.9.1 or newer. The isolated suite runs `python -m pip check`,
`uv pip check` and the installed security baseline before tests. Compatibility jobs enforce `UV_OFFLINE=true` throughout; sockets are
allowed only to the local test server. The separate advisory job queries fixed
PyPI HTTPS metadata for every registry package/version pair, including both
fixtures and all platforms. Any active advisory or unknown result fails Quality.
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

## Release candidates

Release metadata must use the same stable version in `manifest.json` and
`pyproject.toml`. A release candidate is created only from an annotated
`vMAJOR.MINOR.PATCH` tag whose commit is part of `main`.

Before tagging, run `python3 scripts/check_release_ha.py` on the selected
commit and follow the [release checklist](docs/RELEASE_CHECKLIST.md). Pushing
the tag runs the read-only Release Gate. After both test suites and the audit
succeed, the Gate checks the official Core release again. A stale pin or an
unavailable or invalid response stops packaging. A successful run uploads a
deterministic ZIP and SHA-256 checksum. Publication requires separate review.

Release artifacts may only be written inside the repository's `dist` directory.
Relative `--output-directory` paths are interpreted from the repository root,
regardless of the working directory. Paths and directory symlinks that escape
`dist` are rejected before any output is created. Existing artifact symlinks
are replaced without writing to their targets.
