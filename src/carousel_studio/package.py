"""Transactional layout and platform packaging."""
from hashlib import sha256
import json
from pathlib import Path
from shutil import copyfile, rmtree
from tempfile import mkdtemp

from .render import ASPECTS, compose, render_to
from .schema import load


def put(path, text):
    path.write_text(text, encoding="utf-8", newline="\n")


def choose_bluesky(slides):
    if len(slides) <= 4:
        return list(range(len(slides)))
    marked = [i for i,s in enumerate(slides) if s.get("bluesky_selected")]
    if len(marked) > 4:
        raise ValueError("at most four Bluesky slides")
    if marked:
        return marked
    middle = sorted(range(1,len(slides)-1), key=lambda i: (slides[i]["kind"] not in ("chart","point"), i))
    return sorted([0,*middle[:2],len(slides)-1])


def build(input_path, out, *, aspect="portrait", dry_run=False, strict_style=False, assets_dir=None, packaged=True):
    board, assets, warnings = load(input_path, assets_dir=assets_dir, strict_style=strict_style)
    html = compose(board, assets, aspect)
    report = {k:board[k] for k in ("schema_version","slug","theme","variant","platforms")}
    report.update(aspect=aspect, pixel_size=list(ASPECTS[aspect]), slides=len(html), warnings=warnings,
                  qa="not_run" if dry_run else [], pdf_pages=None, files={})
    if dry_run:
        return report
    root = Path(out)
    root.mkdir(parents=True, exist_ok=True)
    name = f"{board['date']}_{board['slug']}"
    target = root / name
    if target.exists() or target.is_symlink():
        raise ValueError(f"output already exists: {name}; use a new --out directory")
    tmp = Path(mkdtemp(prefix=".carousel-", dir=root))
    try:
        raw = tmp / "rendered" if packaged else tmp
        raw.mkdir(exist_ok=True)
        report["qa"] = render_to(html, raw, aspect)
        report["pdf_pages"] = len(html)
        if packaged:
            for platform in board["platforms"]:
                directory = tmp / platform
                directory.mkdir()
                if platform == "linkedin":
                    copyfile(raw / "linkedin_carousel.pdf", directory / "linkedin_carousel.pdf")
                ids = choose_bluesky(board["slides"]) if platform == "bluesky" else range(len(html))
                alts = []
                for ordinal, idx in enumerate(ids, 1):
                    filename = f"slide_{ordinal:02}.png"
                    copyfile(raw / f"slide_{idx+1:02}.png", directory / filename)
                    if platform == "bluesky":
                        alts.append({"file": filename, "alt": board["slides"][idx]["alt_text"]})
                if platform == "bluesky":
                    put(directory / "alt_texts.json", json.dumps(alts, ensure_ascii=False, indent=2)+"\n")
                if platform in board["posts"] or platform in ("instagram","threads"):
                    name = "caption.txt" if platform == "instagram" else "post.txt"
                    put(directory / name, board["posts"].get(platform,"").replace("\r\n","\n").replace("\r","\n"))
            rmtree(raw)
            report["pdf_pages"] = len(html) if "linkedin" in board["platforms"] else 0
        report["files"] = {file.relative_to(tmp).as_posix(): sha256(file.read_bytes()).hexdigest()
                           for file in sorted(tmp.rglob("*")) if file.is_file()}
        put(tmp / "manifest.json", json.dumps(report, ensure_ascii=False, indent=2)+"\n")
        tmp.rename(target)
    finally:
        if tmp.exists():
            rmtree(tmp)
    return report
