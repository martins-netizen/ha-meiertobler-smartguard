# Release notes: 0.8.0

Status: published release

SmartGuard 0.8.0 was [published on 2026-11-15 at 18:28:49 UTC](https://github.com/martins-netizen/ha-meiertobler-smartguard/releases/tag/v0.8.0).

## Changes since 0.7.2

- Add the response-only
  `meiertobler_smartguard.get_write_capabilities` action. Automations can find
  the enabled HK60 operating-mode select for one configured gateway, its
  internal options and current availability. Renamed entity IDs are respected.
  See the [response contract and YAML example](AUTOMATION_EXAMPLES.md#discover-write-capabilities).
- Require Home Assistant Core **2026.11.0 or newer**. Previously supported Core
  versions shipped dependency versions with known vulnerabilities. Upgrade
  Core before installing 0.8.0; keeping 0.7.2 does not repair Core dependencies.
- Maintain validation dependencies in one native universal uv project under
  `ci/`, with hash-checked installation and the reviewed HA fixture binding.
  The relocation from `.github/` was followed by a real Dependabot update PR;
  the internal GitHub rejection rule remains unknown. Include the reviewed
  mypy 2.4.1, pip 26.3, Ruff 0.17.4 and ast-serialize 0.13.1 lock updates.
- Require both full HA 2026.11.0/2026.11.1 suites, 100% statement and branch
  coverage for every integration module, CodeQL and a fail-closed advisory
  audit of the full universal lock. The same advisory audit runs daily.
  Existing strict MyPy, Ruff, SonarCloud, Hassfest and HACS checks remain.
- Separately require **multidict 6.9.1 or newer** in CI and the Release Gate for
  CVE-2026-104874. This is a validation-environment constraint; the integration
  does not install or override Home Assistant's runtime dependencies.

Version 0.8.0 identifies the additive catalogue and the raised Core minimum.
The already published 0.7.2 source, tag and assets remain unchanged.

## Architecture and security scope

The catalogue reads Home Assistant's local entity registry and state; calling
it causes no gateway HTTP request or write. User calls require read access to
the returned select and a loaded, explicitly selected SmartGuard entry.
An absent or disabled select returns an empty parameter mapping; an unavailable
select is described with `available: false`.

The response describes the existing HK60 mode control only. It is not a raw
gateway parameter browser or permission to invoke a returned action. Mode
changes still use `select.select_option`, its control permission, allowlisted
options and immediate gateway readback. The separately confirmed holiday
editor retains its source, identity, expiry and readback checks. No arbitrary
datapoint writes, new heater controls or editable temperature setpoints are
introduced.

The gateway's unauthenticated local HTTP API still requires a trusted,
restricted network. This version does not add gateway authentication or TLS.
The [security policy](../SECURITY.md) and existing network restriction apply.

## Compatibility and update

- SmartGuard 2.0, device type `1001`; HK60 enabled for its entities.
- Core **2026.11.0 or newer**. SmartGuard 0.7.2 remains compatible with Core
  2026.9/2026.10, as historical compatibility rather than a security-update
  recommendation. Complete suites use matching HA 2026.11.0 and 2026.11.1 fixtures in separate environments.
- Up to **45 entities** and **44 coordinated GETs** per 60-second refresh;
  the local catalogue adds neither an entity nor an additional gateway poll.
- To update to 0.8.0, use the existing Marketplace entry and restart HA. Keep
  the existing config entry, IDs, names, saved activation and automations.
  No config-entry migration or entity recreation is required from 0.7.2.
- Existing automations do not need the catalogue. Add its response action
  explicitly where discovery is useful; only a separate chosen control action
  can change a mode. Blueprints are imported separately and are not replaced
  by this integration update.

Private calendars, dashboards, presence simulation and adaptive preheating
remain separate HA configuration. Physical holiday operation and automatic
gateway discovery remain open field checks.

## Source validation and publication

Preparation started from reviewed main
`39a0af1a7b2960f383067f73e324246117b86867`, including merged PRs #56–#60.
Relative to that source, the integration change is the manifest version.
The release includes the capability implementation from PR #56. Root
release metadata and version assertions advanced together. The CI change added
an explicitly exclusive current-fixture group to the native universal lock,
strengthened coverage to 100% for all modules, and made CodeQL and complete
advisory results required through Quality. The advisory audit also runs daily.

Repository and release validation, dependency consistency, Ruff and strict
MyPy passed. Both suites passed on HA 2026.11.0 and 2026.11.1 with full statement
and branch coverage. [PR #61](https://github.com/martins-netizen/ha-meiertobler-smartguard/pull/61)
passed all nine hosted checks on the reviewed head. The
[merged-source validation](https://github.com/martins-netizen/ha-meiertobler-smartguard/actions/runs/43742930107)
also passed. Only CodeQL receives security-result upload permission. The
protected Quality check requires both test environments, CodeQL and the
advisory job. A failure, skip, cancellation or unknown advisory result blocks
it. See the
[engineering/security baseline](CI_SECURITY_BASELINE.md) for the dated results.

The annotated `v0.8.0` tag points to
[`02bf2a6`](https://github.com/martins-netizen/ha-meiertobler-smartguard/commit/02bf2a6b1dceca01d4d4c99ae1080cadb9b93a77).
The [tagged Release Gate](https://github.com/martins-netizen/ha-meiertobler-smartguard/actions/runs/43745963444)
passed and built the deterministic ZIP and its checksum. Both published files
were downloaded and verified after publication. All 23 integration files in
the 51,103-byte ZIP matched the tagged source byte for byte.

The SHA-256 `f7678cf2135c7fb4a25297c0125b65b4789bb27958896c472e12e22f30d69eb3`
identifies `meiertobler_smartguard-0.8.0.zip`.
