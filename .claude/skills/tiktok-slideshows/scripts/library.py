#!/usr/bin/env python3
"""Index the image library so slides can be matched to the right photo.

Usage (run from the repo root; paths are relative to the slideshows/ workspace):
  python3 library.py scan  [--root slideshows]   # find new/missing images, write contact sheets of untagged ones
  python3 library.py set FILE --desc "..." [--tags a,b] [--kind photo|screenshot] [--root slideshows]
  python3 library.py list  [--root slideshows] [--tag TAG] [--unused-days N]

library.json maps each image path (relative to the workspace) to
  {"desc": str, "tags": [str], "kind": "photo"|"screenshot", "w": int, "h": int,
   "last_used": "YYYY-MM-DD"|null, "uses": int}
"last_used"/"uses" are derived from slideshows/posts/*/spec.json on every scan.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

try:
    import pillow_heif  # type: ignore

    pillow_heif.register_heif_opener()
except Exception:
    pass

EXTS = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif"}
FONT = Path(__file__).resolve().parent.parent / "fonts" / "TikTokSans-Bold.ttf"


def load(root: Path) -> dict:
    p = root / "library.json"
    return json.loads(p.read_text()) if p.is_file() else {}


def save(root: Path, lib: dict) -> None:
    (root / "library.json").write_text(json.dumps(dict(sorted(lib.items())), indent=2, ensure_ascii=False) + "\n")


def library_dirs(root: Path) -> list[Path]:
    cfg = root / "config.json"
    names = json.loads(cfg.read_text()).get("library_dirs", ["library"]) if cfg.is_file() else ["library"]
    return [(root / n) for n in names]


def usage(root: Path) -> dict[str, tuple[str, int]]:
    """image key -> (last date used, count) from post specs. Post folders start with YYYY-MM-DD."""
    out: dict[str, tuple[str, int]] = {}
    for spec in sorted((root / "posts").glob("*/spec.json")):
        date = spec.parent.name[:10]
        try:
            slides = json.loads(spec.read_text()).get("slides", [])
        except Exception:
            continue
        for s in slides:
            img = s.get("image")
            if not img:
                continue
            key = Path(img).as_posix()
            for prefix in ("../../", "slideshows/"):
                if key.startswith(prefix):
                    key = key[len(prefix):]
            last, n = out.get(key, ("", 0))
            out[key] = (max(last, date), n + 1)
    return out


def contact_sheets(root: Path, files: list[str], out_dir: Path) -> list[str]:
    tw, th, per_row, per_sheet = 300, 420, 5, 20
    f = ImageFont.truetype(str(FONT), 18)
    sheets = []
    for start in range(0, len(files), per_sheet):
        batch = files[start : start + per_sheet]
        rows = (len(batch) + per_row - 1) // per_row
        sheet = Image.new("RGB", (per_row * tw, rows * (th + 30)), (30, 30, 30))
        d = ImageDraw.Draw(sheet)
        for i, rel in enumerate(batch):
            try:
                im = ImageOps.exif_transpose(Image.open(root / rel)).convert("RGB")
                im.thumbnail((tw - 10, th - 10))
            except Exception as e:  # unreadable file
                im = Image.new("RGB", (tw - 10, 60), (120, 0, 0))
                print(f"warn: cannot read {rel}: {e}", file=sys.stderr)
            r, c = divmod(i, per_row)
            x, y = c * tw, r * (th + 30)
            sheet.paste(im, (x + (tw - im.width) // 2, y + 5))
            label = f"#{start + i + 1} {Path(rel).name}"
            d.text((x + 6, y + th + 4), label[:30], font=f, fill=(255, 255, 0))
        p = out_dir / f"contact-{start // per_sheet + 1:02d}.jpg"
        sheet.save(p, "JPEG", quality=80)
        sheets.append(str(p))
    return sheets


def cmd_scan(root: Path, args) -> int:
    lib = load(root)
    found = []
    for d in library_dirs(root):
        if not d.is_dir():
            continue
        for p in sorted(d.rglob("*")):
            if p.suffix.lower() in EXTS and p.is_file():
                found.append(p.relative_to(root).as_posix())
    missing = [k for k in lib if k not in found]
    for k in missing:
        del lib[k]
    used = usage(root)
    new = []
    for rel in found:
        entry = lib.get(rel)
        if entry is None:
            try:
                with Image.open(root / rel) as im:
                    w, h = ImageOps.exif_transpose(im).size
            except Exception:
                w = h = 0
            entry = {"desc": "", "tags": [], "kind": "screenshot" if (w and abs(w / h - 1179 / 2556) < 0.02) else "photo", "w": w, "h": h}
            lib[rel] = entry
            new.append(rel)
        last, n = used.get(rel, (None, 0))
        entry["last_used"], entry["uses"] = last, n
    save(root, lib)
    untagged = [k for k, v in lib.items() if not v.get("desc")]
    out_dir = Path(args.sheets_dir) if args.sheets_dir else root / ".contact"
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("contact-*.jpg"):
        old.unlink()
    sheets = contact_sheets(root, untagged, out_dir) if untagged else []
    print(json.dumps({"total": len(lib), "new": new, "removed": missing, "untagged": untagged, "contact_sheets": sheets}, indent=2))
    return 0


def cmd_set(root: Path, args) -> int:
    lib = load(root)
    key = Path(args.file).as_posix()
    if key.startswith("slideshows/"):
        key = key[len("slideshows/"):]
    if key not in lib:
        print(f"not in library.json (run scan first): {key}", file=sys.stderr)
        return 1
    if args.desc is not None:
        lib[key]["desc"] = args.desc
    if args.tags is not None:
        lib[key]["tags"] = [t.strip() for t in args.tags.split(",") if t.strip()]
    if args.kind:
        lib[key]["kind"] = args.kind
    save(root, lib)
    print(json.dumps({key: lib[key]}, indent=2, ensure_ascii=False))
    return 0


def cmd_list(root: Path, args) -> int:
    from datetime import date, timedelta

    lib = load(root)
    cutoff = (date.today() - timedelta(days=args.unused_days)).isoformat() if args.unused_days else None
    rows = {}
    for k, v in lib.items():
        if args.tag and args.tag not in v.get("tags", []):
            continue
        if cutoff and v.get("last_used") and v["last_used"] >= cutoff:
            continue
        rows[k] = v
    print(json.dumps(rows, indent=2, ensure_ascii=False))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["scan", "set", "list"])
    ap.add_argument("file", nargs="?")
    ap.add_argument("--root", default="slideshows")
    ap.add_argument("--desc")
    ap.add_argument("--tags")
    ap.add_argument("--kind", choices=["photo", "screenshot"])
    ap.add_argument("--tag")
    ap.add_argument("--unused-days", type=int, default=0)
    ap.add_argument("--sheets-dir")
    args = ap.parse_args()
    root = Path(args.root).resolve()
    if args.cmd == "scan":
        return cmd_scan(root, args)
    if args.cmd == "set":
        if not args.file:
            ap.error("set needs FILE")
        return cmd_set(root, args)
    return cmd_list(root, args)


if __name__ == "__main__":
    sys.exit(main())
