# Carousel Studio

Build offline PNG slides and a LinkedIn PDF from a reviewed Russian or English storyboard. No generation APIs, credentials or auto-posting. Share only outputs you have reviewed and have permission to publish.

## Quick start

Python 3.10+ (CI: 3.12). Install local fonts with Cyrillic and Latin coverage. Linux: DejaVu and Liberation via your package manager; on Windows install DejaVu or use the OS fallback.

```sh
python -m venv .venv
# Linux: . .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip install -e .
python -m playwright install chromium
python -m carousel_studio validate --input tests/fixtures/sample_engineering_ru.json --strict-style
python -m carousel_studio package --input tests/fixtures/sample_engineering_ru.json --out out
pytest -q
```

On Linux where GUI libraries are missing, provision with **python -m playwright install --with-deps chromium**. Initial dependency/browser setup needs network access; rendering uses none. For consistent output use the same browser, OS and fonts. PNG/PDF hashes are not expected to match across OS/font environments.

## CLI

- **validate** checks JSON, artwork path, safe inline SVG, composition exclusions and editorial limits.
- **render** writes PNGs, multi-page PDF and a manifest to **out/<date>_<slug>/**.
- **package** writes the same manifest and channel subfolders, following the storyboard platforms.
- **generate-visuals** (optional, separate from offline rendering) generates illustrations declared via `image.prompt` into `--assets-dir` using `GEMINI_API_KEY` (default, header `x-goog-api-key`, model via `GEMINI_IMAGE_MODEL`) or `MINIMAX_API_KEY`. Supports `--provider gemini|minimax`, `--no-theme-style`, `--dry-run`, and `--force`, validates decoded bytes via Pillow, and caches hashes in `.visuals_cache.json`.
- **render/package** take **--aspect portrait|square|landscape**, **--dry-run**, and the other shared validation flags. **--dry-run** generates HTML/SVG in memory only, checks assets and reports layout QA as not run. **--assets-dir** changes the single allowed image root. Output must not exist already; a failing layout does not publish partial files.

Portrait is 1080 × 1350; square is 1080 × 1080; landscape is 1200 × 627. PDF page dimensions use CSS pixels at 96 dpi. Theme variants are dark and light. Slides support structured `chart`, sanitized `svg_inline` diagrams (mutually exclusive with `chart`), and `image.layout` modes `framed`, `split_top`, and `cover_bg` (with a theme-matched gradient scrim). A synthetically generated picture in the EN tests demonstrates credit and caption.

## Google Antigravity Cloud Environment

```sh
python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt && pip install -e . && python -m playwright install chromium
```

Provision DejaVu/Liberation and Chromium system dependencies in the base image. The Copilot setup workflow installs those packages on Ubuntu. Local CLI and Dots use the same commands.

## Storyboard and agent prompt

“Turn this text into a six-slide engineering-grid carousel in Russian. Keep the actual units and values, write alt text, mark up to four Bluesky slides. Validate with strict style and package offline. Show me the PNG preview before publishing.”

See **AGENTS.md**, **skills/** and **schemas/storyboard.schema.json**. Development copies under **src/carousel_studio/data/** are shipped inside the Python wheel; when editing schemas/themes, sync both copies (CI checks consistency). No actual post is sent.
