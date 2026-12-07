# Release notes: 0.10.0

Status: release candidate

SmartGuard 0.10.0 is not yet published. The annotated `v0.10.0` tag will
identify the approved source for the Release Gate.

## Changes since 0.9.0

- HK60 adds five optional read-only settings for maximum heating flow
  temperature, silent cooling flow temperature, and three dynamic cooling
  flow settings. See the [HK60 flow guide](HK60_FLOW_AND_LIMITS.md).
- Two optional diagnostics report the heat-pump profile ID and the manual
  heating-buffer heater request. The request and the heater status have
  separate entities. See the [controller readings guide](OPERATING_READINGS.md)
  and [heating-buffer guide](ADDITIONAL_MEASUREMENTS.md#manual-heating-buffer-heater-setting).
- The SmartGuard device page shows available gateway firmware and hardware
  versions. Downloaded diagnostics also include the parameter version.
  The integration requests the versions at setup and reload.

## Compatibility and upgrade

Home Assistant Core **2026.11.0 or newer** and SmartGuard 2.0 device type
`1001` are required. Install the update when offered in Marketplace or HACS
and restart Home Assistant. Keep your existing gateway entry. The optional
readings appear after SmartGuard returns valid values for enabled modules.
The five flow settings are specific to entries using HK60.
See the [installation and update guide](INSTALLATION.md#update).

With HK60 selected and all optional readings available, the integration
supports up to **52 entities** and **51 GETs** per coordinated refresh.
It makes one separate version request at setup or reload.
See the [technical reference](TECHNICAL_REFERENCE.md#core-readings).

## Validation and publication

A read-only gateway check confirmed the new datapoints on one installation.
Installation and upgrade verification in Home Assistant is a separate check.

The Release Gate runs the complete suites for the minimum and current
Home Assistant Core versions. Before building the ZIP, it verifies that the
current fixture matches the latest stable Core release. The current fixture
baseline for this candidate is **2026.12.0**. Publication follows a separate
approval and verification of the tagged ZIP and checksum.
See the [release checklist](RELEASE_CHECKLIST.md).
