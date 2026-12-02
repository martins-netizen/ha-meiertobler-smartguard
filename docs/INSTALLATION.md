# Installation, updates and recovery

[Back to the overview](../README.md)

SmartGuard **0.8.0 and newer** require **Home Assistant Core 2026.11.0 or newer**.
Update Home Assistant before installing 0.8.0. Earlier supported Core releases
shipped dependency versions with known vulnerabilities; remaining on the older
integration does not correct those Core dependencies.

| SmartGuard version | Compatible HA Core | Circuit setup and controls |
| --- | --- | --- |
| 0.9.0 | 2026.11.0 or newer | Circuit detection during setup and reconfiguration, with HK60 control discovery |
| 0.8.0 | 2026.11.0 or newer | HK60 setup and read-only HK60 control discovery |
| 0.7.2 | 2026.9.0 or newer | HK60 setup |

[0.7.2](https://github.com/martins-netizen/ha-meiertobler-smartguard/releases/tag/v0.7.2)
remains the compatible historical release for HA 2026.9/2026.10. Compatibility
with those versions is not a recommendation to postpone Core security updates.
See the [release notes for 0.9.0](RELEASE_NOTES_0.9.0.md) and
[0.8.0](RELEASE_NOTES_0.8.0.md).

<a id="install-with-hacs"></a>

## Install with Marketplace (HA 2026.11+)

1. Open **Settings → Marketplace** and acknowledge the community-code notice
   if prompted. Search for **Meier Tobler SmartGuard** and verify
   **martins-netizen/ha-meiertobler-smartguard**.
2. Install the latest stable release. For a first installation not previously
   loaded, Marketplace opens setup without a mandatory HA restart.
3. If setup does not open, use **Settings → Devices & services → Add integration**
   and select **Meier Tobler SmartGuard**.
4. Enter the gateway hostname or IP address without a scheme, path, port or
   credentials. Keep the gateway on a trusted local network.

This project is in the default catalogue. Catalogue installs and updates do not
require GitHub authentication. HA 2026.11 automatically migrates existing HACS
repositories; do not reinstall HACS or recreate configured entries. See the
[official Marketplace guide](https://www.home-assistant.io/integrations/marketplace/).

## Choose a heating or cooling circuit

From **0.9.0**, setup checks HK50, HK60 and HK70 when you enter the gateway
address. It offers circuits that SmartGuard reports as enabled and that return a
valid operating status. A circuit in standby can still be selected.

- If one circuit is detected, confirm it. If several are detected, choose one.
- If none are offered, check the circuit configuration in SmartGuard and submit
  the gateway address again.
- The selected circuit supplies the basic flow temperature, operating status,
  selected/effective mode and season sensors. HK50 and HK70 are read-only.
  The operating-mode control and holiday editor are available for HK60.

Existing entries without an explicit selection continue to use HK60. To change
the address or select another circuit on the same gateway, open **Settings →
Devices & services → Meier Tobler SmartGuard**, then choose **Reconfigure** from
the entry's three-dot menu. Review any circuit-specific dashboard and automation
references after changing the selected circuit.

## Older HA: install with HACS

1. Install HACS using its [official guide](https://www.hacs.xyz/docs/use/download/download/)
   if needed, then search for **Meier Tobler SmartGuard** and verify the owner.
2. Select the latest compatible release for your HA version and restart Home
   Assistant. SmartGuard 0.7.2 supports HA 2026.9 and 2026.10.
3. Add the integration through **Settings → Devices & services** as above.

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

**Prefer Marketplace/HACS for routine upgrades.** The manual ZIP is an alternative;
private dashboard helpers do not update integration software. Keep a verified
HA backup and the previous known-good version.

On HA 2026.11+, install the offered release under **Settings → Updates**, then
restart using the repair notice. On older HA, open the existing HACS entry,
select an update compatible with that HA version and restart. Update Core
before installing a release with the new minimum. Check entity availability
before applying a new dashboard. Keep the existing config entry, entity IDs and
personal settings.

If older HACS does not offer the release, select **Update information**.
Refreshing metadata does not install anything. Updates to already loaded
integrations still need a restart on HA 2026.11+.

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

The dashboard timestamp entities are read-only. Open **Settings → Devices &
services → Meier Tobler SmartGuard**, then use the **Configure gear beside the
existing HK60 gateway entry**. Choose both dates, review the old/new and
intermediate periods, and explicitly confirm. Opening the editor writes nothing.
If the gear is missing immediately after updating files, restart HA to load the
new flow. Keep the existing config entry.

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
