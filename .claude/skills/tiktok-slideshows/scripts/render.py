#!/usr/bin/env python3
"""Render a slideshow spec (JSON) into 1080x1920 JPEG slides for TikTok Photo Mode.

Usage:
  python3 render.py path/to/spec.json [--out DIR] [--no-preview]

Writes slide-01.jpg, slide-02.jpg, ... next to the spec (or into --out), plus
preview.jpg, a contact sheet of every slide with TikTok's UI safe zones marked.
Prints a JSON summary (files, warnings) on stdout.

Spec format: see ../SKILL.md ("Spec format").
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

try:  # iPhone HEIC photos, if pillow-heif is installed
    import pillow_heif  # type: ignore

    pillow_heif.register_heif_opener()
except Exception:  # pragma: no cover - optional
    pass

W, H = 1080, 1920
SKILL_DIR = Path(__file__).resolve().parent.parent
FONT_DIR = SKILL_DIR / "fonts"
FONTS = {
    "medium": "TikTokSans-Medium.ttf",
    "bold": "TikTokSans-Bold.ttf",
    "extrabold": "TikTokSans-ExtraBold.ttf",
    "black": "TikTokSans-Black.ttf",
}

# Parts of the screen TikTok covers with its own UI in Photo Mode (fractions of H/W).
SAFE_TOP = 0.09      # "Following | For You" tabs
SAFE_BOTTOM = 0.78   # caption, music ticker, photo dots below this line
SAFE_RIGHT = 0.86    # like/comment/share column right of this line...
RIGHT_COL_TOP = 0.45  # ...from this height down

DEFAULT_STYLE = {
    "layout": "cover",          # cover | contain | device | none
    "font": "bold",             # medium | bold | extrabold | black
    "size": 64,                 # px at 1080 wide
    "min_size": 38,
    "text_style": "outline",    # outline | shadow | plain | label
    "color": "#FFFFFF",
    "stroke_color": "#000000",
    "stroke": None,             # outline width px; default ~7% of size
    "label_color": "#FFFFFF",   # box colour for text_style=label
    "label_text_color": "#000000",
    "position": 0.30,           # vertical centre of the text block, 0 top .. 1 bottom
    "width": 0.82,              # max text width as a fraction of W
    "align": "center",          # center | left
    "line_spacing": 1.15,
    "background": "#111111",    # canvas colour (device/none layouts, contain fallback)
    "dim": 0.0,                 # 0..1 black overlay on the image for legibility
    "crop": [0, 0, 0, 0],       # trim [left, top, right, bottom] fractions off the source
    "focus": [0.5, 0.5],        # crop focus for layout=cover
    "device_height": 0.66,      # screenshot height as a fraction of H (layout=device)
    "device_y": 0.62,           # vertical centre of the screenshot (layout=device)
    "device_radius": 0.055,     # corner radius as a fraction of screenshot width
}

EMOJI_RE = re.compile(
    "[\U0001F000-\U0001FAFF\U00002600-\U000027BF\U0001F1E6-\U0001F1FF‍️]+"
)


def hex_rgb(value: str) -> tuple[int, int, int]:
    v = value.lstrip("#")
    if len(v) == 3:
        v = "".join(c * 2 for c in v)
    return tuple(int(v[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def font(name: str, size: int) -> ImageFont.FreeTypeFont:
    path = FONT_DIR / FONTS.get(name, FONTS["bold"])
    return ImageFont.truetype(str(path), size)


def resolve_image(ref: str, spec_dir: Path, library_dirs: list[Path]) -> Path:
    p = Path(ref).expanduser()
    candidates = [p] if p.is_absolute() else [spec_dir / p, Path.cwd() / p] + [d / p for d in library_dirs]
    for c in candidates:
        if c.is_file():
            return c
    raise FileNotFoundError(f"image not found: {ref} (looked in {', '.join(str(c.parent) for c in candidates)})")


def load_image(path: Path, crop) -> Image.Image:
    im = Image.open(path)
    im = ImageOps.exif_transpose(im).convert("RGB")
    l, t, r, b = crop
    if any((l, t, r, b)):
        w, h = im.size
        im = im.crop((int(w * l), int(h * t), int(w * (1 - r)), int(h * (1 - b))))
    return im


def cover(im: Image.Image, focus) -> Image.Image:
    scale = max(W / im.width, H / im.height)
    im = im.resize((round(im.width * scale), round(im.height * scale)), Image.LANCZOS)
    fx, fy = focus
    left = min(max(int(im.width * fx - W / 2), 0), im.width - W)
    top = min(max(int(im.height * fy - H / 2), 0), im.height - H)
    return im.crop((left, top, left + W, top + H))


def contain_on_blur(im: Image.Image) -> Image.Image:
    bg = cover(im, (0.5, 0.5)).filter(ImageFilter.GaussianBlur(40))
    bg = Image.blend(bg, Image.new("RGB", (W, H), (0, 0, 0)), 0.35)
    scale = min(W / im.width, H / im.height)
    fg = im.resize((round(im.width * scale), round(im.height * scale)), Image.LANCZOS)
    bg.paste(fg, ((W - fg.width) // 2, (H - fg.height) // 2))
    return bg


def device(im: Image.Image, st: dict) -> Image.Image:
    canvas = Image.new("RGB", (W, H), hex_rgb(st["background"]))
    target_h = int(H * st["device_height"])
    scale = target_h / im.height
    fw, fh = round(im.width * scale), target_h
    if fw > W * 0.86:  # very wide image: fit width instead
        scale = W * 0.86 / im.width
        fw, fh = round(im.width * scale), round(im.height * scale)
    fg = im.resize((fw, fh), Image.LANCZOS)
    radius = int(fw * st["device_radius"])
    mask = Image.new("L", (fw, fh), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, fw - 1, fh - 1), radius=radius, fill=255)
    x = (W - fw) // 2
    y = int(H * st["device_y"] - fh / 2)
    y = min(max(y, 0), H - fh)
    # soft shadow
    shadow = Image.new("L", (W, H), 0)
    ImageDraw.Draw(shadow).rounded_rectangle((x, y + 18, x + fw, y + fh + 18), radius=radius, fill=150)
    shadow = shadow.filter(ImageFilter.GaussianBlur(28))
    canvas = Image.composite(Image.new("RGB", (W, H), (0, 0, 0)), canvas, shadow)
    canvas.paste(fg, (x, y), mask)
    if st.get("device_border", True):
        # hairline edge so a dark screenshot doesn't melt into a dark background
        bg = hex_rgb(st["background"])
        lum = sum(bg) / 3
        edge = tuple(int(c * 0.82 + (255 if lum < 128 else 0) * 0.18) for c in bg)
        ImageDraw.Draw(canvas).rounded_rectangle((x - 1, y - 1, x + fw, y + fh), radius=radius, outline=edge, width=3)
    return canvas


def wrap(text: str, f: ImageFont.FreeTypeFont, max_w: int) -> list[str]:
    lines: list[str] = []
    for para in text.split("\n"):
        words = para.split()
        if not words:
            lines.append("")
            continue
        cur = words[0]
        for w in words[1:]:
            trial = f"{cur} {w}"
            if f.getlength(trial) <= max_w:
                cur = trial
            else:
                lines.append(cur)
                cur = w
        lines.append(cur)
    return lines


def wrap_balanced(text: str, f: ImageFont.FreeTypeFont, max_w: int) -> list[str]:
    """Greedy wrap, then shrink the width as far as possible without adding a line,
    so lines come out even instead of leaving one word dangling on the last line."""
    lines = wrap(text, f, max_w)
    if len(lines) < 2:
        return lines
    lo, hi = int(max_w * 0.4), max_w
    while lo < hi:
        mid = (lo + hi) // 2
        if len(wrap(text, f, mid)) <= len(lines) and all(f.getlength(w) <= mid for w in text.split()):
            hi = mid
        else:
            lo = mid + 1
    return wrap(text, f, hi)


def layout_text(text: str, st: dict):
    """Pick the largest size <= st.size where every word fits and the block is <= 55% of H."""
    max_w = int(W * st["width"])
    size = int(st["size"])
    while True:
        f = font(st["font"], size)
        lines = wrap_balanced(text, f, max_w) if st.get("balance", True) else wrap(text, f, max_w)
        widest = max((f.getlength(line) for line in lines), default=0)
        line_h = int(size * st["line_spacing"])
        block_h = line_h * len(lines)
        if (widest <= max_w and block_h <= H * 0.55) or size <= st["min_size"]:
            return f, lines, line_h, block_h, widest
        size -= 2


def draw_text(canvas: Image.Image, text: str, st: dict, warnings: list[str], idx: int) -> Image.Image:
    f, lines, line_h, block_h, widest = layout_text(text, st)
    size = f.size
    if widest > W * st["width"]:
        warnings.append(f"slide {idx}: a word is too long to fit even at {size}px")
    top = int(H * st["position"] - block_h / 2)
    top = min(max(top, int(H * 0.04)), H - block_h - int(H * 0.04))
    bottom = top + block_h
    if top < H * SAFE_TOP:
        warnings.append(f"slide {idx}: text starts under TikTok's top tabs (move position down)")
    if bottom > H * SAFE_BOTTOM:
        warnings.append(f"slide {idx}: text runs into the caption area at the bottom (move position up / shorten)")
    if bottom > H * RIGHT_COL_TOP and (W + widest) / 2 > W * SAFE_RIGHT and st["align"] == "center":
        warnings.append(f"slide {idx}: text may sit under the like/comment buttons on the right")

    color = hex_rgb(st["color"])
    stroke_c = hex_rgb(st["stroke_color"])
    stroke_w = st["stroke"] if st["stroke"] is not None else max(2, round(size * 0.07))
    margin_x = (W - int(W * st["width"])) // 2

    def x_for(line: str) -> int:
        lw = f.getlength(line)
        return int((W - lw) / 2) if st["align"] == "center" else margin_x

    # Pillow's text y is the ascender top; centre each line in its line box.
    ascent, descent = f.getmetrics()
    y_off = (line_h - (ascent + descent)) // 2

    style = st["text_style"]
    if style == "shadow":
        layer = Image.new("L", (W, H), 0)
        d = ImageDraw.Draw(layer)
        for i, line in enumerate(lines):
            d.text((x_for(line) + 3, top + i * line_h + y_off + 5), line, font=f, fill=200)
        layer = layer.filter(ImageFilter.GaussianBlur(max(4, size // 9)))
        canvas = Image.composite(Image.new("RGB", (W, H), (0, 0, 0)), canvas, layer)

    d = ImageDraw.Draw(canvas)
    if style == "label":
        pad_x, pad_y = int(size * 0.32), int(size * 0.12)
        box = hex_rgb(st["label_color"])
        for i, line in enumerate(lines):
            if not line:
                continue
            lw = f.getlength(line)
            x = x_for(line)
            y = top + i * line_h
            d.rounded_rectangle(
                (x - pad_x, y - pad_y + 2, x + lw + pad_x, y + line_h + pad_y - 2),
                radius=int(size * 0.28),
                fill=box,
            )
        color = hex_rgb(st["label_text_color"])

    for i, line in enumerate(lines):
        y = top + i * line_h + y_off
        if style == "outline":
            d.text((x_for(line), y), line, font=f, fill=color, stroke_width=stroke_w, stroke_fill=stroke_c)
        else:
            d.text((x_for(line), y), line, font=f, fill=color)
    return canvas


def render_slide(slide: dict, base: dict, spec_dir: Path, library_dirs: list[Path], idx: int, warnings: list[str]) -> Image.Image:
    st = {**DEFAULT_STYLE, **base, **{k: v for k, v in slide.items() if k not in ("image", "text")}}
    image_ref = slide.get("image")
    layout = st["layout"] if image_ref else "none"
    if layout == "none":
        canvas = Image.new("RGB", (W, H), hex_rgb(st["background"]))
    else:
        src = load_image(resolve_image(image_ref, spec_dir, library_dirs), st["crop"])
        if layout == "cover":
            if src.width / src.height > 0.75:
                warnings.append(f"slide {idx}: landscape image cropped hard by layout=cover; consider layout=contain")
            if min(src.width, src.height) < 720:
                warnings.append(f"slide {idx}: source image is small ({src.width}x{src.height}); it will look soft")
            canvas = cover(src, st["focus"])
        elif layout == "contain":
            canvas = contain_on_blur(src)
        elif layout == "device":
            canvas = device(src, st)
        else:
            raise ValueError(f"slide {idx}: unknown layout {layout!r}")
        if st["dim"]:
            canvas = Image.blend(canvas, Image.new("RGB", (W, H), (0, 0, 0)), float(st["dim"]))

    text = (slide.get("text") or "").strip()
    if text:
        stripped = EMOJI_RE.sub("", text).strip()
        if stripped != text:
            warnings.append(f"slide {idx}: emoji removed from slide text (put emoji in the caption instead)")
        text = re.sub(r"[ \t]+", " ", stripped)
        canvas = draw_text(canvas, text, st, warnings, idx)
    return canvas


def contact_sheet(slides: list[Image.Image]) -> Image.Image:
    tw, th, gap, per_row = 270, 480, 12, 7
    rows = (len(slides) + per_row - 1) // per_row
    cols = min(len(slides), per_row)
    sheet = Image.new("RGB", (cols * (tw + gap) + gap, rows * (th + gap) + gap), (40, 40, 40))
    for i, s in enumerate(slides):
        t = s.resize((tw, th), Image.LANCZOS)
        d = ImageDraw.Draw(t)
        # safe-zone guides
        d.line((0, th * SAFE_TOP, tw, th * SAFE_TOP), fill=(255, 0, 80), width=1)
        d.line((0, th * SAFE_BOTTOM, tw, th * SAFE_BOTTOM), fill=(255, 0, 80), width=1)
        d.line((tw * SAFE_RIGHT, th * RIGHT_COL_TOP, tw * SAFE_RIGHT, th * SAFE_BOTTOM), fill=(255, 0, 80), width=1)
        d.text((6, 4), str(i + 1), fill=(255, 255, 0), font=font("bold", 22), stroke_width=2, stroke_fill=(0, 0, 0))
        r, c = divmod(i, per_row)
        sheet.paste(t, (gap + c * (tw + gap), gap + r * (th + gap)))
    return sheet


def find_workspace(spec_dir: Path) -> tuple[list[Path], dict]:
    """Walk up from the spec to the slideshows/ workspace (the folder holding config.json).
    Returns (image search dirs, config style defaults)."""
    for parent in [spec_dir, *spec_dir.parents]:
        cfg = parent / "config.json"
        if cfg.is_file():
            dirs = [parent.resolve()]  # workspace root: library.json keys are relative to it
            try:
                conf = json.loads(cfg.read_text())
            except Exception:
                return dirs, {}
            dirs += [(parent / d).resolve() for d in conf.get("library_dirs", ["library"])]
            return dirs, conf.get("style", {})
    return [], {}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec")
    ap.add_argument("--out")
    ap.add_argument("--no-preview", action="store_true")
    args = ap.parse_args()

    spec_path = Path(args.spec).resolve()
    spec = json.loads(spec_path.read_text())
    out = Path(args.out).resolve() if args.out else spec_path.parent
    out.mkdir(parents=True, exist_ok=True)
    slides = spec.get("slides") or []
    if not 1 <= len(slides) <= 35:
        print(json.dumps({"ok": False, "error": f"TikTok photo posts take 1-35 images; spec has {len(slides)}"}))
        return 1

    for old in out.glob("slide-*.jpg"):
        old.unlink()
    library_dirs, config_style = find_workspace(spec_path.parent)
    base_style = {**config_style, **spec.get("style", {})}
    warnings: list[str] = []
    rendered, files = [], []
    for i, slide in enumerate(slides, 1):
        img = render_slide(slide, base_style, spec_path.parent, library_dirs, i, warnings)
        p = out / f"slide-{i:02d}.jpg"
        img.save(p, "JPEG", quality=90, optimize=True, progressive=False)
        rendered.append(img)
        files.append(str(p))
    preview = None
    if not args.no_preview:
        preview = out / "preview.jpg"
        contact_sheet(rendered).save(preview, "JPEG", quality=85)
    print(json.dumps({"ok": True, "files": files, "preview": str(preview) if preview else None, "warnings": warnings}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
