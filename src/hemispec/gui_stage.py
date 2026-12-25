"""Run-area widgets of the HemiSpec GUI: the stained section and the step rail.

The section is a drawing of progress, not of data: every finished scan stains
more cells outward from the midline of the hemisphere being reconstructed. The
rail carries the authoritative state of the whole workflow, because merging and
the tables come after both hemispheres are fully stained.
"""

from __future__ import annotations

import math
import tkinter as tk
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Callable

import numpy as np

SECTION_WIDTH_MM = 146.0
SECTION_HEIGHT_MM = 125.6
SUPERSAMPLE = 2
RESIZE_DEBOUNCE_MS = 90
RAIL_HEIGHT = 46
RAIL_BAR = 6
RAIL_TICK_MS = 60
# Below this height (logical units) the drawing is dropped and only the counts stay.
MIN_SECTION_HEIGHT = 150

STATE_GLYPHS = {"pending": "", "active": "●", "done": "✓", "error": "!", "stopped": "■", "skipped": "–"}


def _rgb(color: str) -> np.ndarray:
    return np.array([int(color[i : i + 2], 16) for i in (1, 3, 5)], dtype=float)


@lru_cache(maxsize=1)
def load_cells(path: Path) -> np.ndarray | None:
    """Return the (n, 7) cell table: x, y, size, aspect, angle, tint, stain order."""

    try:
        with np.load(path) as stored:
            return stored["cells"].astype(float)
    except (OSError, KeyError, ValueError):
        return None


def render_section(
    cells: np.ndarray,
    px_per_mm: float,
    background: str,
    unstained: tuple[str, str],
    left: tuple[str, str],
    right: tuple[str, str],
    left_fraction: float,
    right_fraction: float,
) -> object:
    """Draw the section as a PIL image. Raises ImportError without Pillow."""

    from PIL import Image, ImageDraw

    scale = px_per_mm * SUPERSAMPLE
    size = (int(SECTION_WIDTH_MM * scale), int(SECTION_HEIGHT_MM * scale))
    image = Image.new("RGB", size, background)
    draw = ImageDraw.Draw(image)

    x, y, radius, aspect, angle, tint, order = cells.T
    is_left = x < 0
    stained = order < np.where(is_left, left_fraction, right_fraction)
    ends = np.array([[_rgb(c) for c in pair] for pair in (unstained, left, right)])
    which = np.where(stained, np.where(is_left, 1, 2), 0)
    colors = ends[which, 0] + (ends[which, 1] - ends[which, 0]) * tint[:, None]

    turn = np.linspace(0, 2 * np.pi, 10, endpoint=False)
    reach = radius * np.where(stained, 1.0, 0.82) * scale
    ex = reach[:, None] * np.cos(turn)
    ey = (reach * aspect)[:, None] * np.sin(turn)
    cos, sin = np.cos(angle)[:, None], np.sin(angle)[:, None]
    px = (x[:, None] + SECTION_WIDTH_MM / 2) * scale + ex * cos - ey * sin
    py = (y[:, None] + 1.0) * scale + ex * sin + ey * cos
    outlines = np.stack([px, py], axis=2).reshape(len(cells), -1).tolist()
    for outline, color in zip(outlines, colors.astype(int).tolist()):
        draw.polygon(outline, fill=tuple(color))
    return image.resize((size[0] // SUPERSAMPLE, size[1] // SUPERSAMPLE), Image.LANCZOS)


@dataclass(frozen=True)
class SideStatus:
    """Text and stain level of one hemisphere."""

    title: str
    note: str
    state: str = ""
    count: str = ""
    fraction: float = 0.0


class SectionView(tk.Canvas):
    """The stained coronal section with one count block per hemisphere."""

    def __init__(
        self,
        master: object,
        cells_path: Path | None,
        colors: Callable[[], dict[str, object]],
        fonts: Callable[[int, str, bool], tuple[str, int, str]],
        scaling: Callable[[], float],
    ) -> None:
        self._colors = colors
        super().__init__(master, highlightthickness=0, bd=0, width=1, height=1, bg=str(colors()["stage"]))
        self._cells = load_cells(cells_path) if cells_path is not None else None
        self._fonts = fonts
        self._scaling = scaling
        self._left = SideStatus("", "")
        self._right = SideStatus("", "")
        self._caption = ""
        self._photo: object | None = None
        self._photo_key: tuple[object, ...] | None = None
        self._after_id: str | None = None
        self.bind("<Configure>", self._on_configure)

    def set_status(self, left: SideStatus, right: SideStatus, caption: str) -> None:
        if (left, right, caption) == (self._left, self._right, self._caption):
            return
        self._left, self._right, self._caption = left, right, caption
        self.redraw()

    def has_picture(self) -> bool:
        return self._photo is not None

    def destroy(self) -> None:
        if self._after_id is not None:
            self.after_cancel(self._after_id)
            self._after_id = None
        super().destroy()

    def _on_configure(self, _event: object = None) -> None:
        if self._after_id is not None:
            self.after_cancel(self._after_id)
        self._after_id = self.after(RESIZE_DEBOUNCE_MS, self._resized)

    def _resized(self) -> None:
        self._after_id = None
        self.redraw()

    def redraw(self) -> None:
        width, height = self.winfo_width(), self.winfo_height()
        if width < 40 or height < 20:
            return
        self.delete("all")
        s = self._scaling()
        compact = height < MIN_SECTION_HEIGHT * s
        if compact:
            for side, status in ((0, self._left), (1, self._right)):
                self._draw_side_line(side, status, width, height)
            self._photo = None
            self._photo_key = None
            return
        caption_height = 30 * s
        soft = str(self._colors()["ink_soft"])
        caption = self._width(self.create_text(
            width / 2, height - 11 * s, text=self._caption, anchor="center",
            font=self._fonts(13, "normal", False), fill=soft,
        ))
        notes = [
            self.create_text(
                1 if side == 0 else width - 1, height - 11 * s, text=status.note, anchor="w" if side == 0 else "e",
                font=self._fonts(14, "normal", False), fill=soft, tags="note",
            )
            for side, status in ((0, self._left), (1, self._right))
        ]
        block = max(self._width(item) for item in notes)
        # The caption is permanent; in a narrow window the side notes make room.
        lift = 22 * s
        if caption + 2 * block + 24 * s > width:
            self.delete("note")
            lift = 0.0
        block = max(
            self._draw_side(side, status, width, height - 11 * s - lift, s)
            for side, status in ((0, self._left), (1, self._right))
        )
        # Keep the lower lobes clear of the count blocks in the corners.
        room_w = width - block * 1.8
        room_h = height - caption_height
        self._draw_picture(width / 2, room_h / 2, min(room_w / SECTION_WIDTH_MM, room_h / SECTION_HEIGHT_MM))

    def _draw_picture(self, cx: float, cy: float, px_per_mm: float) -> None:
        if self._cells is None or px_per_mm <= 0.6:
            self._photo = None
            return
        c = self._colors()
        key = (
            round(px_per_mm, 3), c["stage"], round(self._left.fraction, 4), round(self._right.fraction, 4),
        )
        if key != self._photo_key or self._photo is None:
            try:
                from PIL import ImageTk

                image = render_section(
                    self._cells, px_per_mm, str(c["stage"]), c["cell"], c["left"], c["right"],  # type: ignore[arg-type]
                    self._left.fraction, self._right.fraction,
                )
                self._photo = ImageTk.PhotoImage(image, master=self)
                self._photo_key = key
            except ImportError:
                # Pillow is part of the [gui] extra; without it the counts and
                # the rail still report everything.
                self._cells = None
                self._photo = None
                return
        self.create_image(cx, cy, image=self._photo, tags="section")
        self.tag_lower("section")

    def _side_place(self, side: int, width: int) -> tuple[int, str, str]:
        c = self._colors()
        if side == 0:
            return 1, "w", str(c["left_text"])
        return width - 1, "e", str(c["right_text"])

    def _draw_side_line(self, side: int, status: SideStatus, width: int, height: int) -> None:
        x, anchor, color = self._side_place(side, width)
        text = "  ".join(part for part in (status.title, status.count, status.state) if part)
        self.create_text(x, height / 2, text=text, anchor=anchor, font=self._fonts(16, "bold", False), fill=color)

    def _draw_side(self, side: int, status: SideStatus, width: int, y: float, s: float) -> float:
        """Stack state, count and title upward from ``y``; return the block width."""

        c = self._colors()
        x, anchor, color = self._side_place(side, width)
        widths = []
        if status.state:
            widths.append(self._width(self.create_text(
                x, y, text=status.state, anchor=anchor, font=self._fonts(14, "bold", False), fill=str(c["ink"]))))
            y -= 30 * s
        if status.count:
            widths.append(self._width(self.create_text(
                x, y, text=status.count, anchor=anchor, font=self._fonts(32, "normal", True), fill=color)))
            y -= 33 * s
        widths.append(self._width(self.create_text(
            x, y, text=status.title, anchor=anchor, font=self._fonts(18, "bold", False), fill=color)))
        return max(widths)

    def _width(self, item: int) -> float:
        box = self.bbox(item)
        return float(box[2] - box[0]) if box else 0.0


@dataclass(frozen=True)
class RailStep:
    """One workflow step: its id, full label, short label, weight and role."""

    key: str
    label: str
    short: str
    weight: float = 1.0
    role: str = "ink"


class StepRail(tk.Canvas):
    """All workflow steps in order, each with its own progress segment."""

    def __init__(
        self,
        master: object,
        colors: Callable[[], dict[str, object]],
        fonts: Callable[[int, str, bool], tuple[str, int, str]],
        scaling: Callable[[], float],
    ) -> None:
        self._colors = colors
        super().__init__(master, highlightthickness=0, bd=0, width=1, height=RAIL_HEIGHT, bg=str(colors()["stage"]))
        self._fonts = fonts
        self._scaling = scaling
        self._steps: tuple[RailStep, ...] = ()
        self._states: dict[str, str] = {}
        self._fractions: dict[str, float | None] = {}
        self._phase = 0.0
        self._tick_id: str | None = None
        self.bind("<Configure>", lambda _event: self.redraw())

    def set_steps(self, steps: tuple[RailStep, ...]) -> None:
        self._steps = steps
        self.redraw()

    def set_states(self, states: dict[str, str], fractions: dict[str, float | None]) -> None:
        self._states = dict(states)
        self._fractions = dict(fractions)
        self._sync_animation()
        self.redraw()

    def state(self, key: str) -> str:
        return self._states.get(key, "pending")

    def fraction(self, key: str) -> float | None:
        """Filled share of one segment; None while the step has no counter."""

        return self._fractions.get(key)

    def is_animating(self) -> bool:
        return self._tick_id is not None

    def destroy(self) -> None:
        if self._tick_id is not None:
            self.after_cancel(self._tick_id)
            self._tick_id = None
        super().destroy()

    def _sync_animation(self) -> None:
        moving = any(
            state == "active" and self._fractions.get(key) is None for key, state in self._states.items()
        )
        if moving and self._tick_id is None:
            self._tick_id = self.after(RAIL_TICK_MS, self._tick)
        elif not moving and self._tick_id is not None:
            self.after_cancel(self._tick_id)
            self._tick_id = None

    def _tick(self) -> None:
        self._phase = (self._phase + 0.03) % 1.0
        self._tick_id = self.after(RAIL_TICK_MS, self._tick)
        self.redraw()

    def redraw(self) -> None:
        s = self._scaling()
        height = int(round(RAIL_HEIGHT * s))
        if int(self.cget("height")) != height:
            self.configure(height=height)
        width = self.winfo_width()
        self.delete("all")
        if width < 40 or not self._steps:
            return
        c = self._colors()
        gap = 8 * s
        unit = (width - gap * (len(self._steps) - 1)) / sum(step.weight for step in self._steps)
        top = 30 * s
        bottom = top + RAIL_BAR * s
        x = 0.0
        for step in self._steps:
            x1 = x + unit * step.weight
            self._draw_step(step, x, x1, top, bottom, s, c)
            x = x1 + gap

    def _draw_step(
        self, step: RailStep, x0: float, x1: float, top: float, bottom: float, s: float, c: dict[str, object]
    ) -> None:
        state = self.state(step.key)
        strong = state in ("active", "error", "stopped")
        color = str(c["danger"] if state == "error" else c["ink"] if strong or state == "done" else c["ink_soft"])
        font = self._fonts(14, "bold" if strong else "normal", False)
        glyph = STATE_GLYPHS.get(state, "")
        prefix = f"{glyph} " if glyph else ""
        # Full label, then the short one, then the glyph: never overlap a neighbour.
        for text in (prefix + step.label, prefix + step.short, glyph):
            item = self.create_text(x0, 13 * s, text=text, anchor="w", font=font, fill=color, tags=("label", step.key))
            box = self.bbox(item)
            if not text or box is None or box[2] - box[0] <= x1 - x0:
                break
            self.delete(item)

        if state == "skipped":
            middle = (top + bottom) / 2
            self.create_line(x0, middle, x1, middle, fill=str(c["control"]), width=max(1.0, 1.5 * s), dash=(4, 4))
            return
        self.create_rectangle(x0, top, x1, bottom, fill=str(c["track"]), outline="")
        role = {"left": c["left_text"], "right": c["right_text"]}.get(step.role, c["ink"])
        fill = str(c["danger"] if state == "error" else role)
        fraction = self.fraction(step.key)
        if state == "done":
            self.create_rectangle(x0, top, x1, bottom, fill=fill, outline="")
        elif state == "active" and fraction is None:
            span = (x1 - x0) * 0.3
            start = x0 + (x1 - x0 - span) * (0.5 - 0.5 * math.cos(2 * math.pi * self._phase))
            self.create_rectangle(start, top, start + span, bottom, fill=fill, outline="")
        elif fraction:
            self.create_rectangle(x0, top, x0 + (x1 - x0) * min(1.0, fraction), bottom, fill=fill, outline="")
