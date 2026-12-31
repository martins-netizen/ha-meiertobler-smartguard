# Technical reference and development

[Back to the overview](../README.md)

## Core readings

| Sensor | API datapoint |
| --- | --- |
| Source inlet temperature | `101001` |
| Condenser inlet temperature | `101008` |
| Condenser outlet temperature | `101009` |
| Circuit flow temperature | `1001` |
| Circuit operating status | `5003` |
| Circuit selected operating mode | `5004` |
| Circuit effective operating mode | `5005` |
| Circuit season status | `5009` |

From **0.9.0**, the five circuit readings come from the selected HK50 (`1/1`),
HK60 (`1/2`) or HK70 (`1/3`) slot. Existing entries default to HK60.
See [circuit selection](INSTALLATION.md#choose-a-heating-or-cooling-circuit).

See [additional measurements](ADDITIONAL_MEASUREMENTS.md) for optional modules,
paths, types, units and availability behavior.

See [additional operating readings](OPERATING_READINGS.md) for the 0.5.0
room targets, outdoor temperature, Smart Grid status, fault inputs and buffer
heat request, including their separate availability and read-only semantics.

The **0.6.0** [HK60 flow target and limits](HK60_FLOW_AND_LIMITS.md) add the
current flow target and nine controller parameters as optional sensors.
Configured circuit/storage labels provide readable display names and diagnostic
metadata while existing entity IDs and personal names remain intact.

The [0.7.0 release](RELEASE_NOTES_0.7.0.md) added four read-only heating-curve
diagnostics and two holiday timestamps, with shorter HK60 measurement names.
With HK60 selected and all optional readings available, a complete
[0.9.0](RELEASE_NOTES_0.9.0.md) refresh covers **45 entities and 44 GETs**.

Version **0.10.0** adds five optional [HK60 flow settings](HK60_FLOW_AND_LIMITS.md),
the [manual heating-buffer heater diagnostic](ADDITIONAL_MEASUREMENTS.md#manual-heating-buffer-heater-setting)
and the [heat-pump profile ID](OPERATING_READINGS.md#heat-pump-subsystem-identification).
With HK60 selected, the maximum rises to **52 entities and 51 GETs** per
refresh. HK50 and HK70 refreshes add two GETs for the shared diagnostics.

The [0.7.1 release](RELEASE_NOTES_0.7.1.md) fixes holiday date prefilling without
changing this entity set or polling. From 0.7.2, the two heater operating-hour
counters default to disabled for new registry entries. Existing registry choices
are retained, and disabling an entity does not stop its coordinated read.
Use [GitHub Releases](https://github.com/martins-netizen/ha-meiertobler-smartguard/releases/latest)
for publication status, separately from the [0.8.0 preparation record](RELEASE_NOTES_0.8.0.md).

From **0.8.0**, the response-only
`meiertobler_smartguard.get_write_capabilities` action describes the enabled
HK60 mode select for one loaded config entry. It reads HA's entity registry
and state without gateway I/O, respects entity renaming and checks read access
for user calls. It neither enumerates raw datapoints nor expands write access.
The separate select action still checks control permission and write readback.
See the [response contract](AUTOMATION_EXAMPLES.md#discover-write-capabilities).

## HK60 writes

The allowlisted options are `auto`, `normal`, `reduced`, `frost_protection`,
`heating` and `cooling`. Home Assistant translates these stable internal values
for display. Each changed option is written to datapoint `5004`, read back
immediately and followed by a coordinated refresh. A successful HTTP response
alone does not confirm a write, and state is not changed optimistically.

The release also offers a guided [whole-period holiday editor](HOLIDAY_MODE_PLAN.md).
It writes only observed start/end points after explicit confirmation and fresh
source checks, then reads the complete period back. There is no atomic gateway
transaction; the exact intermediate period is shown before confirmation.
Physical holiday behavior remains unverified. No generic write service or
editable temperature entity bypasses the flow. Gateway requests refuse redirects.

## Poll timing and availability

The development version gives each serial poll **30 seconds in total**.
The 60-second coordinator interval and 10-second individual request timeout
are unchanged. The eight core reads always come first. If they cannot
finish, the update fails. If the budget runs out later, the coordinator
receives the core set and completed optional values. Missing readings
become unavailable at that update. The next poll starts its optional reads
with the next module, and the interrupted module resumes with the next
point after a fresh configuration check. These cursors prevent a single
slow endpoint from permanently blocking the rest. There is no extra retry
or parallel traffic. Cancellation during unload still propagates.

Only the heat pump profile ID can be reused. A fresh, enabled controller
configuration and the same serial number are required on every poll.
The previous sample must be less than 270 seconds old to leave the full
poll budget within five minutes at handoff. A missed or invalid reading or
a disabled module clears this cache. All other readings, including fault
flags, holiday dates and modes, require a response in the current poll.

### Timing comparison

Synthetic elapsed seconds from the first request to coordinator handoff,
shown as median / 95th percentile / maximum. Each row uses 100 consecutive
HK60 cycles with all modules enabled. GET latency increases from 25 to
124 ms in 1 ms steps, with 60 seconds between cycles. The percentile uses
the 95th ordered result. The simulator advances an event loop clock, with
no live network traffic.

| Simulated requests | Previous seconds | Bounded seconds | GETs per bounded poll |
| --- | --- | --- | --- |
| Normal | 3.800 / 6.069 / 6.324 | 3.750 / 5.950 / 6.200 | 50–51 |
| Extra 1.5 s per optional GET including module checks | 68.300 / 70.569 / 70.824 | 30 / 30 / 30 | 26–28 |
| All module checks time out at 10 s | 60.596 / 60.952 / 60.992 | 30 / 30 / 30 | 11 |

The 30-second limit leaves half the nominal interval for scheduling
and recovery. In the simulated runs it accommodates all normal cycles
and caps both slow scenarios. Actual event loop scheduling and request
cancellation can add overhead. These results do not establish timing
on a physical gateway.

## Diagnostics

`budget_exhausted` identifies a poll stopped by the shared deadline.
The interrupted request counts as a failure in its group. Unstarted
requests are excluded. `profile_age_seconds` reports the profile's age
at handoff, or null when no profile was available.

Under `coordinator.last_poll`, the most recent cycle reports GET counts,
failures and elapsed seconds separately for `core`, `modules` (configuration)
and `optional` (datapoints). A failed validation or interrupted request
counts as a failure. A disabled module is a successful configuration read.
Setup identity and version checks, interactive reads and writes are excluded.

`duration_seconds` measures the cycle. `oldest_core_age_seconds` measures
elapsed time from the first successful core response to handing the snapshot
to the coordinator. It is null when the core set could not be supplied.
These monotonic durations do not establish sensor sampling times at the
gateway or frontend display latency. Each cycle replaces the previous
measurement in memory. No additional GET or history store is needed.

From **0.10.0**, one optional GET to `/api/v1/system/device/versions` reads the
gateway versions at setup and reload. Home Assistant shows valid firmware and
hardware versions in the standard SmartGuard device information. Downloaded
diagnostics include the parameter version alongside the reported firmware
and hardware versions. The three version fields contain `null` for missing
or invalid values. The integration only sends valid firmware and hardware
values to the Home Assistant device registry. A failed version lookup leaves
the other readings available.

Downloaded diagnostics use the coordinator's existing in-memory values; they
trigger no additional gateway request. Host, global device ID and serial number
are redacted, together with free-text module labels and exact holiday times.
The integration stores no SmartGuard credentials and has no
external Python runtime dependency. The local HTTP REST endpoint has no
authentication, even when the gateway UI has a password.

## Release and HACS layout

HACS installs the integration from the selected tagged source tree. The
separately attached deterministic ZIP is for manual installation. The annotated
tag must match the manifest, project and lock-file root version and belong to
`main`. The read-only Release Gate validates and builds but never publishes.
Tags and assets are not moved or silently replaced after publication.

Keep the README useful across the tag/publication boundary: link to Releases
for availability instead of embedding temporary candidate/publication claims.
Candidate status belongs in versioned release notes and the release checklist.
The Marketplace reads documentation at the installed version, as explained in
the [installation guide](INSTALLATION.md#documentation-in-the-marketplace).
The image in the README is an illustrative overview using the existing community
icon, not a screenshot or a manufacturer product image. Its SVG source and PNG
export are in `docs/images`; absolute public image URLs work in the HACS view.

## Development checks

Use Python 3.14.10 or a later 3.14 patch and the pinned, hash-checked CI dependencies
described in [CONTRIBUTING.md](../CONTRIBUTING.md#ci-dependency-updates).

The `ci` group tests the advertised minimum, **HA 2026.12.2**. The `ci-current`
group pins **HA 2026.12.4** and its matching `pytest-homeassistant`
fixture. Validate and Release Gate each export two separate, mutually exclusive
environments with hashes from `ci/uv.lock`. Before building the ZIP, Release
Gate compares `ci-current` with the latest published stable Core release.
The build stops if the versions differ or the release cannot be verified.
Routine dependency updates respect the reviewed pins. See the
[contribution guide](../CONTRIBUTING.md#ci-dependency-updates) for the update
procedure and hash-checked installation.

The CI manifest and universal lock live together outside `.github/`; workflows
and their dependency-cache inputs point to that same `ci/` project. The
[hosted-updater acceptance check](../CONTRIBUTING.md#ci-dependency-updates)
requires an actual Dependabot update PR after merge, separately from these
repository checks.

Use a virtual environment with the pinned build tools and hash-checked install
flags from the contribution guide. The protected Quality check requires
dependency consistency, repository validation, Ruff, strict MyPy, both complete
test suites, CodeQL and the [full dependency audit](CI_SECURITY_BASELINE.md).
Run the checks from the repository root in each isolated environment.

```bash
python3 -m pip check
python3 scripts/validate.py
python3 scripts/release.py check
python3 scripts/release.py verify-tag --tag v0.10.0
python3 scripts/release.py build --output-directory dist
python3 -m ruff check .
python3 -m mypy \
  custom_components/meiertobler_smartguard \
  scripts/release.py \
  scripts/check_ci_security.py \
  scripts/check_release_ha.py \
  scripts/check_quality_coverage.py \
  tests/test_release.py
UV_OFFLINE=true python3 -m pytest -q \
  --disable-socket --allow-hosts=127.0.0.1,::1 \
  --cov=custom_components/meiertobler_smartguard \
  --cov-report=term-missing --cov-report=json:coverage.json \
  --cov-fail-under=100
python3 scripts/check_quality_coverage.py
```

Run the complete suite for release-status changes, including release-note tests.
The `verify-tag` command above checks the tag name against the working-tree
version only. The tagged Release Gate separately verifies the annotated tag,
exact commit and `main` ancestry. Building the development tree with unchanged
version metadata does not reproduce or publish an existing release. Use each
published release's own integrity record and assets for its download.
Synthetic candidate cases use fixed text independently of the current release
notes. CI requires **100% statement and branch coverage for every integration
module**, including newly added Python modules. No module/error-branch exclusion
is added. See the [security baseline](CI_SECURITY_BASELINE.md) for the daily
advisory audit and separate hosted/settings evidence. The suite
covers setup, unload/reload, config flow, coordinator, API/write verification,
entity formatting, optional readings and redacted diagnostics. Blueprint tests
also exercise the HA GitHub importer with mocked HTTP, time/state triggers,
helper restoration and simulated mode writes. Real UI import and production
replacement remain separate, unclaimed checks. See the
[blueprint and quality evidence review](QUALITY_REVIEW.md).
