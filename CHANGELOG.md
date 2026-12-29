# Changelog

All notable changes to HemiSpec will be recorded here.

## [Unreleased]

### Fixed

- The menu on the documentation home page opens again on phones, tablets, and narrow windows.

## [0.3.0] - 2026-12-29

### Added

- GUI run area with a coronal brain section that is colored in as scans finish, one count per hemisphere, and a step rail that covers every workflow step, including the classifier and test–retest steps.
- GUI warning above the Run button for the most serious environment problem.
- HemiSpec logo: two hemispheres, each with one voxel that the other side cannot predict. It replaces the channel logo on the site, in the README, and as the program icon. The channel logo stays in the credit line.
- Logo and name of Cognomics Lab @ZJU in the credits on the home page.
- Narrated demo video on the home page, in English and Chinese, light and dark.

### Changed

- The main repository is now `cognomicslab/HemiSpec`, with the documentation at https://cognomicslab.github.io/HemiSpec/. Model files download from there. The `mqqq333/HemiSpec` repository and its site stay available as a copy.
- GUI redesigned as a settings column and a run area, with light and dark themes that replace the four earlier color themes. The settings are locked while a run is in progress.
- GUI progress counts a file only after it is finished, names the step a percentage belongs to, and shows hours for runs longer than 60 minutes.
- A failed GUI run names the step and scan in the headline and opens the log at the error.
- The `gui` extra now installs Pillow explicitly.
- Documentation site restyled with a white, ink, and vermilion palette.
- Documentation pages use more of wide screens, and text grows with the page. From 1500px, the home page shows the GUI screenshot beside the introduction.
- Documentation figures follow the page language and the light/dark setting. The workflow figure is redrawn as SVG.

### Fixed

- GUI timers of the previous window content no longer survive a theme switch.
- GUI is scaled down on very small high-DPI screens instead of being cut off.
- GUI file count now uses the same matching as inference. A `**` pattern could show more files than were processed.
- Stopping a run during the classifier check now skips the test–retest step.
- Workflow figure no longer labels the L→R reconstruction as the left hemisphere. L→R reconstructs the right one.

## [0.2.0] - 2026-11-04

### Added

- Co-branded HemiSpec mark, wordmark, 256 px RGBA GUI icon, and multi-size Windows ICO adapted from the 阿瞒的脑洞 / A MAN'S BRAINHOLE circuit-brain head mark.
- Full-width bilingual documentation landing page with hero, four-step workflow, metric formulas, input boundary, method figure, path cards, citation boundary, and scope.
- Four GUI color themes (Cool Teal default, Cool Cyan, Ink Night, Graphite Bronze) with a theme switcher in the header.
- Per-theme HemiSpec header logos for the GUI.

### Changed

- Windows GUI redesigned as a two-pane workbench with a wider analysis pane, Chinese/English UI toggle, queue-based main-thread log polling, stage/progress display, custom high-DPI switches, and pre-run input/output checks.
- Documentation site restyled, with updated installation, CLI, Python API, model-bundle, and project-structure pages.
- ROI mean summaries are computed in a single `bincount` pass, speeding up ROI export.

### Fixed

- GUI worker output now reaches Tk through a queue instead of cross-thread widget calls.
- GUI reports cooperative stop and retained/removed intermediate outputs accurately.
- GUI window sizing now fits the detected work area at high DPI, and Chinese mode translates runtime status, guidance, and mode labels.

## [0.1.0] - 2026-06-28

### Added

- Unified HemiSpec repository layout combining documentation website and toolkit package.
- `src/hemispec` package, `hemispec` CLI, and `hemispec-gui` entry point.
- MkDocs Material documentation site with left-side navigation.
- Public-safe synthetic quickstart and release/build scripts.
- Compact customtkinter standard-workflow GUI for ANS/RNS generation, optional ROI export, classifier validation, and TRT reliability.
- v0.1.0 local release artifacts for Windows CLI/GUI, wheel, sdist, checksums, and external asset policy.

### Changed

- Public identity aligned to HemiSpec while keeping ANS/RNS as metric names.
- Documentation aligned with the compact GUI workflow, MkDocs Pages deployment, and release/data-model guidance.

### Fixed

- TRT boxplot generation now supports Matplotlib versions that use `tick_labels` instead of `labels` (Matplotlib >= 3.9).

### Removed

- Legacy prototype homepage/code assets and private payloads from the public tracked surface.
