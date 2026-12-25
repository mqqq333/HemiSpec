from __future__ import annotations

import contextlib
import importlib.resources
import importlib.util
import io
import locale
import math
import os
import queue
import re
import subprocess
import sys
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
import traceback
from concurrent.futures import CancelledError
from dataclasses import dataclass, fields, replace
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import Callable

from .api import (
    default_input_glob,
    discover_local_dgn_bundles,
    resolve_classifier_model_dir,
    resolve_dgn_model_root,
    resolve_glasser_atlas_path,
    resolve_glasser_label_table,
)
from .gui_stage import MIN_SECTION_HEIGHT, RailStep, SectionView, SideStatus, StepRail
from .hemisphere_classifier import discover_classifier_models
from .io import list_from_glob
from .workflow import BilateralWorkflowConfig, BilateralWorkflowResult, run_bilateral_workflow

try:  # optional dependency: installed with hemispec-toolkit[gui]
    import customtkinter as ctk
except ImportError:  # pragma: no cover - exercised only on machines without GUI extra
    ctk = None  # type: ignore[assignment]


APP_TITLE = "HemiSpec"
APP_SUBTITLE = "ANS/RNS Generation Workbench"
SCROLL_INCREMENT_PX = 12
DEFAULT_WINDOW_SIZE = (1240, 800)
MIN_WINDOW_SIZE = (900, 560)
# Spec section 7.1: target = min(cap, fraction * logical work area); the minimum
# is min(cap, logical work area - 32). Both are computed in logical units.
WINDOW_TARGET_FRACTIONS = (0.94, 0.92)
MIN_WINDOW_INSET_PX = 32
# Smallest logical work area the two-column layout fits; below it the whole UI
# is scaled down instead of overlapping.
MIN_WORK_AREA = (932, 440)
APP_DESCRIPTION = (
    "Generate voxel-wise reconstruction-derived hemispheric specificity maps from "
    "preprocessed GM inputs using the packaged HemiSpec workflow."
)
PREPROCESS_NOTE = (
    "Input files should be preprocessed grey-matter maps, typically ending with "
    "*_GM_masked.nii.gz. Run the packaged preprocessing script before this step."
)

DEFAULT_INPUT_GLOB = default_input_glob()
DEFAULT_DGN_MODEL_ROOT = str(resolve_dgn_model_root())
DEFAULT_GLASSER_ATLAS = str(resolve_glasser_atlas_path())
DEFAULT_GLASSER_LABEL_TABLE = str(resolve_glasser_label_table())
DEFAULT_CLASSIFIER_MODEL_DIR = str(resolve_classifier_model_dir())
_TORCH_AVAILABLE_CACHE: bool | None = None

WORKFLOW_VISIBLE_FIELDS = (
    "input_glob",
    "out_dir",
    "export_roi_table",
    "roi_atlas",
    "roi_label_table",
    "run_classifier",
    "run_trt",
    "keep_intermediate",
)
WORKFLOW_ENCAPSULATED_FIELDS = (
    "model_root",
    "device",
    "roi_stat",
    "classifier_model_dir",
    "classifier_mode",
    "export_voxelwise",
    "write_nan_outside",
    "trt_file_regex",
    "trt_session_a",
    "trt_session_b",
    "gm_thresh",
    "eps",
    "pred_suffix",
    "actual_suffix",
    "clip_low",
    "clip_high",
    "verbose_every",
)
WORKFLOW_REQUIRED_FIELDS = WORKFLOW_VISIBLE_FIELDS + WORKFLOW_ENCAPSULATED_FIELDS

ENCAPSULATED_DEFAULTS = {
    "model_root": DEFAULT_DGN_MODEL_ROOT,
    "device": "auto",
    "roi_stat": "mean",
    "classifier_model_dir": DEFAULT_CLASSIFIER_MODEL_DIR,
    "classifier_mode": "single",
    "export_voxelwise": True,
    "write_nan_outside": True,
    "trt_file_regex": r"(sub-MSC\d+).*?(run-\d+)",
    "trt_session_a": "run-01",
    "trt_session_b": "run-02",
    "gm_thresh": 0.15,
    "eps": 1e-6,
    "pred_suffix": "_PRED_LR_full",
    "actual_suffix": "",
    "clip_low": None,
    "clip_high": None,
    "verbose_every": 50,
}

# Design tokens: design spec section 1.7. Blue is the left hemisphere, purple the
# right; danger red is a separate role, so a side color never means "failed".
@dataclass(frozen=True)
class Theme:
    """One GUI color theme. Every field after ``appearance`` is a hex color."""

    id: str
    name_en: str
    name_zh: str
    appearance: str
    stage: str
    panel: str
    field: str
    hover: str
    line: str
    control: str
    track: str
    ink: str
    ink_hover: str
    ink_soft: str
    on_ink: str
    focus: str
    left_dye: str
    left_dye_deep: str
    left_text: str
    right_dye: str
    right_dye_deep: str
    right_text: str
    cell: str
    cell_deep: str
    success_fg: str
    warning_fg: str
    danger_fg: str
    log_bg: str


THEME_LIGHT = Theme(
    id="light",
    name_en="Light",
    name_zh="浅色",
    appearance="light",
    stage="#F8F7FB",
    panel="#E8E5F0",
    field="#FFFFFF",
    hover="#D9D4E6",
    line="#CFC9DE",
    control="#79718F",
    track="#DAD5E6",
    ink="#231A3D",
    ink_hover="#43376B",
    ink_soft="#4B4762",
    on_ink="#FFFFFF",
    focus="#3B78CF",
    left_dye="#3B78CF",
    left_dye_deep="#163A86",
    left_text="#2259AE",
    right_dye="#BC4AA4",
    right_dye_deep="#74206A",
    right_text="#97307F",
    cell="#CFC9DE",
    cell_deep="#B6AFCB",
    success_fg="#1F6B45",
    warning_fg="#7A4A00",
    danger_fg="#A3201A",
    log_bg="#FFFFFF",
)

THEME_DARK = Theme(
    id="dark",
    name_en="Dark",
    name_zh="深色",
    appearance="dark",
    stage="#0D0B16",
    panel="#1A1727",
    field="#272338",
    hover="#332D49",
    line="#332D49",
    control="#8D86A6",
    track="#3A3450",
    ink="#F0EDF8",
    ink_hover="#CFC8E2",
    ink_soft="#C1BDD3",
    on_ink="#1A1727",
    focus="#3D86F0",
    left_dye="#8CC4FF",
    left_dye_deep="#5C9DF7",
    left_text="#7DB6FF",
    right_dye="#FF9DE6",
    right_dye_deep="#EE72CE",
    right_text="#F488D6",
    cell="#4F4A68",
    cell_deep="#5F5978",
    success_fg="#5FD39A",
    warning_fg="#F2B84B",
    danger_fg="#FF8A80",
    log_bg="#14111F",
)

THEMES: dict[str, Theme] = {theme.id: theme for theme in (THEME_LIGHT, THEME_DARK)}
DEFAULT_THEME = "light"

# Header marks (transparent 256x256 PNGs in resources/gui). The window/EXE icon
# is separate and stays hemispec.ico / hemispec.png.
THEME_MARK_FILES: dict[str, str] = {
    "light": "hemispec_mark_light.png",
    "dark": "hemispec_mark_dark.png",
}
SECTION_CELLS_FILE = "section_cells.npz"

STAGE = THEME_LIGHT.stage
PANEL = THEME_LIGHT.panel
FIELD = THEME_LIGHT.field
HOVER = THEME_LIGHT.hover
LINE = THEME_LIGHT.line
CONTROL = THEME_LIGHT.control
TRACK = THEME_LIGHT.track
INK = THEME_LIGHT.ink
INK_HOVER = THEME_LIGHT.ink_hover
INK_SOFT = THEME_LIGHT.ink_soft
ON_INK = THEME_LIGHT.on_ink
FOCUS = THEME_LIGHT.focus
LEFT_DYE = THEME_LIGHT.left_dye
LEFT_DYE_DEEP = THEME_LIGHT.left_dye_deep
LEFT_TEXT = THEME_LIGHT.left_text
RIGHT_DYE = THEME_LIGHT.right_dye
RIGHT_DYE_DEEP = THEME_LIGHT.right_dye_deep
RIGHT_TEXT = THEME_LIGHT.right_text
CELL = THEME_LIGHT.cell
CELL_DEEP = THEME_LIGHT.cell_deep
SUCCESS_FG = THEME_LIGHT.success_fg
WARNING_FG = THEME_LIGHT.warning_fg
DANGER_FG = THEME_LIGHT.danger_fg
LOG_BG = THEME_LIGHT.log_bg

_THEME_COLOR_FIELDS: tuple[str, ...] = tuple(
    field.name for field in fields(Theme) if field.name not in ("id", "name_en", "name_zh", "appearance")
)


def apply_theme_globals(theme_id: str) -> None:
    """Point every UPPERCASE color constant at ``THEMES[theme_id]``.

    Widgets read these module globals when they are built, so switching the
    globals and rebuilding the window re-skins the whole UI. This also selects
    the customtkinter appearance mode named by the theme.
    """

    theme = THEMES[theme_id]
    globals_ = globals()
    for name in _THEME_COLOR_FIELDS:
        globals_[name.upper()] = getattr(theme, name)
    ctk.set_appearance_mode(theme.appearance)


def _stage_colors() -> dict[str, object]:
    """Current theme colors in the form the run-area canvases read."""

    return {
        "stage": STAGE,
        "track": TRACK,
        "control": CONTROL,
        "ink": INK,
        "ink_soft": INK_SOFT,
        "danger": DANGER_FG,
        "left_text": LEFT_TEXT,
        "right_text": RIGHT_TEXT,
        "cell": (CELL, CELL_DEEP),
        "left": (LEFT_DYE, LEFT_DYE_DEEP),
        "right": (RIGHT_DYE, RIGHT_DYE_DEEP),
    }


# Layout: a fixed settings column on the left, the run area on the right.
PANEL_WIDTH = 348
PANEL_PAD_X = 24
PANEL_TEXT_WIDTH = PANEL_WIDTH - 2 * PANEL_PAD_X - 12
STAGE_PAD_X = 40
STAGE_MIN_WIDTH = 480

# Toggle capsule geometry in logical units.
TOGGLE_TRACK_W = 40
TOGGLE_TRACK_H = 22
TOGGLE_KNOB = 16
TOGGLE_INSET = 3
TOGGLE_FOCUS_RING = 2

# Spec section 7.2/7.3 timing and live-status constants.
MATCH_DEBOUNCE_MS = 300
COPY_FEEDBACK_MS = 1500
ELAPSED_TICK_MS = 1000
AUTOSCROLL_SLACK = 0.01

# Workflow steps in run order. Classifier and test-retest join the rail only when
# they are switched on.
RUN_STEPS = ("l_to_r", "r_to_l", "merge", "roi", "summary")
OPTIONAL_STEPS = ("classifier", "trt")

TRANSLATIONS: dict[str, tuple[str, str]] = {
    # Settings column
    "input_title": ("Gray-matter maps", "灰质图"),
    "input_hint": (
        "Preprocessed *_GM_masked.nii.gz files, not raw T1 scans.",
        "需要预处理后的 *_GM_masked.nii.gz，不能直接用原始 T1。",
    ),
    "input_match_count": ("{n} files found", "找到 {n} 个文件"),
    "input_no_matches": ("No matching files", "没有匹配的文件"),
    "output_title": ("Save results to", "结果保存到"),
    "output_hint": ("Use a new or empty folder for each run.", "每次运行请用新的或空的文件夹。"),
    "also_title": ("Options", "可选内容"),
    "switch_roi": ("ROI table", "ROI 表"),
    "switch_classifier": ("Hemisphere classifier check", "半球分类器验证"),
    "note_classifier": ("Uses the ROI table and turns it on.", "需要 ROI 表，会一并打开。"),
    "switch_trt": ("Test–retest reliability", "重测信度"),
    "note_trt": ("Needs two sessions per participant.", "每位被试需要两次扫描。"),
    "switch_keep": ("Keep intermediate files", "保留中间文件"),
    "note_keep": (
        "Reconstructions and one-direction maps. Deleted at the end if off.",
        "重建结果和单方向指标图。\n关闭时，运行成功后会删除。",
    ),
    "atlas_ready": ("Atlas: {name}", "图谱：{name}"),
    "atlas_no_labels": (
        "Atlas: {name}. No label table, so regions are numbered.",
        "图谱：{name}。没有标签表，脑区只有编号。",
    ),
    "atlas_missing": (
        "No atlas file found. Choose one, or the table is skipped.",
        "没有找到图谱文件。请选择一个，否则不会生成 ROI 表。",
    ),
    "atlas_change": ("Change atlas", "更换图谱"),
    "atlas_hide": ("Hide atlas files", "收起图谱文件"),
    "field_atlas": ("Atlas (NIfTI)", "图谱（NIfTI）"),
    "field_labels": ("Label table", "标签表"),
    "env_title": ("Environment", "运行环境"),
    "mode_lightweight": ("Lightweight", "轻量模式"),
    "mode_model_enabled": ("Model-enabled", "完整模型"),
    "chip_ready": ("Ready", "就绪"),
    "chip_partial": ("Partial", "部分缺失"),
    "chip_missing": ("Missing", "缺失"),
    "chip_optional": ("Optional", "可选"),
    "asset_dgn": ("DGN models", "DGN 模型"),
    "asset_atlas": ("Atlas", "脑区图谱"),
    "asset_classifier": ("Classifier", "分类器"),
    "asset_torch": ("PyTorch", "PyTorch"),
    # What to know before pressing Run, most serious first
    "env_no_torch": ("PyTorch is missing, so runs will fail", "缺少 PyTorch，无法完成运行"),
    "env_classifier_atlas": (
        "The classifier check needs an atlas",
        "半球分类器验证需要图谱",
    ),
    "env_no_models": ("Models are incomplete or not downloaded", "模型不完整或尚未下载"),
    "env_no_atlas": ("No atlas, so no ROI table", "没有图谱，不会生成 ROI 表"),
    "env_ready": ("Environment ready", "运行环境就绪"),
    "env_details": ("Details", "详情"),
    # Buttons
    "button_browse": ("Browse", "浏览"),
    "button_open_folder": ("Open", "打开"),
    "button_refresh": ("Check again", "重新检查"),
    "button_run": ("Run", "开始运行"),
    "button_run_count": ("Run {scans}", "运行 {scans}"),
    "button_running": ("Running…", "运行中…"),
    "button_stop": ("Stop", "停止"),
    "button_stop_requested": ("Stopping…", "正在停止…"),
    "button_copy": ("Copy command", "复制命令"),
    "button_copy_log": ("Copy log", "复制日志"),
    "button_copied": ("Copied ✓", "已复制 ✓"),
    "button_clear": ("Clear log", "清空日志"),
    "button_open": ("Open results", "打开结果"),
    "log_show": ("Show log", "显示日志"),
    "log_hide": ("Hide log", "收起日志"),
    "cli_show": ("Show command", "显示命令"),
    "cli_hide": ("Hide command", "收起命令"),
    # Run area
    "scans_one": ("{n} scan", "{n} 份扫描"),
    "scans_many": ("{n} scans", "{n} 份扫描"),
    "head_choose": ("Choose gray-matter maps to start", "先选择灰质图"),
    "head_ready": ("Ready to run {scans}", "可以运行 {scans}"),
    "head_prepare": ("Preparing the run", "正在准备运行"),
    "head_models": ("Preparing the models", "正在准备模型"),
    "head_l_to_r": ("Reconstructing the right hemisphere", "正在重建右半球"),
    "head_r_to_l": ("Reconstructing the left hemisphere", "正在重建左半球"),
    "head_merge": ("Merging both hemispheres", "正在合并左右半球"),
    "head_roi": ("Writing the ROI table", "正在生成 ROI 表"),
    "head_summary": ("Writing the summary", "正在写入汇总"),
    "head_classifier": ("Checking with the hemisphere classifier", "正在进行半球分类器验证"),
    "head_trt": ("Measuring test–retest reliability", "正在计算重测信度"),
    "head_stopping": ("Stopping after the current file", "完成当前文件后停止"),
    "head_closing": ("Closing after the current file", "完成当前文件后关闭"),
    "head_stopped": ("Run stopped", "运行已停止"),
    "head_failed": ("Run failed at: {step}", "运行失败，停在：{step}"),
    "head_failed_scan": ("Run failed at: {step}, scan {n} of {total}", "运行失败，停在：{step}，第 {n}/{total} 份"),
    "head_done": ("Finished {scans} in {clock}", "{scans}已完成，用时 {clock}"),
    "idle_note": (
        "Each hemisphere is reconstructed from the other, then compared to give ANS and RNS maps.",
        "用一侧半球重建另一侧，再与实际图像比较，得到 ANS 和 RNS 图。",
    ),
    "done_note": ("ANS and RNS maps are in {path}", "ANS 和 RNS 图保存在 {path}"),
    "kept_note": (
        "Files written so far stay in the output folder. A new run starts from the first scan.",
        "已写入的文件保留在输出文件夹中。重新运行会从第一份扫描开始。",
    ),
    "current_file": ("Current file: {name}", "当前文件：{name}"),
    "computing_note": ("Computing ANS and RNS for this hemisphere", "正在计算这一侧的 ANS 和 RNS"),
    "progress_counted": (
        "{done} of {total} · {percent} of this step · {clock} elapsed",
        "已完成 {done}/{total} · 本步骤 {percent} · 已用 {clock}",
    ),
    "progress_clock": ("{clock} elapsed", "已用 {clock}"),
    "section_caption": (
        "Color shows finished scans, not a measurement.",
        "颜色只表示完成进度，不是测量结果。",
    ),
    "side_left": ("Left", "左半球"),
    "side_right": ("Right", "右半球"),
    "side_from_right": ("reconstructed from the right", "由右半球重建"),
    "side_from_left": ("reconstructed from the left", "由左半球重建"),
    "side_waiting": ("Waiting", "等待中"),
    "side_active": ("In progress", "进行中"),
    "side_done": ("✓ Done", "✓ 已完成"),
    "side_stopped": ("Stopped here", "停在这里"),
    # Step names, also used for the rail
    "stage_l_to_r": ("Right hemisphere", "右半球"),
    "stage_r_to_l": ("Left hemisphere", "左半球"),
    "stage_merge": ("Merge", "合并"),
    "stage_roi": ("ROI table", "ROI 表"),
    "stage_summary": ("Summary", "汇总"),
    "stage_classifier": ("Classifier", "分类器"),
    "stage_trt": ("Test–retest", "重测信度"),
    "stage_queued": ("Preparation", "准备"),
    "short_l_to_r": ("Right", "右"),
    "short_r_to_l": ("Left", "左"),
    "short_merge": ("Merge", "合并"),
    "short_roi": ("ROI", "ROI"),
    "short_summary": ("Sum.", "汇总"),
    "short_classifier": ("Class.", "分类"),
    "short_trt": ("Retest", "重测"),
    # Dialogs
    "dialog_no_inputs_title": ("No input files", "没有输入文件"),
    "dialog_no_inputs_body": (
        "No input files match: {glob}",
        "没有找到匹配的输入文件：{glob}",
    ),
    "dialog_nonempty_output_title": ("Output folder not empty", "输出文件夹非空"),
    "dialog_nonempty_output_body": (
        "The output folder is not empty. Existing files may be overwritten. Continue?",
        "输出文件夹非空，已有文件可能被覆盖。继续吗？",
    ),
    "dialog_invalid_title": ("Invalid HemiSpec configuration", "HemiSpec 配置无效"),
    "dialog_cli_title": ("Cannot build CLI command", "无法生成 CLI 命令"),
    "dialog_open_title": ("Cannot open output folder", "无法打开输出文件夹"),
    "dialog_close_title": ("HemiSpec is running", "HemiSpec 正在运行"),
    "dialog_close_body": (
        "A run is still in progress. Stop it and exit?",
        "任务仍在运行。要停止并退出吗？",
    ),
}

_STAGE_KEYS = {step: f"stage_{step}" for step in RUN_STEPS + OPTIONAL_STEPS}
# Hemisphere filled in by each reconstruction step: L→R predicts the right side.
SIDE_OF_STEP = {"l_to_r": "right", "r_to_l": "left"}

_WORKFLOW_STAGE_PATTERNS = (
    (r"\[workflow\]\s+Running L_to_R inference and metrics", "l_to_r"),
    (r"\[workflow\]\s+Running R_to_L inference and metrics", "r_to_l"),
    (r"\[workflow\]\s+Merging bilateral subject maps", "merge"),
    (r"\[workflow\]\s+Exporting bilateral ROI table", "roi"),
    (r"\[workflow\]\s+Writing subject metric summary", "summary"),
    (r"\[workflow\]\s+Running hemisphere-classifier validation", "classifier"),
    (r"\[workflow\]\s+Running TRT reliability validation", "trt"),
)
_INFER_RE = re.compile(
    r"\[infer\]\s+(?P<direction>L_to_R|R_to_L)\s+(?P<current>\d+)/(?P<total>\d+)\s+"
    r"(?P<phase>start|done)\s+(?P<name>.+)"
)
_MERGE_RE = re.compile(r"\[merge\]\s+(?P<current>\d+)/(?P<total>\d+)\s*(?P<name>.*)")


@dataclass(frozen=True)
class ProgressUpdate:
    """Parsed stage/progress information from one workflow log line."""

    stage: str
    detail: str = ""
    current: int | None = None
    total: int | None = None

    @property
    def fraction(self) -> float | None:
        if self.current is None or not self.total:
            return None
        return max(0.0, min(1.0, self.current / self.total))


def parse_progress_line(line: str) -> ProgressUpdate | None:
    """Parse one HemiSpec workflow log line into a stage and optional progress.

    The parser is intentionally pure so it can be tested without Tk or a display.
    Logging itself remains English, as required by the CLI/log contract.
    """

    text = line.strip()
    if not text:
        return None

    infer = _INFER_RE.search(text)
    if infer:
        direction = infer.group("direction")
        stage = "l_to_r" if direction == "L_to_R" else "r_to_l"
        detail = f"{infer.group('phase')} {infer.group('name')}"
        return ProgressUpdate(
            stage=stage,
            detail=detail,
            current=int(infer.group("current")),
            total=int(infer.group("total")),
        )

    merge = _MERGE_RE.search(text)
    if merge:
        return ProgressUpdate(
            stage="merge",
            detail=merge.group("name").strip(),
            current=int(merge.group("current")),
            total=int(merge.group("total")),
        )

    for pattern, stage in _WORKFLOW_STAGE_PATTERNS:
        if re.search(pattern, text):
            return ProgressUpdate(stage=stage, detail="")

    return None


def parse_stage_line(line: str) -> ProgressUpdate | None:
    """Backward-friendly alias for callers that only need stage parsing."""

    return parse_progress_line(line)


def stage_display(stage: str, language: str = "en") -> str:
    """Return the localized display label for a parsed stage code."""

    key = _STAGE_KEYS.get(stage, "stage_queued")
    return translate(key, language)


def translate(key: str, language: str = "en") -> str:
    """Return one UI string in English or Chinese.

    Logs, filesystem paths, and the equivalent CLI command are always emitted in
    English and never pass through this function.
    """

    english, chinese = TRANSLATIONS.get(key, (key, key))
    return chinese if language.lower().startswith("zh") else english


_FONT_FAMILIES = {
    "en": ("Segoe UI", "Microsoft YaHei UI", "Helvetica Neue", "Arial"),
    "zh": ("Microsoft YaHei UI", "Segoe UI", "Helvetica Neue", "Arial"),
}
_FONT_FAMILIES_DARWIN = {
    "en": ("SF Pro Text", "Helvetica Neue", "Arial"),
    "zh": ("PingFang SC", "Hiragino Sans GB", "Helvetica Neue", "Arial"),
}
# Headlines and the large counts.
_DISPLAY_FAMILIES = ("Bahnschrift", "DIN Alternate", "Segoe UI Semibold", "Helvetica Neue", "Arial")
_MONO_FAMILIES = ("Cascadia Code", "Cascadia Mono", "Consolas", "Courier New")


def _first_available_family(families: tuple[str, ...], available: set[str] | None) -> str:
    if not available:
        return families[0]
    lowered = {name.lower(): name for name in available}
    for family in families:
        if family.lower() in lowered:
            return lowered[family.lower()]
    return families[0]


def gui_font_families(
    language: str = "en", mono: bool = False, available: set[str] | None = None, display: bool = False
) -> str:
    """Return the GUI font family for the current OS and language."""

    if mono:
        return _first_available_family(_MONO_FAMILIES, available)
    zh = str(language).lower().startswith("zh")
    if display and not zh:
        return _first_available_family(_DISPLAY_FAMILIES, available)
    if sys.platform == "darwin":
        return _first_available_family(_FONT_FAMILIES_DARWIN["zh" if zh else "en"], available)
    return _first_available_family(_FONT_FAMILIES["zh" if zh else "en"], available)


def default_ui_language() -> str:
    """Return the spec's default UI language: Chinese for a zh system locale.

    Spec section 7.3: Chinese if the system UI locale starts with "zh",
    otherwise EN. Windows exposes the authoritative value through
    ``GetUserDefaultUILanguage``; other platforms fall back to ``locale``.
    """

    if sys.platform.startswith("win"):
        try:
            import ctypes

            lang_id = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            if (int(lang_id) & 0x3FF) == 0x04:  # LANG_CHINESE
                return "zh"
            return "en"
        except Exception:
            pass
    for getter in (locale.getlocale, getattr(locale, "getdefaultlocale", None)):
        if getter is None:
            continue
        try:
            name = getter()[0] or ""
        except Exception:
            continue
        if str(name).lower().startswith("zh"):
            return "zh"
    for env_name in ("LANG", "LC_ALL", "LC_MESSAGES"):
        if str(os.environ.get(env_name, "")).lower().startswith("zh"):
            return "zh"
    return "en"


def ellipsize(text: str, limit: int = 72) -> str:
    """Trim one status detail line to the spec's ellipsized single-line form."""

    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[: max(0, limit - 1)] + "…"


def gui_resource_dir() -> Path | None:
    """Locate the packaged GUI resource directory in source and frozen builds."""

    candidates: list[Path] = []
    candidates.append(Path(__file__).resolve().parent / "resources" / "gui")
    if getattr(sys, "_MEIPASS", None):
        candidates.append(Path(sys._MEIPASS) / "hemispec" / "resources" / "gui")
    try:
        package_gui = importlib.resources.files("hemispec") / "resources" / "gui"
        candidates.append(Path(str(package_gui)))
    except (ImportError, ModuleNotFoundError, TypeError):
        pass
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    return None


def gui_icon_path(filename: str = "hemispec.png") -> Path | None:
    """Safely resolve a GUI icon, returning None when it is unavailable."""

    resource_dir = gui_resource_dir()
    if resource_dir is None:
        return None
    candidate = resource_dir / filename
    return candidate if candidate.is_file() else None


def gui_theme_mark_path(theme_id: str) -> Path | None:
    """Resolve the header mark PNG for ``theme_id``, or None when unavailable."""

    filename = THEME_MARK_FILES.get(theme_id)
    if filename is None:
        return None
    return gui_icon_path(filename)


def find_matching_inputs(input_glob: str) -> tuple[Path, ...]:
    """Return the files the workflow will process for this GM input glob.

    This uses the same matching as inference, where ``**`` covers exactly one
    folder level, so the count on screen is the count that runs.
    """

    pattern = _normalize_input_glob(input_glob)
    if not pattern:
        return ()
    return tuple(path for path in list_from_glob(pattern) if path.is_file())


def output_dir_is_nonempty(path: Path) -> bool:
    """Return True when an existing output path already contains entries."""

    return path.is_dir() and any(path.iterdir())


@dataclass(frozen=True)
class PreflightResult:
    """Outcome of run-time validation that the GUI can act on without dialogs."""

    matches: tuple[Path, ...]
    out_dir: Path | None = None
    requires_confirmation: bool = False


class NoInputFilesError(ValueError):
    """Raised when a glob is valid but matches no input files."""

    def __init__(self, input_glob: str) -> None:
        super().__init__(f"No input files matched: {input_glob}")
        self.input_glob = input_glob


def preflight_workflow_state(state: dict[str, object]) -> PreflightResult:
    """Validate run-time inputs that intentionally stay out of config previews.

    Blocking problems (missing or unmatched inputs, invalid output paths) raise.
    A non-empty output folder is *not* blocking: spec section 7.3 asks the user
    to confirm overwriting, so this returns ``requires_confirmation=True``.
    """

    values: dict[str, object] = dict(ENCAPSULATED_DEFAULTS)
    values.update(state)
    input_glob = _normalize_input_glob(str(values.get("input_glob", "")))
    if not input_glob:
        raise ValueError("GM input glob is required.")
    matches = find_matching_inputs(input_glob)
    if not matches:
        raise NoInputFilesError(input_glob)

    out_text = str(values.get("out_dir", "")).strip()
    if not out_text:
        raise ValueError("Output workspace is required.")
    out_dir = Path(out_text)
    if out_dir.exists() and not out_dir.is_dir():
        raise ValueError(f"Output workspace path is not a directory: {out_dir}")
    return PreflightResult(
        matches=matches,
        out_dir=out_dir,
        requires_confirmation=output_dir_is_nonempty(out_dir),
    )


def safe_match_count(input_glob: str) -> int | None:
    """Count matching input files without letting a bad glob break the UI."""

    try:
        return len(find_matching_inputs(input_glob))
    except (OSError, ValueError, re.error):
        return None


def match_count_display(count: int | None, language: str = "en") -> tuple[str, str]:
    """Return the spec section 7.2 live match text and its status color."""

    if count is None or count <= 0:
        return "! " + translate("input_no_matches", language), WARNING_FG
    return "✓ " + translate("input_match_count", language).format(n=count), SUCCESS_FG


def format_elapsed(seconds: float) -> str:
    """Format elapsed seconds as ``MM:SS``, or ``H:MM:SS`` from one hour up."""

    total = max(0, int(seconds))
    hours, rest = divmod(total, 3600)
    clock = f"{rest // 60:02d}:{rest % 60:02d}"
    return f"{hours}:{clock}" if hours else clock


def format_percent(fraction: float | None) -> str:
    """Format a 0..1 fraction as an integer percentage."""

    value = 0.0 if fraction is None else max(0.0, min(1.0, float(fraction)))
    return f"{int(value * 100 + 0.5)}%"


def scan_count_text(count: int, language: str = "en") -> str:
    """Return ``1 scan`` / ``24 scans`` in the UI language."""

    return translate("scans_one" if count == 1 else "scans_many", language).format(n=count)


def run_progress_text(
    finished: int | None, total: int | None, elapsed_seconds: float, language: str = "en"
) -> str:
    """Return the progress line of a running step.

    The percentage always names its scope, because the run continues with other
    steps after the current one reaches 100%.
    """

    clock = format_elapsed(elapsed_seconds)
    if finished is None or not total:
        return translate("progress_clock", language).format(clock=clock)
    return translate("progress_counted", language).format(
        done=finished, total=total, percent=format_percent(finished / total), clock=clock
    )


def finished_count(update: ProgressUpdate) -> int | None:
    """Files finished according to one log line; a ``start`` line is not finished yet."""

    if update.current is None:
        return None
    return max(0, update.current - 1) if update.detail.startswith("start ") else update.current


def rail_states(
    steps: tuple[str, ...], current: str | None, phase: str, seen: set[str], disabled: set[str]
) -> dict[str, str]:
    """Return the state of every workflow step for the rail.

    ``seen`` holds the steps the log has reported. A step the run passed without
    reporting it (for example the ROI table when no atlas exists) counts as
    skipped, never as done.
    """

    position = steps.index(current) if current in steps else -1
    if phase == "done":
        position = len(steps)
    here = {"running": "active", "failed": "error", "stopped": "stopped"}.get(phase, "pending")
    states: dict[str, str] = {}
    for index, step in enumerate(steps):
        if index == position:
            states[step] = here
        elif step in disabled:
            states[step] = "skipped"
        elif index < position:
            states[step] = "done" if step in seen else "skipped"
        else:
            states[step] = "pending"
    return states


def environment_note(
    states: dict[str, str], *, atlas_found: bool, roi_enabled: bool, classifier_required: bool
) -> tuple[str, str]:
    """Return the most serious environment message as ``(translation key, level)``.

    ``states`` maps asset keys to ``runtime_status_state`` values.
    """

    if states.get("torch") != "ready":
        return "env_no_torch", "danger"
    if classifier_required and not atlas_found:
        return "env_classifier_atlas", "danger"
    if states.get("dgn") != "ready":
        return "env_no_models", "warning"
    if roi_enabled and not atlas_found:
        return "env_no_atlas", "warning"
    return "env_ready", "success"


def should_autoscroll(yview: tuple[float, float], slack: float = AUTOSCROLL_SLACK) -> bool:
    """Return True only when a text widget is already scrolled to the bottom."""

    try:
        _top, bottom = yview
    except (TypeError, ValueError):
        return True
    return float(bottom) >= 1.0 - slack


# Spec section 7.3 "Log tags": one Text tag per row of the table, plus the
# default ink-700 style for everything else.
LOG_TAG_DEFAULT = "log_default"
LOG_TAG_WORKFLOW = "log_workflow"
LOG_TAG_MODELS = "log_models"
LOG_TAG_WARNING = "log_warning"
LOG_TAG_ERROR = "log_error"
LOG_TAG_SUCCESS = "log_success"

LOG_TAG_ORDER = (
    LOG_TAG_WORKFLOW,
    LOG_TAG_MODELS,
    LOG_TAG_WARNING,
    LOG_TAG_ERROR,
    LOG_TAG_SUCCESS,
    LOG_TAG_DEFAULT,
)


def classify_log_line(line: str) -> str:
    """Return the spec section 7.3 log tag for one (possibly partial) line.

    Rows are matched top to bottom in the spec table's order, so the first row
    that matches wins: ``[workflow]``, ``[models]``, WARNING/warn,
    Error/Traceback/ERROR, the final success line, then the ink-700 default.
    """

    text = str(line)
    if "[workflow]" in text:
        return LOG_TAG_WORKFLOW
    if "[models]" in text:
        return LOG_TAG_MODELS
    lowered = text.lower()
    if "warning" in lowered or "warn" in lowered:
        return LOG_TAG_WARNING
    if "error" in lowered or "traceback" in lowered:
        return LOG_TAG_ERROR
    # The workflow's terminal success line is "[done] ... complete".
    if text.strip().startswith("[done]"):
        return LOG_TAG_SUCCESS
    return LOG_TAG_DEFAULT


def _apply_window_icon(window: tk.Misc) -> None:
    """Best-effort window icon loading that never blocks GUI startup."""

    ico_path = gui_icon_path("hemispec.ico")
    if sys.platform.startswith("win") and ico_path is not None:
        try:
            window.iconbitmap(str(ico_path))
            return
        except (tk.TclError, OSError):
            pass
    png_path = gui_icon_path("hemispec.png")
    if png_path is None:
        return
    try:
        image = tk.PhotoImage(master=window, file=str(png_path))
        window.iconphoto(True, image)
        setattr(window, "_hemispec_icon_image", image)
    except (tk.TclError, OSError):
        pass


def fit_window_geometry(
    work_area: tuple[int, int, int, int],
    scaling: float,
    preferred: tuple[int, int] = DEFAULT_WINDOW_SIZE,
    minimum: tuple[int, int] = MIN_WINDOW_SIZE,
    target_fractions: tuple[float, float] = WINDOW_TARGET_FRACTIONS,
    min_inset: int = MIN_WINDOW_INSET_PX,
) -> tuple[int, int, int, int, int, int]:
    """Fit a logical-size CTk window inside a physical monitor work area.

    Spec section 7.1: convert the physical work area to logical units by
    dividing by the window scaling factor ``s``, then target
    ``min(cap, fraction * logical work area)`` and set
    ``minsize = min(cap, logical work area - 32)``. CTk scales window
    width/height but leaves the ``+x+y`` part of the geometry string in
    physical pixels, so this returns logical dimensions plus physical
    placement. The pure helper is separate from Tk for headless tests.
    """

    area_left, area_top, area_width, area_height = (int(value) for value in work_area)
    scale = max(0.4, float(scaling))
    logical_width = max(320.0, area_width / scale)
    logical_height = max(240.0, area_height / scale)
    fraction_x, fraction_y = target_fractions
    target_width = min(int(preferred[0]), int(fraction_x * logical_width))
    target_height = min(int(preferred[1]), int(fraction_y * logical_height))
    # Spec section 7.1: minsize = min(cap, logical work area - 32). The result is
    # a floor for user resizing; raising the target to it only matters in
    # degenerate tiny work areas and keeps the window inside the work area.
    min_width = max(320, min(int(minimum[0]), int(logical_width) - int(min_inset)))
    min_height = max(240, min(int(minimum[1]), int(logical_height) - int(min_inset)))
    width = max(target_width, min_width)
    height = max(target_height, min_height)
    x = area_left + max(0, (area_width - round(width * scale)) // 2)
    y = area_top + max(0, (area_height - round(height * scale)) // 2)
    return width, height, x, y, min_width, min_height


def _windows_work_area(window: tk.Misc) -> tuple[int, int, int, int] | None:
    """Return the primary monitor work area in physical pixels on Windows."""

    if not sys.platform.startswith("win"):
        return None
    try:
        import ctypes
        from ctypes import wintypes

        rect = wintypes.RECT()
        if not ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0):
            return None
        return (rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top)
    except Exception:
        return None


def _window_scaling(window: tk.Misc) -> float:
    if ctk is None:
        return 1.0
    try:
        return float(ctk.ScalingTracker.get_window_scaling(window))
    except Exception:
        return 1.0


def fit_ui_scale(work_area: tuple[int, int, int, int], dpi_scaling: float) -> float:
    """Return the extra UI scale (0.6 to 1.0) that fits the layout on a small screen."""

    _left, _top, width, height = work_area
    dpi = max(0.4, float(dpi_scaling))
    return max(0.6, min(1.0, width / dpi / MIN_WORK_AREA[0], height / dpi / MIN_WORK_AREA[1]))


def apply_ui_scale(window: tk.Misc) -> None:
    """Scale the UI down when the DPI-scaled work area is too small for it."""

    work_area = _windows_work_area(window)
    if work_area is None:
        return
    scale = fit_ui_scale(work_area, ctk.ScalingTracker.get_window_dpi_scaling(window))
    if scale != ctk.ScalingTracker.widget_scaling:
        ctk.set_widget_scaling(scale)
        ctk.set_window_scaling(scale)


def apply_initial_window_geometry(window: tk.Misc) -> None:
    """Size and center the window inside the real DPI-scaled work area."""

    work_area = _windows_work_area(window)
    if work_area is None:
        width, height = DEFAULT_WINDOW_SIZE
        window.geometry(f"{width}x{height}")
        window.minsize(*MIN_WINDOW_SIZE)
        return
    width, height, x, y, min_width, min_height = fit_window_geometry(work_area, _window_scaling(window))
    window.geometry(f"{width}x{height}+{x}+{y}")
    window.minsize(min_width, min_height)


@dataclass(frozen=True)
class RuntimeAssetStatus:
    """Readiness record for GUI-visible runtime dependencies/assets."""

    key: str
    label: str
    ok: bool
    path: Path | None
    message: str
    guidance: str


def _is_torch_available() -> bool:
    """Return per-process torch availability without importing the heavy package."""

    global _TORCH_AVAILABLE_CACHE
    if _TORCH_AVAILABLE_CACHE is None:
        _TORCH_AVAILABLE_CACHE = importlib.util.find_spec("torch") is not None
    return _TORCH_AVAILABLE_CACHE


def build_runtime_asset_status(state: dict[str, object] | None = None) -> tuple[RuntimeAssetStatus, ...]:
    """Return GUI-ready status rows for optional runtime assets.

    The GUI keeps these checks shallow: it verifies paths, expected bundle
    layouts, and Python-package availability without loading large models or
    neuroimaging payloads.
    """

    values: dict[str, object] = dict(ENCAPSULATED_DEFAULTS)
    if state:
        values.update(state)

    model_root = _optional_path(str(values.get("model_root", DEFAULT_DGN_MODEL_ROOT)))
    classifier_dir = _optional_path(str(values.get("classifier_model_dir", DEFAULT_CLASSIFIER_MODEL_DIR)))
    classifier_mode = str(values.get("classifier_mode", ENCAPSULATED_DEFAULTS["classifier_mode"]))
    roi_atlas = _optional_path(str(values.get("roi_atlas", DEFAULT_GLASSER_ATLAS)))
    roi_label_table = _optional_path(str(values.get("roi_label_table", DEFAULT_GLASSER_LABEL_TABLE)))

    statuses = [
        _dgn_status(model_root),
        _atlas_status(roi_atlas, roi_label_table),
        _classifier_status(classifier_dir, classifier_mode),
        _torch_status(),
    ]
    return tuple(statuses)


def runtime_mode_label(statuses: tuple[RuntimeAssetStatus, ...]) -> str:
    """Return the GUI mode badge; classifier assets are intentionally optional."""

    by_key = {item.key: item for item in statuses}
    required = ("torch", "dgn", "atlas")
    if all(by_key.get(key) is not None and by_key[key].ok for key in required):
        return "Model-enabled"
    return "Lightweight"


def runtime_status_state(item: RuntimeAssetStatus, *, classifier_required: bool = False) -> str:
    """Classify one runtime asset row for the spec section 7.3 status chips."""

    if item.ok:
        return "ready"
    if item.key == "classifier" and not classifier_required:
        return "optional"
    if item.message.startswith("partial/") or item.message == "missing label table":
        return "partial"
    return "missing"


def runtime_mode_display(label: str, language: str = "en") -> str:
    """Translate the mode badge for display without changing the English contract."""

    key = {"Lightweight": "mode_lightweight", "Model-enabled": "mode_model_enabled"}.get(label)
    return translate(key, language) if key is not None else label


_RUNTIME_MESSAGE_ZH = {
    "missing model root": "模型根目录缺失",
    "missing/not downloaded model root path": "模型根目录缺失/未下载",
    "found atlas and label table": "已找到 atlas 与标签表",
    "missing atlas NIfTI": "缺少 atlas NIfTI",
    "missing label table": "缺少标签表",
    "missing atlas NIfTI, label table": "缺少 atlas NIfTI、标签表",
    "missing classifier path": "分类器路径缺失",
    "missing classifier model files": "分类器模型文件缺失",
    "missing/not downloaded classifier directory": "分类器目录缺失/未下载",
    "available": "可用",
    "missing": "缺失",
}

_RUNTIME_GUIDANCE_ZH = {
    "Use the default released DGN bundle, or set HEMISPEC_DGN_MODEL_ROOT for a custom bundle.": (
        "使用默认发布的 DGN 模型包，或通过 HEMISPEC_DGN_MODEL_ROOT 指定自定义模型包。"
    ),
    "Ready for DGN inference.": "已就绪，可进行 DGN 推理。",
    "Default installs auto-download released checkpoints on first model run; use --model-root only for custom bundles.": (
        "默认安装会在首次运行模型时自动下载已发布检查点；仅自定义模型包需要使用 --model-root。"
    ),
    "Ready for optional ROI export.": "已就绪，可进行可选 ROI 导出。",
    "Set HEMISPEC_GLASSER_ATLAS / HEMISPEC_GLASSER_LABEL_TABLE or browse custom ROI files.": (
        "设置 HEMISPEC_GLASSER_ATLAS / HEMISPEC_GLASSER_LABEL_TABLE，或浏览选择自定义 ROI 文件。"
    ),
    "Default installs auto-download the released classifier when validation is enabled.": (
        "默认安装会在启用验证时自动下载已发布分类器。"
    ),
    "Check classifier mode and bundle layout.": "请检查分类器模式与模型包目录结构。",
    "Ready when classifier validation is enabled.": "启用分类器验证后即可使用。",
    "Classifier validation is optional; the released bundle can auto-download when validation is enabled.": (
        "分类器验证为可选项；启用验证时已发布模型包可自动下载。"
    ),
    "DGN inference can use the installed torch runtime.": "DGN 推理可使用当前已安装的 torch 运行时。",
    "Start the GUI from an environment with torch, e.g. conda activate d2l, or install hemispec-toolkit[model].": (
        "请在已安装 torch 的环境中启动 GUI，例如 conda activate d2l，或安装 hemispec-toolkit[model]。"
    ),
}


def runtime_status_display(item: RuntimeAssetStatus, language: str = "en") -> tuple[str, str]:
    """Return localized display text for one English runtime-status record."""

    if not str(language).lower().startswith("zh"):
        return item.message, item.guidance

    message = _RUNTIME_MESSAGE_ZH.get(item.message)
    if message is None and item.message.startswith("found bilateral checkpoints ("):
        message = "已找到双侧检查点 (" + item.message[len("found bilateral checkpoints (") :]
    if message is None and item.message.startswith("partial/missing checkpoints ("):
        # Spec section 7.3 names this phrase exactly.
        message = "检查点不完整或缺失"
    if message is None and item.message.startswith("found ") and "model(s) for mode " in item.message:
        detail, _, mode = item.message[len("found ") :].partition(" model(s) for mode ")
        message = f"已找到 {detail} 模型（模式 {mode}）"
    if message is None and item.message.startswith("cannot inspect bundle ("):
        detail = item.message[len("cannot inspect bundle (") :].removesuffix(")")
        message = f"无法检查模型包（{detail}）"
    if message is None:
        message = item.message
    guidance = _RUNTIME_GUIDANCE_ZH.get(item.guidance, item.guidance)
    return message, guidance


def _dgn_status(model_root: Path | None) -> RuntimeAssetStatus:
    if model_root is None:
        return RuntimeAssetStatus(
            key="dgn",
            label="DGN model",
            ok=False,
            path=None,
            message="missing model root",
            guidance="Use the default released DGN bundle, or set HEMISPEC_DGN_MODEL_ROOT for a custom bundle.",
        )
    resolved_root = resolve_dgn_model_root(model_root)
    bundles = discover_local_dgn_bundles(model_root)
    missing = [direction for direction in ("L_to_R", "R_to_L") if direction not in bundles]
    if not missing:
        checkpoints = ", ".join(f"{direction}: {bundle.checkpoint.name}" for direction, bundle in sorted(bundles.items()))
        return RuntimeAssetStatus(
            key="dgn",
            label="DGN model",
            ok=True,
            path=resolved_root,
            message=f"found bilateral checkpoints ({checkpoints})",
            guidance="Ready for DGN inference.",
        )
    if model_root.exists():
        message = f"partial/missing checkpoints ({', '.join(missing)} missing)"
    else:
        message = "missing/not downloaded model root path"
    return RuntimeAssetStatus(
        key="dgn",
        label="DGN model",
        ok=False,
        path=resolved_root,
        message=message,
        guidance="Default installs auto-download released checkpoints on first model run; use --model-root only for custom bundles.",
    )


def _atlas_status(roi_atlas: Path | None, roi_label_table: Path | None) -> RuntimeAssetStatus:
    atlas_ok = roi_atlas is not None and roi_atlas.exists()
    label_ok = roi_label_table is not None and roi_label_table.exists()
    if atlas_ok and label_ok:
        return RuntimeAssetStatus(
            key="atlas",
            label="Glasser atlas",
            ok=True,
            path=roi_atlas,
            message="found atlas and label table",
            guidance="Ready for optional ROI export.",
        )
    missing = []
    if not atlas_ok:
        missing.append("atlas NIfTI")
    if not label_ok:
        missing.append("label table")
    return RuntimeAssetStatus(
        key="atlas",
        label="Glasser atlas",
        ok=False,
        path=roi_atlas or roi_label_table,
        message=f"missing {', '.join(missing)}",
        guidance="Set HEMISPEC_GLASSER_ATLAS / HEMISPEC_GLASSER_LABEL_TABLE or browse custom ROI files.",
    )


def _classifier_status(classifier_dir: Path | None, classifier_mode: str) -> RuntimeAssetStatus:
    if classifier_dir is None:
        return RuntimeAssetStatus(
            key="classifier",
            label="Classifier bundle",
            ok=False,
            path=None,
            message="missing classifier path",
            guidance="Default installs auto-download the released classifier when validation is enabled.",
        )
    try:
        models = discover_classifier_models(classifier_dir, ("ANS", "RNS"))
    except Exception as exc:
        return RuntimeAssetStatus(
            key="classifier",
            label="Classifier bundle",
            ok=False,
            path=classifier_dir,
            message=f"cannot inspect bundle ({exc})",
            guidance="Check classifier mode and bundle layout.",
        )
    if models:
        metrics = ", ".join(metric for metric, _path in models)
        return RuntimeAssetStatus(
            key="classifier",
            label="Classifier bundle",
            ok=True,
            path=classifier_dir,
            message=f"found {metrics} model(s) for mode {classifier_mode}",
            guidance="Ready when classifier validation is enabled.",
        )
    message = "missing classifier model files" if classifier_dir.exists() else "missing/not downloaded classifier directory"
    return RuntimeAssetStatus(
        key="classifier",
        label="Classifier bundle",
        ok=False,
        path=classifier_dir,
        message=message,
        guidance="Classifier validation is optional; the released bundle can auto-download when validation is enabled.",
    )


def _torch_status() -> RuntimeAssetStatus:
    if _is_torch_available():
        return RuntimeAssetStatus(
            key="torch",
            label="PyTorch",
            ok=True,
            path=None,
            message="available",
            guidance="DGN inference can use the installed torch runtime.",
        )
    return RuntimeAssetStatus(
        key="torch",
        label="PyTorch",
        ok=False,
        path=None,
        message="missing",
        guidance="Start the GUI from an environment with torch, e.g. conda activate d2l, or install hemispec-toolkit[model].",
    )


class MissingGuiDependency(RuntimeError):
    """Raised when the optional customtkinter GUI dependency is not installed."""


def ensure_gui_dependency() -> None:
    if ctk is None:
        raise MissingGuiDependency(
            "The HemiSpec GUI requires customtkinter. Install it with:\n"
            "  pip install hemispec-toolkit[gui]\n"
            "or from the repository with:\n"
            "  py -3.12 -m pip install -e .[gui]"
        )


def _optional_path(value: str) -> Path | None:
    text = value.strip()
    return Path(text) if text else None


def _normalize_input_glob(value: str) -> str:
    text = value.strip().strip('"').strip("'")
    path = Path(text)
    return str(path / "*_GM_masked.nii.gz") if path.is_dir() else text


def _path_exists_or_empty(value: str) -> bool:
    text = value.strip()
    return not text or Path(text).exists()


def default_output_dir() -> str:
    return str(Path.cwd() / "hemispec_outputs" / "gui_run")


def _speed_up_scroll(scrollable: object) -> None:
    canvas = getattr(scrollable, "_parent_canvas", None)
    if canvas is not None:
        canvas.configure(yscrollincrement=SCROLL_INCREMENT_PX)


def make_workflow_config(state: dict[str, object]) -> BilateralWorkflowConfig:
    """Convert GUI state into the single workflow config used by CLI/API.

    This is deliberately separate from widgets so tests can enforce the same
    validation rules even when GUI controls are refactored.
    """

    input_glob = _normalize_input_glob(str(state["input_glob"]))
    out_dir = str(state["out_dir"]).strip()
    export_roi_table = bool(state.get("export_roi_table", True))
    run_classifier = bool(state.get("run_classifier", False))
    run_trt = bool(state.get("run_trt", False))

    if not input_glob:
        raise ValueError("GM input glob is required.")
    if not out_dir:
        raise ValueError("Output workspace is required.")

    if run_classifier:
        export_roi_table = True

    roi_atlas = _optional_path(str(state.get("roi_atlas", ""))) if export_roi_table or run_classifier else None
    roi_label_table = _optional_path(str(state.get("roi_label_table", ""))) if export_roi_table or run_classifier else None
    if run_classifier and roi_atlas is not None and not roi_atlas.exists():
        raise ValueError(f"Classifier validation requires an existing ROI atlas: {roi_atlas}")

    clip_low = state.get("clip_low", ENCAPSULATED_DEFAULTS["clip_low"])
    clip_high = state.get("clip_high", ENCAPSULATED_DEFAULTS["clip_high"])
    clip_recon = None
    if clip_low is not None and clip_high is not None:
        clip_recon = (float(clip_low), float(clip_high))

    return BilateralWorkflowConfig(
        input_glob=input_glob,
        out_dir=Path(out_dir),
        model_root=_optional_path(str(state.get("model_root", ENCAPSULATED_DEFAULTS["model_root"]))),
        device=str(state.get("device", ENCAPSULATED_DEFAULTS["device"])),  # type: ignore[arg-type]
        gm_thresh=float(state.get("gm_thresh", ENCAPSULATED_DEFAULTS["gm_thresh"])),
        eps=float(state.get("eps", ENCAPSULATED_DEFAULTS["eps"])),
        clip_recon=clip_recon,
        reconstructed_suffix_to_strip=str(state.get("pred_suffix", ENCAPSULATED_DEFAULTS["pred_suffix"])),
        actual_suffix_to_strip=str(state.get("actual_suffix", ENCAPSULATED_DEFAULTS["actual_suffix"])),
        export_voxelwise=bool(state.get("export_voxelwise", ENCAPSULATED_DEFAULTS["export_voxelwise"])),
        write_nan_outside=bool(state.get("write_nan_outside", ENCAPSULATED_DEFAULTS["write_nan_outside"])),
        export_roi_table=export_roi_table,
        roi_atlas=roi_atlas,
        roi_label_table=roi_label_table,
        roi_stat=str(state.get("roi_stat", ENCAPSULATED_DEFAULTS["roi_stat"])),  # type: ignore[arg-type]
        run_classifier=run_classifier,
        classifier_model_dir=_optional_path(
            str(state.get("classifier_model_dir", ENCAPSULATED_DEFAULTS["classifier_model_dir"]))
        ),
        classifier_mode=str(state.get("classifier_mode", ENCAPSULATED_DEFAULTS["classifier_mode"])),
        run_trt=run_trt,
        keep_intermediate=bool(state.get("keep_intermediate", False)),
        trt_file_regex=str(state.get("trt_file_regex", ENCAPSULATED_DEFAULTS["trt_file_regex"])),
        trt_session_a=str(state.get("trt_session_a", ENCAPSULATED_DEFAULTS["trt_session_a"])),
        trt_session_b=str(state.get("trt_session_b", ENCAPSULATED_DEFAULTS["trt_session_b"])),
        verbose_every=int(state.get("verbose_every", ENCAPSULATED_DEFAULTS["verbose_every"])),
    )


def workflow_cli_command(state: dict[str, object]) -> str:
    """Return a reproducible CLI command equivalent to the visible GUI choices."""

    return " ".join(_workflow_cli_parts(make_workflow_config(state)))


def workflow_cli_display_command(state: dict[str, object]) -> str:
    """Return the same command split over lines for the GUI preview."""

    parts = _workflow_cli_parts(make_workflow_config(state))
    lines = [" ".join(parts[:2])]
    idx = 2
    while idx < len(parts):
        flag = parts[idx]
        if idx + 1 < len(parts) and not parts[idx + 1].startswith("--"):
            lines.append(f"  {flag} {parts[idx + 1]}")
            idx += 2
        else:
            lines.append(f"  {flag}")
            idx += 1
    return " `\n".join(lines)


def _workflow_cli_parts(config: BilateralWorkflowConfig) -> list[str]:
    parts = [
        "hemispec",
        "workflow",
        "--input-glob",
        _quote(config.input_glob),
        "--out-dir",
        _quote(str(config.out_dir)),
    ]
    if not config.export_roi_table:
        parts.append("--no-roi-table")
    else:
        if config.roi_atlas is not None:
            parts.extend(["--roi-atlas", _quote(str(config.roi_atlas))])
        if config.roi_label_table is not None:
            parts.extend(["--roi-label-table", _quote(str(config.roi_label_table))])
    if config.run_classifier:
        parts.append("--run-classifier")
    if config.run_trt:
        parts.append("--run-trt")
    if config.keep_intermediate:
        parts.append("--keep-intermediate")
    return parts


def _quote(value: str) -> str:
    escaped = value.replace('"', '\\"')
    if not re.fullmatch(r"[A-Za-z0-9_./:\\-]+", escaped):
        return f'"{escaped}"'
    return escaped


def _open_path(path: Path) -> bool:
    """Open an existing folder in the OS file manager; no-op when absent."""

    if not path.is_dir():
        return False
    if sys.platform.startswith("win"):
        os.startfile(str(path))  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)])
    return True


class _StdoutProxy(io.TextIOBase):
    def __init__(self, emit: Callable[[str], None]) -> None:
        self._emit = emit

    def write(self, text: str) -> int:
        if text:
            self._emit(text)
        return len(text)

    def flush(self) -> None:
        return None


def _widget_scaling(widget: object) -> float:
    if ctk is None:
        return 1.0
    try:
        return max(0.4, float(ctk.ScalingTracker.get_widget_scaling(widget)))
    except Exception:
        return 1.0


def bind_button_keyboard(
    button: object,
    *,
    focus_color: str | None = None,
    ring_width: int = TOGGLE_FOCUS_RING,
) -> object:
    """Make a CTkButton Tab-reachable and Enter/Space activatable.

    Spec section 7.5: tab order follows visual order and every action is
    keyboard-reachable. CTkButton keeps focus on its internal canvas and does
    not take focus by default, so that canvas is the widget that receives keys.
    The 2px focus ring uses the current theme's focus color, resolved at call
    time so a rebuilt window tracks the active theme.
    Returns the invoke handler so tests can call it directly; an unmapped
    window cannot receive generated key events.
    """

    if focus_color is None:
        focus_color = FOCUS

    canvas = getattr(button, "_canvas", None)
    if canvas is None:
        return None
    try:
        canvas.configure(takefocus=1)
    except tk.TclError:
        return None

    def _state(attribute: str, default: object) -> object:
        try:
            return button.cget(attribute)  # type: ignore[attr-defined]
        except (tk.TclError, AttributeError, ValueError):
            return default

    def invoke(_event: object = None) -> str:
        if str(_state("state", "normal")) == "disabled":
            return "break"
        try:
            button.invoke()  # type: ignore[attr-defined]
        except (tk.TclError, AttributeError):
            pass
        return "break"

    def focus_in(_event: object = None) -> None:
        if getattr(button, "_hemispec_resting_border", None) is None:
            resting = (_state("border_width", 0), _state("border_color", focus_color))
            setattr(button, "_hemispec_resting_border", resting)
        setattr(button, "_hemispec_focused", True)
        try:
            button.configure(  # type: ignore[attr-defined]
                border_width=ring_width, border_color=focus_color
            )
        except (tk.TclError, AttributeError, ValueError):
            pass

    def focus_out(_event: object = None) -> None:
        width, color = getattr(button, "_hemispec_resting_border", None) or (0, focus_color)
        setattr(button, "_hemispec_focused", False)
        try:
            button.configure(border_width=width, border_color=color)  # type: ignore[attr-defined]
        except (tk.TclError, AttributeError, ValueError):
            pass

    for sequence in ("<Return>", "<KP_Enter>", "<space>"):
        try:
            canvas.bind(sequence, invoke)
        except tk.TclError:
            continue
    try:
        canvas.bind("<FocusIn>", focus_in)
        canvas.bind("<FocusOut>", focus_out)
    except tk.TclError:
        pass
    setattr(button, "_hemispec_keyboard_invoke", invoke)
    setattr(button, "_hemispec_keyboard_focus", (focus_in, focus_out))
    return invoke


def set_resting_border(button: object, width: int, color: str) -> None:
    """Change a button's border without overwriting a visible focus ring."""

    setattr(button, "_hemispec_resting_border", (width, color))
    if not getattr(button, "_hemispec_focused", False):
        button.configure(border_width=width, border_color=color)  # type: ignore[attr-defined]


class ToggleCapsule(ctk.CTkFrame if ctk is not None else tk.Frame):  # type: ignore[misc]
    """Spec section 7.3 toggle: a Canvas capsule, never CTkSwitch.

    The track is 40x22 logical with radius 11, a 16px knob inset 3, and it is
    reachable by Tab (Space/Enter toggle). The caller owns the BooleanVar.
    """

    def __init__(self, master: object, variable: object, command: Callable[[], None] | None = None) -> None:
        super().__init__(master, fg_color="transparent", width=0, height=0)
        self._variable = variable
        self._command = command
        self._enabled = True
        self._hover = False
        self._focused = False
        self._toggle_canvas = tk.Canvas(
            self, highlightthickness=0, bd=0, bg=PANEL, takefocus=1, cursor="hand2"
        )
        self._toggle_canvas.pack()
        self._toggle_canvas.bind("<Button-1>", lambda _event: self.toggle())
        self._toggle_canvas.bind("<space>", lambda _event: self.toggle())
        self._toggle_canvas.bind("<Return>", lambda _event: self.toggle())
        self._toggle_canvas.bind("<Enter>", self._on_enter)
        self._toggle_canvas.bind("<Leave>", self._on_leave)
        self._toggle_canvas.bind("<FocusIn>", self._on_focus_in)
        self._toggle_canvas.bind("<FocusOut>", self._on_focus_out)
        try:
            variable.trace_add("write", lambda *_args: self._redraw())  # type: ignore[union-attr]
        except AttributeError:
            pass
        self._redraw()

    def _on_enter(self, _event: object = None) -> None:
        if self._enabled:
            self._hover = True
            self._redraw()

    def _on_leave(self, _event: object = None) -> None:
        self._hover = False
        self._redraw()

    def _on_focus_in(self, _event: object = None) -> None:
        self._focused = True
        self._redraw()

    def _on_focus_out(self, _event: object = None) -> None:
        self._focused = False
        self._redraw()

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = bool(enabled)
        try:
            self._toggle_canvas.configure(takefocus=1 if self._enabled else 0, cursor="hand2" if self._enabled else "")
        except tk.TclError:
            pass
        self._redraw()

    def toggle(self) -> None:
        if not self._enabled:
            return
        try:
            self._variable.set(not bool(self._variable.get()))  # type: ignore[union-attr]
        except AttributeError:
            return
        self._redraw()
        if self._command is not None:
            self._command()

    def _set_scaling(self, *args: object, **kwargs: object) -> None:
        super()._set_scaling(*args, **kwargs)  # type: ignore[misc]
        if hasattr(self, "_canvas"):
            self._redraw()

    @staticmethod
    def _stadium_fill(canvas: tk.Canvas, x0: float, y0: float, x1: float, y1: float, radius: float, fill: str) -> None:
        canvas.create_oval(x0, y0, x0 + 2 * radius, y1, fill=fill, outline="")
        canvas.create_oval(x1 - 2 * radius, y0, x1, y1, fill=fill, outline="")
        # On Windows, Tk leaves out a rectangle's last row, but not an oval's.
        extra = 1 if canvas.tk.call("tk", "windowingsystem") == "win32" else 0
        canvas.create_rectangle(x0 + radius, y0, x1 - radius, y1 + extra, fill=fill, outline="")

    @staticmethod
    def _stadium_outline(
        canvas: tk.Canvas,
        x0: float,
        y0: float,
        x1: float,
        y1: float,
        radius: float,
        color: str,
        width: float,
    ) -> None:
        canvas.create_arc(
            x0, y0, x0 + 2 * radius, y1, start=90, extent=180, style="arc", outline=color, width=width
        )
        canvas.create_arc(
            x1 - 2 * radius, y0, x1, y1, start=270, extent=180, style="arc", outline=color, width=width
        )
        # Tk centers an arc's stroke on its box, so the straight edges sit there too.
        canvas.create_line(x0 + radius, y0, x1 - radius, y0, fill=color, width=width)
        canvas.create_line(x0 + radius, y1, x1 - radius, y1, fill=color, width=width)

    def _redraw(self) -> None:
        scale = _widget_scaling(self)
        # Whole pixels: Tk rounds arcs, ovals, and lines differently.
        track_w, track_h = round(TOGGLE_TRACK_W * scale), round(TOGGLE_TRACK_H * scale)
        gap = max(1, round(scale))
        margin = gap + math.ceil(scale)  # the focus ring's offset plus half its stroke
        width = track_w + 2 * margin + 1
        # Spec section 7.3: hit target is at least 28 logical units tall.
        height = max(track_h + 2 * margin + 1, round(28 * scale))
        canvas = self._toggle_canvas
        try:
            if int(canvas.cget("width") or 0) != width or int(canvas.cget("height") or 0) != height:
                canvas.configure(width=width, height=height)
        except (tk.TclError, ValueError):
            return
        canvas.delete("all")

        on = bool(self._variable.get())  # type: ignore[union-attr]
        if not self._enabled:
            track, border, knob = (CONTROL, "", PANEL) if on else (PANEL, CONTROL, CONTROL)
        elif on:
            track, border, knob = (INK_HOVER if self._hover else INK), "", ON_INK
        else:
            track, border, knob = FIELD, (INK if self._hover else CONTROL), CONTROL

        x0, y0 = margin, (height - track_h) // 2
        x1, y1 = x0 + track_w, y0 + track_h
        radius = round(track_h / 2)

        if self._focused and self._enabled:
            self._stadium_outline(
                canvas, x0 - gap, y0 - gap, x1 + gap, y1 + gap, radius + gap, FOCUS, 2 * scale
            )
        self._stadium_fill(canvas, x0, y0, x1, y1, radius, track)
        if border:
            self._stadium_outline(canvas, x0, y0, x1, y1, radius, border, 1.5 * scale)

        diameter = TOGGLE_KNOB * scale
        center_y = (y0 + y1) / 2
        if on:
            center_x = x1 - TOGGLE_INSET * scale - diameter / 2
        else:
            center_x = x0 + TOGGLE_INSET * scale + diameter / 2
        canvas.create_oval(
            center_x - diameter / 2,
            center_y - diameter / 2,
            center_x + diameter / 2,
            center_y + diameter / 2,
            fill=knob,
            outline="",
        )


class HemiSpecGui(ctk.CTk if ctk is not None else tk.Tk):  # type: ignore[misc]
    """HemiSpec desktop workbench.

    Settings sit in a fixed column on the left. The run area on the right shows
    one headline, the progress of the current step, a rail with every step, and
    a coronal section that is stained as scans finish. The log and the
    equivalent CLI command open in a drawer below it. All worker output reaches
    Tk through a queue polled on the main thread.
    """

    def __init__(self) -> None:
        ensure_gui_dependency()
        super().__init__()
        apply_theme_globals(DEFAULT_THEME)

        self.title(f"{APP_TITLE} — {APP_SUBTITLE}")
        self.configure(fg_color=STAGE)
        apply_ui_scale(self)
        apply_initial_window_geometry(self)
        _apply_window_icon(self)

        self._available_fonts = self._detect_available_fonts()
        self._font_specs: list[tuple[object, bool, bool]] = []
        self.is_running = False
        self.cancel_event = threading.Event()
        self.last_out_dir: Path | None = None
        self.vars: dict[str, object] = {}
        self.language_var = ctk.StringVar(value=default_ui_language())
        self.theme_var = ctk.StringVar(value=DEFAULT_THEME)
        self._i18n_labels: list[tuple[object, str]] = []
        self._language_refreshers: list[Callable[[], None]] = []
        self._language_buttons: dict[str, object] = {}
        self._events: queue.Queue[tuple[str, object]] = queue.Queue()
        self._poll_after_id: str | None = None
        self._close_when_done = False
        self._closing = False
        self._header_image: object | None = None

        # Run state. The headline, progress line, rail and section are all drawn
        # from these fields by _refresh_run_view.
        self._phase = "idle"  # idle, running, done, stopped, failed
        self._run_stage: str | None = None
        self._run_steps: tuple[str, ...] = RUN_STEPS
        self._run_seen: set[str] = set()
        self._run_counts: dict[str, tuple[int, int]] = {}
        self._run_file = ""
        self._run_total = 0
        self._run_error = ""
        self._run_result_dir: Path | None = None
        self._run_started_at: float | None = None
        self._run_clock = 0.0
        self._loading_models = False

        self._match_count: int | None = None
        self._match_after_id: str | None = None
        self._status_refresh_after_id: str | None = None
        self._elapsed_after_id: str | None = None
        self._copy_after_id: str | None = None
        self._copy_feedback: tuple[object, str] | None = None
        self._log_bold_font: object | None = None
        self._active_drawer: str | None = None
        self._atlas_open = False
        self._counted_glob = ""
        self._run_disabled: set[str] = set()

        self._build_state()
        self._build_layout()
        self._sync_roi_state()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.bind_all("<FocusIn>", self._reveal_focused, add="+")
        self._poll_after_id = self.after(80, self._poll_events)

    # ------------------------------------------------------------------ fonts
    def _font(self, size: int, weight: str = "normal", mono: bool = False, display: bool = False) -> object:
        font = ctk.CTkFont(family=self._family(mono, display), size=size, weight=weight)
        self._font_specs.append((font, mono, display))
        return font

    def _family(self, mono: bool = False, display: bool = False) -> str:
        return gui_font_families(str(self.language_var.get()), mono, self._available_fonts, display)

    def _retune_fonts(self) -> None:
        for font, mono, display in self._font_specs:
            try:
                font.configure(family=self._family(mono, display))  # type: ignore[attr-defined]
            except (tk.TclError, AttributeError, ValueError):
                continue

    def _canvas_font(self, size: int, weight: str = "normal", digits: bool = False) -> tuple[str, int, str]:
        # Canvas text does not follow CTk widget scaling, so the pixel size is
        # computed here (a negative Tk font size means pixels). Large counts use
        # the display face in both languages.
        if digits:
            family = _first_available_family(_DISPLAY_FAMILIES, self._available_fonts)
        else:
            family = self._family()
        return (family, -max(1, int(round(size * _widget_scaling(self)))), weight)

    # ------------------------------------------------------------------- i18n
    def _set_language(self, language: str) -> None:
        language = "zh" if str(language).lower().startswith("zh") else "en"
        previous = str(self.language_var.get())
        self.language_var.set(language)
        self._apply_language()
        if previous != language:
            self._log(
                "[ui] Language set to "
                f"{'Chinese' if language == 'zh' else 'English'} "
                "(workflow logs, paths, and CLI commands remain English).\n"
            )

    def _apply_language(self) -> None:
        self._retune_fonts()
        for widget, key in list(self._i18n_labels):
            try:
                widget.configure(text=self._t(key))  # type: ignore[attr-defined]
            except (tk.TclError, AttributeError, ValueError):
                continue
        for refresh in list(self._language_refreshers):
            try:
                refresh()
            except (tk.TclError, AttributeError, ValueError):
                continue
        self._refresh_match_count()
        self._refresh_language_buttons()
        self._refresh_action_buttons()
        self._refresh_drawer_buttons()
        self._refresh_atlas_summary()
        self._refresh_runtime_status()
        self._refresh_run_view()

    def _refresh_language_buttons(self) -> None:
        for code, button in self._language_buttons.items():
            active = code == str(self.language_var.get())
            button.configure(  # type: ignore[attr-defined]
                fg_color=INK if active else "transparent",
                hover_color=INK_HOVER if active else HOVER,
                text_color=ON_INK if active else INK,
            )

    # --------------------------------------------------------------- theming
    def apply_theme(self, theme_id: str) -> bool:
        """Switch to ``THEMES[theme_id]`` and rebuild the window content.

        Refused (returns ``False``, no change) while a run is in progress. The
        settings, language, run state, open drawer and log text survive.
        """

        if theme_id not in THEMES or self.is_running:
            return False
        if theme_id == str(self.theme_var.get()):
            return True

        self._cancel_rebuild_after_jobs()
        log_text = self.log_box.get("1.0", "end-1c")
        log_scroll = self.log_box.yview()
        drawer = self._active_drawer

        self.theme_var.set(theme_id)
        apply_theme_globals(theme_id)
        self.configure(fg_color=STAGE)
        self._main_frame.destroy()
        self._drop_orphan_timers()
        self._i18n_labels = []
        self._language_refreshers = []
        self._language_buttons = {}
        self._font_specs = []
        self._build_layout()

        # The rebuilt log box starts with the welcome line; replace it with the
        # captured text and re-apply the per-line tags.
        self._clear_log()
        self._log(log_text)
        self._select_drawer(drawer)
        self.log_box.yview_moveto(log_scroll[0])
        self._sync_roi_state()
        self._apply_language()
        return True

    def _toggle_theme(self) -> None:
        self.apply_theme("dark" if str(self.theme_var.get()) == "light" else "light")

    def _refresh_theme_button(self) -> None:
        # The button names the theme it switches to.
        other = THEMES["dark" if str(self.theme_var.get()) == "light" else "light"]
        glyph = "☾" if other.appearance == "dark" else "☀"
        name = other.name_zh if str(self.language_var.get()) == "zh" else other.name_en
        self.theme_button.configure(text=f"{glyph} {name}", state="disabled" if self.is_running else "normal")

    # --------------------------------------------------------------- layout
    def _build_layout(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        main = ctk.CTkFrame(self, corner_radius=0, fg_color=STAGE)
        self._main_frame = main
        main.grid(row=0, column=0, sticky="nsew")
        main.grid_columnconfigure(1, weight=1)
        main.grid_rowconfigure(0, weight=1)
        self._build_panel(main)
        self._build_stage(main)
        self._refresh_language_buttons()
        self._refresh_theme_button()
        self._refresh_action_buttons()
        self._refresh_run_view()

    def _build_panel(self, main: object) -> None:
        panel = ctk.CTkFrame(main, width=PANEL_WIDTH, corner_radius=0, fg_color=PANEL)
        panel.grid(row=0, column=0, sticky="ns")
        panel.grid_propagate(False)
        panel.grid_columnconfigure(0, weight=1)
        panel.grid_rowconfigure(1, weight=1)
        self._panel = panel
        self._lockable: list[object] = []
        self._toggles: list[ToggleCapsule] = []

        self._build_brand_row(panel)

        scroll = ctk.CTkScrollableFrame(
            panel,
            corner_radius=0,
            fg_color=PANEL,
            width=PANEL_WIDTH - 24,
            height=100,
            scrollbar_fg_color=PANEL,
            scrollbar_button_color=PANEL,
            scrollbar_button_hover_color=CONTROL,
        )
        _speed_up_scroll(scroll)
        scroll.grid(row=1, column=0, sticky="nsew")
        scroll.grid_columnconfigure(0, weight=1)
        self._panel_scroll = scroll
        scroll.bind("<Configure>", self._sync_scrollbar, add="+")
        scroll._parent_canvas.bind("<Configure>", self._sync_scrollbar, add="+")

        self._build_path_sections(scroll)
        self._build_options_section(scroll)
        self._build_environment_section(scroll)
        self._build_panel_footer(panel)

    def _build_brand_row(self, panel: object) -> None:
        row = ctk.CTkFrame(panel, fg_color="transparent")
        row.grid(row=0, column=0, padx=(PANEL_PAD_X, 16), pady=(18, 14), sticky="ew")
        row.grid_columnconfigure(1, weight=1)
        self._header_image = self._load_header_image()
        ctk.CTkLabel(
            row,
            text="" if self._header_image is not None else "H",
            image=self._header_image,
            width=34,
            height=34,
            text_color=INK,
            font=self._font(18, "bold"),
        ).grid(row=0, column=0, padx=(0, 8))
        ctk.CTkLabel(
            row, text=APP_TITLE, anchor="w", text_color=INK, font=self._font(20, display=True)
        ).grid(row=0, column=1, sticky="w")
        for column, (code, text) in enumerate((("zh", "中文"), ("en", "EN")), start=2):
            button = self._quiet_button(row, None, lambda value=code: self._set_language(value), width=40)
            button.configure(text=text)
            button.grid(row=0, column=column, padx=(0, 2))
            self._language_buttons[code] = button
        self.theme_button = self._quiet_button(row, None, self._toggle_theme, width=48)
        self.theme_button.grid(row=0, column=4, padx=(6, 0))
        self._language_refreshers.append(self._refresh_theme_button)

    def _section_title(self, parent: object, row: int, key: str, top: int) -> object:
        head = ctk.CTkFrame(parent, fg_color="transparent")
        head.grid(row=row, column=0, padx=(PANEL_PAD_X, 12), pady=(top, 6), sticky="ew")
        head.grid_columnconfigure(1, weight=1)
        self._label(head, key, height=22, text_color=INK, font=self._font(16, "bold")).grid(
            row=0, column=0, sticky="w"
        )
        return head

    def _hint(self, parent: object, key: str, wraplength: int = PANEL_TEXT_WIDTH) -> object:
        return self._label(
            parent, key, wraplength=wraplength, justify="left", anchor="w", text_color=INK_SOFT, font=self._font(14)
        )

    def _build_path_sections(self, scroll: object) -> None:
        head = self._section_title(scroll, 0, "input_title", 4)
        self.match_count_label = ctk.CTkLabel(head, text="", height=22, anchor="e", font=self._font(14))
        self.match_count_label.grid(row=0, column=1, sticky="e")
        self.input_entry, self.input_browse_button = self._path_row(
            scroll, 1, "input_glob", self._browse_input_file
        )
        self._hint(scroll, "input_hint").grid(row=2, column=0, padx=(PANEL_PAD_X, 12), pady=(6, 0), sticky="w")

        head = self._section_title(scroll, 3, "output_title", 20)
        self.open_button = self._quiet_button(head, "button_open_folder", self._open_output, width=48)
        self.open_button.grid(row=0, column=1, sticky="e")
        self.output_entry, self.output_browse_button = self._path_row(
            scroll, 4, "out_dir", self._browse_output_dir
        )
        self._hint(scroll, "output_hint").grid(row=5, column=0, padx=(PANEL_PAD_X, 12), pady=(6, 0), sticky="w")
        self._schedule_match_count()

    def _path_row(
        self, parent: object, row: int, var_key: str, browse: Callable[[], None], padx: object = (PANEL_PAD_X, 12)
    ) -> tuple[object, object]:
        frame = ctk.CTkFrame(parent, fg_color="transparent")
        frame.grid(row=row, column=0, padx=padx, sticky="ew")
        frame.grid_columnconfigure(0, weight=1)
        entry = ctk.CTkEntry(
            frame,
            textvariable=self.vars[var_key],
            height=36,
            corner_radius=6,
            border_width=1,
            border_color=CONTROL,
            fg_color=FIELD,
            text_color=INK,
            font=self._font(14),
        )
        entry.grid(row=0, column=0, padx=(0, 6), sticky="ew")
        entry.bind("<KeyRelease>", lambda _event: self._on_config_changed())
        entry.bind("<FocusIn>", lambda _event: entry.configure(border_color=FOCUS, border_width=2))

        def leave(_event: object = None) -> None:
            entry.configure(border_color=CONTROL, border_width=1)
            show_end()

        def show_end(*_args: object) -> None:
            # The end of a path names the file, so keep that part visible.
            inner = getattr(entry, "_entry", None)
            try:
                if inner is not None and self.focus_get() is not inner:
                    inner.xview_moveto(1.0)
            except (tk.TclError, KeyError):
                pass

        entry.bind("<FocusOut>", leave)
        entry.bind("<Configure>", show_end, add="+")
        button = self._quiet_button(frame, "button_browse", browse, width=68, height=36, outlined=True)
        button.grid(row=0, column=1)
        self._lockable += [entry, button]
        return entry, button

    def _build_options_section(self, scroll: object) -> None:
        self._section_title(scroll, 6, "also_title", 20)
        box = ctk.CTkFrame(scroll, fg_color="transparent")
        box.grid(row=7, column=0, padx=(PANEL_PAD_X, 12), sticky="ew")
        box.grid_columnconfigure(0, weight=1)

        roi_text = self._toggle_row(box, 0, "switch_roi", "export_roi_table", self._roi_toggled)
        self.atlas_label = ctk.CTkLabel(
            roi_text, text="", anchor="w", justify="left", wraplength=PANEL_TEXT_WIDTH - 60, font=self._font(14)
        )
        self.atlas_label.grid(row=1, column=0, sticky="w")
        self.atlas_button = self._quiet_button(roi_text, None, self._toggle_atlas_files, width=40)
        self.atlas_button.configure(anchor="w", border_spacing=0, corner_radius=2)
        self.atlas_button.grid(row=2, column=0, pady=(2, 0), sticky="w")

        self.roi_reveal = ctk.CTkFrame(box, fg_color="transparent")
        self.roi_reveal.grid(row=1, column=0, pady=(0, 10), sticky="ew")
        self.roi_reveal.grid_columnconfigure(0, weight=1)
        for row, (label_key, var_key, browse) in enumerate(
            (
                ("field_atlas", "roi_atlas", self._browse_atlas_file),
                ("field_labels", "roi_label_table", self._browse_label_file),
            )
        ):
            self._label(
                self.roi_reveal, label_key, height=22, anchor="w", text_color=INK_SOFT, font=self._font(14)
            ).grid(row=2 * row, column=0, pady=(4, 2), sticky="w")
            self._path_row(self.roi_reveal, 2 * row + 1, var_key, browse, padx=0)

        for row, (label_key, var_key, command, note_key) in enumerate(
            (
                ("switch_classifier", "run_classifier", self._sync_classifier_state, "note_classifier"),
                ("switch_trt", "run_trt", self._on_config_changed, "note_trt"),
                ("switch_keep", "keep_intermediate", self._on_config_changed, "note_keep"),
            ),
            start=2,
        ):
            text = self._toggle_row(box, row, label_key, var_key, command)
            self._hint(text, note_key, PANEL_TEXT_WIDTH - 60).grid(row=1, column=0, sticky="w")

    def _toggle_row(
        self, parent: object, row: int, label_key: str, var_key: str, command: Callable[[], None]
    ) -> object:
        """One switch row; returns the text frame so the caller can add a note."""

        frame = ctk.CTkFrame(parent, fg_color="transparent")
        frame.grid(row=row, column=0, pady=(0, 10), sticky="ew")
        frame.grid_columnconfigure(0, weight=1)
        text = ctk.CTkFrame(frame, fg_color="transparent")
        text.grid(row=0, column=0, sticky="w")
        label = self._label(text, label_key, anchor="w", height=26, text_color=INK, font=self._font(15))
        label.grid(row=0, column=0, sticky="w")
        toggle = ToggleCapsule(frame, self.vars[var_key], command=command)
        toggle.grid(row=0, column=1, padx=(10, 0), sticky="ne")
        label.bind("<Button-1>", lambda _event: toggle.toggle())
        label.configure(cursor="hand2")
        self._toggles.append(toggle)
        return text

    def _build_environment_section(self, scroll: object) -> None:
        head = self._section_title(scroll, 8, "env_title", 14)
        self.mode_label = ctk.CTkLabel(head, text="", height=22, text_color=INK_SOFT, font=self._font(14))
        self.mode_label.grid(row=0, column=1, sticky="e")
        self.asset_frame = ctk.CTkFrame(scroll, fg_color="transparent")
        self.asset_frame.grid(row=9, column=0, padx=(PANEL_PAD_X, 12), sticky="ew")
        self.asset_frame.grid_columnconfigure(0, weight=1)
        self._asset_fonts = (self._font(14), self._font(14, "bold"))
        self.refresh_button = self._quiet_button(
            scroll, "button_refresh", self._refresh_runtime_status, width=60, outlined=True
        )
        self.refresh_button.grid(row=10, column=0, padx=(PANEL_PAD_X, 12), pady=(8, 20), sticky="w")
        self._env_head = head

    def _build_panel_footer(self, panel: object) -> None:
        ctk.CTkFrame(panel, height=1, corner_radius=0, fg_color=LINE).grid(row=2, column=0, sticky="ew")
        footer = ctk.CTkFrame(panel, fg_color="transparent")
        footer.grid(row=3, column=0, padx=(PANEL_PAD_X, 16), pady=(8, 18), sticky="ew")
        footer.grid_columnconfigure(0, weight=1)
        self.env_note = ctk.CTkLabel(
            footer, text="", anchor="w", justify="left", wraplength=PANEL_WIDTH - 130, height=30, font=self._font(14)
        )
        self.env_note.grid(row=0, column=0, sticky="w")
        self.env_button = self._quiet_button(footer, "env_details", self._show_environment, width=60)
        self.env_button.grid(row=0, column=1, sticky="e")
        self.run_button = ctk.CTkButton(
            footer,
            text=self._t("button_run"),
            command=self._run_clicked,
            width=100,
            height=46,
            corner_radius=6,
            fg_color=INK,
            hover_color=INK_HOVER,
            text_color=ON_INK,
            font=self._font(16, "bold"),
        )
        self.run_button.grid(row=1, column=0, pady=(6, 0), sticky="ew")
        bind_button_keyboard(self.run_button)
        self.stop_button = ctk.CTkButton(
            footer,
            text=self._t("button_stop"),
            command=self._stop_clicked,
            width=92,
            height=46,
            corner_radius=6,
            state="disabled",
            fg_color="transparent",
            hover_color=HOVER,
            border_width=2,
            border_color=CONTROL,
            text_color=DANGER_FG,
            text_color_disabled=INK_SOFT,
            font=self._font(16, "bold"),
        )
        self.stop_button.grid(row=1, column=1, padx=(8, 0), pady=(6, 0))
        bind_button_keyboard(self.stop_button)

    def _build_stage(self, main: object) -> None:
        stage = ctk.CTkFrame(main, corner_radius=0, fg_color=STAGE)
        stage.grid(row=0, column=1, sticky="nsew")
        stage.grid_columnconfigure(0, weight=1)
        stage.grid_propagate(False)
        self._stage = stage
        pad = (STAGE_PAD_X, STAGE_PAD_X)

        self.headline_label = ctk.CTkLabel(
            stage, text="", anchor="w", justify="left", height=38, text_color=INK, font=self._font(28, display=True)
        )
        self.headline_label.grid(row=0, column=0, padx=pad, pady=(20, 0), sticky="ew")
        self.progress_label = ctk.CTkLabel(
            stage, text="", anchor="w", justify="left", height=24, text_color=INK, font=self._font(16)
        )
        self.progress_label.grid(row=1, column=0, padx=pad, pady=(2, 0), sticky="ew")
        self.detail_label = ctk.CTkLabel(
            stage, text="", anchor="w", justify="left", height=22, text_color=INK_SOFT, font=self._font(14)
        )
        self.detail_label.grid(row=2, column=0, padx=pad, sticky="ew")

        stage.bind("<Configure>", self._stage_resized, add="+")

        def scaling() -> float:
            return _widget_scaling(self)

        self.rail = StepRail(stage, _stage_colors, self._canvas_font, scaling)
        self.rail.grid(row=3, column=0, padx=self._physical(STAGE_PAD_X), pady=self._physical(10), sticky="ew")
        # The rail moves whenever the text above it wraps to another line.
        self.rail.bind("<Configure>", lambda _event: self._share_stage_height(), add="+")
        self.section = SectionView(
            stage, gui_icon_path(SECTION_CELLS_FILE), _stage_colors, self._canvas_font, scaling
        )
        self.section.grid(row=4, column=0, padx=self._physical(STAGE_PAD_X), sticky="nsew")
        self._build_drawer(stage)

        bar = ctk.CTkFrame(stage, fg_color="transparent")
        bar.grid(row=6, column=0, padx=(STAGE_PAD_X - 10, STAGE_PAD_X), pady=(8, 16), sticky="ew")
        bar.grid_columnconfigure(2, weight=1)
        self._drawer_buttons: dict[str, object] = {}
        for column, name in enumerate(("log", "cli")):
            button = self._quiet_button(bar, None, lambda value=name: self._toggle_drawer(value), width=60, height=34)
            button.grid(row=0, column=column, padx=(0, 6), sticky="w")
            self._drawer_buttons[name] = button
        self.results_button = self._quiet_button(
            bar, "button_open", self._open_results, width=120, height=38, outlined=True
        )
        self.results_button.grid(row=0, column=3, sticky="e")
        self._select_drawer(None)

    def _stage_resized(self, event: object) -> None:
        room = int(getattr(event, "width", 0) / _widget_scaling(self)) - 2 * STAGE_PAD_X
        for label in (self.headline_label, self.progress_label, self.detail_label):
            label.configure(wraplength=max(200, room))
        # Plain Tk canvases do not follow a DPI change by themselves.
        self.rail.grid_configure(padx=self._physical(STAGE_PAD_X), pady=self._physical(10))
        self.section.grid_configure(padx=self._physical(STAGE_PAD_X))
        self._share_stage_height()

    def _physical(self, value: int) -> int:
        # Plain Tk widgets take physical pixels; CTk widgets scale by themselves.
        return int(round(value * _widget_scaling(self)))

    def _build_drawer(self, stage: object) -> None:
        # Both text boxes stay alive; the drawer only swaps which one is shown.
        drawer = ctk.CTkFrame(stage, corner_radius=0, fg_color="transparent")
        drawer.grid_columnconfigure(0, weight=1)
        drawer.grid_rowconfigure(0, weight=1)
        self._drawer = drawer
        self._drawer_pages: dict[str, object] = {}
        for name in ("log", "cli"):
            page = ctk.CTkFrame(drawer, corner_radius=0, fg_color="transparent")
            page.grid(row=0, column=0, sticky="nsew")
            page.grid_columnconfigure(0, weight=1)
            page.grid_rowconfigure(1, weight=1)
            box = ctk.CTkTextbox(
                page,
                height=60,
                wrap="word",
                corner_radius=6,
                border_width=1,
                border_color=LINE,
                fg_color=LOG_BG,
                text_color=INK,
                scrollbar_button_color=CONTROL,
                scrollbar_button_hover_color=INK_SOFT,
                font=self._font(14, mono=True),
            )
            box.grid(row=1, column=0, sticky="nsew")
            tools = ctk.CTkFrame(page, corner_radius=0, fg_color="transparent")
            tools.grid(row=0, column=0, pady=(0, 4), sticky="e")
            self._drawer_pages[name] = page
            if name == "log":
                self.log_box = box
                self.log_copy_button = self._quiet_button(tools, "button_copy_log", self._copy_log, width=70)
                self.log_copy_button.grid(row=0, column=0, padx=(0, 6))
                self.clear_button = self._quiet_button(tools, "button_clear", self._clear_log, width=70)
                self.clear_button.grid(row=0, column=1)
            else:
                self.cli_box = box
                self.copy_button = self._quiet_button(tools, "button_copy", self._copy_cli, width=90)
                self.copy_button.grid(row=0, column=0)
        self._configure_log_tags()
        self._log("Ready. Configure inputs and click Run.\n")
        self._refresh_cli_box()

    def _select_drawer(self, name: str | None) -> None:
        self._active_drawer = name if name in self._drawer_pages else None
        if self._active_drawer is None:
            self._drawer.grid_remove()
        else:
            self._drawer.grid(row=5, column=0, padx=(STAGE_PAD_X, STAGE_PAD_X), pady=(6, 0), sticky="nsew")
        for key, page in self._drawer_pages.items():
            if key == self._active_drawer:
                page.grid()  # type: ignore[attr-defined]
            else:
                page.grid_remove()  # type: ignore[attr-defined]
        self._refresh_drawer_buttons()
        self._share_stage_height()
        if self._active_drawer == "log":
            # The newest lines matter most, above all the error after a failure.
            self.update_idletasks()
            self.log_box.see("end")

    def _share_stage_height(self) -> None:
        """Split the run area between section and drawer.

        A short window keeps only the two counts, so the drawer gets the rest.
        """

        stage = self._stage
        if not hasattr(self, "_drawer_buttons"):
            return
        if self._active_drawer is None:
            stage.grid_rowconfigure(4, weight=1, minsize=0, uniform="")
            stage.grid_rowconfigure(5, weight=0, uniform="")
            return
        used = sum(stage.grid_bbox(0, row)[3] for row in (0, 1, 2, 3, 6))
        section = (stage.winfo_height() - used) * 0.55
        if section < self._physical(MIN_SECTION_HEIGHT):
            stage.grid_rowconfigure(4, weight=0, minsize=self._physical(34), uniform="")
            stage.grid_rowconfigure(5, weight=1, uniform="")
        else:
            stage.grid_rowconfigure(4, weight=11, minsize=0, uniform="body")
            stage.grid_rowconfigure(5, weight=9, uniform="body")

    def _toggle_drawer(self, name: str) -> None:
        self._select_drawer(None if self._active_drawer == name else name)

    def _refresh_drawer_buttons(self) -> None:
        for name, button in self._drawer_buttons.items():
            verb = "hide" if name == self._active_drawer else "show"
            button.configure(text=self._t(f"{name}_{verb}"))  # type: ignore[attr-defined]

    def _quiet_button(
        self,
        parent: object,
        key: str | None,
        command: Callable[[], None],
        width: int = 80,
        height: int = 30,
        outlined: bool = False,
    ) -> object:
        """Secondary button: ink text, optional outline, hover fill, keyboard focus ring."""

        button = ctk.CTkButton(
            parent,
            text=self._t(key) if key else "",
            command=command,
            width=width,
            height=height,
            corner_radius=6,
            fg_color="transparent",
            hover_color=HOVER,
            border_width=1 if outlined else 0,
            border_color=CONTROL,
            text_color=INK,
            text_color_disabled=INK_SOFT,
            font=self._font(14, "bold"),
        )
        if key:
            self._register_label(button, key)
        bind_button_keyboard(button)
        return button

    def _sync_scrollbar(self, _event: object = None) -> None:
        # Hide the scrollbar thumb while everything fits.
        scroll = self._panel_scroll
        try:
            idle = tuple(scroll._parent_canvas.yview()) == (0.0, 1.0)
            scroll._scrollbar.configure(button_color=PANEL if idle else CONTROL)
        except (tk.TclError, AttributeError, ValueError):
            pass

    def _scroll_panel_to(self, widget: object, only_if_hidden: bool = False) -> None:
        canvas = self._panel_scroll._parent_canvas
        self.update_idletasks()
        content = max(1, int(self._panel_scroll.winfo_height()))
        view = int(canvas.winfo_height())
        top = int(widget.winfo_rooty()) - int(self._panel_scroll.winfo_rooty())  # type: ignore[attr-defined]
        bottom = top + int(widget.winfo_height())  # type: ignore[attr-defined]
        first = int(canvas.canvasy(0))
        if only_if_hidden and top >= first and bottom <= first + view:
            return
        margin = self._physical(16)
        target = top - margin if not only_if_hidden or top < first else bottom - view + margin
        canvas.yview_moveto(max(0, target) / content)

    def _reveal_focused(self, event: object) -> None:
        # Tabbing to a control below the fold scrolls the settings column to it.
        widget = getattr(event, "widget", None)
        if not isinstance(widget, tk.Misc) or self._closing:
            return
        try:
            if str(widget).startswith(str(self._panel_scroll) + "."):
                self._scroll_panel_to(widget, only_if_hidden=True)
        except (tk.TclError, AttributeError):
            return

    def _show_environment(self) -> None:
        self._scroll_panel_to(self._env_head)

    # ------------------------------------------------------------------ state
    def _detect_available_fonts(self) -> set[str]:
        try:
            return set(tkfont.families(self))
        except (tk.TclError, AttributeError):
            return set()

    def _build_state(self) -> None:
        self.vars = {
            "input_glob": ctk.StringVar(value=DEFAULT_INPUT_GLOB),
            "out_dir": ctk.StringVar(value=default_output_dir()),
            "export_roi_table": ctk.BooleanVar(value=True),
            "roi_atlas": ctk.StringVar(value=DEFAULT_GLASSER_ATLAS),
            "roi_label_table": ctk.StringVar(value=DEFAULT_GLASSER_LABEL_TABLE),
            "run_classifier": ctk.BooleanVar(value=False),
            "run_trt": ctk.BooleanVar(value=False),
            "keep_intermediate": ctk.BooleanVar(value=False),
        }
        for key, value in ENCAPSULATED_DEFAULTS.items():
            if key not in self.vars:
                self.vars[key] = value

    def _t(self, key: str) -> str:
        return translate(key, str(self.language_var.get()))

    def _register_label(self, widget: object, key: str) -> object:
        self._i18n_labels.append((widget, key))
        return widget

    def _label(self, parent: object, key: str, **kwargs: object) -> object:
        widget = ctk.CTkLabel(parent, text=self._t(key), **kwargs)
        return self._register_label(widget, key)

    def _cancel_rebuild_after_jobs(self) -> list[str]:
        """Cancel pending ``after()`` jobs that target the destroyed widgets."""

        cancelled: list[str] = []
        for attribute in (
            "_match_after_id",
            "_status_refresh_after_id",
            "_copy_after_id",
        ):
            after_id = getattr(self, attribute, None)
            if after_id is not None:
                try:
                    self.after_cancel(after_id)
                    cancelled.append(str(attribute))
                except tk.TclError:
                    pass
                setattr(self, attribute, None)
        return cancelled

    def _drop_orphan_timers(self) -> None:
        """Cancel Tk timers whose Python command died with its widget.

        CTkTextbox re-arms a timer until it is destroyed but never cancels the
        last one. Tk command names are recycled, so that timer could fire a new
        widget's callback instead.
        """

        for timer in self.tk.splitlist(self.tk.call("after", "info")):
            command = self.tk.splitlist(self.tk.call("after", "info", timer))[0]
            if not self.tk.splitlist(self.tk.call("info", "commands", command)):
                self.tk.call("after", "cancel", timer)

    def _load_header_image(self) -> object | None:
        self._header_mark_path = None
        theme_var = getattr(self, "theme_var", None)
        theme_id = str(theme_var.get()) if theme_var is not None else DEFAULT_THEME
        path = gui_theme_mark_path(theme_id) or gui_icon_path("hemispec.png")
        if path is None or ctk is None:
            return None
        try:
            from PIL import Image

            with Image.open(path) as opened:
                image = opened.convert("RGBA").copy()
            header_image = ctk.CTkImage(light_image=image, dark_image=image, size=(34, 34))
            self._header_mark_path = path
            return header_image
        except Exception:
            return None

    # --------------------------------------------------------------- browsing
    def _browse_input_file(self) -> None:
        path = filedialog.askdirectory(title="Select folder containing *_GM_masked.nii.gz files")
        if not path:
            return
        self.vars["input_glob"].set(str(Path(path) / "*_GM_masked.nii.gz"))  # type: ignore[union-attr]
        self._on_config_changed()

    def _browse_output_dir(self) -> None:
        path = filedialog.askdirectory(title="Select output workspace")
        if path:
            self.vars["out_dir"].set(path)  # type: ignore[union-attr]
            self._on_config_changed()

    def _browse_atlas_file(self) -> None:
        path = filedialog.askopenfilename(title="Select ROI atlas NIfTI", filetypes=[("NIfTI", "*.nii *.nii.gz"), ("All", "*")])
        if path:
            self.vars["roi_atlas"].set(path)  # type: ignore[union-attr]
            self._on_config_changed()

    def _browse_label_file(self) -> None:
        path = filedialog.askopenfilename(
            title="Select ROI label table", filetypes=[("Tables", "*.xlsx *.csv *.tsv"), ("All", "*")]
        )
        if path:
            self.vars["roi_label_table"].set(path)  # type: ignore[union-attr]
            self._on_config_changed()

    # ---------------------------------------------------------------- options
    def _sync_classifier_state(self) -> None:
        # The classifier reads the ROI table, so switching it on switches ROI on.
        if bool(self.vars["run_classifier"].get()):  # type: ignore[union-attr]
            self.vars["export_roi_table"].set(True)  # type: ignore[union-attr]
        self._sync_roi_state()

    def _roi_toggled(self) -> None:
        if not bool(self.vars["export_roi_table"].get()):  # type: ignore[union-attr]
            self.vars["run_classifier"].set(False)  # type: ignore[union-attr]
        self._sync_roi_state()

    def _sync_roi_state(self) -> None:
        self._refresh_atlas_summary()
        self._on_config_changed()

    def _toggle_atlas_files(self) -> None:
        self._atlas_open = not self._atlas_open
        self._refresh_atlas_summary()

    def _atlas_paths(self) -> tuple[Path | None, Path | None]:
        return (
            _optional_path(str(self.vars["roi_atlas"].get())),  # type: ignore[union-attr]
            _optional_path(str(self.vars["roi_label_table"].get())),  # type: ignore[union-attr]
        )

    def _refresh_atlas_summary(self) -> None:
        """Show which atlas the ROI table uses, and the pickers when asked for."""

        if not bool(self.vars["export_roi_table"].get()):  # type: ignore[union-attr]
            for widget in (self.atlas_label, self.atlas_button, self.roi_reveal):
                widget.grid_remove()
            return
        atlas, labels = self._atlas_paths()
        if atlas is None or not atlas.is_file():
            text, color = self._t("atlas_missing"), WARNING_FG
        else:
            name = ellipsize(re.sub(r"\.nii(\.gz)?$", "", atlas.name), 30)
            key = "atlas_ready" if labels is not None and labels.is_file() else "atlas_no_labels"
            text, color = self._t(key).format(name=name), INK_SOFT
        self.atlas_label.configure(text=text, text_color=color)
        self.atlas_label.grid()
        self.atlas_button.configure(text=self._t("atlas_hide" if self._atlas_open else "atlas_change"))
        self.atlas_button.grid()
        if self._atlas_open:
            self.roi_reveal.grid()
        else:
            self.roi_reveal.grid_remove()

    def _set_settings_locked(self, locked: bool) -> None:
        # A run uses the settings it started with, so editing them is disabled.
        for widget in self._lockable:
            widget.configure(state="disabled" if locked else "normal")  # type: ignore[attr-defined]
            if isinstance(widget, ctk.CTkEntry):
                widget.configure(fg_color=PANEL if locked else FIELD, text_color=INK_SOFT if locked else INK)
        for toggle in self._toggles:
            toggle.set_enabled(not locked)

    def _state_snapshot(self) -> dict[str, object]:
        snapshot: dict[str, object] = {}
        for key in WORKFLOW_VISIBLE_FIELDS:
            value = self.vars[key]
            snapshot[key] = value.get() if hasattr(value, "get") else value
        snapshot.update(ENCAPSULATED_DEFAULTS)
        return snapshot

    def _validate_state(self) -> tuple[dict[str, object], PreflightResult]:
        state = self._state_snapshot()
        make_workflow_config(state)
        preflight = preflight_workflow_state(state)
        self._log(f"[preflight] matched {len(preflight.matches)} input file(s)\n")
        if bool(state["export_roi_table"]):
            atlas = str(state.get("roi_atlas", ""))
            label_table = str(state.get("roi_label_table", ""))
            if atlas and not _path_exists_or_empty(atlas):
                self._log(f"[warning] ROI atlas not found; workflow will continue without ROI tables unless classifier validation requires ROI features: {atlas}\n")
            if label_table and not _path_exists_or_empty(label_table):
                self._log(f"[warning] ROI label table not found; labels will be skipped if ROI export runs: {label_table}\n")
        return state, preflight

    def _on_config_changed(self) -> None:
        self._refresh_cli_box()
        self._schedule_runtime_status_refresh()
        self._schedule_match_count()

    # ------------------------------------------------------ live match count
    def _schedule_match_count(self, delay_ms: int = MATCH_DEBOUNCE_MS) -> None:
        """Debounce the live glob match count so typing never scans every key."""

        if self._match_after_id is not None:
            try:
                self.after_cancel(self._match_after_id)
            except tk.TclError:
                pass
        self._match_after_id = self.after(delay_ms, self._refresh_match_count)

    def _refresh_match_count(self) -> None:
        self._match_after_id = None
        input_glob = str(self.vars["input_glob"].get())  # type: ignore[union-attr]
        if input_glob != self._counted_glob and not self.is_running:
            # New inputs: the previous run's result no longer describes them.
            self._phase = "idle"
        self._counted_glob = input_glob
        self._match_count = safe_match_count(input_glob)
        text, color = match_count_display(self._match_count, str(self.language_var.get()))
        self.match_count_label.configure(text=text, text_color=color)
        self._refresh_action_buttons()
        self._refresh_run_view()

    # ------------------------------------------------------------ environment
    def _schedule_runtime_status_refresh(self, delay_ms: int = 300) -> None:
        if self._status_refresh_after_id is not None:
            try:
                self.after_cancel(self._status_refresh_after_id)
            except tk.TclError:
                pass
        self._status_refresh_after_id = self.after(delay_ms, self._refresh_runtime_status)

    def _refresh_runtime_status(self) -> None:
        self._status_refresh_after_id = None
        for child in self.asset_frame.winfo_children():
            child.destroy()

        language = str(self.language_var.get())
        classifier_required = bool(self.vars["run_classifier"].get())  # type: ignore[union-attr]
        statuses = build_runtime_asset_status(self._state_snapshot())
        self.mode_label.configure(text=runtime_mode_display(runtime_mode_label(statuses), language))

        colors = {"ready": SUCCESS_FG, "partial": WARNING_FG, "missing": DANGER_FG, "optional": INK_SOFT}
        plain, bold = self._asset_fonts
        states: dict[str, str] = {}
        row = 0
        for item in statuses:
            state = runtime_status_state(item, classifier_required=classifier_required)
            states[item.key] = state
            # Plain labels: these rows are rebuilt on every refresh, so they must
            # not accumulate in the i18n registry.
            ctk.CTkLabel(
                self.asset_frame, text=self._t(f"asset_{item.key}"), anchor="w", height=26, text_color=INK, font=plain
            ).grid(row=row, column=0, sticky="w")
            glyph = "✓ " if state == "ready" else ""
            ctk.CTkLabel(
                self.asset_frame,
                text=glyph + self._t(f"chip_{state}"),
                anchor="e",
                height=26,
                text_color=colors[state],
                font=bold,
            ).grid(row=row, column=1, sticky="e")
            row += 1
            if state in ("partial", "missing"):
                message, guidance = runtime_status_display(item, language)
                separator = "。" if language == "zh" else ". "
                ctk.CTkLabel(
                    self.asset_frame,
                    text=f"{message}{separator}{guidance}",
                    anchor="w",
                    justify="left",
                    wraplength=PANEL_TEXT_WIDTH,
                    text_color=INK_SOFT,
                    font=plain,
                ).grid(row=row, column=0, columnspan=2, pady=(0, 8), sticky="w")
                row += 1

        atlas, _labels = self._atlas_paths()
        key, level = environment_note(
            states,
            atlas_found=atlas is not None and atlas.is_file(),
            roi_enabled=bool(self.vars["export_roi_table"].get()),  # type: ignore[union-attr]
            classifier_required=classifier_required,
        )
        glyph, color = {
            "danger": ("!", DANGER_FG), "warning": ("!", WARNING_FG), "success": ("✓", SUCCESS_FG)
        }[level]
        self.env_note.configure(text=f"{glyph} {self._t(key)}", text_color=color)
        self._refresh_atlas_summary()

    # ----------------------------------------------------- command and log tools
    def _refresh_cli_box(self) -> None:
        try:
            cli = workflow_cli_display_command(self._state_snapshot())
        except Exception as exc:  # keep GUI responsive while fields are being edited
            cli = f"# incomplete configuration: {exc}"
        self.cli_box.configure(state="normal")
        self.cli_box.delete("1.0", "end")
        self.cli_box.insert("1.0", cli)
        self.cli_box.configure(state="disabled")

    def _copy_cli(self) -> None:
        try:
            cli = workflow_cli_command(self._state_snapshot())
        except Exception as exc:
            messagebox.showerror(self._t("dialog_cli_title"), str(exc))
            return
        self.clipboard_clear()
        self.clipboard_append(cli)
        self._show_copy_feedback(self.copy_button, "button_copy")

    def _copy_log(self) -> None:
        self.clipboard_clear()
        self.clipboard_append(self.log_box.get("1.0", "end-1c"))
        self._show_copy_feedback(self.log_copy_button, "button_copy_log")

    def _show_copy_feedback(self, button: object, key: str, duration_ms: int = COPY_FEEDBACK_MS) -> None:
        """Show "Copied ✓" on a copy button, then revert to its own label."""

        self._revert_copy_feedback()
        button.configure(text=self._t("button_copied"))  # type: ignore[attr-defined]
        self._copy_feedback = (button, key)
        self._copy_after_id = self.after(duration_ms, self._revert_copy_feedback)

    def _revert_copy_feedback(self) -> None:
        if self._copy_after_id is not None:
            try:
                self.after_cancel(self._copy_after_id)
            except tk.TclError:
                pass
            self._copy_after_id = None
        feedback, self._copy_feedback = self._copy_feedback, None
        if feedback is None:
            return
        button, key = feedback
        try:
            button.configure(text=self._t(key))  # type: ignore[attr-defined]
        except (tk.TclError, AttributeError, ValueError):
            pass

    def _open_folder(self, folder: Path | None) -> None:
        # Opens the OS file manager; a no-op while the folder does not exist yet.
        if folder is None or not folder.is_dir():
            return
        try:
            _open_path(folder)
        except Exception as exc:
            messagebox.showerror(self._t("dialog_open_title"), str(exc))

    def _open_output(self) -> None:
        self._open_folder(_optional_path(str(self.vars["out_dir"].get())))  # type: ignore[union-attr]

    def _open_results(self) -> None:
        # The last run's folder, even if the output field was edited since.
        self._open_folder(self.last_out_dir)

    def _clear_log(self) -> None:
        self.log_box.configure(state="normal")
        self.log_box.delete("1.0", "end")
        self.log_box.configure(state="disabled")

    # -------------------------------------------------------------------- run
    def _run_clicked(self) -> None:
        if self.is_running:
            return
        try:
            state, preflight = self._validate_state()
            config = make_workflow_config(state)
        except NoInputFilesError as exc:
            # Spec section 7.3: "No inputs" is a blocking error dialog.
            messagebox.showerror(
                self._t("dialog_no_inputs_title"),
                self._t("dialog_no_inputs_body").format(glob=exc.input_glob),
            )
            return
        except Exception as exc:
            messagebox.showerror(self._t("dialog_invalid_title"), str(exc))
            return

        if preflight.requires_confirmation:
            # Spec section 7.3: non-empty output warns and lets the user continue.
            if not messagebox.askokcancel(
                self._t("dialog_nonempty_output_title"),
                self._t("dialog_nonempty_output_body"),
                parent=self,
            ):
                self._log(
                    "[preflight] Output folder is not empty; run cancelled by user.\n"
                )
                return

        self.cancel_event.clear()
        config = replace(config, should_cancel=self.cancel_event.is_set)
        self.is_running = True
        self.last_out_dir = config.out_dir
        self._close_when_done = False
        self._begin_run_view(len(preflight.matches))
        self._refresh_action_buttons()
        self._log("\n[run] Starting HemiSpec standard workflow\n")
        self._log(f"[run] output: {config.out_dir}\n")
        self._log(f"[run] CLI: {workflow_cli_command(state)}\n")

        thread = threading.Thread(target=self._run_worker, args=(config,), daemon=True)
        thread.start()

    def _refresh_action_buttons(self) -> None:
        running = self.is_running
        stopping = running and self.cancel_event.is_set()
        if running:
            run_text = self._t("button_running")
        elif self._match_count:
            language = str(self.language_var.get())
            run_text = self._t("button_run_count").format(scans=scan_count_text(self._match_count, language))
        else:
            run_text = self._t("button_run")
        self.run_button.configure(
            text=run_text,
            state="disabled" if running else "normal",
            fg_color=HOVER if running else INK,
            text_color_disabled=INK_SOFT,
        )
        self.stop_button.configure(
            text=self._t("button_stop_requested" if stopping else "button_stop"),
            state="normal" if running and not stopping else "disabled",
        )
        set_resting_border(self.stop_button, 2, DANGER_FG if running and not stopping else CONTROL)
        self._set_settings_locked(running)
        self._refresh_theme_button()

    def _request_stop(self) -> None:
        if not self.is_running:
            return
        self.cancel_event.set()
        self._refresh_action_buttons()
        self._refresh_run_view()
        self._log(
            "[cancel] Cooperative stop requested. HemiSpec will stop after the current "
            "inference file and skip later stages; cleanup may still finish.\n"
        )

    def _stop_clicked(self) -> None:
        self._request_stop()

    def _run_worker(self, config: BilateralWorkflowConfig) -> None:
        def emit(text: str) -> None:
            self._events.put(("log", text))

        try:
            with contextlib.redirect_stdout(_StdoutProxy(emit)), contextlib.redirect_stderr(
                _StdoutProxy(emit)
            ):
                result = run_bilateral_workflow(config)
            self._events.put(("finished", (result, None)))
        except Exception as exc:  # pragma: no cover - GUI worker path
            detail = traceback.format_exc()
            self._events.put(("finished", (None, (exc, detail))))

    def _poll_events(self) -> None:
        self._poll_after_id = None
        touched = False
        try:
            for _ in range(400):
                kind, payload = self._events.get_nowait()
                if kind == "log":
                    touched = self._read_output_text(str(payload)) or touched
                elif kind == "finished":
                    result, error = payload  # type: ignore[misc]
                    self._run_finished(result, error)
                    touched = False
                    if self._closing:
                        return
        except queue.Empty:
            pass
        if touched:
            # One redraw per poll, however many lines arrived.
            self._refresh_run_view()
        if not self._closing:
            try:
                self._poll_after_id = self.after(80, self._poll_events)
            except tk.TclError:
                self._closing = True

    def _handle_output_text(self, text: str) -> None:
        if self._read_output_text(text):
            self._refresh_run_view()

    def _read_output_text(self, text: str) -> bool:
        """Log worker output and update the run state; True when it changed."""

        self._log(text)
        changed = False
        for line in text.splitlines():
            update = parse_progress_line(line)
            if update is not None:
                self._apply_progress(update)
                changed = True
            elif classify_log_line(line) == LOG_TAG_MODELS:
                self._loading_models = True
                changed = True
        return changed

    def _apply_progress(self, update: ProgressUpdate) -> None:
        self._loading_models = False
        self._run_stage = update.stage
        self._run_seen.add(update.stage)
        finished = finished_count(update)
        if finished is None or not update.total:
            self._run_file = ""
            return
        self._run_counts[update.stage] = (finished, update.total)
        if update.stage in SIDE_OF_STEP:
            # The log knows how many files the run really processes.
            self._run_total = update.total
            self._run_file = update.detail.partition(" ")[2]
        else:
            # Merge lines name a subject after it is written, not the current one.
            self._run_file = ""

    # --------------------------------------------------------------- run view
    def _begin_run_view(self, total: int) -> None:
        self._phase = "running"
        self._run_stage = None
        self._run_seen = set()
        self._run_counts = {}
        self._run_file = ""
        self._run_total = total
        self._run_error = ""
        self._run_result_dir = None
        self._loading_models = False
        self._run_steps = self._planned_steps()
        self._run_disabled = self._disabled_steps()
        self._run_started_at = time.monotonic()
        self._run_clock = 0.0
        self._refresh_run_view()
        self._schedule_elapsed_tick()

    def _planned_steps(self) -> tuple[str, ...]:
        extra = (("classifier", "run_classifier"), ("trt", "run_trt"))
        return RUN_STEPS + tuple(step for step, var in extra if bool(self.vars[var].get()))  # type: ignore[union-attr]

    def _disabled_steps(self) -> set[str]:
        return set() if bool(self.vars["export_roi_table"].get()) else {"roi"}  # type: ignore[union-attr]

    def _schedule_elapsed_tick(self) -> None:
        self._stop_elapsed_tick()
        self._elapsed_after_id = self.after(ELAPSED_TICK_MS, self._elapsed_tick)

    def _elapsed_tick(self) -> None:
        self._elapsed_after_id = None
        if not self.is_running:
            return
        self._refresh_run_view()
        self._schedule_elapsed_tick()

    def _stop_elapsed_tick(self) -> None:
        if self._elapsed_after_id is not None:
            try:
                self.after_cancel(self._elapsed_after_id)
            except tk.TclError:
                pass
            self._elapsed_after_id = None

    def _elapsed_seconds(self) -> float:
        if self._phase == "running" and self._run_started_at is not None:
            self._run_clock = max(0.0, time.monotonic() - self._run_started_at)
        return self._run_clock

    def _refresh_run_view(self) -> None:
        """Redraw headline, progress, rail and section from the run state."""

        phase = self._phase
        idle = phase == "idle"
        steps = self._planned_steps() if idle else self._run_steps
        disabled = self._disabled_steps() if idle else self._run_disabled
        states = rail_states(steps, None if idle else self._run_stage, phase, self._run_seen, disabled)
        fractions: dict[str, float | None] = {}
        if not idle:
            fractions = {step: done / total for step, (done, total) in self._run_counts.items()}

        headline, color = self._headline()
        progress, progress_color, detail = self._progress_text()
        self.headline_label.configure(text=headline, text_color=color)
        self.progress_label.configure(text=progress, text_color=progress_color)
        self.detail_label.configure(text=detail)

        self.rail.set_steps(
            tuple(
                RailStep(
                    step,
                    self._t(f"stage_{step}"),
                    self._t(f"short_{step}"),
                    2.2 if step in SIDE_OF_STEP else 1.2,
                    SIDE_OF_STEP.get(step, "ink"),
                )
                for step in steps
            )
        )
        self.rail.set_states(states, fractions)
        self.section.set_status(
            self._side_status("left", "r_to_l", states),
            self._side_status("right", "l_to_r", states),
            self._t("section_caption"),
        )
        self._refresh_results_button()

    def _headline(self) -> tuple[str, str]:
        language = str(self.language_var.get())
        step = self._run_stage
        if self._phase == "idle":
            if not self._match_count:
                return self._t("head_choose"), INK
            return self._t("head_ready").format(scans=scan_count_text(self._match_count, language)), INK
        if self._phase == "done":
            clock = format_elapsed(self._elapsed_seconds())
            scans = scan_count_text(self._run_total, language)
            return self._t("head_done").format(scans=scans, clock=clock), INK
        if self._phase == "stopped":
            return self._t("head_stopped"), INK
        if self._phase == "failed":
            name = self._t(f"stage_{step or 'queued'}")
            finished, total = self._run_counts.get(step or "", (0, 0))
            if finished < total:
                text = self._t("head_failed_scan").format(step=name, n=finished + 1, total=total)
            else:
                text = self._t("head_failed").format(step=name)
            return text, DANGER_FG
        if self.cancel_event.is_set():
            return self._t("head_closing" if self._close_when_done else "head_stopping"), INK
        if self._loading_models:
            return self._t("head_models"), INK
        return self._t(f"head_{step}" if step else "head_prepare"), INK

    def _progress_text(self) -> tuple[str, str, str]:
        """Return the progress line, its color, and the quieter line below it."""

        if self._phase == "idle":
            return self._t("idle_note"), INK_SOFT, ""
        if self._phase == "done":
            return self._t("done_note").format(path=self._run_result_dir), INK, ""
        if self._phase == "failed":
            return ellipsize(self._run_error, 220), INK, self._t("kept_note")
        if self._phase == "stopped":
            return self._t("kept_note"), INK, ""
        finished, total = self._run_counts.get(self._run_stage or "", (None, None))
        text = run_progress_text(finished, total, self._elapsed_seconds(), str(self.language_var.get()))
        if self._run_stage in SIDE_OF_STEP and finished is not None and finished == total:
            return text, INK, self._t("computing_note")
        return text, INK, self._t("current_file").format(name=self._run_file) if self._run_file else ""

    def _side_status(self, side: str, step: str, states: dict[str, str]) -> SideStatus:
        title = self._t(f"side_{side}")
        note = self._t("side_from_right" if side == "left" else "side_from_left")
        if self._phase == "idle":
            return SideStatus(title, note)
        state = states[step]
        finished, total = self._run_counts.get(step, (0, self._run_total))
        if state == "done":
            finished = total
        key = {"done": "side_done", "active": "side_active", "error": "side_stopped", "stopped": "side_stopped"}
        return SideStatus(
            title,
            note,
            self._t(key.get(state, "side_waiting")),
            f"{finished}/{total}",
            finished / total if total else 0.0,
        )

    def _refresh_results_button(self) -> None:
        # Filled after a successful run; also usable for what a stopped or failed
        # run left behind.
        done = self._phase == "done"
        folder = self.last_out_dir
        usable = self._phase in ("done", "stopped", "failed") and folder is not None and folder.is_dir()
        self.results_button.configure(
            state="normal" if usable else "disabled",
            fg_color=INK if done else "transparent",
            hover_color=INK_HOVER if done else HOVER,
            text_color=ON_INK if done else INK,
        )

    def _run_finished(self, result: BilateralWorkflowResult | None, error: tuple[BaseException, str] | None) -> None:
        self._elapsed_seconds()  # freeze the clock before the phase changes
        self.is_running = False
        self.cancel_event.clear()
        self._loading_models = False
        self._stop_elapsed_tick()
        if error is not None:
            exc, detail = error
            if isinstance(exc, CancelledError):
                self._phase = "stopped"
                self._log("[stopped] HemiSpec workflow stopped by user.\n")
            else:
                # No modal on failure: the headline names the failed step and the
                # log opens with the details.
                self._phase = "failed"
                self._run_error = str(exc) or type(exc).__name__
                self._log(f"[error] {exc}\n{detail}\n")
                self._select_drawer("log")
            self._refresh_action_buttons()
            self._refresh_run_view()
            self._close_if_requested()
            return
        assert result is not None
        self._phase = "done"
        self._run_result_dir = result.hemi_maps_dir
        self._refresh_action_buttons()
        self._refresh_run_view()
        self._log("[done] HemiSpec workflow complete\n")
        self._log(f"out_dir: {result.out_dir}\n")
        self._log(f"voxel_maps: {result.hemi_maps_dir}\n")
        intermediate_dir = result.out_dir / "intermediate"
        if intermediate_dir.exists() and any(intermediate_dir.iterdir()):
            self._log(f"intermediate_outputs: retained under {intermediate_dir}\n")
        else:
            self._log(
                "intermediate_outputs: removed after a successful run. Enable "
                "'Keep intermediate files' "
                "to retain intermediate/recon, direction_metrics, and combined_maps.\n"
            )
        self._log(f"subject_summary_csv: {result.subject_summary_csv}\n")
        self._log(f"roi_csv: {result.roi_csv if result.roi_csv else 'skipped'}\n")
        self._log(f"roi_wide_csv: {result.roi_wide_csv if result.roi_wide_csv else 'skipped'}\n")
        if result.classifier is not None:
            self._log(f"classifier_summary: {result.classifier.summary_csv}\n")
        if result.trt is not None:
            self._log(f"trt_summary: {result.trt.summary_csv}\n")
        self._close_if_requested()

    def _close_if_requested(self) -> None:
        if not self._close_when_done:
            return
        self._closing = True
        self._log("[close] Run finished; closing HemiSpec.\n")
        try:
            self.after(150, self.destroy)
        except tk.TclError:
            self.destroy()

    def _on_close(self) -> None:
        if not self.is_running:
            self._closing = True
            self.destroy()
            return
        if messagebox.askyesno(
            self._t("dialog_close_title"),
            self._t("dialog_close_body"),
            parent=self,
        ):
            if not self.is_running:
                # The run ended while the question was open.
                self._closing = True
                self.destroy()
                return
            self._close_when_done = True
            self._request_stop()
            self._log("[close] Close requested; HemiSpec will close after the current file and cleanup.\n")

    # -------------------------------------------------------------------- log
    def _threadsafe_log(self, text: str) -> None:
        """Queue worker output for the main-thread poller.

        Kept as a small public seam for compatibility with earlier GUI builds.
        """

        if text:
            self._events.put(("log", text))

    def _log_is_at_bottom(self) -> bool:
        """Return True when the log is scrolled to (or past) the end."""

        if not hasattr(self, "log_box"):
            return True
        try:
            return should_autoscroll(self.log_box.yview())
        except (tk.TclError, AttributeError, ValueError):
            return True

    def _log(self, text: str) -> None:
        if not hasattr(self, "log_box"):
            return
        # Spec section 7.2: autoscroll only while the user is already at the
        # bottom; stay put while the user has scrolled up to read.
        at_bottom = self._log_is_at_bottom()
        self.log_box.configure(state="normal")
        # Spec section 7.3 "Log tags": tag every chunk separately so a
        # multi-line write gets one style per line and a partial (unterminated)
        # final chunk is still classified.
        for chunk in str(text).splitlines(keepends=True) or ([str(text)] if text else []):
            start = self.log_box.index("end-1c")
            self.log_box.insert("end", chunk)
            self.log_box.tag_add(classify_log_line(chunk), start, "end-1c")
        if at_bottom:
            self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def _configure_log_tags(self) -> None:
        """Create the spec section 7.3 log tags on the underlying tk.Text.

        ``CTkTextbox.tag_config`` rejects ``font`` (it would not scale), so the
        bold variants are configured directly on the inner tk.Text widget.
        """

        textbox = getattr(self.log_box, "_textbox", None)
        if textbox is None:
            return
        try:
            textbox.tag_configure(LOG_TAG_DEFAULT, foreground=INK)
            textbox.tag_configure(LOG_TAG_MODELS, foreground=LEFT_TEXT)
            textbox.tag_configure(LOG_TAG_WARNING, foreground=WARNING_FG)
            textbox.tag_configure(LOG_TAG_ERROR, foreground=DANGER_FG)
        except tk.TclError:
            return
        self._refresh_log_tag_fonts()
        # The bold variants track the UI font family when the language changes.
        font_obj = getattr(self.log_box, "_font", None)
        if font_obj is not None and hasattr(font_obj, "add_size_configure_callback"):
            font_obj.add_size_configure_callback(self._refresh_log_tag_fonts)

    def _refresh_log_tag_fonts(self) -> None:
        """Re-create the bold log font from the log box's current UI font."""

        textbox = getattr(self.log_box, "_textbox", None)
        if textbox is None:
            return
        bold: object | None = None
        try:
            bold = tkfont.Font(root=self, font=textbox.cget("font"))
            bold.configure(weight="bold")
        except (tk.TclError, ValueError):
            bold = None
        self._log_bold_font = bold
        bold_kwargs = {"font": bold} if bold is not None else {}
        try:
            textbox.tag_configure(LOG_TAG_WORKFLOW, foreground=INK, **bold_kwargs)
            textbox.tag_configure(LOG_TAG_SUCCESS, foreground=SUCCESS_FG, **bold_kwargs)
        except tk.TclError:
            pass


def main() -> None:
    try:
        ensure_gui_dependency()
    except MissingGuiDependency as exc:
        root = tk.Tk()
        root.withdraw()
        _apply_window_icon(root)
        messagebox.showerror("Missing HemiSpec GUI dependency", str(exc))
        root.destroy()
        raise SystemExit(str(exc)) from exc
    app = HemiSpecGui()
    app.mainloop()


if __name__ == "__main__":
    main()
