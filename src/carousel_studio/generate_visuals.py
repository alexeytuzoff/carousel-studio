"""Optional illustration generation via Gemini or MiniMax REST APIs (stdlib HTTP)."""
import base64
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from PIL import Image

from .render import ASPECTS
from .schema import asset_path, load

PROVIDERS = ("gemini", "minimax")
DEFAULT_PROVIDER = "gemini"
DEFAULT_GEMINI_MODEL = "gemini-2.5-flash-image"
DEFAULT_MINIMAX_MODEL = "image-01"
GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"
MINIMAX_IMAGE_URL = "https://api.minimax.io/v1/image_generation"
CACHE_FILENAME = ".visuals_cache.json"

FORMAT_BY_SUFFIX = {
    ".png": "PNG",
    ".jpg": "JPEG",
    ".jpeg": "JPEG",
    ".webp": "WEBP",
}

THEME_STYLE_PRESETS = {
    "engineering-grid": (
        "Technical editorial illustration, clean industrial blueprint aesthetic, "
        "deep slate-navy and muted teal palette, crisp architectural lighting, "
        "minimal uncluttered composition, no text, no letters, no watermark."
    ),
    "editorial-archive": (
        "Warm documentary editorial illustration, archival magazine print tone, "
        "warm paper cream, muted terracotta and charcoal harmony, subtle film grain, "
        "balanced negative space, no text, no letters, no watermark."
    ),
    "data-card": (
        "Minimal modern geometric editorial visual, crisp studio lighting, "
        "clean neutral background with deep indigo and soft lavender accents, "
        "strong focal clarity, no text, no letters, no watermark."
    ),
}


def resolve_model(provider, model=None):
    if model:
        return model.strip()
    if provider == "gemini":
        return (os.environ.get("GEMINI_IMAGE_MODEL") or DEFAULT_GEMINI_MODEL).strip()
    if provider == "minimax":
        return (os.environ.get("MINIMAX_IMAGE_MODEL") or DEFAULT_MINIMAX_MODEL).strip()
    raise ValueError(f"unsupported provider: {provider}")


def choose_aspect_ratio(aspect, layout):
    if aspect == "landscape":
        return "16:9"
    if aspect == "square":
        return "1:1" if layout == "cover_bg" else "16:9"
    return "3:4" if layout == "cover_bg" else "4:3"


def compose_prompt(prompt, theme, *, use_theme_style=True):
    clean_prompt = prompt.strip()
    if not use_theme_style:
        return clean_prompt, ""
    preset = THEME_STYLE_PRESETS.get(theme, "")
    if not preset:
        return clean_prompt, ""
    return f"{clean_prompt}\n\nVisual style: {preset}", preset


def cache_digest(*, provider, model, aspect_ratio, layout, prompt, theme, theme_preset):
    payload = {
        "provider": provider,
        "model": model,
        "aspect_ratio": aspect_ratio,
        "layout": layout,
        "prompt": prompt.strip(),
        "theme": theme,
        "theme_preset": theme_preset,
    }
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode("utf-8")
    return sha256(raw).hexdigest()


def _load_cache(cache_path):
    if not cache_path.is_file():
        return {}
    try:
        data = json.loads(cache_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _atomic_write_bytes(target, content):
    target.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=target.parent, prefix=".tmp-visual-", delete=False) as tmp:
        tmp.write(content)
        tmp_path = Path(tmp.name)
    try:
        tmp_path.replace(target)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def validate_and_encode_image(raw_bytes, suffix):
    if not raw_bytes:
        raise ValueError("provider returned empty image payload")
    fmt = FORMAT_BY_SUFFIX.get(suffix.lower())
    if not fmt:
        raise ValueError(f"unsupported image extension: {suffix}")
    try:
        with Image.open(BytesIO(raw_bytes)) as img:
            img.load()
            if img.width <= 0 or img.height <= 0:
                raise ValueError("image has empty dimensions")
            if img.width * img.height > 25_000_000:
                raise ValueError("image exceeds 25 megapixels")
            if fmt == "JPEG":
                prepared = img.convert("RGB")
            elif img.mode not in ("RGB", "RGBA"):
                prepared = img.convert("RGBA")
            else:
                prepared = img
            buf = BytesIO()
            prepared.save(buf, format=fmt)
            return buf.getvalue(), (prepared.width, prepared.height)
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise ValueError(f"invalid generated image: {exc}") from exc


def _post_json(url, payload, headers, *, timeout=60, opener=urlopen):
    body = json.dumps(payload, ensure_ascii=True).encode("utf-8")
    request = Request(url, data=body, headers=headers, method="POST")
    try:
        with opener(request, timeout=timeout) as response:
            raw = response.read()
    except HTTPError as exc:
        raise ValueError(f"image provider HTTP {exc.code}") from None
    except URLError as exc:
        raise ValueError(f"image provider network error: {exc.reason}") from None
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("image provider returned invalid JSON") from exc


def _decode_b64(encoded):
    try:
        return base64.b64decode(encoded, validate=True)
    except Exception as exc:
        raise ValueError("image provider returned malformed base64 image data") from exc


def _extract_gemini_bytes(data):
    for pred in data.get("predictions", []):
        if isinstance(pred, dict) and pred.get("bytesBase64Encoded"):
            return _decode_b64(pred["bytesBase64Encoded"])
    for cand in data.get("candidates", []):
        content = cand.get("content", {}) if isinstance(cand, dict) else {}
        for part in content.get("parts", []):
            if not isinstance(part, dict):
                continue
            inline = part.get("inlineData") or part.get("inline_data")
            if isinstance(inline, dict) and inline.get("data"):
                return _decode_b64(inline["data"])
    output_image = data.get("output_image")
    if isinstance(output_image, dict) and output_image.get("data"):
        return _decode_b64(output_image["data"])
    raise ValueError("Gemini response did not contain image data")


def _extract_minimax_bytes(data):
    base_resp = data.get("base_resp")
    if isinstance(base_resp, dict) and base_resp.get("status_code") not in (None, 0):
        msg = base_resp.get("status_msg") or f"code {base_resp.get('status_code')}"
        raise ValueError(f"MiniMax API error: {msg}")
    images = (data.get("data") or {}).get("image_base64") or []
    if images and isinstance(images[0], str):
        return _decode_b64(images[0])
    raise ValueError("MiniMax response did not contain image_base64 data")


def fetch_image_bytes(provider, model, prompt, aspect_ratio, *, api_key, opener=urlopen):
    if provider == "gemini":
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
        }
        encoded_model = quote(model, safe="")
        if model.startswith("imagen-"):
            url = f"{GEMINI_API_BASE}/{encoded_model}:predict"
            payload = {
                "instances": [{"prompt": prompt}],
                "parameters": {"sampleCount": 1, "aspectRatio": aspect_ratio},
            }
        else:
            url = f"{GEMINI_API_BASE}/{encoded_model}:generateContent"
            payload = {
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {
                    "responseModalities": ["IMAGE"],
                    "imageConfig": {"aspectRatio": aspect_ratio},
                },
            }
        response = _post_json(url, payload, headers, opener=opener)
        return _extract_gemini_bytes(response)

    if provider == "minimax":
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        }
        payload = {
            "model": model,
            "prompt": prompt,
            "aspect_ratio": aspect_ratio,
            "response_format": "base64",
            "n": 1,
        }
        response = _post_json(MINIMAX_IMAGE_URL, payload, headers, opener=opener)
        return _extract_minimax_bytes(response)

    raise ValueError(f"unsupported provider: {provider}")


def _require_api_key(provider):
    env_var = "GEMINI_API_KEY" if provider == "gemini" else "MINIMAX_API_KEY"
    key = os.environ.get(env_var, "").strip()
    if not key:
        raise ValueError(f"{env_var} environment variable is required for provider {provider!r}")
    return key


def generate_visuals(
    input_path,
    *,
    assets_dir=None,
    provider=DEFAULT_PROVIDER,
    model=None,
    aspect="portrait",
    use_theme_style=True,
    dry_run=False,
    force=False,
    strict_style=False,
    opener=urlopen,
):
    """Generate missing or stale slide illustrations defined via image.prompt."""
    if provider not in PROVIDERS:
        raise ValueError(f"unsupported provider: {provider}")
    if aspect not in ASPECTS:
        raise ValueError(f"unsupported aspect: {aspect}")

    input_path = Path(input_path)
    root = Path(assets_dir).resolve() if assets_dir is not None else input_path.parent.resolve()
    board, _, warnings = load(
        input_path,
        assets_dir=root,
        strict_style=strict_style,
        require_assets=False,
    )
    resolved_model = resolve_model(provider, model)
    cache_path = root / CACHE_FILENAME
    cache = _load_cache(cache_path)
    api_key = None
    items = []

    for slide in board["slides"]:
        image_cfg = slide.get("image")
        if not image_cfg:
            continue
        raw_path = image_cfg["path"]
        target = asset_path(root, raw_path, must_exist=False)
        rel_key = target.relative_to(root).as_posix()
        raw_prompt = image_cfg.get("prompt")
        if not raw_prompt:
            items.append({"slide_id": slide["id"], "path": rel_key, "status": "skip_no_prompt"})
            continue

        layout = image_cfg.get("layout", "framed")
        slide_use_theme = use_theme_style and image_cfg.get("use_theme_style", True)
        effective_prompt, preset = compose_prompt(raw_prompt, board["theme"], use_theme_style=slide_use_theme)
        aspect_ratio = choose_aspect_ratio(aspect, layout)
        digest = cache_digest(
            provider=provider,
            model=resolved_model,
            aspect_ratio=aspect_ratio,
            layout=layout,
            prompt=raw_prompt,
            theme=board["theme"],
            theme_preset=preset,
        )

        entry = cache.get(rel_key)
        is_cached = (
            not force
            and target.is_file()
            and isinstance(entry, dict)
            and entry.get("request_sha256") == digest
            and entry.get("file_sha256") == sha256(target.read_bytes()).hexdigest()
        )
        if is_cached:
            items.append({
                "slide_id": slide["id"],
                "path": rel_key,
                "status": "cached",
                "request_sha256": digest,
                "aspect_ratio": aspect_ratio,
            })
            continue

        if dry_run:
            items.append({
                "slide_id": slide["id"],
                "path": rel_key,
                "status": "would_generate",
                "request_sha256": digest,
                "aspect_ratio": aspect_ratio,
                "theme_style_applied": bool(preset),
                "effective_prompt": effective_prompt,
            })
            continue

        if api_key is None:
            api_key = _require_api_key(provider)

        raw_image = fetch_image_bytes(
            provider,
            resolved_model,
            effective_prompt,
            aspect_ratio,
            api_key=api_key,
            opener=opener,
        )
        encoded_bytes, size = validate_and_encode_image(raw_image, target.suffix)
        _atomic_write_bytes(target, encoded_bytes)
        file_digest = sha256(encoded_bytes).hexdigest()
        cache[rel_key] = {
            "request_sha256": digest,
            "file_sha256": file_digest,
            "provider": provider,
            "model": resolved_model,
            "aspect_ratio": aspect_ratio,
            "theme_style_applied": bool(preset),
        }
        cache_bytes = (json.dumps(cache, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
        _atomic_write_bytes(cache_path, cache_bytes)
        items.append({
            "slide_id": slide["id"],
            "path": rel_key,
            "status": "generated",
            "request_sha256": digest,
            "file_sha256": file_digest,
            "pixel_size": list(size),
            "aspect_ratio": aspect_ratio,
            "theme_style_applied": bool(preset),
        })

    return {
        "slug": board["slug"],
        "theme": board["theme"],
        "provider": provider,
        "model": resolved_model,
        "dry_run": dry_run,
        "use_theme_style": use_theme_style,
        "warnings": warnings,
        "items": items,
    }
