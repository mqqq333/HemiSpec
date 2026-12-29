# GUI user guide

The package-installed `hemispec-gui` command launches the standard HemiSpec bilateral workflow. Start it from the same Python environment that contains HemiSpec and PyTorch.

## Launch

Install the current GUI from a Git LFS source checkout of `main`:

```bash
git lfs install
git clone https://github.com/cognomicslab/HemiSpec.git
cd HemiSpec
git lfs pull
python -m pip install -e ".[gui,model,classifier]"
git rev-parse HEAD
hemispec-gui
```

Record the printed commit hash with the analysis. The PyPI project is not public, and this guide does not use the archived v0.1.0 wheel. Packaged releases are on the [GitHub Releases page](https://github.com/cognomicslab/HemiSpec/releases).

## Before opening the GUI

Prepare one DGN-ready GM map per subject. Raw T1-weighted images must first pass through the documented FSL preprocessing workflow:

```text
T1-weighted NIfTI -> process_single_subject.sh -> *_GM_masked.nii.gz
```

See [Input and preprocessing](../input-preprocessing.md).

## Window layout

The window has a settings column on the left and a run area on the right. The language switch and the light/dark button are at the top of the settings column. The settings are locked while a run is in progress.

## Settings

### Gray-matter maps

Select a directory or enter a glob such as:

```text
derivatives/*_GM_masked.nii.gz
```

The number of matching files appears next to the section title.

### Save results to

Choose a new, empty output directory for each run. Final maps are written under `voxel_maps/`; tables and optional validation outputs use their own subdirectories. **Open** opens the folder.

### Options

- **ROI table** — needs an atlas; without a label table the regions are numbered only. The line below the switch names the atlas in use. **Change atlas** opens the **Atlas (NIfTI)** and **Label table** fields. The atlas must share the input-map grid and affine. A custom atlas is valid for ROI-only export. The released classifier instead requires its compatible Glasser 1.5 mm atlas, with labels `1..180` on the left and `1001..1180` on the right.
- **Hemisphere classifier check** requires the compatible Glasser ROI features and a local classifier bundle from the Git LFS checkout; switching it on also switches on the ROI table. Current classifier cache download is incomplete; see [Data and models](../data-and-models.md#current-cache-download-boundary).
- **Test–retest reliability** requires at least two subjects with two scans each. The GUI uses its encapsulated default pattern, such as `sub-MSC001_run-01_GM_masked.nii.gz` and `sub-MSC001_run-02_GM_masked.nii.gz`; use the CLI when filenames such as `sub-001_run-01_GM_masked.nii.gz` require explicit regex/session flags.
- **Keep intermediate files** preserves reconstructions and direction-specific maps for debugging, plus `intermediate/combined_maps/` for later standalone validation. Direction-specific maps use a different suffix contract.

### Environment

Confirm that the DGN models and PyTorch are ready. The atlas and classifier items are optional unless their corresponding options are enabled. An item that is partial or missing shows a status word and guidance; use **Check again** after changing the environment. The most serious problem is repeated above the **Run** button; **Details** scrolls to this list.

## Running

**Run** starts the workflow; its label shows how many scans will be processed. **Stop** requests a stop, which takes effect after the current file.

The run area shows:

- **Headline** — the current step, or the result of the last run.
- **Progress line** — finished files, the percentage of the current step, and the elapsed time. The percentage covers one step, not the whole run.
- **Step rail** — the right hemisphere is reconstructed first (L→R), then the left (R→L), followed by the merge, the ROI table, and the summary. `✓` is done, `●` is running, `–` is skipped, `■` is stopped, and `!` is failed.
- **Brain section** — each side is colored in as its scans finish. The colors show progress only; they are not ANS or RNS values.

After a run, **Open results** opens the output folder. The final maps are in `voxel_maps/`.

### If a run fails or is stopped

After a failure, the headline names the step and the scan, the line below it shows the error, and the log opens at the end. Files written so far stay in the output folder. There is no resume: a new run starts from the first scan, so choose a new folder or confirm the overwrite prompt.

### Log and command

**Show log** opens the workflow output, with **Copy log** and **Clear log**. **Show command** opens the CLI command that matches the current settings, with **Copy command**.

## Reproducibility

Copy the command from **Show command** into the study record together with the HemiSpec commit/version, preprocessing script version, model bundle, atlas version, and enabled optional validation steps.

ANS/RNS and the cross-hemispheric DGN framework originate from Wang et al. (2024); see [Citation](../citation.md).
