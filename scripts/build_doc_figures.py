"""Build the documentation figures that follow the page language and color scheme.

Run from a source checkout: ``python scripts/build_doc_figures.py``.
Needs numpy, Pillow and scipy, plus a CJK font for the Chinese labels.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

ROOT = Path(__file__).resolve().parents[1]
FIGURES = ROOT / "docs" / "assets" / "figures"
CELLS = ROOT / "src" / "hemispec" / "resources" / "gui" / "section_cells.npz"

SCHEMES = {
    "light": {"ink": "#111318", "soft": "#4a5260", "line": "#7d8696", "left": "#2e3440", "right": "#c4221a", "recon": "0.5"},
    "dark": {"ink": "#f1f4f8", "soft": "#b4bcc8", "line": "#7d8696", "left": "#dfe4ea", "right": "#ff7668", "recon": "0.74", "card": "#1a1d24"},
}
FONT = (
    "-apple-system,BlinkMacSystemFont,'Segoe UI','PingFang SC','Hiragino Sans GB',"
    "'Microsoft YaHei UI','Microsoft YaHei','Noto Sans CJK SC',Arial,sans-serif"
)

# ---------------------------------------------------------------- workflow SVG

WORKFLOW_TEXT = {
    "en": {
        "heads": ("Gray-matter map", "Reconstruct the other side", "Compare", "ANS and RNS maps"),
        "source": ("Left, actual", "Right, actual"),
        "recon": ("Right, reconstructed", "Left, reconstructed"),
        "actual": ("Right, actual", "Left, actual"),
        "optional": "Optional, from the maps",
        "extras": ("ROI table", "Hemisphere classifier check", "Test–retest reliability"),
    },
    "zh": {
        "heads": ("灰质图", "用一侧重建另一侧", "与实际比较", "ANS 与 RNS 图"),
        "source": ("左半球（实际）", "右半球（实际）"),
        "recon": ("右半球（重建）", "左半球（重建）"),
        "actual": ("右半球（实际）", "左半球（实际）"),
        "optional": "可选，基于上述结果图",
        "extras": ("ROI 表", "半球分类器验证", "重测信度"),
    },
}


def _half_paths(left: bool) -> str:
    """One hemisphere as round-capped zero-length strokes, in 0.1 mm units."""

    with np.load(CELLS) as stored:
        cells = stored["cells"].astype(float)
    cells = cells[(cells[:, 0] < 0) == left]
    cells = cells[np.argsort(cells[:, 6], kind="stable")][::3]
    x, y, radius = cells[:, 0], cells[:, 1], cells[:, 2]
    groups = []
    edges = np.quantile(radius, [0, 0.1, 0.55, 1])
    for low, high in zip(edges[:-1], edges[1:]):
        chosen = (radius >= low) & ((radius < high) | (high == edges[-1]))
        width = 2 * radius[chosen].mean() * 1.45 * 10
        points = "".join(f"M{px * 10:.0f} {py * 10:.0f}h0" for px, py in zip(x[chosen], y[chosen]))
        groups.append(f'<path stroke-width="{width:.0f}" d="{points}"/>')
    return "".join(groups)


def workflow_svg(language: str, scheme: str) -> str:
    text, color = WORKFLOW_TEXT[language], SCHEMES[scheme]
    with np.load(CELLS) as stored:
        ys = stored["cells"][:, 1].astype(float)
        xs = stored["cells"][:, 0].astype(float)
    middle, half_width = (ys.min() + ys.max()) / 2, np.abs(xs).max()
    scale = 120 / (ys.max() - ys.min())
    out: list[str] = []

    def half(side: str, center_x: float, center_y: float, opacity: str = "1") -> None:
        inner = half_width * scale / 2 * (1 if side == "left" else -1)
        out.append(
            f'<use href="#{side}" transform="translate({center_x + inner:.1f} {center_y - middle * scale:.1f}) '
            f'scale({scale / 10:.4f})" stroke="{color[side]}" opacity="{opacity}"/>'
        )

    def label(x: float, y: float, value: str, size: int = 17, anchor: str = "middle", fill: str = "ink", extra: str = "") -> None:
        out.append(
            f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}" fill="{color.get(fill, fill)}"{extra}>{value}</text>'
        )

    def arrow(x0: float, x1: float, y: float, both: bool = False) -> None:
        start = f'M{x0 + 7} {y - 5}L{x0} {y}L{x0 + 7} {y + 5}' if both else ""
        out.append(
            f'<path d="M{x0} {y}H{x1}M{x1 - 7} {y - 5}L{x1} {y}L{x1 - 7} {y + 5}{start}" '
            f'fill="none" stroke="{color["ink"]}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>'
        )

    columns = ((8, 166), (184, 444), (468, 628), (652, 952))
    for number, ((x0, x1), head) in enumerate(zip(columns, text["heads"]), start=1):
        out.append(f'<path d="M{x0} 10H{x1}" stroke="{color["ink"]}" stroke-width="1.5"/>')
        label(x0, 37, f"{number:02d}", 16, "start", "right")
        label(x0, 64, head, 20, "start", extra=' font-weight="600"')

    rows = (156, 330)
    center = sum(rows) / 2
    offset = half_width * scale / 2 + 0.5
    half("left", 82 - offset, center)
    half("right", 82 + offset, center)
    label(82, center + 90, "*_GM_masked", 16, fill="soft")
    label(82, center + 111, ".nii.gz", 16, fill="soft")
    for row, (source, target) in enumerate((("left", "right"), ("right", "left"))):
        y, suffix = rows[row], target[0].upper()
        out.append(
            f'<path d="M160 {center}C176 {center} 164 {y} 180 {y}" fill="none" stroke="{color["line"]}" stroke-width="1.8"/>'
        )
        half(source, 228, y)
        arrow(276, 344, y)
        label(310, y - 11, "L→R" if row == 0 else "R→L", 17, extra=' font-weight="600"')
        label(310, y + 24, "DGN", 16, fill="soft")
        half(target, 392, y, color["recon"])
        arrow(444, 516, y, both=True)
        half(target, 564, y)
        arrow(612, 652, y)
        for x, metric in ((728, "ANS"), (876, "RNS")):
            out.append(
                f'<rect x="{x - 62}" y="{y - 68}" width="124" height="136" rx="2" fill="none" stroke="{color["line"]}"/>'
            )
            half(target, x, y)
            label(x, y + 90, f"{metric}.{suffix}", 17, extra=' font-weight="600"')
        label(236, y + 86, text["source"][row], 16)
        label(382, y + 86, text["recon"][row], 16)
        label(564, y + 86, text["actual"][row], 16)

    label(666, 456, "ANS = |Act − Recon|", 16, "start", "soft")
    label(666, 480, "RNS = |(Act − Recon) / (Act + Recon)|", 16, "start", "soft")

    out.append(f'<path d="M8 508H952" stroke="{color["line"]}" stroke-width="1"/>')
    label(8, 546, text["optional"], 17, "start", "soft")
    for x0, x1, value in zip((222, 392, 690), (342, 632, 952), text["extras"]):
        out.append(f'<rect x="{x0}" y="524" width="{x1 - x0}" height="34" rx="2" fill="none" stroke="{color["ink"]}" stroke-width="1.2"/>')
        label((x0 + x1) / 2, 547, value, 17)
    arrow(348, 386, 541)

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 566" width="960" height="566" lang="{language}" '
        f'font-family="{FONT}"><defs><g id="left" stroke-linecap="round">{_half_paths(True)}</g>'
        f'<g id="right" stroke-linecap="round">{_half_paths(False)}</g></defs>{"".join(out)}</svg>\n'
    )


# ------------------------------------------------- study-design figure variants

# (regular file, bold file, face index)
CJK_FONTS = (
    ("C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/msyhbd.ttc", 0),
    ("/System/Library/Fonts/STHeiti Light.ttc", "/System/Library/Fonts/STHeiti Medium.ttc", 0),
    (
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        2,  # Simplified Chinese
    ),
)
# (box to clear, Chinese label, size, bold)
STUDY_LABELS = (
    ((400, 25, 474, 60), "输入灰质图", 16, True),
    ((574, 33, 696, 52), "重建", 17, True),
    ((837, 33, 987, 55), "差异分析", 17, True),
    ((1071, 25, 1231, 59), "半球特异性指标", 17, True),
    ((1287, 35, 1455, 55), "下游分析", 17, True),
    ((1323, 63, 1418, 96), "半球分类", 17, False),
    ((1320, 242, 1415, 276), "利手分类", 17, False),
    ((1307, 282, 1360, 313), "左利手", 16, False),
    ((1388, 282, 1440, 313), "右利手", 16, False),
    ((81, 290, 174, 326), "同源成分", 17, False),
    ((232, 298, 339, 317), "共享因子", 17, False),
    ((80, 336, 170, 373), "特异成分", 17, False),
    ((233, 347, 339, 367), "独有因子", 17, False),
    ((595, 138, 672, 152), "生成器", 16, False),
    ((593, 295, 670, 310), "生成器", 16, False),
)
# Brain and hand pictures keep their colors in the dark version.
STUDY_PICTURES = (
    (116, 110, 172, 240), (190, 108, 250, 240), (398, 88, 457, 219), (402, 240, 463, 374),
    (806, 87, 866, 220), (884, 86, 944, 219), (803, 239, 862, 373), (880, 240, 936, 371),
    (1302, 110, 1359, 237), (1378, 110, 1438, 239), (1312, 314, 1370, 376), (1374, 314, 1431, 376),
)  # fmt: skip


def translate_study_design(image: Image.Image) -> Image.Image:
    fonts = next((entry for entry in CJK_FONTS if all(Path(name).exists() for name in entry[:2])), None)
    if fonts is None:
        raise SystemExit("No CJK font found. Looked for: " + ", ".join(entry[0] for entry in CJK_FONTS))
    image = image.copy()
    draw = ImageDraw.Draw(image)
    for (x0, y0, x1, y1), value, size, bold in STUDY_LABELS:
        draw.rectangle((x0, y0, x1, y1), fill=image.getpixel((x0, y0)))
        draw.text(((x0 + x1) / 2, (y0 + y1) / 2), value, "black", ImageFont.truetype(fonts[bold], size, index=fonts[2]), "mm")
    return image


def darken_study_design(image: Image.Image) -> Image.Image:
    """Turn white paper dark and black ink light; keep every colored area."""

    rgb = np.asarray(image).astype(float)
    ink = np.array([int(SCHEMES["dark"]["ink"][i : i + 2], 16) for i in (1, 3, 5)], float)
    chroma = rgb.max(2) - rgb.min(2)
    keep = ndimage.binary_fill_holes(chroma > 16)
    pictures = np.zeros_like(keep)
    for x0, y0, x1, y1 in STUDY_PICTURES:
        window = (slice(y0, y1), slice(x0, x1))
        blobs, _ = ndimage.label(ndimage.binary_fill_holes(rgb[window].min(2) < 236))
        pictures[window] |= blobs == np.argmax(np.bincount(blobs.ravel())[1:]) + 1

    keep &= ~pictures

    color = np.broadcast_to(ink, rgb.shape).copy()
    alpha = 1 - rgb.mean(2) / 255
    color[keep], alpha[keep] = rgb[keep], 1
    # Shape outlines go from black to light: replace the black share of each edge pixel.
    edge = keep & ~ndimage.binary_erosion(keep, iterations=2)
    shapes, _ = ndimage.label(keep)
    for index, window in enumerate(ndimage.find_objects(shapes), start=1):
        own, part = shapes[window] == index, rgb[window]
        light = part.max(2)
        fill = own & (light >= 0.9 * np.percentile(light[own], 90))
        nearest = ndimage.distance_transform_edt(~fill, return_distances=False, return_indices=True)
        base = part[tuple(nearest)]
        share = np.clip(light / base.max(2), 0, 1)[..., None]
        blended = base * share + ink * (1 - share)
        color[window][own & edge[window]] = blended[own & edge[window]]
    # Picture edges are blended with white paper: take the color from just inside.
    core = ndimage.binary_erosion(pictures, iterations=2)
    nearest = ndimage.distance_transform_edt(~core, return_distances=False, return_indices=True)
    rim = pictures & ~core
    inside = rgb[tuple(nearest)]
    cover = np.clip((255 - rgb.min(2)) / np.maximum(1, 255 - inside.min(2)), 0, 1)
    color[rim], alpha[rim] = inside[rim], cover[rim]
    color[core], alpha[core] = rgb[core], 1
    card = np.array([int(SCHEMES["dark"]["card"][i : i + 2], 16) for i in (1, 3, 5)], float)
    mixed = color * alpha[..., None] + card * (1 - alpha[..., None])
    return Image.fromarray(mixed.round().astype("uint8"))


def main() -> None:
    for language, tail in (("en", ""), ("zh", "-zh")):
        for scheme in SCHEMES:
            path = FIGURES / f"hemispec-workflow-{scheme}{tail}.svg"
            path.write_bytes(workflow_svg(language, scheme).encode("utf-8"))
    original = Image.open(FIGURES / "hemispec-study-design.png").convert("RGB")
    original.paste("white", (0, 0, 34, 6))  # stray window corner in the source image
    translated = translate_study_design(original)
    translated.save(FIGURES / "hemispec-study-design-zh.png", optimize=True)
    darken_study_design(original).save(FIGURES / "hemispec-study-design-dark.png", optimize=True)
    darken_study_design(translated).save(FIGURES / "hemispec-study-design-dark-zh.png", optimize=True)


if __name__ == "__main__":
    main()
