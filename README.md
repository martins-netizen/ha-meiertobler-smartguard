# Meier Tobler SmartGuard

![SmartGuard: local heat-pump readings, verified HK60 mode selection and optional storage monitoring](https://raw.githubusercontent.com/martins-netizen/ha-meiertobler-smartguard/main/docs/images/overview.png)

[![HACS default catalogue](https://img.shields.io/badge/HACS-Default-41BDF5)](https://github.com/hacs/default/pull/11172)
[![Latest release](https://img.shields.io/github/v/release/martins-netizen/ha-meiertobler-smartguard)](https://github.com/martins-netizen/ha-meiertobler-smartguard/releases/latest)
[![Validation](https://github.com/martins-netizen/ha-meiertobler-smartguard/actions/workflows/validate.yml/badge.svg?branch=main)](https://github.com/martins-netizen/ha-meiertobler-smartguard/actions/workflows/validate.yml)

Connect **Meier Tobler SmartGuard 2.0** to **Home Assistant** over your local
network. Monitor your heat pump and storage temperatures, select the
operating mode of the HK60 heating circuit and edit its holiday period through
a guided confirmation dialog. No cloud account is needed.

The graphic is an illustrative feature overview, not a live installation screenshot.

## What you get

- **Heat pump:** source inlet and condenser inlet/outlet temperatures.
- **HK60:** actual and requested flow temperature, operating status,
  selected/effective mode and season, plus read-only room targets, outdoor
  thresholds, design outdoor temperature and damping durations.
- **Configured names:** keep short measurement-first names and show circuit/storage
  assignments separately; diagnostic label sensors show the configured labels.
- **HK50 and HK70 (from 0.9.0):** actual flow temperature, operating status,
  selected/effective mode and season for the circuit chosen during setup. These
  sensors are read-only. Mode control and the holiday editor are specific to HK60.
- **Controller:** outdoor temperature, Smart Grid status and three fault inputs.
- **HK60 mode control:** Auto, Normal, Reduced, Frost protection, Heating and
  Cooling. The [development version](docs/TECHNICAL_REFERENCE.md#hk60-writes)
  checks for local changes even when the requested mode already appears selected.
  It never repeats a write automatically.
- **HK60 holidays:** two read-only date sensors and a whole-period editor with
  explicit confirmation, source checks and readback of both dates.
- **Optional storage:** heating-buffer and hot-water temperatures, reported
  heater indicators, diagnostic operating-hour counters and buffer heat request.
- **Local operation:** one coordinated poll every 60 seconds, UI setup,
  gateway reconfiguration, actionable configuration repairs and redacted
  diagnostics.

From **0.10.0**, the integration reports five optional HK60 heating and cooling
flow settings, the heat-pump profile ID and the manual heating-buffer heater
request. It also shows available firmware and hardware versions on the
SmartGuard device page.

With HK60 selected and every supported module and reading available, 0.10.0
supports **38 numeric/enum/timestamp sensors, six diagnostic label sensors,
seven binary sensors and one mode select** (52 entities). Module availability
and saved entity activation determine what you see.

Heater indicators and heat requests report gateway status; they do not measure
electrical power or energy. This integration adds no heater controls or editable
temperature setpoints. See the [operating readings guide](docs/OPERATING_READINGS.md)
and [HK60 target and limits guide](docs/HK60_FLOW_AND_LIMITS.md) for availability,
configured names and interpretation.

<a id="release-status"></a>

## Discover supported controls (from 0.8.0)

From SmartGuard **0.8.0**, use the read-only
`meiertobler_smartguard.get_write_capabilities` action for automations to find
the existing HK60 mode select, its options and its availability. It uses local
Home Assistant state and read permissions; changing a mode still requires the
standard select action and its control permission. See the
[response and YAML example](docs/AUTOMATION_EXAMPLES.md#discover-write-capabilities).
The catalogue currently describes the HK60 operating-mode select. It does not
expose arbitrary gateway parameters or add a new device write path. For the
Core version required by each release, see the [compatibility table](docs/INSTALLATION.md).

## Downloads and entity defaults

Use **[GitHub Releases](https://github.com/martins-netizen/ha-meiertobler-smartguard/releases/latest)**
for the current stable version and available downloads. The release badge above
follows that published status automatically.

From version **0.7.2**, the two diagnostic heater operating-hour counters default
to disabled only when first registered. Existing activation, IDs and names are
preserved. Earlier releases, including 0.7.1, retain their original defaults.
Install and update through **Settings → Marketplace** on supported HA releases.
On older HA, use HACS with the compatible SmartGuard release described under
[Compatibility and security](#compatibility-and-security).
The [changelog](CHANGELOG.md) separates changes on `main` from published releases;
the [storage guide](docs/ADDITIONAL_MEASUREMENTS.md#default-activation-in-the-next-release)
explains counter activation. The Marketplace displays the README from the
installed version, so documentation on GitHub's default branch can be newer.
Install a newer published release to receive its documentation; see the
[version-specific documentation guidance](docs/INSTALLATION.md#documentation-in-the-marketplace).

The holiday editor stores the HK60 start/end dates after explicit confirmation.
Physical holiday operation still needs separate acceptance. Lighting presence
simulation, absence tracking, calendars, dashboards and adaptive preheating are
separate Home Assistant configuration; they are not supplied by this integration.

## Installation

<a id="new-installation-with-hacs"></a>

### New installation

Update Home Assistant Core to **2026.12.2 or newer** for the
[security fix](https://www.home-assistant.io/blog/2026/12/11/critical-security-update-in-home-assistant-2026-12-2/).
Install **Meier Tobler SmartGuard** under
**Settings → Marketplace**. Next, open **Connect to SmartGuard** to enter the
gateway's hostname or IP address. If setup does not open automatically, use
**Settings → Devices & services → Integrations → Add integration**. From **0.9.0**, select
**Find circuits**. Confirm the only circuit found or choose one from the list.
A circuit supplies one part of the heating or cooling system. Home Assistant
shows the names set in SmartGuard (for example, **HK60: Floor heating** or
**HK50: Radiators**). See the
[first setup steps](docs/INSTALLATION.md#connect-your-gateway) and
[what to do if no circuit is found](docs/INSTALLATION.md#choose-a-heating-or-cooling-circuit).

For **HA 2026.9 and 2026.10**, install SmartGuard **0.7.2** through
[HACS](docs/INSTALLATION.md#older-ha-install-with-hacs).

### Update an existing installation

Install the offered release under **Settings → Updates**, then restart Home
Assistant. Keep your existing entry. Entries without a circuit setting
continue to use HK60 with their existing entity IDs and settings. See the
[update guide](docs/INSTALLATION.md#update) for older HA and HACS.

<a id="holiday-period-editor"></a>

### Change an existing gateway entry

Open **Settings → Devices & services → Integrations → Meier Tobler SmartGuard**.
Find the row for your gateway (**SmartGuard 2.0** by default) and choose an
action on that row.

| To change | Choose |
| --- | --- |
| Gateway address or circuit | [Reconfigure](docs/INSTALLATION.md#change-the-gateway-address-or-circuit) in the three-dot menu |
| HK60 holiday dates | The [Configure](docs/INSTALLATION.md#enter-holiday-dates) gear |

See the [installation guide](docs/INSTALLATION.md) for other installation methods,
rollback and removal.

## Compatibility and security

- The next SmartGuard release and its blueprint require **Home Assistant
  Core 2026.12.2 or newer**. Releases 0.8.0 through 0.10.0 declared a minimum
  of 2026.11.0. See the [compatibility table](docs/INSTALLATION.md) for older versions.
- The protected Quality check runs the full suite on **HA 2026.12.2** (minimum)
  and **2026.12.4** (current). It also requires full statement and branch
  coverage, CodeQL and a full dependency audit with a
  [limited owner review process](CONTRIBUTING.md#temporary-review-of-the-isolated-ha-fixture).
  The Release Gate checks the current pin against the latest stable Core
  release before packaging. See the [release checklist](docs/RELEASE_CHECKLIST.md).
- **SmartGuard 2.0, device type `1001`.** Circuit entities require the selected
  circuit to be enabled on the gateway.
- Storage and additional operating readings are optional. Unsupported or
  unavailable optional readings do not block the original entities.
- **Trusted local network required:** the gateway REST API uses unauthenticated
  HTTP. Its UI password does not secure this API. Restrict gateway access to
  Home Assistant and never expose the API to the internet.

This is an independent community integration, not affiliated with or endorsed
by Meier Tobler AG. See the [security policy](SECURITY.md).

The development [night blueprint](docs/AUTOMATION_EXAMPLES.md) now checks the
origin of delayed confirmations and leaves a notice for unresolved requests.
It checks a restored marker against the known selection on startup, reload
and re-enabling. Auto is the morning target of a confirmed night switch.
A later manual change observed by HA, including Normal followed by Heating
while the automation is disabled, cancels that return. A late helper reply
cannot restore it. A rename preserves the history of the same entities.
A different gateway or helper cannot inherit the return. Confirmed cleanup
retires only the corresponding unchanged warning. See [morning priority and restart limits](docs/AUTOMATION_EXAMPLES.md#morning-priority).
The integration
checks the original conditions again under the write lock before sending.
This blueprint requires the matching night marker trigger and guard
condition. Wait for a compatible release before re-importing it.

## Guides and support

- [Installation, updates and recovery](docs/INSTALLATION.md)
- [Troubleshooting](docs/TROUBLESHOOTING.md)
- [Guarded automation examples](docs/AUTOMATION_EXAMPLES.md)
- [Blueprint and quality evidence review](docs/QUALITY_REVIEW.md)
- [Additional storage measurements](docs/ADDITIONAL_MEASUREMENTS.md)
- [Additional read-only operating readings](docs/OPERATING_READINGS.md)
- [HK60 heating-curve diagnostics](docs/HK60_HEATING_CURVE.md)
- [Holiday period editor and presence-simulation plan](docs/HOLIDAY_MODE_PLAN.md)
- [Technical reference and development checks](docs/TECHNICAL_REFERENCE.md)
- [Report a bug](https://github.com/martins-netizen/ha-meiertobler-smartguard/issues/new/choose)

Review diagnostics before sharing them. Keep hostnames, device identifiers and
raw installation data out of public issues; report security problems privately.

## Releases and verification

Use [GitHub Releases](https://github.com/martins-netizen/ha-meiertobler-smartguard/releases/latest)
for available downloads and the [changelog](CHANGELOG.md) for changes.
Preparation and publication evidence live in the
[release checklist](docs/RELEASE_CHECKLIST.md), away from the installation steps.

- Release records: [0.10.0](docs/RELEASE_NOTES_0.10.0.md),
  [0.9.0](docs/RELEASE_NOTES_0.9.0.md),
  [0.8.0](docs/RELEASE_NOTES_0.8.0.md),
  [0.7.2](docs/RELEASE_NOTES_0.7.2.md),
  [0.7.1](docs/RELEASE_NOTES_0.7.1.md),
  [0.7.0](docs/RELEASE_NOTES_0.7.0.md),
  [0.6.0](docs/RELEASE_NOTES_0.6.0.md),
  [0.5.0](docs/RELEASE_NOTES_0.5.0.md),
  [0.4.1](docs/RELEASE_NOTES_0.4.1.md),
  [0.4.0](docs/RELEASE_NOTES_0.4.0.md), [0.3.0](docs/RELEASE_NOTES_0.3.0.md).
- HACS records: [0.4.0 upgrade](docs/HACS_TEST_V0.4.0.md),
  [0.3.0 installation](docs/HACS_TEST_V0.3.0.md).

## Deutsch – kurz erklärt

Diese lokale Integration verbindet **Meier Tobler SmartGuard 2.0** mit
**Home Assistant**. Sie zeigt Wärmepumpen- und HK60-Werte sowie optional die
Temperaturen und gemeldeten Heizeinsatzwerte von Heizpuffer und Warmwasser.
Weitere optionale Anzeigen umfassen Vorlauf SOLL und IST, Raum-Sollwerte,
Heiz-/Kühlschwellen, Dämpfungszeiten, Aussentemperatur, Smart-Grid-Status,
Störsignale und Heizpuffer-Heizanforderung. Konfigurierte Modulbezeichnungen
machen die Anzeigen verständlicher; bestehende Entity-IDs bleiben erhalten. Sollwerte werden
nur angezeigt; sie sind hier nicht einstellbar.
Die HK60-Betriebsmoduswahl wird nach jeder Änderung unmittelbar zurückgelesen.
Heizeinsatz-Anzeigen sind keine elektrische Leistungs- oder Energiemessung.
Ferienbeginn und -ende lassen sich über den geführten HK60-Ferieneditor mit
ausdrücklicher Bestätigung ändern. Kalender, Dashboards, Anwesenheitssimulation
und adaptives Vorheizen gehören zur separaten Home-Assistant-Konfiguration.

Ein Heiz- oder Kühlkreis versorgt einen Teil deiner Anlage, etwa die
Fussbodenheizung oder die Heizkörper.
Ab **0.9.0** zeigt **Kreise suchen** nach Eingabe der Gateway-Adresse die
verfügbaren Kreise an. Bei einem Treffer **Diesen Kreis übernehmen** wählen.
Bei mehreren Treffern einen Kreis aus der Liste auswählen (z. B.
**HK60: Fussbodenheizung** oder **HK50: Heizkörper**) und
**Gewählten Kreis übernehmen** wählen. Die Namen in der Liste stammen aus SmartGuard.
Ohne Treffer in SmartGuard prüfen, ob der gewünschte Kreis aktiviert ist,
und erneut suchen. Bestehende Einträge ohne Auswahl verwenden weiterhin HK60.

- **Neuinstallation:** Unter **Einstellungen → Marktplatz** «Meier Tobler
  SmartGuard» installieren. Falls die Einrichtung danach nicht erscheint, unter
  **Einstellungen → Geräte & Dienste → Integrationen → Integration hinzufügen**
  «Meier Tobler SmartGuard» wählen.

Für Änderungen an einem bestehenden Eintrag öffne **Einstellungen → Geräte &
Dienste → Integrationen → Meier Tobler SmartGuard**. Suche auf dieser Seite die
Zeile **SmartGuard 2.0** (oder die Zeile mit dem Namen, den du dem Eintrag gegeben hast).

- **Adresse oder Kreis ändern.** In dieser Zeile rechts das Dreipunkt-Menü **⋮** öffnen und
  **Neu konfigurieren** wählen. Für einen Kreiswechsel die Adresse stehen
  lassen. Für eine reine Adressänderung denselben Kreis wieder auswählen.
- **HK60-Ferien ändern.** In dieser Zeile das Zahnrad **Konfigurieren** wählen.
  Beginn und Ende eingeben und **Feriendaten prüfen** wählen. Die Angaben
  bestätigen und **Ferienzeitraum speichern** wählen.

Ab **0.8.0** liefert die lesende Aktion
`meiertobler_smartguard.get_write_capabilities` die vorhandene HK60-Moduswahl,
ihre Optionen und Verfügbarkeit für Automationen. Sie fragt den lokalen
HA-Zustand ab; die separate Modusänderung behält ihre Berechtigungsprüfung und
das unmittelbare Zurücklesen. Weitere Geräteparameter werden nicht freigegeben.

**Verfügbare Versionen:** [GitHub Releases](https://github.com/martins-netizen/ha-meiertobler-smartguard/releases/latest).
Ab 0.7.2 sind neu registrierte Diagnose-Betriebsstundenzähler standardmässig aus;
bestehende Aktivierungen, Namen und IDs bleiben erhalten. Der Marktplatz zeigt
die README der installierten Version; eine neuere GitHub-Dokumentation erscheint
dort nach dem entsprechenden Integrationsupdate.

**Installation über [Marketplace oder HACS](#new-installation).**
Die nächste Version und die zugehörige Automationsvorlage benötigen
SmartGuard-Gerätetyp `1001` und Home Assistant Core **ab 2026.12.2**.
Aktualisiere zuerst Home Assistant. Die bisherige Mindestversion für
SmartGuard 0.8.0 bis 0.10.0 war 2026.11.0.
Die ungeschützte lokale HTTP-API gehört ausschliesslich in ein vertrauenswürdiges
lokales Netzwerk. Unabhängiges Community-Projekt ohne Herstellerunterstützung.

Development dependencies use the separate [`ci/` project](ci/pyproject.toml).
Dependency updates and the coordinated HA test baseline are described in
[CONTRIBUTING.md](CONTRIBUTING.md#ci-dependency-updates). The
[quality review](docs/QUALITY_REVIEW.md#quality-scale-scope) is a self-assessment
against HA criteria; this custom integration has no official Gold certification.
