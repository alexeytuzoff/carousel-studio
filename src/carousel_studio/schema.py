"""Validate schema and cross-field rules before creating output."""
import json
import math
from pathlib import Path, PureWindowsPath
from datetime import date
from importlib.resources import files

import regex
from jsonschema import Draft202012Validator, FormatChecker

from .svg_sanitize import sanitize_svg

PLATFORMS = ("linkedin", "instagram", "threads", "bluesky")
IMAGE_LAYOUTS = ("framed", "split_top", "cover_bg")
STAMP = ("в современном мире", "не секрет, что", "давайте разберёмся",
         "unlock the power", "game-changer", "in today's fast-paced world")
WORD = regex.compile(r"[\p{L}\p{N}]+(?:[-‑’'][\p{L}\p{N}]+)*")


def words(s):
    return len(WORD.findall(s))


def asset_path(root, raw, *, must_exist=True):
    root = Path(root).resolve()
    rel = Path(raw)
    win = PureWindowsPath(raw)
    if rel.is_absolute() or win.anchor or ".." in rel.parts or ".." in win.parts:
        raise ValueError("image.path must stay within the assets directory")
    target = (root / rel).resolve()
    if not target.is_relative_to(root):
        raise ValueError("image.path must stay within the assets directory")
    if must_exist:
        if not target.is_file():
            raise ValueError(f"image not found: {raw}")
    elif target.exists() and not target.is_file():
        raise ValueError(f"image path is not a regular file: {raw}")
    if target.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp"):
        raise ValueError("image must be PNG, JPEG or WebP")
    return target


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON field: {key}")
        result[key] = value
    return result


def _numbers(node):
    if isinstance(node, float) and not math.isfinite(node):
        raise ValueError("non-finite JSON number")
    if isinstance(node, dict):
        for value in node.values():
            _numbers(value)
    elif isinstance(node, list):
        for value in node:
            _numbers(value)


def load(input_path, *, assets_dir=None, strict_style=False, require_assets=True):
    input_path = Path(input_path)
    board = json.loads(input_path.read_text(encoding="utf-8"), object_pairs_hook=_object)
    _numbers(board)
    schema = json.loads(files(__package__).joinpath("data/storyboard.schema.json").read_text(encoding="utf-8"))
    errors = list(Draft202012Validator(schema, format_checker=FormatChecker()).iter_errors(board))
    if errors:
        error = errors[0]
        raise ValueError(f"{error.json_path}: {error.message}")
    date.fromisoformat(board["date"])
    if not regex.fullmatch(r"[a-z0-9-]+", board["slug"]):
        raise ValueError("slug must contain only a-z, 0-9 and -")
    board.setdefault("variant", "dark" if board["theme"] == "engineering-grid" else "light")
    board.setdefault("platforms", list(PLATFORMS))
    board.setdefault("posts", {})
    if len(regex.findall(r"\X", board["posts"].get("bluesky", ""))) > 300:
        raise ValueError("Bluesky post exceeds 300 graphemes")
    ids, warnings, assets = set(), [], {}
    for i, slide in enumerate(board["slides"], 1):
        sid, kind = slide["id"], slide["kind"]
        if not regex.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,39}", sid) or sid in ids:
            raise ValueError(f"slide {i}: invalid or duplicate id {sid!r}")
        ids.add(sid)
        limits = {"kicker": 5, "title": 12 if kind == "quote" else 10, "body": 40}
        for field, limit in limits.items():
            value = slide.get(field)
            if value is not None and (not value.strip() or words(value) > limit):
                raise ValueError(f"slide {i}: {field} must be nonblank and at most {limit} words")
        if any(not b.strip() or words(b) > 18 for b in slide.get("bullets", [])):
            raise ValueError(f"slide {i}: bullets must be nonblank and at most 18 words each")
        if len(slide["alt_text"].strip()) < 10:
            raise ValueError(f"slide {i}: alt_text too short")
        if kind == "chart" and "chart" not in slide:
            raise ValueError(f"slide {i}: chart data is required")
        has_chart = "chart" in slide
        has_svg = "svg_inline" in slide
        if has_chart and has_svg:
            raise ValueError(f"slide {i}: chart and svg_inline cannot be combined on the same slide")
        if has_svg:
            slide["svg_inline"] = sanitize_svg(slide["svg_inline"], alt_text=slide["alt_text"])
        if slide.get("image"):
            layout = slide["image"].get("layout", "framed")
            if layout in ("framed", "split_top") and (has_chart or has_svg):
                raise ValueError(f"slide {i}: image layout {layout!r} cannot be combined with chart or svg_inline")
            assets[sid] = asset_path(
                assets_dir if assets_dir is not None else input_path.parent,
                slide["image"]["path"],
                must_exist=require_assets,
            )
        def strings(value):
            if isinstance(value, str):
                yield value
            elif isinstance(value, list):
                for item in value:
                    yield from strings(item)
            elif isinstance(value, dict):
                for key, item in value.items():
                    if key not in ("path", "id", "kind", "type", "svg_inline", "layout", "prompt", "use_theme_style"):
                        yield from strings(item)
        phrase = " ".join(strings(slide)).casefold().replace("’", "'")
        warnings.extend(f"slide {i}: style cliché {stamp!r}" for stamp in STAMP if stamp in phrase)
        if phrase.count("—") > 2:
            warnings.append(f"slide {i}: more than two long dashes")
    if sum(s.get("bluesky_selected", False) for s in board["slides"]) > 4:
        raise ValueError("at most four bluesky_selected slides are allowed")
    if strict_style and warnings:
        raise ValueError("; ".join(warnings))
    return board, assets, warnings
