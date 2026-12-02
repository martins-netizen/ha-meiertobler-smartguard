# Release notes: 0.9.0

Status: release candidate

Prepared on 2026-12-02 and not yet published. After review and merge, the
annotated `v0.9.0` tag identifies the source for the Release Gate. Check
[GitHub Releases](https://github.com/martins-netizen/ha-meiertobler-smartguard/releases/latest)
for current availability.

## Changes since 0.8.0

- After you enter the gateway address, setup checks HK50, HK60 and HK70 for an
  enabled circuit with a valid operating status. Confirm the one circuit found,
  choose among several, or check SmartGuard and retry the address if none are
  detected. Standby is a valid status. Setup verifies the gateway identity and
  chosen circuit again before saving.
- HK50 and HK70 offer read-only flow temperature, operating status, selected
  and effective mode, and season sensors. HK60 retains its operating mode
  control, advanced readings and holiday editor. For an HK50 or HK70 entry,
  the control discovery action returns an empty parameter mapping.
- The night-heating blueprint keeps its four step numbers visible and explains
  how to create its two dedicated helpers. Its saved inputs and automation
  behavior are unchanged.
- Correct the Home Assistant navigation for actions and update the validation
  tool pins, including Ruff and CodeQL Action.

## Compatibility and upgrade

Home Assistant Core **2026.11.0 or newer** and SmartGuard 2.0 device type
`1001` are required. Once published, update the existing Marketplace entry and
restart Home Assistant. Entries without an explicit circuit selection continue
to use HK60 with their registered entity IDs and settings. Existing HK60
automations can keep their references.

Use **Reconfigure** to select another circuit on the same gateway. Review
circuit-specific dashboard and automation references if you switch. See the
[installation guide](INSTALLATION.md#choose-a-heating-or-cooling-circuit).

## Validation and publication

The feature baseline is [main `23629eeb`](https://github.com/martins-netizen/ha-meiertobler-smartguard/commit/23629eeb6cd5dd33903d2dbde7d51c44d3606591),
which includes the [circuit discovery change](https://github.com/martins-netizen/ha-meiertobler-smartguard/pull/69).
Its [hosted CI run](https://github.com/martins-netizen/ha-meiertobler-smartguard/actions/runs/46930133826)
passed both Home Assistant suites, CodeQL, the dependency audit, Quality,
Hassfest and HACS. SonarCloud also passed for that commit. These checks cover
the feature baseline. The release candidate still requires its own review,
hosted checks and tagged Release Gate. Live HK50 and HK70 hardware validation
remains open.

Before publication, verify the deterministic ZIP and its checksum against the
tagged source. Publication is a separate owner decision. See the
[release checklist](RELEASE_CHECKLIST.md).
