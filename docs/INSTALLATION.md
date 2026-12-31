# Installation, updates and recovery

[Back to the overview](../README.md)

The next SmartGuard release and the blueprint on `main` require
**Home Assistant Core 2026.12.2 or newer**. Update Core first to get the
[JSON security fix](https://www.home-assistant.io/blog/2026/12/11/critical-security-update-in-home-assistant-2026-12-2/).
The table lists the original requirements of earlier releases for reference.

| SmartGuard version | Compatible HA Core | Circuit setup |
| --- | --- | --- |
| Next release (unreleased) | 2026.12.2 or newer | Choose HK50, HK60 or HK70 if detected |
| 0.10.0 and 0.9.0 | 2026.11.0 or newer | Choose HK50, HK60 or HK70 if detected |
| 0.8.0 | 2026.11.0 or newer | HK60 setup |
| 0.7.2 | 2026.9.0 or newer | HK60 setup |

[0.7.2](https://github.com/martins-netizen/ha-meiertobler-smartguard/releases/tag/v0.7.2)
remains the compatible historical release for HA 2026.9/2026.10. Compatibility
with those versions is not a recommendation to postpone Core security updates.
Check [GitHub Releases](https://github.com/martins-netizen/ha-meiertobler-smartguard/releases/latest)
for the version available to install. See the release notes for
[0.10.0](RELEASE_NOTES_0.10.0.md), [0.9.0](RELEASE_NOTES_0.9.0.md) and
[0.8.0](RELEASE_NOTES_0.8.0.md).

<a id="install-with-hacs"></a>

## Install with Marketplace (HA 2026.11+)

1. Open **Settings → Marketplace** and search for **Meier Tobler SmartGuard**.
   Choose **martins-netizen/ha-meiertobler-smartguard** and select **Install**.
2. After installation, continue with [first setup](#connect-your-gateway).

This project is in the default catalogue. Catalogue installs and updates do not
require GitHub authentication. HA 2026.11 automatically migrates existing HACS
repositories; do not reinstall HACS or recreate configured entries. See the
[official Marketplace guide](https://www.home-assistant.io/integrations/marketplace/).

## Connect your gateway

If Marketplace opens setup, use the **Connect to SmartGuard** form. To open it
later, go to **Settings → Devices & services → Integrations → Add integration** and choose
**Meier Tobler SmartGuard**. If installation raises a restart notice, restart
Home Assistant first.

In **Host or IP address**, enter the gateway's hostname or IP address. Enter
only the address, without `http://`, a port, a path or credentials. Keep the
gateway on a trusted local network. From **0.9.0**, select **Find circuits**.
Earlier versions use HK60 and finish setup without a circuit choice.

## Read-only entry

On the development branch, select **Read only** on the address screen during
setup or under **Reconfigure**. Keep the address and circuit unchanged to
adjust only this setting. Complete circuit confirmation to save. Cancelling
leaves the old setting in place. Existing entries keep their current access
until you change it.

Check your automations first. Finish any active mode or holiday change and
check the actual schedule before switching. An already submitted request
cannot be recalled. In read-only mode, the HK60 sensors remain available,
the mode select is not loaded, and the holiday editor stops before editing.
The write catalogue returns an empty parameters object. Scheduled returns to
Auto that rely on the select will no longer work. To restore the controls,
clear the setting, confirm the same circuit and check the select and schedule
before enabling automations again.

The restriction applies only to writes issued by this entry. The gateway's
HTTP API remains reachable by other permitted clients. Keep the network
restricted and review access from other devices on the same network.

## Choose a heating or cooling circuit

A circuit supplies one part of your heating or cooling system. Home Assistant
shows the names configured in SmartGuard.

From **0.9.0**, each SmartGuard entry uses one circuit. Home Assistant looks
for enabled HK50, HK60 and HK70 circuits with a readable operating status.
Standby counts as a valid status.

| Circuits found | What to do |
| --- | --- |
| One | Check the circuit shown and select **Use this circuit**. |
| Several | Pick one under **Heating or cooling circuit** (e.g. **HK60: Floor heating** or **HK50: Radiators**) and select **Use selected circuit**. |
| None | Check that the circuit is enabled in SmartGuard, then select **Find circuits** again in Home Assistant. |

HK50 and HK70 provide read-only sensors. HK60 also offers operating-mode
control and the holiday editor.

## Change the gateway address or circuit

These steps apply from **0.9.0**. Earlier versions use **Reconfigure** to change
the gateway address and keep HK60.

1. Open **Settings → Devices & services → Integrations → Meier Tobler SmartGuard**.
   Find the **SmartGuard 2.0** row (or the name you gave the entry). Open the
   three-dot menu **⋮** on the right of that row and select **Reconfigure**.
2. Keep the displayed address if you are changing only the circuit. To change
   the address, enter the new address for the same SmartGuard device. Select
   **Find circuits**.
3. [Confirm or choose the circuit](#choose-a-heating-or-cooling-circuit). To
   change only the address, confirm or select the circuit you already use.
   If that circuit is missing, close the form and check it in SmartGuard before
   trying again. If you switch circuits, review dashboards and automations that
   use the earlier circuit's entities.

To change holiday dates, use [Configure on the HK60 gateway entry](#enter-holiday-dates).

## Older HA: install with HACS

1. Install HACS using its [official guide](https://www.hacs.xyz/docs/use/download/download/)
   if needed, then search for **Meier Tobler SmartGuard** and verify the owner.
2. Select the latest compatible release for your HA version and restart Home
   Assistant. SmartGuard 0.7.2 supports HA 2026.9 and 2026.10.
3. [Connect your gateway](#connect-your-gateway). SmartGuard 0.7.2 uses HK60.

## Custom repository

Custom registration is normally unnecessary. If the catalogue entry is absent:

- **HA 2026.11+: Settings → Marketplace → Add from link**. Connect GitHub if
  prompted (required for custom repositories), enter
  `https://github.com/martins-netizen/ha-meiertobler-smartguard`, then **Add**.
  The type is detected; select **Integration** only if asked.
- **Older HA: HACS → three-dot menu → Custom repositories**. Add the same URL
  with category **Integration**.

Adding a URL registers metadata; it does not install files. Open the entry and
install the release using the matching version-specific procedure above.

## Update

1. Keep a verified backup. Install the offered SmartGuard release under
   **Settings → Updates** on HA 2026.11+. On older HA, use the existing HACS
   entry to install a compatible update.
2. Restart Home Assistant, then check that your existing entities are available.
   Marketplace provides a restart repair notice.

Keep the existing gateway entry and automations. Entries without a circuit
selection continue to use HK60 with the same entity IDs and settings.
Use **Reconfigure** to change the address or circuit.
If HACS does not offer a compatible update, use **Update information** to
refresh the release list before installing.

Optional storage and [operating entities](OPERATING_READINGS.md) appear after
their first valid readings. Operating-hour counters are diagnostic entities.
The heat-pump and selected-circuit entities can work without optional modules.

Check [GitHub Releases](https://github.com/martins-netizen/ha-meiertobler-smartguard/releases/latest)
for the current stable version. From 0.7.2, newly registered diagnostic counters
default to disabled, while saved activation, IDs and names are retained.
Version 0.7.1 retains its original defaults. See
[counter activation](ADDITIONAL_MEASUREMENTS.md#default-activation-in-the-next-release)
for the entity filter and enable action. A disabled counter is different from
an enabled entity whose gateway reading is unavailable; entity activation does
not change the coordinated gateway poll.

An integration update does not re-import blueprints or replace saved automations.
Before separately re-importing the night-heating blueprint, review its
[two-helper setup and ownership rules](AUTOMATION_EXAMPLES.md).

Updating from 0.7.2 to 0.8.0 needs no config-entry migration or recreation of
entities. Existing mode and holiday automations keep their action paths. To
use the new catalogue, explicitly add its
[response action](AUTOMATION_EXAMPLES.md#discover-write-capabilities) to the
automation. The catalogue itself does not send a gateway request or mode change.

## Documentation in the Marketplace

For an installed integration, HA 2026.11 reads the repository README at its
installed version or commit. For an uninstalled repository it uses the offered
version. A later README commit on the default branch does not change either
versioned file. Refreshing repository information therefore cannot replace an
old README inside an unchanged release tag.

Use the repository's GitHub overview for the newest development documentation.
To receive newer documentation in the Marketplace, install a newer published
integration release and follow its normal restart instruction. Publication
alone does not change an already installed version. Existing tags and assets
are retained; they are not rewritten to refresh documentation.

Source: [HA 2026.11 repository documentation selection](https://github.com/home-assistant/core/blob/2026.11.0/homeassistant/components/marketplace/repositories/base.py#L1899-L1931).

## Enter holiday dates

1. Open **Settings → Devices & services → Integrations → Meier Tobler SmartGuard**.
   Find the row for your HK60 gateway (**SmartGuard 2.0** by default) and
   select its **Configure** gear.
2. Enter **Holiday start** and **Holiday end**, then select **Review dates**.
3. Review the previous, requested and intermediate periods. Select
   **Yes, save this exact period for this circuit**, then **Save holiday period**.
   Home Assistant reads both saved dates back from the gateway.

These button labels apply from **0.9.0**. The gateway stores the two dates
separately, so review the intermediate period before saving. Use the displayed
holiday sensors to check the saved dates. See the [holiday editor details](HOLIDAY_MODE_PLAN.md).

## Manual installation

1. Open the [release compatible with your HA version](https://github.com/martins-netizen/ha-meiertobler-smartguard/releases).
2. Download the attached `meiertobler_smartguard-<version>.zip` and its `.sha256`
   file. Verify the ZIP against the checksum for that same version.
3. Extract it into the Home Assistant configuration directory, preserving
   `custom_components/meiertobler_smartguard`.
4. Restart Home Assistant, then add the integration as described above if this
   is a new installation.

Marketplace/HACS installs the tagged `custom_components/meiertobler_smartguard` source.
The attached deterministic ZIP is a separate manual-installation bundle;
`hacs.json` does not enable `zip_release`. GitHub's automatic source archives
are different from that bundle.

## Existing YAML/REST installations

Migrate automation and dashboard references, including their state/option
values, before removing old definitions. Keep a verified backup and confirm the
new entities first. Both old and new mode selects control the same physical
setting; do not operate them concurrently. Do not remove unrelated helpers or
automations as part of installing this integration.

## Rollback

Select the previous published version in the installed Marketplace/HACS entry,
if offered, or restore a verified backup,
then restart. Additional entities introduced by the newer version may stop
providing data. Keep the existing config entry and settings when rolling back.

Changing integration files does **not** undo a holiday period already stored
in the gateway. Before the first holiday write, retain the previous complete
period. After a partial or interrupted write, inspect both dates and the mode
directly in SmartGuard. Review and explicitly confirm any corrective change;
do not assume that downgrading or removing the integration restores device data.

## Removal

Remove the config entry under **Settings → Devices & services**. For a
Marketplace/HACS installation, use its software removal action and restart
(Marketplace provides a restart repair). For a manual installation,
remove `custom_components/meiertobler_smartguard` and restart. Review dependent
automations and dashboards before removal.
