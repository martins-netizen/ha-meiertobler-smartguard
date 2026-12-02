# Release notes: 0.7.2

Status: published release

SmartGuard 0.7.2 was [published on 2026-11-08 at 21:56:02 UTC](https://github.com/martins-netizen/ha-meiertobler-smartguard/releases/tag/v0.7.2).

## Changes since 0.7.1

- Ship a README that stays accurate across publication. Marketplace reads the
  README at the installed version or commit; a documentation-only merge on
  `main` cannot replace the old file inside the immutable 0.7.1 tag. This
  version removes temporary candidate/latest-version claims from the overview.
- Default the two diagnostic heater operating-hour counters to disabled only
  when first registered, as reviewed in PR #53. Existing enabled/disabled
  choices, IDs and names are retained. Optional reading and polling continue.
- Include the complete current/minimum HA test matrix from PR #52 and the
  refreshed user/developer guides from PR #54. Both complete suites must pass
  the protected Quality check.

## Compatibility and update

- Minimum HA remains **2026.9.0**; CI covers **2026.11.0** and **2026.9.0**.
- Up to 45 supported entities and 44 coordinated GETs per 60-second refresh.
- To update to 0.7.2, use the existing Marketplace/HACS entry and restart
  Home Assistant. Keep the existing config entry and registered entity IDs.
- Publication alone does not update the files or README of an installation
  that still reports 0.7.1. Check the installed version and the Marketplace
  README separately after updating.
- The counter default does not change an existing registry entry. No heater
  control, temperature-setpoint control, iDM dependency or adaptive preheating
  is added. Existing mode and confirmed holiday writes retain their guards.

Physical holiday effect remains separate from successful stored-date readback.
Private calendars, dashboards and presence simulation remain outside this
integration. Existing field acceptance is retained for its unchanged scope.

## Source validation and publication

Preparation started from reviewed main
`6579b0c6a08f5b5739569e67f2cbd90e67812e95`. Only the manifest version changes
inside the integration relative to that commit. Release metadata and version
assertions advanced together.

[PR #55](https://github.com/martins-netizen/ha-meiertobler-smartguard/pull/55)
passed both HA suites and the repository, release, lint, typing and hosted
integration checks. The [merged-source validation](https://github.com/martins-netizen/ha-meiertobler-smartguard/actions/runs/42495741160)
also passed.

The annotated `v0.7.2` tag points to
[`314ab60`](https://github.com/martins-netizen/ha-meiertobler-smartguard/commit/314ab60e474cbaba99f82442f858ae205619d778).
The [tagged Release Gate](https://github.com/martins-netizen/ha-meiertobler-smartguard/actions/runs/42527517556)
passed and built the deterministic ZIP and its checksum. Both published files
were downloaded and verified after publication. All 21 integration files in
the 48,843-byte ZIP matched the tagged source byte for byte.

The SHA-256 `bd326d61c28aa448e8af2ab3184d03b675871d8af075e78da1b68894289d3e70`
identifies `meiertobler_smartguard-0.7.2.zip`.
