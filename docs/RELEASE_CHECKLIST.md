# Release and publication checklist

This checklist separates technical release validation from publication and
post-release distribution tests. Tagging and passing the Release Gate never
publish automatically; the owner must make a separate publication decision.

Use **Settings → Marketplace** on supported HA releases. For HA 2026.9 or
2026.10, use HACS with the compatible 0.7.2 release. See the
[installation and upgrade steps](INSTALLATION.md).

For each new release:

- Record the full candidate commit and tree, annotated tag target, workflow
  URL and run attempt. Both HA suites, the strict package audit and packaging
  must refer to that revision. Check both HA versions against their matching
  fixtures. A different SHA requires fresh evidence even when versions match.
- Stop on any active or unknown package result. Record the number of checked
  package/version pairs and the affected pins. A regular PR warning or an
  earlier daily run cannot authorize a tag. Confirm that the latest stable
  Core supports any proposed dependency fix before changing the test lock.
  Keep the supported minimum and isolated fixture checks intact.

- Verify that the advertised Core minimum in `hacs.json` has a complete,
  passing test run with the matching Home Assistant fixture package.
- Keep README, installation instructions and the changelog consistent with
  the supported Core versions. Explain the upgrade path when the minimum rises.
- Record the UI and HA version used for any distribution test.

## 0.10.0 optional readings and device versions

See the [0.10.0 release notes](RELEASE_NOTES_0.10.0.md) for candidate status and
compatibility. During the Home Assistant smoke check, verify discovery of the
new read-only entities, the gateway versions shown after reload, and the
version fields in downloaded diagnostics. Record the selected circuit and
which optional modules are supported without including installation values.

## 0.8.0 capability catalogue and Core security baseline

Source preparation only; see [0.8.0 notes](RELEASE_NOTES_0.8.0.md) and
[GitHub Releases](https://github.com/martins-netizen/ha-meiertobler-smartguard/releases/latest)
for publication status. The candidate includes the reviewed runtime from PRs #56–#60 and the proposed CI/security controls
described in the [baseline comparison](CI_SECURITY_BASELINE.md). It requires **Core 2026.11.0 or newer**; 0.7.2 remains the
historical compatible version for Core 2026.9/2026.10.

- [x] Align manifest, project, root lock and existing release assertions at 0.8.0.
- [x] Document the response-only HK60 catalogue, unchanged control permissions
      and Core upgrade requirement in the user and technical guides.
- [x] Record successful hosted Dependabot PR creation and reviewed tool updates.
- [x] Pass complete local suites on both HA fixtures, 100% coverage of every
      integration module, Ruff, strict MyPy and dependency consistency; verify
      two identical builds and every ZIP member against source.
- [x] Audit all universal-lock registry selections with no active advisories or
      unknown results at the local check time.
- [ ] Verify the new hosted CodeQL, both HA suites and required advisory job;
      obtain a current owner-authenticated GitHub alert/settings inventory.
- [ ] Pass all exact-head PR checks and obtain normal merge approval.
- [ ] Verify the actual merged source and its checks before selecting a tag.
- [ ] Pass the annotated tag's Release Gate and compare every package member.
- [ ] Explicitly approve publication; verify the release and both assets.
- [ ] Confirm the later HA update and the new response action separately.

The catalogue uses HA state without gateway I/O. Its read permission does not
grant control access; mode and holiday writes retain their existing safeguards.
Do not exercise a physical mode change merely to test the new read-only action.
Existing entity counts, identities and registry choices are retained. Publication
does not prove physical holiday behavior or close the open discovery/blueprint
UI evidence items in the quality checklist.

## Published 0.7.2 Marketplace documentation

SmartGuard 0.7.2 was [published](https://github.com/martins-netizen/ha-meiertobler-smartguard/releases/tag/v0.7.2)
on 2026-11-08 at 21:56:02 UTC. See the versioned
[preparation record](RELEASE_NOTES_0.7.2.md) for source and scope.

- [x] Retain the reviewed main implementation from PRs #52, #53 and #54.
- [x] Align manifest, project, root lock and release assertions at 0.7.2.
- [x] Remove temporary publication claims from the README; document versioned
      Marketplace selection and counter defaults from 0.7.2.
- [x] Pass PR and merge checks on the 0.7.2 source.
- [x] Pass the annotated tag's Release Gate and verify the ZIP and checksum.
- [x] Publish and verify the stable release and both assets.
- [x] Confirm installation of 0.7.2 on the maintainer's Home Assistant.
- [ ] Review the versioned 0.7.2 README in the Marketplace.

Earlier tags and assets remain unchanged. The only runtime behavior difference
from 0.7.1 is the already reviewed default for two newly registered diagnostic
counters. Existing registry choices are retained; no heater or holiday command
is introduced. Publication and installation remain separate steps.

## Changes prepared after 0.7.1

The following changes were merged after 0.7.1 and are included in the 0.7.2
source preparation. They do not rewrite the existing 0.7.1 tag, assets or
installation. Check [GitHub Releases](https://github.com/martins-netizen/ha-meiertobler-smartguard/releases/latest)
for current availability and the [changelog](../CHANGELOG.md) for version scope.

| Change | Source and status | Publication effect |
| --- | --- | --- |
| HA compatibility tests | [PR #52](https://github.com/martins-netizen/ha-meiertobler-smartguard/pull/52), merged: full suites on HA 2026.11.0 and minimum HA 2026.9.0, both required by Quality | Development CI only; no new release |
| Diagnostic operating-hour defaults | [PR #53](https://github.com/martins-netizen/ha-meiertobler-smartguard/pull/53), merged: only newly registered counters default to disabled; saved activation, IDs and names are retained | Included from 0.7.2; 0.7.1 keeps its original defaults |
| Installation and guide updates | Marketplace on HA 2026.11+, HACS on older HA; stable/source scope and developer commands clarified | Documentation only; no integration download or HA restart |

Before publishing any future version, prepare its own version metadata, tagged
validation, release notes and verified assets. Use the release tag to identify
the published source.
Private dashboards, calendars, presence simulation and adaptive preheating
remain separate Home Assistant configuration, outside this release checklist.

## Published 0.7.1 holiday-editor patch

Status: **published on 2026-11-02 at 21:47:25 UTC** as the stable latest release.
See [0.7.1 release notes](RELEASE_NOTES_0.7.1.md) for the exact source and assets.

- [x] Retain reviewed holiday-selector and category fixes from PRs #47 and #48.
- [x] Align manifest, project and root lock-file versions at 0.7.1.
- [x] Prepare version-specific notes and unchanged 45-entity maximum.
- [x] Pass four release-PR checks and merge PR #49 after owner approval.
- [x] Verify Quality, Hassfest, HACS and SonarCloud on the actual merged source
      `93be8e6ad95f12eadbbb6a0c3a88820a4ec320e5`.
- [x] Create the annotated v0.7.1 tag and pass
      [Release Gate 41531211956](https://github.com/martins-netizen/ha-meiertobler-smartguard/actions/runs/41531211956).
- [x] Record the publication's 21-file source comparison and both verified assets.
- [x] Publish the stable full GitHub release explicitly.
- [x] Receive a separate field report on 2026-11-03: HACS installed/latest
      v0.7.1, update state off.
- [ ] Confirm native editor date/time rendering in the browser separately.
- [ ] Keep physical holiday-period acceptance and return path as a separate
      concretely confirmed test.

The HACS field report does not claim a new independent file audit or physical
holiday operation. Private dashboards and presence simulation remain separate
Home Assistant configuration. This record requires no additional device write,
restart, tag or release. Existing tags and assets are preserved.

## Published 0.7.0 holiday editor and diagnostics

Status: **published on 2026-11-02 at 05:42:07 UTC** as the stable latest release.
See [0.7.0 notes](RELEASE_NOTES_0.7.0.md). Prefer HACS for routine upgrades;
the ZIP is a manual alternative and does not install personal dashboards.

- [x] Retain reviewed naming, diagnostics, timestamps and editor PRs #40–#43.
- [x] Align versions and validate deterministic 21-file builds.
- [x] Merge release PR #44 and verify four final-main checks.
- [x] Create annotated v0.7.0 on `1cb5494caea9a6d8d6141d477bf3f49f5a84583d`.
- [x] Pass [Release Gate 41395371529](https://github.com/martins-netizen/ha-meiertobler-smartguard/actions/runs/41395371529).
- [x] Confirm both assets and digests; publish the stable full release.
- [x] Receive a separate technical comparison of all 21 installed files.
- [ ] Confirm HACS-path and rendered options-editor/UI acceptance separately.
- [ ] Accept a chosen physical holiday period and reviewed return path.

File installation does not prove active holiday heating or the K reduction's
reference. Presence-simulation coupling remains separate HA work.

## Published 0.6.0 flow-target and configured-name release

Status: **published on 2026-11-01 at 11:03:54 UTC** as the stable full release.
PR #38 versions PR #37's ten optional HK60 readings and configured labels.
The annotated `v0.6.0` tag, tagged Release Gate and both verified assets are
complete. A separate 2026-11-01 technical report verified all 19 installed
0.6.0 files. **HACS-path and rendered-UI acceptance remain pending**. See
[0.6.0 notes](RELEASE_NOTES_0.6.0.md).

- [x] Retain the reviewed feature implementation and unchanged mode controls.
- [x] Align manifest, project and root lock-file versions at 0.6.0.
- [x] Prepare notes, changelog, 39-entity maximum and upgrade guidance.
- [x] Validate the exact versioned source, full suite and deterministic bundle.
- [x] Merge the release PR after Quality, Hassfest, HACS and SonarCloud pass.
- [x] Verify all four checks on the exact merged commit.
- [x] Create the annotated tag and verify its successful tagged Release Gate.
- [x] Compare all 19 ZIP members with source and verify both uploaded assets.
- [x] Publish the stable full GitHub release explicitly.
- [x] Verify the installed 0.6.0 source against all 19 release files.
- [ ] Verify the HACS update path, rendered names and existing IDs.

The earlier endpoint reads establish read-only datapoint mappings on one
gateway. They do not establish installation acceptance of this candidate.
Historical night-switching and 0.5.0 HACS results remain valid, separate records.

Published source: `1b64e1e83e49a70b21fc025de09ee62eac6ec924`; annotated
tag object: `5da0707fc126e241555fcc8ca70e94eeb7964809`;
[Release Gate 41299829242](https://github.com/martins-netizen/ha-meiertobler-smartguard/actions/runs/41299829242)
passed on that source. The full release contains the verified 39,421-byte ZIP
and 99-byte checksum file. ZIP SHA-256:
`339623147f11bb719da3894f44804ed2c64700ec999154444490fbfb7419e520`.

## Published 0.5.0 operating-readings and repairs record

Status: **published on 2026-10-30 at 18:32:19 UTC**. The maintainer confirmed
the HACS update and successful operation on **Home Assistant Core 2026.10.4 /
Home Assistant OS 18.4** on the same date. See
[0.5.0 release notes](RELEASE_NOTES_0.5.0.md). Earlier tags/assets remain
unchanged; the read-only Release Gate never publishes automatically.

- [x] Merge eight optional read-only operating entities and configuration repairs.
- [x] Include the tested blueprint ownership guard and guided setup; imported
      blueprints and existing production automations are not automatically replaced.
- [x] Choose 0.5.0 for additive functionality and align manifest/project/root lock.
- [x] Prepare versioned notes, changelog, entity counts and upgrade guidance.
- [x] Complete validation, Ruff, strict MyPy, all tests and deterministic bundle
      inspection on the exact versioned candidate.
- [x] Review and merge release PR #35 after Quality, Hassfest, HACS and SonarCloud.
- [x] Verify those four checks again on the exact final main commit.
- [x] Create annotated `v0.5.0`, pass its tagged Release Gate and inspect its ZIP.
- [x] Explicitly publish the full GitHub release with both verified assets.
- [x] Receive positive maintainer feedback on the actual HACS update and operation
      of 0.5.0 on Core 2026.10.4 / OS 18.4.

Published source: `a541c3a17d0ca44206b70b32559512a10891e707`;
annotated tag object: `39ffba0c6c29c9b5572d730c0524343259389710`.
The [four final main checks](https://github.com/martins-netizen/ha-meiertobler-smartguard/actions/runs/41105418305)
and [tagged Release Gate](https://github.com/martins-netizen/ha-meiertobler-smartguard/actions/runs/41107474165)
passed on that exact source. The
[full release](https://github.com/martins-netizen/ha-meiertobler-smartguard/releases/tag/v0.5.0)
contains both verified assets. ZIP SHA-256:
`f7f388c34184fd3cb08a4f45c2258bec11d1f3857373c8417fb608ae647d6d4a`.

The read-only live inventory verified the eight selected datapoints; the later
maintainer-reported HACS update is a separate operating result. That feedback
did not separately count all entities or provide a new file/registry audit.
Repair fault injection, a new physical mode cycle and migration to a newly
saved blueprint automation are not claimed or required as repetitions of
already completed unchanged-behavior checks. A clean install on the minimum
supported HA version remains separately unconfirmed.

Local candidate checks passed on Python 3.14.10 / HA 2026.10.4: **209 tests and
26 subtests**, **100% integration statement/branch coverage**. Two independent
ZIP builds were identical; all **19 integration files** matched their source
bytes. These local checks and the subsequent successful tagged Release Gate
are distinct records; publication verified the gated bundle and both downloads.

## Published 0.4.1 documentation patch record

Status: **published on 2026-10-23 at 05:40:13 UTC**. HACS update, new README/graphic
and all 15 existing entities were user-confirmed on **2026-10-25**. See
[0.4.1 release notes](RELEASE_NOTES_0.4.1.md) for exact scope and source references.

- [x] Prepare the concise README, illustrative graphic and linked guides.
- [x] Keep manifest, project and lock-file root versions at 0.4.1.
- [x] Retain 0.4.0 runtime logic; only its manifest version changes.
- [x] Pass the publication source checks, annotated tag and Release Gate.
- [x] Publish the full GitHub release with both verified assets.
- [x] Confirm the 0.4.1 HACS update, new overview and existing entities.

Current annotated `v0.4.1` source: `094845ea561b3d23ccf26bc9fea0913de68a5b5d`.
Its [subsequent tagged revalidation](https://github.com/martins-netizen/ha-meiertobler-smartguard/actions/runs/40373063287)
passed after repository metadata maintenance. ZIP SHA-256
`bbc4734035a05897faa24063822a3da9a06d7a7e346abdb155e10121e4ffba22`;
original assets and tag remain unchanged by this release preparation.
The HACS/UI confirmation is not a new independent byte audit.

## Published 0.4.0 record

Status: published on 2026-10-22 at 20:01:41 UTC. The maintainer confirmed the
HACS upgrade and entity availability on 2026-10-23; see
[HACS_TEST_V0.4.0.md](HACS_TEST_V0.4.0.md) for scope and limitations.

- [x] Select 0.4.0 for the additive storage measurements and release/CI hardening.
- [x] Keep manifest, project and root lock-file versions consistent.
- [x] Prepare [0.4.0 release notes](RELEASE_NOTES_0.4.0.md) and changelog.
- [x] Complete the merged feature's Home Assistant installation test; see
      [Additional measurements](ADDITIONAL_MEASUREMENTS.md).
- [x] Pass release PR #24 and final source `main` checks: Quality, Hassfest,
      HACS and SonarCloud. Source: `02b7cff7869a642b2191d3877e19f211cc72a35f`.
- [x] Create the annotated `v0.4.0` tag and pass its
      [Release Gate](https://github.com/martins-netizen/ha-meiertobler-smartguard/actions/runs/39843987656).
- [x] Inspect and verify the tagged ZIP/checksum and all 18 integration files.
      SHA-256: `9b856d6c16bb023262992da7a9528a71cdc231ce92abe7e4e54daea3182bb4b2`.
- [x] Explicitly approve and publish the
      [full latest release](https://github.com/martins-netizen/ha-meiertobler-smartguard/releases/tag/v0.4.0).
- [x] Verify the public release, latest status and both downloaded assets.
- [x] Receive user confirmation of the HACS update to published 0.4.0 and all
      existing entities present. The prior installation was 0.3.0 plus the
      already-tested storage feature; no new independent byte check is claimed.

Security PR #23, release PR #24 and README PR #25 were merged before tagging.
The publication check did not contact Home Assistant. The completed feature
installation and the subsequent user-confirmed HACS upgrade are distinct records.

The completed feature test need not be repeated solely for a manifest version
change. Preserve that evidence and verify that the release's runtime files are
otherwise identical. Initial installation on the minimum supported Home
Assistant version remains a distinct, unclaimed check. Existing guarded night
switching has been exercised in the field; read-only measurements do not
require another physical mode change.

## Published 0.3.0 record

- [x] Protected source commit:
      `94b7305c3fcb61b3647452637fb479735a66e8b7`.
- [x] Annotated tag: `v0.3.0`.
- [x] Release Gate run: `35496534407`.
- [x] Deterministic ZIP SHA-256:
      `190b3aeb71e43fed8592242416ed5cd702bdbc9c2e82bdb279b4cea4d9209dc5`.
- [x] Field smoke test passed on 2026-09-20.
- [x] Public Quality, Hassfest, and official HACS validation passed.
- [x] Public release reviewed and published on 2026-09-21.
- [x] `main` remains protected by the active `Protect main` ruleset.
- [x] HACS custom-repository download, restart, and reload test passed on
      2026-09-21. See [HACS_TEST_V0.3.0.md](HACS_TEST_V0.3.0.md).
- [x] HACS default-catalogue submission opened on 2026-09-22:
      [hacs/default#11172](https://github.com/hacs/default/pull/11172).
- [x] HACS maintainers approved and merged the default-catalogue submission
      on 2026-10-19 in
      [hacs/default#11172](https://github.com/hacs/default/pull/11172).

## 1. Prepare a version pull request

- [ ] Choose one stable version in `MAJOR.MINOR.PATCH` form.
- [ ] Update the version in
      `custom_components/meiertobler_smartguard/manifest.json` and
      `pyproject.toml`, and the root package entry in `uv.lock` in the same pull
      request.
- [ ] Add the version to `CHANGELOG.md` and prepare version-specific release
      notes without claiming that the candidate has already been published.
- [ ] Update version-specific documentation and compatibility statements.
- [ ] Check the [latest stable Home Assistant Core release](https://github.com/home-assistant/core/releases/latest).
      Update the `ci-current` fixture pin, `ci/uv.lock` and both workflow
      matrices together if a newer stable version is available. Keep running
      the advertised minimum in `ci`.
- [ ] Confirm that no credentials, internal addresses, serial numbers, device
      identifiers, or unreviewed diagnostics are present.
- [ ] Run `python3 scripts/validate.py`.
- [ ] Run `python3 scripts/release.py check`.
- [ ] Run Ruff, strict MyPy, and the complete test suite in the
      [technical reference](TECHNICAL_REFERENCE.md).
- [ ] Open a pull request and require successful Quality, Hassfest, and HACS
      checks before review.

## 2. Approve the exact source commit

- [ ] Review the complete pull-request diff and its security impact.
- [ ] Squash-merge only while all required checks are successful.
- [ ] Update local `main` with a fast-forward-only pull.
- [ ] Record the exact full commit SHA selected for the release.
- [ ] Confirm that the final Validate workflow for that exact `main` commit is
      successful.
- [ ] Review a fresh, complete dependency audit for this exact commit before
      tagging. Require zero active findings and zero unknown results. A CI
      warning on the PR or squash merge cannot satisfy the release check.
- [ ] Confirm that the working tree is clean.
- [ ] Run `python3 scripts/check_release_ha.py` from the selected commit just
      before tagging. If the current fixture is stale, update and review the
      test baseline and select a commit with successful Validate checks.

Do not tag a feature branch, an unreviewed commit, or a commit that is not part
of `main`.

## 3. Run the read-only release gate

- [ ] Create an annotated tag named `vMAJOR.MINOR.PATCH` on the approved full
      commit SHA.
- [ ] Verify the local tag object and target before pushing it.
- [ ] Push only that tag.
- [ ] Wait for the **Release Gate** workflow on the tag to succeed.
- [ ] Download the temporary ZIP and `.sha256` workflow artifacts.
- [ ] Recalculate SHA-256 locally and compare it with the supplied checksum.
- [ ] Inspect the ZIP file list and confirm that it contains only the expected
      integration files.
- [ ] Complete the relevant Home Assistant smoke checks for the selected
      candidate: setup, polling, new entities, reload and recovery.

Retain existing evidence for unchanged mode-write/readback and removal behavior.
Adding read-only values does not require a new physical mode-switch cycle.

The tag workflow has read-only repository permissions. It builds artifacts
only after both suites, the audit and the latest-stable Core check succeed.
If the upstream version cannot be verified, resolve the problem and rerun the
Gate. If the pin is stale, prepare and validate an updated release candidate.
Publication remains a separate step.

## 4. Publication decision

For a first public release, stop here unless publication is explicitly
approved. Before making a private repository public:

- [ ] Confirm the repository description, topics, license, support status, and
      issues configuration.
- [ ] Enable GitHub Private Vulnerability Reporting when it is available for the
      public repository.
- [ ] Re-read the security policy and known unauthenticated HTTP limitation.
- [ ] Confirm that the repository history contains no private installation data.
- [ ] Make the repository public only as a separate, deliberate action.
- [ ] Run the official HACS action and Hassfest successfully on the public
      repository.
- [ ] Publish the tested SmartGuard blueprint at a stable public URL, verify
      import into a test Home Assistant instance, and add the public link to the
      automation documentation.
- [ ] Mark the Home Assistant `docs-examples` quality rule complete only after
      that public blueprint link and import test exist.

## 5. Create the full GitHub release manually

- [ ] Confirm again that the release tag targets the approved `main` commit.
- [ ] Create a full GitHub release for the existing tag; a tag without a release
      is not sufficient for HACS publication.
- [ ] Attach the inspected deterministic ZIP and its checksum.
- [ ] Write release notes with supported Home Assistant versions, supported
      SmartGuard device type, changes, known limitations, and upgrade steps.
- [ ] Review the draft release and attached checksums before selecting
      **Publish release**.
- [ ] Test installation and update through HACS as a custom repository.

## 6. HACS default-repository submission

Submitted on 2026-09-22 for `v0.3.0` in
[hacs/default#11172](https://github.com/hacs/default/pull/11172). HACS maintainers
approved and merged the submission on 2026-10-19.

- [x] Verify that the repository is public and hosted on GitHub.
- [x] Verify that the official HACS action and Hassfest pass without errors or
      ignores.
- [x] Verify that at least one full GitHub release exists.
- [x] Verify that repository description, topics, issues, brand assets,
      `manifest.json`, and `hacs.json` meet current HACS requirements.
- [x] Submit the repository only from the owner or a major contributor and
      follow the current HACS submission template.
- [x] HACS maintainers approve and merge the default-catalogue submission.

The repository is included in the default HACS catalogue. Distribution of the
updated catalogue to users can take up to eight hours after approval. Existing
HACS installations do not need to be reinstalled because of the catalogue
addition. The completed custom-repository installation test is recorded in
[HACS_TEST_V0.3.0.md](HACS_TEST_V0.3.0.md).

## 7. Post-release verification and recovery

- [x] Confirmed that HACS resolves the published version and installs the
      expected tagged `custom_components` source tree. The attached release
      ZIP was separately verified; `hacs.json` does not enable `zip_release`.
- [ ] Confirm a clean installation and restart on the minimum supported Home
      Assistant version.
- [ ] Monitor issues without requesting private diagnostics in public.
- [ ] If a release is unsafe, document the impact, remove the affected release
      asset or mark the release accordingly, and publish a corrected version.
- [ ] Do not move or silently replace an existing version tag or asset.
