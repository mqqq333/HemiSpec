import os
import sys
from pathlib import Path

import pytest

import hemispec.cli as cli
import hemispec.gui as gui_module
import hemispec.gui_stage as gui_stage_module
from hemispec.gui import (
    ENCAPSULATED_DEFAULTS,
    LOG_TAG_DEFAULT,
    LOG_TAG_ERROR,
    LOG_TAG_MODELS,
    LOG_TAG_SUCCESS,
    LOG_TAG_WARNING,
    LOG_TAG_WORKFLOW,
    WORKFLOW_ENCAPSULATED_FIELDS,
    WORKFLOW_REQUIRED_FIELDS,
    WORKFLOW_VISIBLE_FIELDS,
    HemiSpecGui,
    NoInputFilesError,
    build_runtime_asset_status,
    classify_log_line,
    environment_note,
    find_matching_inputs,
    finished_count,
    fit_ui_scale,
    fit_window_geometry,
    format_elapsed,
    format_percent,
    gui_icon_path,
    gui_theme_mark_path,
    make_workflow_config,
    match_count_display,
    output_dir_is_nonempty,
    parse_progress_line,
    parse_stage_line,
    preflight_workflow_state,
    rail_states,
    run_progress_text,
    runtime_mode_display,
    runtime_mode_label,
    runtime_status_display,
    safe_match_count,
    scan_count_text,
    should_autoscroll,
    stage_display,
    workflow_cli_command,
)


def _state(**overrides: object) -> dict[str, object]:
    state: dict[str, object] = {
        "input_glob": "E:/data/**/*_GM_masked.nii.gz",
        "out_dir": "E:/out/HemiSpec Run",
        "export_roi_table": True,
        "roi_atlas": "E:/atlas/glasser.nii.gz",
        "roi_label_table": "E:/atlas/labels.xlsx",
        "run_classifier": False,
        "run_trt": False,
        "keep_intermediate": False,
    }
    state.update(ENCAPSULATED_DEFAULTS)
    state.update(overrides)
    return state


def test_standard_workflow_exposes_only_user_decisions() -> None:
    assert WORKFLOW_VISIBLE_FIELDS == (
        "input_glob",
        "out_dir",
        "export_roi_table",
        "roi_atlas",
        "roi_label_table",
        "run_classifier",
        "run_trt",
        "keep_intermediate",
    )


def test_standard_workflow_encapsulates_model_assets_and_internal_parameters() -> None:
    encapsulated = set(WORKFLOW_ENCAPSULATED_FIELDS)
    assert {"model_root", "device", "classifier_model_dir"}.issubset(encapsulated)
    assert {"gm_thresh", "eps", "pred_suffix", "actual_suffix", "trt_file_regex", "roi_stat"}.issubset(encapsulated)
    assert encapsulated.isdisjoint(WORKFLOW_VISIBLE_FIELDS)


def test_standard_workflow_field_contract_has_no_duplicates() -> None:
    assert len(WORKFLOW_REQUIRED_FIELDS) == len(set(WORKFLOW_REQUIRED_FIELDS))
    assert set(WORKFLOW_REQUIRED_FIELDS) == set(WORKFLOW_VISIBLE_FIELDS) | set(WORKFLOW_ENCAPSULATED_FIELDS)


def test_classifier_forces_roi_export_in_config() -> None:
    config = make_workflow_config(
        _state(export_roi_table=False, run_classifier=True, roi_atlas="", roi_label_table="")
    )
    assert config.export_roi_table is True
    assert config.run_classifier is True


def test_no_roi_flag_is_preserved_when_classifier_is_off() -> None:
    config = make_workflow_config(_state(export_roi_table=False, run_classifier=False))
    assert config.export_roi_table is False
    assert config.roi_atlas is None
    assert config.roi_label_table is None


def test_gui_accepts_input_directory_as_gm_glob(tmp_path: Path) -> None:
    config = make_workflow_config(_state(input_glob=str(tmp_path), export_roi_table=False))

    assert config.input_glob == str(tmp_path / "*_GM_masked.nii.gz")


def test_gui_state_to_cli_command_quotes_paths_and_flags(tmp_path: Path) -> None:
    atlas = tmp_path / "glasser.nii.gz"
    labels = tmp_path / "labels.xlsx"
    atlas.write_text("atlas placeholder")
    labels.write_text("label placeholder")
    cli = workflow_cli_command(_state(run_classifier=True, run_trt=True, roi_atlas=str(atlas), roi_label_table=str(labels)))
    assert cli.startswith("hemispec workflow")
    assert '--input-glob "E:/data/**/*_GM_masked.nii.gz"' in cli
    assert f'--out-dir "{Path("E:/out/HemiSpec Run")}"' in cli
    assert f'--roi-atlas {atlas}' in cli
    assert f'--roi-label-table {labels}' in cli
    assert "--run-classifier" in cli
    assert "--run-trt" in cli
    assert "--keep-intermediate" not in cli


def test_gui_state_to_cli_command_can_keep_intermediate() -> None:
    cli = workflow_cli_command(_state(export_roi_table=False, keep_intermediate=True))
    assert "--keep-intermediate" in cli


def test_gui_state_to_cli_command_no_roi_table() -> None:
    cli = workflow_cli_command(_state(export_roi_table=False, run_classifier=False))
    assert "--no-roi-table" in cli
    assert "--roi-atlas" not in cli
    assert "--roi-label-table" not in cli


def test_hidden_defaults_reach_workflow_config() -> None:
    config = make_workflow_config(_state(model_root="E:/models/dgn", gm_thresh=0.23, eps=1e-5))
    assert config.model_root == Path("E:/models/dgn")
    assert config.device == "auto"
    assert config.gm_thresh == 0.23
    assert config.eps == 1e-5


def test_gui_state_to_cli_command_quotes_shell_special_paths() -> None:
    cli_text = workflow_cli_command(_state(out_dir="E:/out/A&B", export_roi_table=False))
    assert f'--out-dir "{Path("E:/out/A&B")}"' in cli_text


def test_hidden_gui_defaults_match_cli_workflow_defaults() -> None:
    parser = cli.build_parser()
    args = parser.parse_args(["workflow", "--input-glob", "E:/data/*_GM_masked.nii.gz", "--out-dir", "E:/out"])
    config = make_workflow_config(_state(input_glob=args.input_glob, out_dir=args.out_dir, export_roi_table=not args.no_roi_table))

    assert config.device == args.device
    assert config.gm_thresh == args.gm_thresh
    assert config.eps == args.eps
    assert config.output_suffix == args.output_suffix
    assert config.reconstructed_suffix_to_strip == args.pred_suffix_to_strip
    assert config.actual_suffix_to_strip == args.actual_suffix_to_strip
    assert config.export_voxelwise is (not args.no_voxelwise)
    assert config.write_nan_outside is (not args.write_zero_outside)
    assert config.roi_stat == args.roi_stat
    assert config.classifier_mode == args.classifier_mode
    assert config.run_classifier is args.run_classifier
    assert config.run_trt is args.run_trt
    assert config.keep_intermediate is args.keep_intermediate
    assert config.trt_file_regex == args.trt_file_regex
    assert config.trt_session_a == args.trt_session_a
    assert config.trt_session_b == args.trt_session_b
    assert config.trt_metric == args.trt_metric
    assert config.trt_mask_type == args.trt_mask_type
    assert config.trt_thr == args.trt_thr
    assert config.trt_rate_thr == args.trt_rate_thr
    assert config.trt_mask_mode == args.trt_mask_mode
    assert config.trt_symmetrize is (not args.trt_no_symmetrize)
    assert config.trt_write_plots is (not args.trt_no_plots)
    assert config.verbose_every == args.verbose_every


def test_runtime_asset_status_reports_model_enabled_setup(monkeypatch, tmp_path: Path) -> None:
    model_root = tmp_path / "models" / "dgn"
    (model_root / "outputs_bi_stable_L" / "ckpts").mkdir(parents=True)
    (model_root / "outputs_bi_stable_R" / "ckpts").mkdir(parents=True)
    (model_root / "outputs_bi_stable_L" / "ckpts" / "best_netG_R2L.pth").write_bytes(b"toy")
    (model_root / "outputs_bi_stable_R" / "ckpts" / "best_netG_L2R.pth").write_bytes(b"toy")

    atlas = tmp_path / "atlases" / "glasser.nii.gz"
    labels = tmp_path / "atlases" / "labels.xlsx"
    atlas.parent.mkdir(parents=True)
    atlas.write_bytes(b"atlas")
    labels.write_bytes(b"labels")

    classifier = tmp_path / "models" / "classifier"
    for metric in ("GLS_ANS", "GLS_RNS"):
        metric_dir = classifier / metric
        metric_dir.mkdir(parents=True)
        (metric_dir / f"{metric}_noICBM_train_ICBM_test_model_bundle.joblib").write_bytes(b"joblib")

    monkeypatch.setattr(gui_module, "_is_torch_available", lambda: True)

    statuses = build_runtime_asset_status(
        _state(
            model_root=str(model_root),
            roi_atlas=str(atlas),
            roi_label_table=str(labels),
            classifier_model_dir=str(classifier),
        )
    )
    by_key = {item.key: item for item in statuses}

    assert by_key["dgn"].ok is True
    assert by_key["atlas"].ok is True
    assert by_key["classifier"].ok is True
    assert by_key["torch"].ok is True
    assert runtime_mode_label(statuses) == "Model-enabled"


def test_runtime_asset_status_reports_lightweight_when_assets_missing(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(gui_module, "_is_torch_available", lambda: False)

    statuses = build_runtime_asset_status(
        _state(
            model_root=str(tmp_path / "missing-dgn"),
            roi_atlas=str(tmp_path / "missing-atlas.nii.gz"),
            roi_label_table=str(tmp_path / "missing-labels.xlsx"),
            classifier_model_dir=str(tmp_path / "missing-classifier"),
        )
    )
    by_key = {item.key: item for item in statuses}

    assert by_key["dgn"].ok is False
    assert "missing" in by_key["dgn"].message
    assert by_key["atlas"].ok is False
    assert by_key["classifier"].ok is False
    assert by_key["torch"].ok is False
    assert runtime_mode_label(statuses) == "Lightweight"


def test_runtime_mode_treats_classifier_as_optional(monkeypatch, tmp_path: Path) -> None:
    model_root = tmp_path / "models" / "dgn"
    (model_root / "outputs_bi_stable_L" / "ckpts").mkdir(parents=True)
    (model_root / "outputs_bi_stable_R" / "ckpts").mkdir(parents=True)
    (model_root / "outputs_bi_stable_L" / "ckpts" / "best_netG_R2L.pth").write_bytes(b"toy")
    (model_root / "outputs_bi_stable_R" / "ckpts" / "best_netG_L2R.pth").write_bytes(b"toy")
    atlas = tmp_path / "atlas.nii.gz"
    labels = tmp_path / "labels.xlsx"
    atlas.write_bytes(b"atlas")
    labels.write_bytes(b"labels")
    monkeypatch.setattr(gui_module, "_is_torch_available", lambda: True)

    statuses = build_runtime_asset_status(
        _state(
            model_root=str(model_root),
            roi_atlas=str(atlas),
            roi_label_table=str(labels),
            classifier_model_dir=str(tmp_path / "missing-classifier"),
        )
    )
    by_key = {item.key: item for item in statuses}

    assert by_key["classifier"].ok is False
    assert runtime_mode_label(statuses) == "Model-enabled"


def test_runtime_asset_status_reports_partial_dgn_bundle(monkeypatch, tmp_path: Path) -> None:
    model_root = tmp_path / "models" / "dgn"
    (model_root / "outputs_bi_stable_L" / "ckpts").mkdir(parents=True)
    (model_root / "outputs_bi_stable_L" / "ckpts" / "best_netG_R2L.pth").write_bytes(b"toy")
    monkeypatch.setattr(gui_module, "_is_torch_available", lambda: True)

    statuses = build_runtime_asset_status(_state(model_root=str(model_root)))
    dgn = {item.key: item for item in statuses}["dgn"]

    assert dgn.ok is False
    assert "partial/missing checkpoints" in dgn.message
    assert "L_to_R" in dgn.message


def test_runtime_asset_status_reports_partial_atlas(tmp_path: Path) -> None:
    atlas = tmp_path / "atlas.nii.gz"
    atlas.write_bytes(b"atlas")

    statuses = build_runtime_asset_status(
        _state(roi_atlas=str(atlas), roi_label_table=str(tmp_path / "missing-labels.xlsx"))
    )
    atlas_status = {item.key: item for item in statuses}["atlas"]

    assert atlas_status.ok is False
    assert atlas_status.message == "missing label table"


def test_progress_parser_reads_inference_counter() -> None:
    update = parse_progress_line("[infer] L_to_R 3/12 done sub-001_GM_masked.nii.gz")
    assert update is not None
    assert update.stage == "l_to_r"
    assert update.current == 3
    assert update.total == 12
    assert update.fraction == 0.25
    assert "sub-001_GM_masked.nii.gz" in update.detail


def test_progress_parser_reads_workflow_stage_and_merge_counter() -> None:
    stage = parse_stage_line("[workflow] Running R_to_L inference and metrics")
    merge = parse_progress_line("[merge] 2/5 sub-002")

    assert stage is not None
    assert stage.stage == "r_to_l"
    assert merge is not None
    assert merge.stage == "merge"
    assert merge.current == 2
    assert merge.total == 5
    assert merge.fraction == 0.4
    assert parse_progress_line("ordinary output line") is None


def test_stage_display_is_bilingual() -> None:
    assert stage_display("classifier", "en") == "Classifier"
    assert stage_display("classifier", "zh") == "分类器"


def test_find_matching_inputs_matches_what_inference_processes(tmp_path: Path) -> None:
    from hemispec.io import list_from_glob

    nested = tmp_path / "sub-001" / "derivatives"
    nested.mkdir(parents=True)
    for folder in (tmp_path, tmp_path / "sub-001", nested):
        (folder / "sub-001_GM_masked.nii.gz").write_bytes(b"nifti")
        (folder / "notes.txt").write_text("not an input")

    for pattern in ("*_GM_masked.nii.gz", "*/*_GM_masked.nii.gz", "**/*_GM_masked.nii.gz"):
        matches = find_matching_inputs(str(tmp_path / pattern))
        assert matches == tuple(list_from_glob(str(tmp_path / pattern)))
        assert len(matches) == 1


def test_output_dir_is_nonempty_only_for_existing_entries(tmp_path: Path) -> None:
    empty = tmp_path / "empty"
    empty.mkdir()
    full = tmp_path / "full"
    full.mkdir()
    (full / "existing.txt").write_text("keep me")

    assert output_dir_is_nonempty(empty) is False
    assert output_dir_is_nonempty(full) is True
    assert output_dir_is_nonempty(tmp_path / "missing") is False


def test_preflight_requires_matched_inputs(tmp_path: Path) -> None:
    with pytest.raises(NoInputFilesError) as excinfo:
        preflight_workflow_state(
            _state(input_glob=str(tmp_path / "*_GM_masked.nii.gz"), out_dir=str(tmp_path / "out"))
        )

    # Missing inputs stay blocking (spec 7.3 "No inputs" error dialog).
    assert excinfo.value.input_glob.endswith("*_GM_masked.nii.gz")


def test_preflight_requires_confirmation_for_nonempty_output(tmp_path: Path) -> None:
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    first = inputs / "sub-001_GM_masked.nii.gz"
    first.write_bytes(b"nifti")
    out = tmp_path / "out"
    out.mkdir()
    (out / "old.txt").write_text("old")

    # Spec 7.3 changed this from a hard rejection to an overwrite confirmation.
    result = preflight_workflow_state(_state(input_glob=str(inputs), out_dir=str(out)))

    assert result.matches == (first,)
    assert result.requires_confirmation is True


def test_preflight_accepts_matched_inputs_and_empty_output(tmp_path: Path) -> None:
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    first = inputs / "sub-001_GM_masked.nii.gz"
    first.write_bytes(b"nifti")
    out = tmp_path / "out"
    out.mkdir()

    result = preflight_workflow_state(_state(input_glob=str(inputs), out_dir=str(out)))

    assert result.matches == (first,)
    assert result.requires_confirmation is False


def test_gui_icon_assets_resolve_from_package() -> None:
    assert gui_icon_path("hemispec.png") is not None
    assert gui_icon_path("hemispec.ico") is not None
    assert gui_icon_path("does-not-exist.png") is None


def test_window_geometry_fits_200_percent_work_area() -> None:
    # Spec 7.1: 2560x1360 physical at 200% is 1280x680 logical. The target is
    # min(1240, 0.94*1280=1203) x min(800, 0.92*680=625), so both dimensions
    # changed from the earlier fixed 1240x584 clamp.
    width, height, x, y, min_width, min_height = fit_window_geometry((0, 0, 2560, 1360), 2.0)

    assert (width, height) == (1203, 625)
    # minsize is the spec formula min(900, 1280-32) x min(560, 680-32).
    assert (min_width, min_height) == (900, 560)
    assert min_width <= width
    assert min_height <= height
    assert x >= 0 and y >= 0
    assert x + round(width * 2.0) <= 2560
    assert y + round(height * 2.0) <= 1360


def test_window_geometry_clamps_to_small_work_area() -> None:
    # 1280x680 physical at 200% is 640x340 logical: target 601x312, and the
    # spec minsize min(900, 608)=608 x min(560, 308)=308 raises the width.
    width, height, x, y, min_width, min_height = fit_window_geometry((0, 0, 1280, 680), 2.0)

    assert (width, height) == (608, 312)
    assert (min_width, min_height) == (608, 308)
    assert min_width <= width
    assert min_height <= height
    assert x + round(width * 2.0) <= 1280
    assert y + round(height * 2.0) <= 680


def test_window_minsize_keeps_both_columns_at_100_and_200_percent() -> None:
    needed = gui_module.PANEL_WIDTH + gui_module.STAGE_MIN_WIDTH
    for scaling in (1.0, 2.0):
        width, height, _x, _y, min_width, min_height = fit_window_geometry(
            (0, 0, 1920, 1080), scaling
        )
        assert min_width == 900
        assert min_width >= needed
        # At 200% the logical work height is 540, so the formula gives
        # min(560, 540-32) = 508; at 100% it is the full 560.
        assert min_height == (560 if scaling == 1.0 else 508)
        assert min_width <= width and min_height <= height


def test_ui_scale_shrinks_only_when_the_work_area_is_too_small() -> None:
    assert fit_ui_scale((0, 0, 1920, 1040), 1.0) == 1.0
    assert fit_ui_scale((0, 0, 1920, 1040), 2.0) == 1.0
    # 1366x728 at 200% is 683x364 logical, too small for two columns.
    scale = fit_ui_scale((0, 0, 1366, 728), 2.0)
    assert scale == pytest.approx(683 / gui_module.MIN_WORK_AREA[0])
    _w, _h, _x, _y, min_width, _min_height = fit_window_geometry((0, 0, 1366, 728), 2.0 * scale)
    assert min_width == 900
    assert fit_ui_scale((0, 0, 200, 100), 2.0) == 0.6


def test_window_default_size_matches_spec_caps() -> None:
    # Spec 7.1: target logical size caps at 1240 x 800.
    from hemispec.gui import DEFAULT_WINDOW_SIZE

    assert DEFAULT_WINDOW_SIZE == (1240, 800)
    width, height, _x, _y, _min_w, _min_h = fit_window_geometry((0, 0, 3840, 2160), 1.0)
    assert (width, height) == (1240, 800)


def test_runtime_display_translates_mode_status_and_guidance(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(gui_module, "_is_torch_available", lambda: False)
    statuses = build_runtime_asset_status(
        _state(
            model_root=str(tmp_path / "missing-dgn"),
            roi_atlas=str(tmp_path / "missing-atlas.nii.gz"),
            roi_label_table=str(tmp_path / "missing-labels.xlsx"),
            classifier_model_dir=str(tmp_path / "missing-classifier"),
        )
    )
    dgn = {item.key: item for item in statuses}["dgn"]

    assert runtime_mode_label(statuses) == "Lightweight"
    assert runtime_mode_display("Lightweight", "zh") == "轻量模式"
    assert runtime_mode_display("Model-enabled", "zh") == "完整模型"
    assert runtime_status_display(dgn, "en") == (dgn.message, dgn.guidance)
    assert runtime_status_display(dgn, "zh")[0] == "模型根目录缺失/未下载"
    assert "默认安装" in runtime_status_display(dgn, "zh")[1]


def test_progress_line_names_the_scope_of_the_percentage() -> None:
    assert run_progress_text(12, 24, 192, "en") == "12 of 24 · 50% of this step · 03:12 elapsed"
    assert run_progress_text(12, 24, 192, "zh") == "已完成 12/24 · 本步骤 50% · 已用 03:12"
    # Steps without a counter show the clock only, never an invented percentage.
    assert run_progress_text(None, None, 192, "en") == "03:12 elapsed"


def test_a_started_file_is_not_counted_as_finished() -> None:
    started = parse_progress_line("[infer] R_to_L 13/24 start sub-013.nii.gz")
    done = parse_progress_line("[infer] R_to_L 13/24 done sub-013.nii.gz")
    merged = parse_progress_line("[merge] 7/24 sub-007")
    stage_only = parse_progress_line("[workflow] Writing subject metric summary")
    assert [finished_count(update) for update in (started, done, merged, stage_only)] == [12, 13, 7, None]


def test_rail_states_follow_the_log() -> None:
    steps = gui_module.RUN_STEPS
    assert steps == ("l_to_r", "r_to_l", "merge", "roi", "summary")

    def states(*args) -> list[str]:
        return list(rail_states(steps, *args).values())

    pending = ["pending"] * 5
    assert states(None, "idle", set(), set()) == pending
    assert states(None, "running", set(), set()) == pending
    assert states("r_to_l", "running", {"l_to_r", "r_to_l"}, set()) == [
        "done", "active", "pending", "pending", "pending",
    ]
    assert states("r_to_l", "failed", {"l_to_r", "r_to_l"}, {"roi"}) == [
        "done", "error", "pending", "skipped", "pending",
    ]
    assert states("l_to_r", "stopped", {"l_to_r"}, set())[0] == "stopped"
    # The ROI step was enabled but the log never reported it (no atlas).
    seen = {"l_to_r", "r_to_l", "merge", "summary"}
    assert states("summary", "running", seen, set()) == ["done", "done", "done", "skipped", "active"]
    assert states("summary", "done", seen, set()) == ["done", "done", "done", "skipped", "done"]


def test_environment_note_reports_the_most_serious_problem() -> None:
    ready = {"torch": "ready", "dgn": "ready", "atlas": "ready", "classifier": "optional"}

    def note(states=ready, atlas_found=True, roi_enabled=True, classifier_required=False):
        return environment_note(
            states, atlas_found=atlas_found, roi_enabled=roi_enabled, classifier_required=classifier_required
        )

    assert note() == ("env_ready", "success")
    assert note(atlas_found=False) == ("env_no_atlas", "warning")
    assert note(atlas_found=False, roi_enabled=False) == ("env_ready", "success")
    assert note(atlas_found=False, classifier_required=True) == ("env_classifier_atlas", "danger")
    assert note({**ready, "dgn": "partial"}, atlas_found=False) == ("env_no_models", "warning")
    assert note({**ready, "dgn": "missing", "torch": "missing"}) == ("env_no_torch", "danger")


def test_every_translation_has_both_languages_and_matching_fields() -> None:
    import string

    def fields_of(text: str) -> set[str]:
        return {name for _, name, _, _ in string.Formatter().parse(text) if name}

    for key, (english, chinese) in gui_module.TRANSLATIONS.items():
        assert english and chinese, key
        assert fields_of(english) == fields_of(chinese), key
    source = Path(gui_module.__file__).read_text(encoding="utf-8")
    for step in gui_module.RUN_STEPS + gui_module.OPTIONAL_STEPS:
        for prefix in ("head", "stage", "short"):
            assert f"{prefix}_{step}" in gui_module.TRANSLATIONS
    assert "input_placeholder" not in source


def test_clock_and_percent_formatting() -> None:
    assert format_elapsed(0) == "00:00"
    assert format_elapsed(72.9) == "01:12"
    assert format_elapsed(3600) == "1:00:00"
    assert format_elapsed(-5) == "00:00"
    assert format_percent(None) == "0%"
    assert format_percent(0.504) == "50%"
    assert format_percent(1.0) == "100%"
    assert format_percent(2.0) == "100%"
    assert (scan_count_text(1), scan_count_text(24)) == ("1 scan", "24 scans")


def test_match_count_display_is_bilingual_with_a_symbol_and_color() -> None:
    good, bad = gui_module.THEME_LIGHT.success_fg, gui_module.THEME_LIGHT.warning_fg
    assert match_count_display(24, "en") == ("✓ 24 files found", good)
    assert match_count_display(24, "zh") == ("✓ 找到 24 个文件", good)
    assert match_count_display(0, "en") == ("! No matching files", bad)
    assert match_count_display(None, "zh") == ("! 没有匹配的文件", bad)


def test_safe_match_count_counts_fake_gm_files(tmp_path: Path) -> None:
    # Fake inputs live in tmp_path, never in the repository.
    for index in range(3):
        (tmp_path / f"sub-{index:03d}_GM_masked.nii.gz").write_bytes(b"nifti")
    (tmp_path / "notes.txt").write_text("ignored")

    assert safe_match_count(str(tmp_path / "*_GM_masked.nii.gz")) == 3
    assert safe_match_count(str(tmp_path / "empty-dir" / "*_GM_masked.nii.gz")) == 0


def test_autoscroll_only_when_already_at_bottom() -> None:
    assert should_autoscroll((0.0, 1.0)) is True
    assert should_autoscroll((0.5, 0.9)) is False
    assert should_autoscroll((0.0, 0.995)) is True
    assert should_autoscroll((0.0, 0.0)) is False


def test_classify_log_line_matches_spec_table() -> None:
    # Spec 7.3 "Log tags": one row per line, matched top to bottom.
    assert classify_log_line("[workflow] Running L_to_R inference and metrics\n") == LOG_TAG_WORKFLOW
    assert classify_log_line("[models] downloading asset -> target\n") == LOG_TAG_MODELS
    assert classify_log_line("[warning] ROI atlas not found\n") == LOG_TAG_WARNING
    assert classify_log_line("WARNING: low memory\n") == LOG_TAG_WARNING
    assert classify_log_line("[error] RuntimeError: boom\n") == LOG_TAG_ERROR
    assert classify_log_line("Traceback (most recent call last):\n") == LOG_TAG_ERROR
    assert classify_log_line("[done] HemiSpec workflow complete\n") == LOG_TAG_SUCCESS
    assert classify_log_line("out_dir: E:/out\n") == LOG_TAG_DEFAULT
    # Partial lines (no trailing newline) still classify.
    assert classify_log_line("[models] downloading") == LOG_TAG_MODELS
    # Spec table order wins when a line matches several rows.
    assert classify_log_line("[workflow] ERROR while merging\n") == LOG_TAG_WORKFLOW


# ---------------------------------------------------------------- GUI behavior
# These instantiate the real window, so they only run where Tk is available.

GUI_REQUIRES_DISPLAY = pytest.mark.skipif(
    not (
        sys.platform.startswith("win")
        or os.environ.get("DISPLAY")
        or os.environ.get("WAYLAND_DISPLAY")
    ),
    reason="Tk GUI tests require a graphical display",
)


def _make_gui() -> HemiSpecGui:
    # PIL ImageTk binds a PhotoImage to one Tk interpreter; a header image made
    # for a destroyed interpreter breaks the next window. The tests exercise
    # widgets, not the logo, so use the spec's "H" mark fallback instead.
    original = HemiSpecGui._load_header_image
    HemiSpecGui._load_header_image = lambda self: None  # type: ignore[method-assign]
    try:
        app = HemiSpecGui()
    finally:
        HemiSpecGui._load_header_image = original  # type: ignore[method-assign]
    app.withdraw()
    # Pin English so assertions are independent of the host UI locale.
    app.language_var.set("en")
    app._apply_language()
    return app


def _start(app: HemiSpecGui, total: int = 24) -> None:
    """Put the window into the running state without a worker thread."""

    app.is_running = True
    app.cancel_event.clear()
    app._begin_run_view(total)
    app._refresh_action_buttons()


def _feed_until_scan_13(app: HemiSpecGui) -> None:
    app._handle_output_text(
        "[workflow] Running L_to_R inference and metrics\n"
        "[infer] L_to_R 24/24 done sub-024_GM_masked_PRED_LR_full.nii.gz\n"
        "[workflow] Running R_to_L inference and metrics\n"
        "[infer] R_to_L 12/24 done sub-012_GM_masked_PRED_LR_full.nii.gz\n"
        "[infer] R_to_L 13/24 start sub-013_GM_masked.nii.gz\n"
    )


@pytest.mark.gui
@GUI_REQUIRES_DISPLAY
def test_run_continues_after_overwrite_confirmation(tmp_path: Path, monkeypatch) -> None:
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    (inputs / "sub-001_GM_masked.nii.gz").write_bytes(b"nifti")
    out = tmp_path / "out"
    out.mkdir()
    (out / "old.txt").write_text("old")

    asked: list[str] = []

    def fake_askokcancel(title: str, message: str, **kwargs: object) -> bool:
        asked.append(title)
        return True

    started: list[object] = []

    class FakeThread:
        def __init__(self, target: object, args: tuple[object, ...], daemon: bool) -> None:
            self._args = args

        def start(self) -> None:
            started.append(self._args[0])

    monkeypatch.setattr(gui_module.messagebox, "askokcancel", fake_askokcancel)
    monkeypatch.setattr(gui_module.threading, "Thread", FakeThread)
    app = _make_gui()
    try:
        app.vars["input_glob"].set(str(inputs / "*_GM_masked.nii.gz"))
        app.vars["out_dir"].set(str(out))
        app._run_clicked()
        # Confirm was asked once and the workflow was actually started.
        assert asked and "not empty" in asked[0]
        assert started
        assert app.is_running is True
    finally:
        app.is_running = False
        app.destroy()


@pytest.mark.gui
@GUI_REQUIRES_DISPLAY
def test_run_cancelled_at_overwrite_confirmation_does_not_start(
    tmp_path: Path, monkeypatch
) -> None:
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    (inputs / "sub-001_GM_masked.nii.gz").write_bytes(b"nifti")
    out = tmp_path / "out"
    out.mkdir()
    (out / "old.txt").write_text("old")

    started: list[object] = []

    class FakeThread:
        def __init__(self, target: object, args: tuple[object, ...], daemon: bool) -> None:
            self._args = args

        def start(self) -> None:
            started.append(self._args[0])

    monkeypatch.setattr(gui_module.messagebox, "askokcancel", lambda *a, **k: False)
    monkeypatch.setattr(gui_module.threading, "Thread", FakeThread)
    app = _make_gui()
    try:
        app.vars["input_glob"].set(str(inputs / "*_GM_masked.nii.gz"))
        app.vars["out_dir"].set(str(out))
        app._run_clicked()
        assert not started
        assert app.is_running is False
    finally:
        app.destroy()


@pytest.mark.gui
@GUI_REQUIRES_DISPLAY
def test_missing_inputs_still_blocks_run(tmp_path: Path, monkeypatch) -> None:
    errors: list[str] = []
    started: list[object] = []

    class FakeThread:
        def __init__(self, target: object, args: tuple[object, ...], daemon: bool) -> None:
            self._args = args

        def start(self) -> None:
            started.append(self._args[0])

    monkeypatch.setattr(
        gui_module.messagebox, "showerror", lambda title, message, **k: errors.append(message)
    )
    monkeypatch.setattr(gui_module.threading, "Thread", FakeThread)
    app = _make_gui()
    try:
        app.vars["input_glob"].set(str(tmp_path / "nothing" / "*_GM_masked.nii.gz"))
        app.vars["out_dir"].set(str(tmp_path / "out"))
        app._run_clicked()
        assert errors and "No input files match" in errors[0]
        assert not started
    finally:
        app.destroy()


@pytest.mark.gui
@GUI_REQUIRES_DISPLAY

def test_failure_names_the_step_and_opens_the_log_without_modal(tmp_path: Path, monkeypatch) -> None:
    shown: list[str] = []
    for name in ("showerror", "showinfo", "showwarning"):
        monkeypatch.setattr(gui_module.messagebox, name, lambda *a, **k: shown.append("modal"))
    app = _make_gui()
    try:
        app.last_out_dir = tmp_path
        _start(app)
        _feed_until_scan_13(app)
        app._run_finished(None, (RuntimeError("boom"), "Traceback: boom"))
        assert shown == []
        assert app.headline_label.cget("text") == "Run failed at: Left hemisphere, scan 13 of 24"
        assert app.headline_label.cget("text_color") == gui_module.DANGER_FG
        assert app.progress_label.cget("text") == "boom"
        assert [app.rail.state(step) for step in gui_module.RUN_STEPS] == [
            "done", "error", "pending", "pending", "pending",
        ]
        assert app.section._left.count == "12/24"
        assert app.section._left.state == "Stopped here"
        assert "Traceback: boom" in app.log_box.get("1.0", "end-1c")
        assert app._active_drawer == "log"
        # What the run left behind stays reachable, and a new run is possible.
        assert str(app.results_button.cget("state")) == "normal"
        assert str(app.run_button.cget("state")) == "normal"
    finally:
        app.destroy()


@pytest.mark.gui
@GUI_REQUIRES_DISPLAY

def test_failure_before_the_first_step_names_the_preparation() -> None:
    app = _make_gui()
    try:
        _start(app)
        app._run_finished(None, (RuntimeError(""), "Traceback"))
        assert app.headline_label.cget("text") == "Run failed at: Preparation"
        assert app.progress_label.cget("text") == "RuntimeError"
        assert app.rail.state("l_to_r") == "pending"
    finally:
        app.destroy()


@pytest.mark.gui
@GUI_REQUIRES_DISPLAY

def test_run_view_follows_the_log(monkeypatch) -> None:
    app = _make_gui()
    try:
        _start(app)
        monkeypatch.setattr(app, "_elapsed_seconds", lambda: 192.0)
        assert app.headline_label.cget("text") == "Preparing the run"
        _feed_until_scan_13(app)
        # L→R fills the right hemisphere first; R→L then fills the left one.
        assert app.headline_label.cget("text") == "Reconstructing the left hemisphere"
        assert app.progress_label.cget("text") == "12 of 24 · 50% of this step · 03:12 elapsed"
        assert app.detail_label.cget("text") == "Current file: sub-013_GM_masked.nii.gz"
        assert (app.section._right.count, app.section._right.fraction) == ("24/24", 1.0)
        assert (app.section._left.count, app.section._left.fraction) == ("12/24", 0.5)
        assert app.rail.fraction("r_to_l") == 0.5
        assert app._run_seen == {"l_to_r", "r_to_l"}

        app._handle_output_text("[infer] R_to_L 24/24 done sub-024.nii.gz\n")
        assert app.detail_label.cget("text") == "Computing ANS and RNS for this hemisphere"
        app._handle_output_text("[workflow] Merging bilateral subject maps\n")
        # A full section is not a finished run: the merge step is still active.
        assert app.section._left.fraction == app.section._right.fraction == 1.0
        assert app.headline_label.cget("text") == "Merging both hemispheres"
        assert app.rail.state("merge") == "active"
        assert app.progress_label.cget("text") == "03:12 elapsed"
    finally:
        app.is_running = False
        app.destroy()


@pytest.mark.gui
@GUI_REQUIRES_DISPLAY

def test_stop_and_finish_states(tmp_path: Path) -> None:
    from concurrent.futures import CancelledError
    from types import SimpleNamespace

    app = _make_gui()
    try:
        app.last_out_dir = tmp_path
        _start(app)
        _feed_until_scan_13(app)
        app._stop_clicked()
        assert app.headline_label.cget("text") == "Stopping after the current file"
        assert app.stop_button.cget("text") == "Stopping…"
        assert str(app.stop_button.cget("state")) == "disabled"
        app._run_finished(None, (CancelledError(), ""))
        assert app.headline_label.cget("text") == "Run stopped"
        assert app.rail.state("r_to_l") == "stopped"
        assert app._active_drawer is None

        _start(app)
        _feed_until_scan_13(app)
        app._handle_output_text(
            "[infer] R_to_L 24/24 done sub-024.nii.gz\n[workflow] Merging bilateral subject maps\n"
            "[workflow] Writing subject metric summary\n"
        )
        result = SimpleNamespace(
            out_dir=tmp_path, hemi_maps_dir=tmp_path / "voxel_maps", subject_summary_csv=tmp_path / "s.csv",
            roi_csv=None, roi_wide_csv=None, classifier=None, trt=None,
        )
        app._run_finished(result, None)
        assert app.headline_label.cget("text") == "Finished 24 scans in 00:00"
        assert str(tmp_path / "voxel_maps") in app.progress_label.cget("text")
        assert [app.rail.state(step) for step in gui_module.RUN_STEPS] == [
            "done", "done", "done", "skipped", "done",
        ]
        assert app.results_button.cget("fg_color") == gui_module.INK
        # Choosing other inputs clears the finished run from the headline.
        app.vars["input_glob"].set(str(tmp_path / "none" / "*.nii.gz"))
        app._refresh_match_count()
        assert app.headline_label.cget("text") == "Choose gray-matter maps to start"
    finally:
        app.is_running = False
        app.destroy()


@pytest.mark.gui
@GUI_REQUIRES_DISPLAY

def test_counts_come_from_the_log_not_from_the_preflight() -> None:
    app = _make_gui()
    try:
        _start(app, total=3)
        assert app.section._right.count == "0/3"
        app._handle_output_text("[infer] L_to_R 2/2 done sub-002.nii.gz\n")
        assert (app.section._right.count, app.section._left.count) == ("2/2", "0/2")
        app._phase = "done"
        assert app._headline()[0].startswith("Finished 2 scans")
        app._phase = "running"
        app._handle_output_text("[merge] 1/2 sub-001\n")
        assert app.detail_label.cget("text") == ""
    finally:
        app.is_running = False
        app.destroy()


@pytest.mark.gui
@GUI_REQUIRES_DISPLAY
def test_close_works_when_the_run_ends_during_the_question(monkeypatch) -> None:
    app = _make_gui()
    destroyed: list[bool] = []

    def answer(*_args: object, **_kwargs: object) -> bool:
        app.is_running = False  # the run finishes while the dialog is open
        return True

    monkeypatch.setattr(gui_module.messagebox, "askyesno", answer)
    try:
        app.is_running = True
        monkeypatch.setattr(app, "destroy", lambda: destroyed.append(True))
        app._on_close()
        assert destroyed == [True]
    finally:
        monkeypatch.undo()
        app.destroy()


@pytest.mark.gui
@GUI_REQUIRES_DISPLAY
def test_stop_button_keeps_its_focus_ring_and_resting_border() -> None:
    app = _make_gui()
    try:
        stop = app.stop_button
        focus_in, focus_out = getattr(stop, "_hemispec_keyboard_focus")
        focus_in()
        assert stop.cget("border_color") == gui_module.FOCUS
        _start(app)
        assert stop.cget("border_color") == gui_module.FOCUS
        focus_out()
        assert stop.cget("border_color") == gui_module.DANGER_FG
        focus_in()
        app._stop_clicked()
        focus_out()
        assert stop.cget("border_color") == gui_module.CONTROL
    finally:
        app.is_running = False
        app.destroy()


@pytest.mark.gui
@GUI_REQUIRES_DISPLAY
def test_settings_are_locked_while_running() -> None:
    app = _make_gui()
    try:
        _start(app)
        assert str(app.input_entry.cget("state")) == "disabled"
        assert str(app.output_browse_button.cget("state")) == "disabled"
        before = app.vars["run_trt"].get()
        for toggle in app._toggles:
            toggle.toggle()
        assert app.vars["run_trt"].get() == before
        app.is_running = False
        app._refresh_action_buttons()
        assert str(app.input_entry.cget("state")) == "normal"
    finally:
        app.is_running = False
        app.destroy()


@pytest.mark.gui
@GUI_REQUIRES_DISPLAY

def test_classifier_and_roi_switches_stay_consistent() -> None:
    app = _make_gui()
    try:
        app.vars["export_roi_table"].set(False)
        app._roi_toggled()
        assert app.atlas_label.winfo_manager() == ""
        app.vars["run_classifier"].set(True)
        app._sync_classifier_state()
        assert app.vars["export_roi_table"].get() is True
        assert app.atlas_label.winfo_manager() == "grid"
        app.vars["export_roi_table"].set(False)
        app._roi_toggled()
        assert app.vars["run_classifier"].get() is False
    finally:
        app.destroy()


@pytest.mark.gui
@GUI_REQUIRES_DISPLAY
def test_copy_feedback_reverts_after_delay(monkeypatch) -> None:
    app = _make_gui()
    try:
        monkeypatch.setattr(app, "clipboard_clear", lambda: None)
        monkeypatch.setattr(app, "clipboard_append", lambda text: None)
        app._copy_cli()
        assert app.copy_button.cget("text") == "Copied ✓"
        # Simulate the 1.5s timer firing.
        app._revert_copy_feedback()
        assert app.copy_button.cget("text") == "Copy command"
        app._copy_log()
        assert app.log_copy_button.cget("text") == "Copied ✓"
        app._revert_copy_feedback()
        assert app.log_copy_button.cget("text") == "Copy log"
    finally:
        app.destroy()


@pytest.mark.gui
@GUI_REQUIRES_DISPLAY
def test_log_does_not_autoscroll_while_scrolled_up(monkeypatch) -> None:
    app = _make_gui()
    try:
        seen: list[str] = []
        monkeypatch.setattr(app.log_box, "see", lambda index: seen.append(index))
        monkeypatch.setattr(app, "_log_is_at_bottom", lambda: False)
        app._log("more output\n")
        assert seen == []
        monkeypatch.setattr(app, "_log_is_at_bottom", lambda: True)
        app._log("more output\n")
        assert seen == ["end"]
    finally:
        app.destroy()


@pytest.mark.gui
@GUI_REQUIRES_DISPLAY
def test_log_tags_exist_and_are_applied_per_line() -> None:
    # Spec 7.3 "Log tags": tags exist with the spec colors and every line of a
    # mixed multi-line chunk gets its own tag.
    app = _make_gui()
    try:
        textbox = app.log_box._textbox
        configured = set(textbox.tag_names())
        assert {
            LOG_TAG_DEFAULT,
            LOG_TAG_WORKFLOW,
            LOG_TAG_MODELS,
            LOG_TAG_WARNING,
            LOG_TAG_ERROR,
            LOG_TAG_SUCCESS,
        }.issubset(configured)
        assert textbox.tag_cget(LOG_TAG_WORKFLOW, "foreground") == gui_module.THEME_LIGHT.ink
        assert textbox.tag_cget(LOG_TAG_MODELS, "foreground") == gui_module.THEME_LIGHT.left_text
        assert textbox.tag_cget(LOG_TAG_WARNING, "foreground") == gui_module.THEME_LIGHT.warning_fg
        assert textbox.tag_cget(LOG_TAG_ERROR, "foreground") == gui_module.THEME_LIGHT.danger_fg
        assert textbox.tag_cget(LOG_TAG_SUCCESS, "foreground") == gui_module.THEME_LIGHT.success_fg
        assert textbox.tag_cget(LOG_TAG_DEFAULT, "foreground") == gui_module.THEME_LIGHT.ink
        assert textbox.tag_cget(LOG_TAG_WORKFLOW, "font")
        assert textbox.tag_cget(LOG_TAG_SUCCESS, "font")

        app._clear_log()
        app._log(
            "[workflow] Running L_to_R inference and metrics\n"
            "[models] downloading asset\n"
            "[warning] ROI atlas not found\n"
            "[error] RuntimeError: boom\n"
            "[done] HemiSpec workflow complete\n"
            "out_dir: E:/out\n"
        )
        for line_number, tag in enumerate(
            (
                LOG_TAG_WORKFLOW,
                LOG_TAG_MODELS,
                LOG_TAG_WARNING,
                LOG_TAG_ERROR,
                LOG_TAG_SUCCESS,
                LOG_TAG_DEFAULT,
            ),
            start=1,
        ):
            assert textbox.tag_names(f"{line_number}.0")[0] == tag
    finally:
        app.destroy()


@pytest.mark.gui
@GUI_REQUIRES_DISPLAY

def test_rail_animates_only_while_the_step_has_no_counter() -> None:
    app = _make_gui()
    try:
        _start(app)
        assert app.rail.is_animating() is False
        app._handle_output_text("[models] downloading asset -> target\n")
        assert app.headline_label.cget("text") == "Preparing the models"
        app._handle_output_text("[workflow] Running L_to_R inference and metrics\n")
        assert app.rail.is_animating() is True
        app._handle_output_text("[infer] L_to_R 1/8 start sub-001\n")
        assert app.rail.is_animating() is False
        assert app.rail.fraction("l_to_r") == 0.0
        app._handle_output_text("[infer] L_to_R 1/8 done sub-001\n")
        assert app.rail.fraction("l_to_r") == pytest.approx(0.125)
        app._handle_output_text("[workflow] Writing subject metric summary\n")
        assert app.rail.is_animating() is True
        app._run_finished(None, (RuntimeError("boom"), ""))
        assert app.rail.is_animating() is False
    finally:
        app.is_running = False
        app.destroy()


@pytest.mark.gui
@GUI_REQUIRES_DISPLAY
def test_action_buttons_are_keyboard_reachable() -> None:
    # Spec 7.5: every action is keyboard-reachable, and disabled buttons
    # ignore Return/Space.
    app = _make_gui()
    try:
        buttons = (
            app.run_button,
            app.stop_button,
            app.input_browse_button,
            app.output_browse_button,
            app.open_button,
            app.copy_button,
            app.refresh_button,
            app.log_copy_button,
            app.results_button,
            app.clear_button,
            app.atlas_button,
            app.env_button,
            app.theme_button,
            app._drawer_buttons["log"],
            app._drawer_buttons["cli"],
            app._language_buttons["zh"],
            app._language_buttons["en"],
        )
        for button in buttons:
            assert str(button._canvas.cget("takefocus")) == "1"
            assert button._canvas.bind("<Return>")
            assert button._canvas.bind("<KP_Enter>")
            assert button._canvas.bind("<space>")

        # The bound handler invokes the command; disabled buttons do nothing.
        calls: list[str] = []
        app.run_button.configure(command=lambda: calls.append("run"))
        handler = getattr(app.run_button, "_hemispec_keyboard_invoke")
        handler()
        assert calls == ["run"]

        app.run_button.configure(state="disabled")
        handler()
        assert calls == ["run"]
        app.run_button.configure(state="normal")

        app.stop_button.configure(command=lambda: calls.append("stop"))
        app.stop_button.configure(state="disabled")
        getattr(app.stop_button, "_hemispec_keyboard_invoke")()
        assert "stop" not in calls
        app.stop_button.configure(state="normal")
        getattr(app.stop_button, "_hemispec_keyboard_invoke")()
        assert "stop" in calls
    finally:
        app.destroy()


@pytest.mark.gui
@GUI_REQUIRES_DISPLAY

def test_open_buttons_are_bilingual_and_target_the_right_folder(tmp_path: Path, monkeypatch) -> None:
    opened: list[Path] = []
    monkeypatch.setattr(gui_module, "_open_path", lambda path: opened.append(path))
    app = _make_gui()
    try:
        assert (app.open_button.cget("text"), app.results_button.cget("text")) == ("Open", "Open results")
        app.language_var.set("zh")
        app._apply_language()
        assert (app.open_button.cget("text"), app.results_button.cget("text")) == ("打开", "打开结果")

        run_dir, next_dir = tmp_path / "run", tmp_path / "next"
        run_dir.mkdir()
        app.last_out_dir = run_dir
        app.vars["out_dir"].set(str(next_dir))
        app._open_output()
        assert opened == []  # the folder does not exist yet
        next_dir.mkdir()
        app._open_output()
        app._open_results()
        assert opened == [next_dir, run_dir]
    finally:
        app.destroy()


_THEME_META_FIELDS = {"id", "name_en", "name_zh", "appearance"}


def _theme_color_fields():
    import dataclasses

    from hemispec import gui as g

    return [f.name for f in dataclasses.fields(g.Theme) if f.name not in _THEME_META_FIELDS]


def test_default_theme_is_light():
    assert gui_module.DEFAULT_THEME == "light"


def test_theme_colors_are_hex():
    import re

    from hemispec import gui as g

    for theme in g.THEMES.values():
        for name in _theme_color_fields():
            assert re.fullmatch(r"#[0-9A-Fa-f]{6}", getattr(theme, name)), (theme.id, name)


def test_module_color_constants_mirror_default_theme():
    from hemispec import gui as g

    theme = g.THEMES["light"]
    mirrored = _theme_color_fields()
    assert mirrored
    for name in mirrored:
        assert getattr(g, name.upper()) == getattr(theme, name), name


def test_hex_literals_only_in_theme_registry():
    import re
    from pathlib import Path

    from hemispec import gui as g

    lines = Path(g.__file__).read_text(encoding="utf-8").splitlines()
    start = next(i for i, line in enumerate(lines) if "THEME_LIGHT = Theme(" in line)
    end = next(i for i, line in enumerate(lines) if line.startswith("THEMES: dict[str, Theme]"))
    for i, line in enumerate(lines):
        if re.search(r"#[0-9A-Fa-f]{6}\b", line):
            assert start < i < end, (i + 1, line)


_THEME_TEXT_PAIRS = [
    (fg, bg) for fg in ("ink", "ink_soft") for bg in ("stage", "panel", "field", "hover", "log_bg")
] + [
    ("on_ink", "ink"),
    ("on_ink", "ink_hover"),
    ("left_text", "stage"),
    ("left_text", "log_bg"),
    ("right_text", "stage"),
    ("success_fg", "panel"),
    ("success_fg", "log_bg"),
    ("warning_fg", "panel"),
    ("warning_fg", "log_bg"),
    ("danger_fg", "stage"),
    ("danger_fg", "panel"),
    ("danger_fg", "log_bg"),
]
# Borders, switches, focus rings and the stained cells against their background.
_THEME_MARK_PAIRS = [
    ("control", "panel"),
    ("control", "field"),
    ("focus", "panel"),
    ("focus", "stage"),
    ("left_dye", "stage"),
    ("left_dye_deep", "stage"),
    ("right_dye", "stage"),
    ("right_dye_deep", "stage"),
]


def _contrast_ratio(a, b):
    def luminance(hex_color):
        channels = []
        for i in (1, 3, 5):
            c = int(hex_color[i : i + 2], 16) / 255
            channels.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
        return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]

    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def test_light_and_dark_themes_registered():
    names = {tid: (t.name_en, t.name_zh, t.appearance) for tid, t in gui_module.THEMES.items()}
    assert names == {"light": ("Light", "浅色", "light"), "dark": ("Dark", "深色", "dark")}


def test_theme_text_contrast():
    from hemispec import gui as g

    failures = [
        (tid, fg, bg, round(_contrast_ratio(getattr(t, fg), getattr(t, bg)), 2))
        for tid, t in g.THEMES.items()
        for fg, bg in _THEME_TEXT_PAIRS
        if _contrast_ratio(getattr(t, fg), getattr(t, bg)) < 4.5
    ]
    assert not failures


def test_theme_mark_contrast():
    from hemispec import gui as g

    failures = [
        (tid, mark, bg, round(_contrast_ratio(getattr(t, mark), getattr(t, bg)), 2))
        for tid, t in g.THEMES.items()
        for mark, bg in _THEME_MARK_PAIRS
        if _contrast_ratio(getattr(t, mark), getattr(t, bg)) < 3.0
    ]
    assert not failures


def test_stained_cells_stand_out_from_unstained_ones():
    # Every cell takes a random tint between two ends, so compare the midpoints.
    def middle(theme, name: str) -> str:
        ends = [getattr(theme, name), getattr(theme, f"{name}_deep")]
        return "#" + "".join(f"{sum(int(c[i : i + 2], 16) for c in ends) // 2:02X}" for i in (1, 3, 5))

    for theme in gui_module.THEMES.values():
        for dye in ("left_dye", "right_dye"):
            assert _contrast_ratio(middle(theme, dye), middle(theme, "cell")) >= 3.0, (theme.id, dye)


# --------------------------------------------------------------- theme runtime

def _iter_widget_colors(widget):
    """Yield every fg_color / border_color / text_color value in the tree."""

    stack = [widget]
    while stack:
        current = stack.pop()
        for attribute in ("fg_color", "border_color", "text_color"):
            try:
                value = current.cget(attribute)
            except Exception:
                continue
            if isinstance(value, str) and value.startswith("#"):
                yield attribute, value.upper()
        try:
            children = current.winfo_children()
        except Exception:
            children = []
        stack.extend(children)


@pytest.fixture
def _restore_default_theme():
    yield
    gui_module.apply_theme_globals("light")


@pytest.mark.gui
@GUI_REQUIRES_DISPLAY

def test_theme_button_names_the_other_theme(_restore_default_theme) -> None:
    app = _make_gui()
    try:
        assert app.theme_button.cget("text") == "☾ Dark"
        app._toggle_theme()
        assert app.theme_var.get() == "dark"
        assert app.theme_button.cget("text") == "☀ Light"
        app.language_var.set("zh")
        app._apply_language()
        assert app.theme_button.cget("text") == "☀ 浅色"
        app._toggle_theme()
        assert app.theme_var.get() == "light"
    finally:
        app.destroy()


@pytest.mark.gui
@GUI_REQUIRES_DISPLAY

def test_apply_theme_recolors_widgets_and_restores(_restore_default_theme) -> None:
    light, dark = gui_module.THEME_LIGHT, gui_module.THEME_DARK
    light_only = {getattr(light, n) for n in _theme_color_fields()} - {
        getattr(dark, n) for n in _theme_color_fields()
    }
    app = _make_gui()
    try:
        assert app.cget("fg_color") == light.stage
        assert app._panel.cget("fg_color") == light.panel
        assert app.apply_theme("dark") is True
        assert app.cget("fg_color") == dark.stage
        assert app._panel.cget("fg_color") == dark.panel
        assert app.log_box.cget("fg_color") == dark.log_bg
        assert app.section.cget("bg") == app.rail.cget("bg") == dark.stage
        stray = {(a, v) for a, v in _iter_widget_colors(app) if v in light_only}
        assert not stray, stray
        assert app.apply_theme("light") is True
        assert app.cget("fg_color") == light.stage
    finally:
        app.destroy()


@pytest.mark.gui
@GUI_REQUIRES_DISPLAY

def test_theme_switch_leaves_no_orphan_timers(_restore_default_theme) -> None:
    # A timer whose command died with its widget can fire a recycled command.
    app = _make_gui()
    try:
        app.update()
        app.apply_theme("dark")
        for timer in app.tk.splitlist(app.tk.call("after", "info")):
            command = app.tk.splitlist(app.tk.call("after", "info", timer))[0]
            assert app.tk.splitlist(app.tk.call("info", "commands", command)), command
    finally:
        app.destroy()


@pytest.mark.gui
@GUI_REQUIRES_DISPLAY
def test_apply_theme_preserves_state(_restore_default_theme) -> None:
    app = _make_gui()
    try:
        app.vars["input_glob"].set("Z:/data/*_GM_masked.nii.gz")
        app.vars["run_classifier"].set(True)
        app._log("[workflow] keep me across themes\n")
        before = app.log_box.get("1.0", "end-1c")

        assert app.apply_theme("dark") is True

        assert app.vars["input_glob"].get() == "Z:/data/*_GM_masked.nii.gz"
        assert app.vars["run_classifier"].get() is True
        after = app.log_box.get("1.0", "end-1c")
        assert after == before
    finally:
        app.destroy()


@pytest.mark.gui
@GUI_REQUIRES_DISPLAY

def test_apply_theme_refused_while_running(_restore_default_theme) -> None:
    app = _make_gui()
    try:
        _start(app)
        assert app.apply_theme("dark") is False
        assert app.theme_var.get() == "light"
        assert str(app.theme_button.cget("state")) == "disabled"
        app.is_running = False
        app._refresh_action_buttons()
        assert str(app.theme_button.cget("state")) == "normal"
    finally:
        app.is_running = False
        app.destroy()


@pytest.mark.gui
@GUI_REQUIRES_DISPLAY
def test_new_gui_reapplies_default_theme_globals(_restore_default_theme) -> None:
    """A fresh HemiSpecGui must reset the module color constants.

    Regression: __init__ only set the appearance mode, so after switching to
    dark in the same process a second window kept the dark constants even
    though theme_var said light.
    """

    first = _make_gui()
    try:
        assert first.apply_theme("dark") is True
        assert first.theme_var.get() == "dark"
    finally:
        first.destroy()

    second = _make_gui()
    try:
        assert gui_module.STAGE == gui_module.THEME_LIGHT.stage
        assert second.cget("fg_color") == gui_module.THEME_LIGHT.stage
        assert second.theme_var.get() == "light"
    finally:
        second.destroy()


def test_theme_mark_files_cover_every_theme_with_distinct_transparent_pngs() -> None:
    pytest.importorskip("PIL")
    from PIL import Image

    assert set(gui_module.THEME_MARK_FILES) == set(gui_module.THEMES)
    seen: set[bytes] = set()
    for theme_id in gui_module.THEMES:
        path = gui_theme_mark_path(theme_id)
        assert path is not None and path.is_file(), theme_id
        with Image.open(path) as opened:
            assert opened.format == "PNG"
            assert opened.size == (256, 256)
            assert opened.mode == "RGBA"
            width, height = opened.size
            for corner in ((0, 0), (width - 1, 0), (0, height - 1), (width - 1, height - 1)):
                assert opened.getpixel(corner)[3] == 0, (theme_id, corner)
        seen.add(path.read_bytes())
    assert len(seen) == len(gui_module.THEMES)
    assert gui_theme_mark_path("no-such-theme") is None


def _make_gui_with_header_mark(monkeypatch) -> HemiSpecGui:
    # Load the real mark to record its path, but discard the CTkImage so no
    # PhotoImage is bound to this test's Tk interpreter.
    original = HemiSpecGui._load_header_image

    def load_and_discard(self):
        original(self)
        return None

    monkeypatch.setattr(HemiSpecGui, "_load_header_image", load_and_discard)
    app = HemiSpecGui()
    app.withdraw()
    return app


@pytest.mark.gui
@GUI_REQUIRES_DISPLAY
def test_header_mark_follows_active_theme(_restore_default_theme, monkeypatch) -> None:
    app = _make_gui_with_header_mark(monkeypatch)
    try:
        assert app._header_mark_path == gui_theme_mark_path("light")
        assert app.apply_theme("dark") is True
        assert app._header_mark_path == gui_theme_mark_path("dark")
    finally:
        app.destroy()


@pytest.mark.gui
@GUI_REQUIRES_DISPLAY
def test_window_icon_ignores_theme_marks(_restore_default_theme, monkeypatch) -> None:
    requested: list[str] = []
    real = gui_module.gui_icon_path

    def recording(filename: str = "hemispec.png"):
        requested.append(filename)
        return real(filename)

    app = _make_gui()
    try:
        monkeypatch.setattr(gui_module, "gui_icon_path", recording)
        for theme_id in ("light", "dark"):
            assert app.apply_theme(theme_id) is True
            requested.clear()
            gui_module._apply_window_icon(app)
            assert requested and set(requested) <= {"hemispec.ico", "hemispec.png"}
        assert gui_icon_path("hemispec.png") is not None
        assert gui_icon_path("hemispec.ico") is not None
    finally:
        app.destroy()


# ------------------------------------------------------------- run area and drawer
def _canvas_texts(canvas, tag="all") -> list[str]:
    return [canvas.itemcget(item, "text") for item in canvas.find_withtag(tag) if canvas.type(item) == "text"]


@pytest.mark.gui
@GUI_REQUIRES_DISPLAY
def test_drawer_keeps_both_text_boxes_alive(monkeypatch) -> None:
    app = _make_gui()
    try:
        # Closed at start: the section gets the whole run area.
        assert app._active_drawer is None
        assert app._drawer.winfo_manager() == ""
        assert app._drawer_buttons["log"].cget("text") == "Show log"

        getattr(app._drawer_buttons["cli"], "_hemispec_keyboard_invoke")()
        assert app._active_drawer == "cli"
        assert app._drawer.winfo_manager() == "grid"
        assert app._drawer_pages["cli"].winfo_manager() == "grid"
        assert app._drawer_pages["log"].winfo_manager() == ""
        assert app._drawer_buttons["cli"].cget("text") == "Hide command"
        assert app.cli_box.get("1.0", "end-1c")

        # The hidden log box keeps receiving output.
        app._log("[workflow] written while the command is shown\n")
        app._toggle_drawer("log")
        assert "written while the command is shown" in app.log_box.get("1.0", "end-1c")
        assert app._drawer_pages["cli"].winfo_manager() == ""
        app._toggle_drawer("log")
        assert app._active_drawer is None
        assert app._drawer.winfo_manager() == ""
    finally:
        app.destroy()


@pytest.mark.gui
@GUI_REQUIRES_DISPLAY
def test_starting_a_run_updates_the_buttons_and_keeps_the_drawer(tmp_path: Path, monkeypatch) -> None:
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    (inputs / "sub-001_GM_masked.nii.gz").write_bytes(b"nifti")

    class FakeThread:
        def __init__(self, target: object, args: tuple[object, ...], daemon: bool) -> None:
            self._args = args

        def start(self) -> None:
            return None

    monkeypatch.setattr(gui_module.threading, "Thread", FakeThread)
    app = _make_gui()
    try:
        app.vars["input_glob"].set(str(inputs / "*_GM_masked.nii.gz"))
        app.vars["out_dir"].set(str(tmp_path / "out"))
        app._select_drawer("cli")
        app._run_clicked()
        assert app.is_running is True
        assert app._active_drawer == "cli"
        assert app.headline_label.cget("text") == "Preparing the run"
        assert str(app.stop_button.cget("state")) == "normal"
        assert app.run_button.cget("text") == "Running…"
        assert str(app.run_button.cget("state")) == "disabled"
    finally:
        app.is_running = False
        app.destroy()


@pytest.mark.gui
@GUI_REQUIRES_DISPLAY
def test_environment_lists_guidance_only_for_partial_or_missing(monkeypatch) -> None:
    app = _make_gui()

    def texts(states: dict[str, str]) -> list[str]:
        monkeypatch.setattr(
            gui_module, "runtime_status_state", lambda item, classifier_required=False: states.get(item.key, "ready")
        )
        app._refresh_runtime_status()
        return [child.cget("text") for child in app.asset_frame.winfo_children()]

    try:
        assert texts({}) == [
            "DGN models", "✓ Ready", "Atlas", "✓ Ready", "Classifier", "✓ Ready", "PyTorch", "✓ Ready",
        ]
        assert "Optional" in texts({"classifier": "optional"})
        assert len(texts({"classifier": "optional"})) == 8
        assert len(texts({"dgn": "missing", "atlas": "partial"})) == 10
        assert app.env_note.cget("text") == "! Models are incomplete or not downloaded"
        texts({"torch": "missing"})
        assert app.env_note.cget("text") == "! PyTorch is missing, so runs will fail"
        assert app.env_note.cget("text_color") == gui_module.DANGER_FG
    finally:
        app.destroy()


# These two use plain Tk canvases, so they check what is really drawn.
def _stage_widget(factory):
    root = gui_module.tk.Tk()
    root.geometry("900x620+0+0")
    widget = factory(root, gui_module._stage_colors, lambda size, weight, digits: ("Segoe UI", -size, weight))
    widget.pack(fill="both", expand=True)
    root.update()
    return root, widget


@pytest.mark.gui
@GUI_REQUIRES_DISPLAY
def test_rail_draws_every_step_and_shortens_labels_when_narrow() -> None:
    Rail, Step = gui_stage_module.StepRail, gui_stage_module.RailStep
    root, rail = _stage_widget(lambda *a: Rail(*a, lambda: 1.0))
    try:
        steps = tuple(
            Step(key, gui_module.translate(f"stage_{key}"), gui_module.translate(f"short_{key}"))
            for key in gui_module.RUN_STEPS
        )
        rail.set_steps(steps)
        rail.set_states(
            {"l_to_r": "done", "r_to_l": "active", "roi": "skipped"}, {"l_to_r": 1.0, "r_to_l": 0.5}
        )
        assert _canvas_texts(rail, "label") == [
            "✓ Right hemisphere", "● Left hemisphere", "Merge", "– ROI table", "Summary",
        ]
        root.geometry("380x620")
        root.update()
        assert _canvas_texts(rail, "label")[0] == "✓ Right"
        boxes = [rail.bbox(item) for item in rail.find_withtag("label")]
        assert all(left[2] <= right[0] for left, right in zip(boxes, boxes[1:]))
    finally:
        root.destroy()


@pytest.mark.gui
@GUI_REQUIRES_DISPLAY
def test_section_draws_counts_caption_and_picture() -> None:
    pytest.importorskip("PIL")
    View, Side = gui_stage_module.SectionView, gui_stage_module.SideStatus
    path = gui_icon_path(gui_module.SECTION_CELLS_FILE)
    assert path is not None
    root, view = _stage_widget(lambda m, colors, fonts: View(m, path, colors, fonts, lambda: 1.0))
    try:
        left = Side("Left", "from the right", "In progress", "12/24", 0.5)
        right = Side("Right", "from the left", "✓ Done", "24/24", 1.0)
        view.set_status(left, right, "Color shows finished scans.")
        assert view.has_picture()
        assert {"12/24", "24/24", "✓ Done", "from the left", "Color shows finished scans."} <= set(_canvas_texts(view))
        # Narrow: the side notes give way, the caption and counts stay.
        root.geometry("330x620")
        root.update()
        view.redraw()
        texts = set(_canvas_texts(view))
        assert "from the left" not in texts
        assert {"12/24", "Color shows finished scans."} <= texts
        # Too short for the picture: one line per side.
        root.geometry("900x120")
        root.update()
        view.redraw()
        assert not view.has_picture()
        assert _canvas_texts(view) == ["Left  12/24  In progress", "Right  24/24  ✓ Done"]
    finally:
        root.destroy()


@pytest.mark.gui
@GUI_REQUIRES_DISPLAY
def test_section_without_artwork_still_shows_the_counts(tmp_path: Path) -> None:
    View, Side = gui_stage_module.SectionView, gui_stage_module.SideStatus
    root, view = _stage_widget(lambda m, colors, fonts: View(m, tmp_path / "none.npz", colors, fonts, lambda: 1.0))
    try:
        view.set_status(Side("Left", "", "", "3/8", 0.4), Side("Right", "", "", "8/8", 1.0), "Caption")
        assert not view.has_picture()
        assert {"3/8", "8/8"} <= set(_canvas_texts(view))
    finally:
        root.destroy()


def test_stain_fraction_colors_only_its_own_hemisphere() -> None:
    np = pytest.importorskip("numpy")
    pytest.importorskip("PIL")
    cells = gui_stage_module.load_cells(gui_icon_path(gui_module.SECTION_CELLS_FILE))
    grey, blue, red = ("#808080",) * 2, ("#0000FF",) * 2, ("#FF0000",) * 2

    def stained(left: float, right: float) -> tuple[int, int, int, int]:
        image = np.asarray(gui_stage_module.render_section(cells, 2.0, "#FFFFFF", grey, blue, red, left, right)).astype(int)
        middle = image.shape[1] // 2
        is_blue = (image[..., 2] - image[..., 0]) > 100
        is_red = (image[..., 0] - image[..., 2]) > 100
        return tuple(int(mask.sum()) for mask in (is_blue[:, :middle], is_blue[:, middle:], is_red[:, :middle], is_red[:, middle:]))

    assert stained(0.0, 0.0) == (0, 0, 0, 0)
    half, full = stained(0.5, 0.0), stained(1.0, 1.0)
    assert half[0] > 0 and half[1:] == (0, 0, 0)
    assert full[0] > 1.5 * half[0] and full[3] > 0
    # Left dye never lands on the right side, or the reverse (1 px of midline aside).
    assert full[1] <= full[0] * 0.02 and full[2] <= full[3] * 0.02
