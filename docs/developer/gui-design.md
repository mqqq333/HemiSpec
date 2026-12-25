# GUI design

The HemiSpec GUI is a compact `customtkinter` launcher over the same bilateral workflow exposed by the Python API and `hemispec workflow` CLI command. It is not a separate analysis implementation.

## Design goals

- expose only decisions required for routine ANS/RNS generation;
- keep advanced model, threshold, suffix, and validation parameters in the CLI/API;
- show the equivalent CLI command for reproducibility;
- report runtime/model readiness before a long run;
- keep logs, cancellation, and output-folder access visible.

## User-visible workflow

The window has two areas at every size: a settings column on the left and a run area on the right.

**Settings column**

1. **Gray-matter maps** — a directory or glob resolving to preprocessed `*_GM_masked.nii.gz` files, with a live count of matching files.
2. **Save results to** — the destination for voxel maps, tables, validation results, and optional intermediates.
3. **Options** — four switches: ROI table (which names the atlas in use and opens the atlas and label-table paths on request), hemisphere classifier check, test–retest reliability, and intermediate-file retention.
4. **Environment** — shallow checks for the DGN models (both directions), atlas files, the classifier bundle, and PyTorch. Guidance appears only for items that are partial or missing.

A footer that never scrolls away holds the most serious environment message and the **Run** and **Stop** buttons. The settings are locked while a run is in progress.

**Run area**

1. **Headline and progress** — what is happening, how many files are done, the percentage of the current step, the elapsed time, and the current file. There is no estimate of the remaining time.
2. **Step rail** — every workflow step in order, each with its own progress segment: right hemisphere (L→R), left hemisphere (R→L), merge, ROI table, and summary, plus the classifier and test–retest steps when they are switched on.
3. **Brain section** — a drawn coronal section. Each hemisphere is colored from the midline outward as its scans are reconstructed, with a count beside it.
4. **Log and command** — a drawer below the section. It opens by itself when a run fails.

## Progress display rules

- The section shows only the two reconstruction passes. It is full before the run is finished, so the headline and the rail carry the state of the whole run.
- The section is an illustration, not data. The caption that says so is always visible while the section is.
- A file counts as finished when the log reports `done`, not when it reports `start`.
- A step that the run passed without reporting it is shown as skipped, never as done.
- Blue is the left hemisphere and purple the right in both themes. Red is reserved for failures. Every state also has a word or a symbol.

Hemisphere-classifier validation remains opt-in. Enabling it also enables ROI export because the classifier consumes ROI features.

## Encapsulated defaults

The GUI intentionally hides:

- DGN checkpoint paths and direction-specific bundle names;
- device selection;
- GM and inference thresholds;
- reconstruction clipping and suffix rules;
- classifier mode and model path;
- TRT session regexes and mask parameters.

These values are defined in the GUI state-to-config adapter and remain available through the CLI/API for advanced or study-specific use.

## Shared execution path

```text
GUI state
  -> make_workflow_config(...)
  -> BilateralWorkflowConfig
  -> run_bilateral_workflow(...)
  -> voxel_maps/ + tables/ + optional validation/
```

The generated CLI preview is derived from the same workflow configuration. Contract tests under `tests/test_gui_contract.py` protect this alignment.

## Runtime behavior

The GUI performs only shallow setup checks before execution; it does not load large checkpoints during status refresh. A background worker runs the workflow so the interface can stream logs and accept cancellation. Cancellation is cooperative: it is checked before each file and between workflow stages. Files already written stay in the output folder, and a new run starts from the first scan.

## Code layout

- `src/hemispec/gui.py` — themes, translations, settings, run state, and the worker thread.
- `src/hemispec/gui_stage.py` — the two canvases of the run area, `SectionView` and `StepRail`.
- `src/hemispec/resources/gui/section_cells.npz` — the points of the section, derived from the ICBM 2009a Nonlinear Symmetric template. Keep `section_cells.LICENSE.txt` next to it. Without this file or without Pillow, the GUI shows the counts and the rail only.

## Maintenance rules

- Keep visible fields synchronized with `WORKFLOW_VISIBLE_FIELDS`.
- Keep hidden defaults synchronized with CLI defaults and contract tests.
- Do not add a GUI-only computation path.
- Treat new advanced parameters as CLI/API options unless routine users must decide them.
- Update the GUI user guide and screenshots whenever visible sections, steps, or labels change.

ANS/RNS and the cross-hemispheric DGN framework originate from Wang et al. (2024); see [Citation](../citation.md).
