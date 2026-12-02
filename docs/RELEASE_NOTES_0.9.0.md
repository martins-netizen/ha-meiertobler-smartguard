# Release notes: 0.9.0

Status: release candidate

Prepared on 2026-12-02 and not yet published. The annotated `v0.9.0` tag
points to the reviewed source and has passed the Release Gate. Check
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

The [tagged Release Gate](https://github.com/martins-netizen/ha-meiertobler-smartguard/actions/runs/46949455347)
passed on `07c0303` with HA Core 2026.11.0 and 2026.11.1. All 23 files in the
ZIP and its SHA-256 checksum were verified against the tagged source.
The ZIP SHA-256 is `b4b0058992dfdd6aa49783ede48863006ccef5e4d994d39456eb981a3e5e6e11`.
A [separate Validate run](https://github.com/martins-netizen/ha-meiertobler-smartguard/actions/runs/46947395705)
passed on HA Core 2026.11.3 using the same integration code.
A later local run also passed the full suite with HA Core 2026.12.0 and
its matching official test fixture against the same integration files.

The automated tests cover HK50 and HK70. Confirmation on a real HK50 or HK70
installation is still open. Publication requires a separate decision. See the
[release checklist](RELEASE_CHECKLIST.md).
