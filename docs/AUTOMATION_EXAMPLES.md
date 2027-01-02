# Automation examples

Use the internal SmartGuard states in YAML: `auto`, `normal`, `reduced`,
`frost_protection`, `heating` and `cooling`. Home Assistant may translate their
labels. Find the exact IDs under **Settings > Devices & services >
Meier Tobler SmartGuard > Entities**.

## Discover write capabilities

SmartGuard [0.8.0](RELEASE_NOTES_0.8.0.md) introduced this action.
The blueprint on `main` requires **HA Core 2026.12.2 or newer**.
Check the [compatibility table](INSTALLATION.md) for earlier releases.

Choose **Meier Tobler SmartGuard: Get write capabilities** in **Settings > Tools
> Actions** and select a configured gateway. You can also search by action ID:
`meiertobler_smartguard.get_write_capabilities`. In an automation, use the same
action with a response variable.

```yaml
actions:
  - action: meiertobler_smartguard.get_write_capabilities
    data:
      config_entry_id: REPLACE_WITH_SMARTGUARD_CONFIG_ENTRY_ID
    response_variable: smartguard_capabilities
  - condition: template
    value_template: >-
      {{ smartguard_capabilities.parameters.get('hk60.operating_mode', {}).get('available', false) }}
```

The action returns a `parameters` mapping. A registered and enabled HK60 mode
select appears as `hk60.operating_mode`, with these fields.

| Field | Meaning |
| --- | --- |
| `type` | `select` |
| `available` | Whether Home Assistant currently has a valid mode state for the select |
| `options` | The internal option values accepted by the select |
| `action` | `select.select_option` |
| `target` | The current entity ID of the select, including any custom name |
| `value_field` | `option`, the field to pass to the select action |

An absent or disabled select gives an empty `parameters` mapping. The lookup
uses Home Assistant state, checks read access to the select for user calls and
requires the selected SmartGuard entry to be loaded. To change mode, call the
separate `select.select_option` action with the returned target and an explicit
option. The select action checks control permissions and verifies a mode write
against the gateway.

## Guarded night-heating blueprint

The [repository blueprint](../blueprints/automation/martins_netizen/smartguard_guarded_night_heating.yaml)
selects heating only when automatic operation is cooling and the indoor
temperature is low enough. A persistent ownership helper records a confirmed
change made by this automation. Morning recovery leaves manually selected
heating alone when that marker is off.

**Compatibility** · This development blueprint requires the matching
SmartGuard integration with the `meiertobler_smartguard` automation
trigger and the `meiertobler_smartguard.night_guard` condition.
Version 0.10.0 lacks both. Wait for a compatible release
before importing this blueprint. Existing imported copies are unchanged.

### 1. Create the two helpers

Under **Settings > Devices & services > Helpers > Create helper > Toggle**,
create **two separate Toggle helpers**:

1. **SmartGuard Blueprint – Freigabe**: permits new automatic night changes.
2. **SmartGuard Blueprint – Nachtmerker**: remembers a confirmed change made by
   this automation so it can return that change to Auto in the morning.

Start **both off**. Use a new, dedicated marker for each automation. The
blueprint selects existing helpers; it does not create them for you.
The names above are suggestions, not automatically created entities. Create
two new, distinct helpers for this blueprint and keep the helpers of an
existing controller assigned to that controller.

Keep the marker's normal state restoration. If you create helpers in YAML,
omit an `initial` value that would reset the marker at every restart. Use
different helpers for the two fields. The automation manages the marker;
leave it off during setup.

### 2. Import the blueprint

1. Open **Settings > Automations & scenes > Blueprints > Import blueprint**.
2. Paste this GitHub address, select **Preview**, then **Import blueprint**:

   https://github.com/martins-netizen/ha-meiertobler-smartguard/blob/main/blueprints/automation/martins_netizen/smartguard_guarded_night_heating.yaml

3. Choose **Create automation** to open the configuration form.

Importing and opening this form is enough for an initial visual check. You can
leave the editor without saving an automation. Keep an existing working night
automation while reviewing this separate example.

### 3. Fill in the numbered form sections

The form uses German labels and includes its helper-creation instructions.
Section titles start with `Schritt N –` so Home Assistant's Markdown renderer
does not interpret each title as a separate numbered list starting at one.
Follow the sections in order:

1. **Schritt 1 – Zwei Helfer vorbereiten**: select the two helpers created above.
2. **Schritt 2 – SmartGuard auswählen**: select the operating-mode control and current
   operating-status sensor from the same SmartGuard device.
3. **Schritt 3 – Raumtemperatur prüfen**: select a room-temperature sensor and review the
   temperature limit.
4. **Schritt 4 – Schaltzeiten (optional)**: expand this section only to change the default
   times, **23:00 / 06:00**, in Home Assistant's configured time zone.

| Form field | Select or enter |
| --- | --- |
| Freigabeschalter | **SmartGuard Blueprint – Freigabe**, initially off |
| Nachtmerker | **SmartGuard Blueprint – Nachtmerker**, initially off; dedicated to this automation |
| Betriebsmodus einstellen | The SmartGuard select, labelled **HK60 Betriebsmodus einstellen** in German, with internal options `auto` and `heating` |
| Aktueller Betriebsstatus | The operating-status sensor, labelled **HK60 Betriebsstatus** in German; its states include heating and cooling |
| Raumtemperaturfühler | A representative or maximum room-temperature sensor in **°C** |
| Temperaturgrenze für den Nachtwechsel | Your permission limit; default **25 °C**, including equality. SmartGuard continues to regulate the heating; this is not a room-temperature setpoint. |
| Nachts auf Heizen wechseln um | Local time; default **23:00** |
| Morgens zurück auf Auto um | Local time; default **06:00** |

Both helpers, the SmartGuard entities and the temperature sensor require a
selection. The temperature limit and times already have defaults. Using the
same helper for enable and ownership prevents all actions.

### 4. Save when ready to use the automation

Save a new automation with the two helpers still off. Review all inputs and
coordinate any replacement of an existing night automation before turning the
**Freigabe** helper on. Two active night controllers must not compete over the
same mode select. Existing production automations are not replaced by an import.

The URL tracks reviewed changes on `main`. Keep a copy before re-importing.
Home Assistant imports GitHub files under the owner name: the default stored
path uses **`martins-netizen/`**, with a hyphen.

This example shows a saved configuration. Replace every example entity ID:

```yaml
alias: SmartGuard - guarded night heating
use_blueprint:
  path: martins-netizen/smartguard_guarded_night_heating.yaml
  input:
    mode_select: select.replace_with_your_smartguard_mode_select
    operating_status: sensor.replace_with_your_smartguard_operating_status
    enable_helper: input_boolean.replace_with_your_night_heating_enable
    override_helper: input_boolean.replace_with_your_night_heating_owner
    indoor_temperature: sensor.replace_with_your_indoor_temperature
    maximum_indoor_temperature: 25.0
    heating_time: "23:00:00"
    auto_time: "06:00:00"
```

### What happens

| Situation | Result |
| --- | --- |
| Enable on, marker off, requested `auto`, status `cooling`, valid °C temperature at/below limit | Select `heating`; set marker only after successful service and reported `heating` |
| A night safeguard fails, temperature missing/non-finite or unit not °C | No mode change |
| Morning, valid ownership, marker on and mode still `heating` | Select `auto`; clear marker after reported `auto` |
| Morning, manually selected `heating` with marker off | No mode change |
| A different known mode is selected or already present when the automation loads | Clear the marker and preserve the selection |
| Select `unknown`/`unavailable` | No mode write; retain marker until mode can be read |
| Enable turned off after a confirmed night override | No new override; morning recovery of the owned change still runs |

The SmartGuard trigger checks the current selection whenever the automation
attaches, including startup, reload and re-enabling. It watches only the
configured select and marker, and checks when the helper service is ready.
If it sees `auto`, `normal`, `reduced`, `frost_protection` or `cooling` while
the marker is on or missing, it remembers that the old claim is no longer
valid. Even a switch to Heating before the marker appears cannot revive
that claim. A missing or unknown selection defers clearing the marker.
Only the blueprint turns the marker off. Reconciliation issues no mode
command and never replays a missed time trigger.

A known conflict immediately blocks the morning command. If the helper
does not turn off, a persistent notice asks you to check it. Only the
helper may be cleared on a later observation or at the scheduled morning
check. No mode request is retried.

### Morning priority

Auto is the target for a confirmed night switch that the automation still
owns. A newer observed manual choice ends that permission. The priority
does not grant permission to override that choice.

| After a confirmed night switch | At the scheduled return |
| --- | --- |
| Heating remains selected and the marker remains valid | Send Auto once |
| Auto is already selected | Leave Auto alone |
| Normal or another mode has been selected | Preserve that selection |
| Normal and then Heating have been selected | Preserve Heating |
| An old helper reply arrives after reload or re-enabling | No new permission to return |
| Mode or marker unavailable | Leave the mode alone and check the notice |

While the automation is disabled or being reloaded in the same HA instance,
a passive listener watches an existing claim for this select and marker.
It stops at the first known conflict, when the marker turns off or when the
automation attaches again. It cannot call services, change the helper or
contact the gateway. A brief unknown mode alone preserves the claim.
A new attachment cannot resume a previous action. An outstanding helper
request cannot become a confirmed night switch across the interruption.
After the marker has been off, turning it on alone grants no permission.
Only a fresh confirmed switch can establish ownership again.

The integration checks the Select registry entry, the loaded gateway identity,
HK60 and both dedicated helper entries. Renaming an entity keeps its registry
identity. Update the blueprint input to the new name before the return.
During a reload a rename preserves both an existing claim and an observed
veto. Reusing a name for another entity does not transfer permission.
A changed assignment, a missing device or competing observers block commands
and show a notice at the next evaluation. Use distinct automation names and
dedicated helpers. A shared name can flag a conflict but cannot grant a return.

Before reassigning a device or replacing helpers, check the actual mode and
resolve any outstanding override manually. Set the old and new markers off,
correct the inputs and reload the automation with the marker off. Only a new
confirmed night switch permits a return. Switching back to the first device
with the old marker on does not recover that permission.

A failed cleanup has its own warning. Once HA observes the marker off, only
the unchanged notice for that incident is dismissed. An unrelated or replaced
notice is left alone. A detached observer never dismisses notifications.

HA schedules these times by local calendar second. Enabling or reloading in
the scheduled second can still arm the timer, even a fraction of a second
after its start. From the next second there is no catch-up run.

A full HA restart clears this in-memory history. At first attachment the
dedicated restored marker is the existing record of the previous night.
An on marker with a verified Heating selection and no observed conflict
still allows one scheduled return. An off or missing marker never authorizes
a return. If a contradiction occurred before the restart and the marker
could not be cleared, Heating plus the restored on marker cannot reveal
that history. Check an unresolved marker before the scheduled return.

Selecting **Heating again while Heating is already selected** produces no
distinguishable state change. To keep heating manually beyond the morning
time, turn the ownership marker **off**. A change while Home Assistant cannot
observe the gateway also cannot be reliably attributed.

The blueprint checks the current conditions and records the selected mode
and helper states before creating its persistent notice. For a night switch
it also records the enable, operating status and temperature states. The
guard checks the original states again before calling Select and just
before the HTTP request, under the same lock used by holiday writes.
A changed state, even a temporary change back to the original value or an
attribute update, cancels this request. Manual Select calls still use
their own preflight. Disabling new night switches leaves an already owned
morning return available.

After the service returns, the blueprint waits up to ten seconds for the
selection. Claiming the marker requires a matching HA context and a single
uninterrupted change from Auto to Heating through helper confirmation.
A quick poll can share an action context, so a conflicting intermediate
mode invalidates the claim. The notice is dismissed only after the helper
actually reaches its target state. Check any remaining notice against the
current mode, helper and automation trace before acting. A missing helper
or unavailable mode during an owned morning return also leaves a notice.
A state change after the HTTP request has left HA cannot recall it.

If Home Assistant is stopped or the gateway is unavailable at the morning
time, there is no startup/reconnection catch-up. Inspect the actual mode and
marker and return to Auto manually if needed. A restart alone must not reset
the helper. A failed night service does not create ownership; a failed morning
return retains existing ownership. Inspect the automation trace.

### Existing automations and re-importing

The development version keeps the existing inputs and adds confirmation
checks and persistent notices. Re-import the blueprint separately after
updating the integration to a version with both the night marker trigger and the guard condition.
A Marketplace/HACS update leaves imported blueprints unchanged. Review all
inputs after re-importing.

The new blueprint requires the **separate ownership helper**. Older copies
returned any current `heating` mode to `auto` without recording who selected it.

Before re-importing, disable the affected blueprint automation, preserve its
inputs/YAML and resolve any active night override. Re-import, edit the existing
automation, select the new helper and review every input before enabling it.
The new required input is not migrated automatically.

Marketplace/HACS updates the integration, not this separate blueprint. The URL on `main`
supplies the corrected blueprint after the reviewed change is merged. Older
tagged URLs retain their older contents.

Do not operate the old YAML/REST select and the integration select concurrently;
both write SmartGuard datapoint `5004`. Keep an already working production night
automation until its replacement has been checked. Importing alone does not
replace an existing automation.

### Verification scope

Automated tests use Home Assistant's GitHub importer with mocked HTTP content,
schema/input validation, time and state triggers, automation reload and
re-enabling, late helper restoration, and a loaded select with simulated
gateway responses. No gateway is contacted and no real operating mode is changed.

The existing production night automation has separate field evidence. These
tests do not prove a new user's UI import/setup or replacement of a production
automation. The `docs-examples` quality rule remains pending that confirmation.
See the [quality review](QUALITY_REVIEW.md).

## Notify after prolonged unavailability

This optional example waits ten minutes before reporting a connectivity problem.

```yaml
alias: SmartGuard - report prolonged unavailability
description: Notify after the SmartGuard mode select is unavailable for 10 minutes.
triggers:
  - trigger: state
    entity_id: select.replace_with_your_smartguard_mode_select
    to: "unavailable"
    for: "00:10:00"
conditions: []
actions:
  - action: persistent_notification.create
    data:
      title: "SmartGuard unavailable"
      message: >-
        The SmartGuard operating-mode select has been unavailable for 10 minutes.
        Check the local network and the integration diagnostics.
mode: single
```

Review diagnostics privately. The integration does not use the SmartGuard UI
password. Keep its unauthenticated HTTP API on a trusted local network.
