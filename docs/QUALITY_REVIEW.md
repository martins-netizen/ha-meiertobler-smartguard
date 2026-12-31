# Blueprint and quality evidence review

This guide retains the original blueprint assessment and its historical
validation evidence, followed by the current quality follow-ups.
The rule statuses for the current source branch are maintained
in [quality_scale.yaml](../custom_components/meiertobler_smartguard/quality_scale.yaml).

## Quality-scale scope

This is a custom integration outside Home Assistant Core. Its rule checklist
is a self-assessment and a development guide; it is not an official Gold award
or certification. Open `todo` rules remain work to do. Official tier changes
for Core integrations require a reviewed pull request and Core-team approval;
see the [tier definitions](https://contributors.home-assistant.io/core/quality-scale/tiers/)
and [review process](https://contributors.home-assistant.io/core/quality-scale/raise-tier/).

## Current development and release scope

Use [GitHub Releases](https://github.com/martins-netizen/ha-meiertobler-smartguard/releases/latest)
for stable downloads. The protected Quality check requires the complete suite
on **HA 2026.12.2** (minimum) and **2026.12.4** (current). It also
requires CodeQL, the [full dependency audit](CI_SECURITY_BASELINE.md) and 100%
statement and branch coverage for every integration module. The Release Gate
checks that the current pin matches the latest stable Core before packaging.
The [baseline comparison](CI_SECURITY_BASELINE.md) records these automated
engineering controls separately from open field, Gold and settings evidence.
[SmartGuard 0.8.0](RELEASE_NOTES_0.8.0.md) introduced the response-only HK60
capability catalogue. Its local lookup does not perform
gateway I/O; existing mode-control permissions and readback remain unchanged.
This addition does not close the open `discovery` or blueprint UI evidence
items below, or establish a new physical heating test.
The diagnostic counter defaults were merged separately
([PR #53](https://github.com/martins-netizen/ha-meiertobler-smartguard/pull/53))
and are included in the 0.7.2 source. See its
[preparation record](RELEASE_NOTES_0.7.2.md) for scope and publication gates. Historical test counts and environments below belong
to their named checks; they do not describe every later commit or prove a
physical heating result.

## Blueprint findings and correction

The earlier blueprint returned any selected `heating` mode to `auto` in the
morning, even when it had not selected heating itself. Its two tests validated
schema and input substitution, not actual actions. The documentation's claim
that a manual selection was never overwritten was therefore too broad.

The corrected [blueprint](../blueprints/automation/martins_netizen/smartguard_guarded_night_heating.yaml)
requires a separate persistent ownership toggle. It sets that marker only after
a successful service call with `heating` reported, requires it for morning
recovery, and clears it after a known different mode. Time and state events are
serialized. Unavailable states do not erase the marker. Night temperature must
be a finite number in °C, and the enable and ownership helpers must differ.

See [setup, re-import and limitations](AUTOMATION_EXAMPLES.md) before using it.
In particular, selecting Heating again while already Heating cannot identify
a new manual intention, and no startup/reconnection catch-up is provided.

### Section-heading rendering

Home Assistant renders blueprint section titles as Markdown. Titles beginning
with `1.`, `2.` and so on are parsed as separate ordered lists; sanitizing the
list start attribute can make each displayed section start at one. The form
uses `Schritt N –` headings to keep the step numbers as text and clarifies that
the two dedicated helpers must be created separately. This presentation change
preserves every input key, selector, default, condition, trigger and action.
It does not establish a new production migration or close the UI/save evidence
items below.

## Evidence and remaining work

| Item | Evidence | Remaining work |
| --- | --- | --- |
| Blueprint schema and inputs | Home Assistant schema/substitution tests, including the newly required helper | Select both distinct helpers in the UI |
| GitHub import | HA importer consumes mocked HTTP content at the documented public URL; validates the owner-derived stored path and substituted automation | New user's real UI preview/import/save remains unconfirmed |
| Night/morning behavior | Actual HA time/state triggers, real input booleans and simulated select service | Production replacement remains a separate decision |
| Manual choice | No morning write without ownership; changing away and immediately back clears ownership | Identical-value or unobserved manual writes cannot be distinguished |
| Restart and failures | Restored helper, unavailable select, failed/unconfirmed writes and missing/non-finite temperature tests | No claim of a new physical gateway cycle |
| Existing installation | Maintainer has previously verified its own night automation and HACS 0.4.1 with all 15 entities | That is not a field test of this changed public blueprint |

The automated tests are in [test_blueprint.py](../tests/test_blueprint.py).
They neither contact a gateway nor alter the maintainer's Home Assistant.

The original blueprint validation used Python 3.14.8 and the hash-pinned CI environment with
Home Assistant 2026.9.3: **155 tests and 26 subtests passed**, including 30
blueprint cases; integration statement/branch coverage remains **100%**.
The manual-heating regression test fails against the original blueprint and
passes against the corrected one. Repository validation, Ruff and dependency
consistency passed. Strict MyPy passed for its 13 configured source files using
a process-local workaround for this host's unavailable psutil PID lookup; the
repository dependencies and CI MyPy command were not changed.

## Quality checklist corrections

| Rule | Current status and reason |
| --- | --- |
| `reauthentication-flow` | Exempt: the verified local HTTP API does not authenticate integration requests; remove the obsolete 0.3.0 qualifier |
| `docs-examples` | Todo: automated import/execution evidence is now present; keep the previously required UI/import and production migration confirmation open |
| `entity-disabled-by-default` | Done in the 0.7.2 source: newly registered diagnostic operating-hour counters default to disabled; existing registry choices are preserved |
| `discovery` | Todo: no reliable local discovery mechanism verified |
| `repair-issues` | Done since published 0.5.0: entry-specific notices for invalid saved hosts, unsupported devices and changed gateway identities; transient/ambiguous failures retain retries |

Other existing checklist entries are retained. This is a focused review rather
than a new audit of every rule. The operating-hour counter default review is
documented below; the remaining blueprint UI and discovery work stays open.

## Operating-hour counter defaults from 0.7.2

Only the heating-buffer and domestic-hot-water heater operating-hour counters
set `entity_registry_enabled_default=False`. Operational temperatures, heater
indicators and the other entities retain their defaults. Both counters remain
diagnostic, read-only, total-increasing sensors measured in hours.

[Native HA registry tests](../tests/test_entity_defaults.py) cover initial and
late discovery, explicit user activation, existing enabled/user-disabled/
integration-disabled entries, custom IDs and names, and integration reload.
The established optional-measurement value/recovery test explicitly enables
the counters through the entity registry and reloads the integration; separate
default tests retain the normal defaults. No existing registry entry is migrated
or rewritten by the integration.
Version 0.7.1 keeps its previous defaults; the change applies from 0.7.2.

Counter-default validation used Python 3.14.10 with HA 2026.11.0 and HA 2026.9.0:
each complete suite passed **448 tests and 26 subtests**, with **100%** integration
statement/branch coverage. Repository validation, Ruff and strict MyPy passed.
The local MyPy run used a process-local CPU-affinity lookup fallback for this
host's PID namespace; its strict options and the normal CI command were retained.

## Actionable configuration repairs since 0.5.0

Existing entries stop setup and receive a translated repair when the saved
host is invalid, the responding device is unsupported, or its global identity
differs from the saved identity. A mismatched gateway is rejected before
reading measurements or exposing controls. The original identity is retained;
legacy entries without a saved unique ID are not falsely labelled mismatched.

Notices are persistent, scoped by config-entry ID, deduplicated, and replaced
when a different permanent cause is confirmed. A successful identity check
clears them; an ambiguous timeout does not prove recovery. Entry removal clears
only that entry's notices. The descriptions link to the existing reconfigure
UI and explain how to reload a restored original gateway. There is no automatic
repair action or gateway write. Temporary communication/measurement failures
keep normal retries without new repair notices.

[Native HA lifecycle tests](../tests/test_issues.py) cover blocked setup,
transient failures, reconfiguration, unchanged entity IDs, multiple entries,
removal and privacy. Both existing EN/DE catalogs contain issue and setup-error
translations. This is automated evidence; no rendered repair UI, live gateway
fault or productive installation is claimed by these tests. The repairs are
included in versions from 0.5.0; see the
[0.5.0 notes](RELEASE_NOTES_0.5.0.md) for their original publication record.

## Reference contracts

- [HA blueprint import and re-import](https://www.home-assistant.io/docs/automation/using_blueprints/)
- [HA disabled-by-default rule](https://developers.home-assistant.io/docs/core/integration-quality-scale/rules/entity-disabled-by-default/)
- [HA actionable repair issues](https://developers.home-assistant.io/docs/core/integration-quality-scale/rules/repair-issues/)

Re-import can change all automations that use that blueprint. The new ownership
input must be supplied explicitly; updating the HACS integration alone does not
update an imported blueprint. Existing production automations are not migrated
by this repository change.

## Evidence for completed rules

This is a self-assessment. The evidence test checks that each completed rule
has a review target and that the file still exists. Review the stated behavior
when the implementation or the HA rule changes. For [parallel updates](https://contributors.home-assistant.io/core/quality-scale/parallel-updates/),
the coordinator reads both sensor platforms centrally. Setting their limits
to zero leaves scheduling to the coordinator. The select platform runs one
action at a time. The client lock remains necessary across mode and holiday
actions, including callers outside the select platform.

| Rule | File | What to check |
| --- | --- | --- |
| `action-setup` | `tests/test_services.py` | Registration without a loaded device |
| `appropriate-polling` | `custom_components/meiertobler_smartguard/coordinator.py` | Update interval and one snapshot per entry |
| `brands` | `custom_components/meiertobler_smartguard/brand/icon.png` | Local icon and PNG validation |
| `common-modules` | `custom_components/meiertobler_smartguard/entity.py` | Shared identity and naming logic |
| `config-flow-test-coverage` | `tests/test_config_flow.py` | Setup, retry and reconfigure branches |
| `config-flow` | `custom_components/meiertobler_smartguard/config_flow.py` | User setup with circuit selection |
| `dependency-transparency` | `custom_components/meiertobler_smartguard/manifest.json` | No additional runtime requirements |
| `docs-actions` | `docs/AUTOMATION_EXAMPLES.md` | Response-only capability action |
| `docs-high-level-description` | `README.md` | Purpose and control boundaries |
| `docs-installation-instructions` | `docs/INSTALLATION.md` | Install and connect |
| `docs-removal-instructions` | `docs/INSTALLATION.md` | Removal and automation dependencies |
| `entity-unique-id` | `tests/test_module_labels.py` | Stable IDs on label changes |
| `has-entity-name` | `tests/test_compact_names.py` | Device and measurement names |
| `runtime-data` | `custom_components/meiertobler_smartguard/data.py` | Typed config entry |
| `test-before-configure` | `tests/test_config_flow.py` | Identity and snapshot checks before saving |
| `test-before-setup` | `tests/test_init.py` | Unavailable identity defers setup |
| `unique-config-entry` | `tests/test_config_flow.py` | Duplicate device rejected |
| `action-exceptions` | `tests/test_entities.py` | Invalid options and device errors |
| `config-entry-unloading` | `tests/test_init.py` | Platform teardown |
| `docs-configuration-parameters` | `docs/INSTALLATION.md` | Reconfigure the gateway or circuit |
| `docs-installation-parameters` | `docs/INSTALLATION.md` | Initial address and circuit |
| `entity-unavailable` | `tests/test_entities.py` | Unknown mode and malformed values |
| `integration-owner` | `.github/CODEOWNERS` | Compare with the manifest owner |
| `log-when-unavailable` | `tests/test_coordinator.py` | UpdateFailed reaches HA coordinator logging |
| `parallel-updates` | `tests/test_quality_evidence.py` | Platform limits and overlapping HA calls |
| `test-coverage` | `scripts/check_quality_coverage.py` | Every module, statement and branch |
| `devices` | `tests/test_init.py` | Device registry links and versions |
| `diagnostics` | `tests/test_diagnostics.py` | Sensitive fields excluded |
| `docs-data-update` | `docs/TECHNICAL_REFERENCE.md` | Polling order and availability |
| `docs-known-limitations` | `README.md` | Supported circuits and unverified behavior |
| `docs-supported-devices` | `README.md` | Gateway and circuit scope |
| `docs-supported-functions` | `README.md` | Readings and allowed changes |
| `docs-troubleshooting` | `docs/TROUBLESHOOTING.md` | Symptoms and resolutions |
| `docs-use-cases` | `docs/AUTOMATION_EXAMPLES.md` | Guarded night control |
| `entity-category` | `tests/test_entity_defaults.py` | Diagnostic counters |
| `entity-device-class` | `custom_components/meiertobler_smartguard/sensor.py` | Device classes and units |
| `entity-disabled-by-default` | `tests/test_entity_defaults.py` | New and existing registry choices |
| `entity-translations` | `custom_components/meiertobler_smartguard/strings.json` | Compare entity keys in both catalogs |
| `exception-translations` | `tests/test_entities.py` | Exceptions use matching translation keys |
| `reconfiguration-flow` | `tests/test_config_flow.py` | Same device on a new address |
| `repair-issues` | `tests/test_issues.py` | Persistent issues and recovery |
| `async-dependency` | `custom_components/meiertobler_smartguard/api.py` | Async HTTP and bounded requests |
| `inject-websession` | `custom_components/meiertobler_smartguard/__init__.py` | HA-managed session passed to client |
| `strict-typing` | `.github/ha-isolation/suite.sh` | Run mypy with project strict settings |
