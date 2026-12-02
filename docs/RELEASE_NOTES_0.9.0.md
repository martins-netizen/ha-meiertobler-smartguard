# Release notes: 0.9.0

Status: published release

[SmartGuard 0.9.0](https://github.com/martins-netizen/ha-meiertobler-smartguard/releases/tag/v0.9.0)
was published on 2026-12-02. The annotated `v0.9.0` tag points to the source
verified by the Release Gate.

## Changes since 0.8.0

- After you enter the gateway address, setup checks HK50, HK60 and HK70 for an
  enabled circuit with a valid operating status. Confirm the one circuit found,
  choose among several, or check SmartGuard and retry the address if none are
  detected. Standby is a valid status. Setup verifies the gateway identity and
  chosen circuit again before saving.
- Initially, HK50 and HK70 provide read-only readings for flow temperature,
  operating status, selected and effective mode, and season. If field testing
  confirms reliable operation, we may evaluate adding write support in a
  future release. HK60 supports operating-mode control, advanced readings and
  holiday editing. For an HK50 or HK70 entry, the control discovery action
  returns an empty parameter mapping.
- The night-heating blueprint keeps its four step numbers visible and explains
  how to create its two dedicated helpers. Its saved inputs and automation
  behavior are unchanged.
- Correct the Home Assistant navigation for actions and update the validation
  tool pins, including Ruff and CodeQL Action.

## Compatibility and upgrade

Home Assistant Core **2026.11.0 or newer** and SmartGuard 2.0 device type
`1001` are required. Update your existing integration through Marketplace or
HACS and restart Home Assistant. Entries without an explicit circuit selection continue
to use HK60 with their registered entity IDs and settings. Existing HK60
automations can keep their references.

Use **Reconfigure** to select another circuit on the same gateway. Review
circuit-specific dashboard and automation references if you switch. See the
[installation guide](INSTALLATION.md#choose-a-heating-or-cooling-circuit).

## Validation and publication

The [tagged Release Gate](https://github.com/martins-netizen/ha-meiertobler-smartguard/actions/runs/46949455347)
passed on `07c0303` with HA Core 2026.11.0 and 2026.11.1. All 23 files in the
ZIP were compared with the tagged source. Both public downloads matched the
files from the Release Gate byte for byte.
ZIP SHA-256 `b4b0058992dfdd6aa49783ede48863006ccef5e4d994d39456eb981a3e5e6e11`.
A [separate Validate run](https://github.com/martins-netizen/ha-meiertobler-smartguard/actions/runs/46947395705)
passed on HA Core 2026.11.3 using the same integration code.
The [Validate run on 2026.12.0](https://github.com/martins-netizen/ha-meiertobler-smartguard/actions/runs/46954012278)
also passed against the same integration files.

The automated tests cover HK50 and HK70. Field confirmation remains open.
[Issue #68](https://github.com/martins-netizen/ha-meiertobler-smartguard/issues/68)
tracks feedback from an HK50 installation.
