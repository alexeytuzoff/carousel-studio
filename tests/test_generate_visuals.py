import base64
from io import BytesIO
import json
from pathlib import Path
from urllib.error import HTTPError

from PIL import Image
import pytest

from carousel_studio.cli import main as cli_main
from carousel_studio.generate_visuals import (
    CACHE_FILENAME,
    THEME_STYLE_PRESETS,
    generate_visuals,
)


def _png_bytes(color="#1c4e63", size=(120, 90)):
    im = Image.new("RGB", size, color)
    buf = BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


class _FakeResponse:
    def __init__(self, payload):
        self._raw = json.dumps(payload).encode("utf-8")

    def read(self):
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _make_board(tmp_path, *, theme="engineering-grid", slides=None):
    board = {
        "schema_version": 1,
        "slug": "visual-demo",
        "date": "2026-12-07",
        "language": "ru",
        "theme": theme,
        "slides": slides or [
            {
                "id": "s01",
                "kind": "cover",
                "title": "Схема проветривания",
                "alt_text": "Слайд 1. Иллюстрация вентиляционного канала",
                "image": {
                    "path": "cover.png",
                    "layout": "cover_bg",
                    "prompt": "Isometric ventilation tunnel cross-section with airflow streams",
                },
            },
            {
                "id": "s02",
                "kind": "point",
                "title": "Локальное фото",
                "alt_text": "Слайд 2. Фото без промпта генерации",
                "image": {
                    "path": "manual.png",
                    "layout": "framed",
                },
            },
        ],
    }
    path = tmp_path / "storyboard.json"
    path.write_text(json.dumps(board, ensure_ascii=False), encoding="utf-8")
    return path


def test_dry_run_requires_no_keys_and_no_network(tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("MINIMAX_API_KEY", raising=False)
    board_path = _make_board(tmp_path)
    assets = tmp_path / "assets"

    result = generate_visuals(
        board_path,
        assets_dir=assets,
        dry_run=True,
        opener=lambda *a, **kw: pytest.fail("dry_run must not open network"),
    )
    assert result["provider"] == "gemini"
    assert result["dry_run"] is True
    assert not assets.exists()
    assert result["items"][0]["status"] == "would_generate"
    assert result["items"][0]["theme_style_applied"] is True
    assert THEME_STYLE_PRESETS["engineering-grid"] in result["items"][0]["effective_prompt"]
    assert result["items"][1]["status"] == "skip_no_prompt"


def test_gemini_header_model_env_and_caching(tmp_path, monkeypatch):
    secret = "gm-secret-test-key-999"
    monkeypatch.setenv("GEMINI_API_KEY", secret)
    monkeypatch.setenv("GEMINI_IMAGE_MODEL", "gemini-custom-image-model")
    board_path = _make_board(tmp_path)
    assets = tmp_path / "assets"
    calls = []

    def fake_opener(req, timeout=60):
        calls.append({
            "url": req.full_url,
            "headers": {k.lower(): v for k, v in req.header_items()},
            "body": json.loads(req.data.decode("utf-8")),
        })
        b64 = base64.b64encode(_png_bytes("#205060")).decode("ascii")
        return _FakeResponse({
            "candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "image/png", "data": b64}}]}}]
        })

    first = generate_visuals(board_path, assets_dir=assets, opener=fake_opener)
    assert len(calls) == 1
    assert "gemini-custom-image-model:generateContent" in calls[0]["url"]
    assert "key=" not in calls[0]["url"]
    assert secret not in calls[0]["url"]
    assert calls[0]["headers"]["x-goog-api-key"] == secret
    assert THEME_STYLE_PRESETS["engineering-grid"] in calls[0]["body"]["contents"][0]["parts"][0]["text"]
    assert first["items"][0]["status"] == "generated"
    assert (assets / "cover.png").is_file()
    assert (assets / CACHE_FILENAME).is_file()

    # Second run hits cache with zero network calls.
    second = generate_visuals(
        board_path,
        assets_dir=assets,
        opener=lambda *a, **kw: pytest.fail("cache hit should not call API"),
    )
    assert second["items"][0]["status"] == "cached"

    # Disabling theme style changes SHA-256 cache digest and regenerates without preset.
    third = generate_visuals(board_path, assets_dir=assets, use_theme_style=False, opener=fake_opener)
    assert len(calls) == 2
    assert third["items"][0]["status"] == "generated"
    assert third["items"][0]["theme_style_applied"] is False
    assert THEME_STYLE_PRESETS["engineering-grid"] not in calls[1]["body"]["contents"][0]["parts"][0]["text"]
    assert third["items"][0]["request_sha256"] != first["items"][0]["request_sha256"]

    # Force regenerates even when cached.
    fourth = generate_visuals(board_path, assets_dir=assets, use_theme_style=False, force=True, opener=fake_opener)
    assert len(calls) == 3
    assert fourth["items"][0]["status"] == "generated"


def test_gemini_imagen_predict_route(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "gm-imagen-key")
    monkeypatch.setenv("GEMINI_IMAGE_MODEL", "imagen-3.0-generate-002")
    board_path = _make_board(tmp_path, theme="editorial-archive")
    assets = tmp_path / "assets"
    seen = []

    def fake_opener(req, timeout=60):
        seen.append(req)
        b64 = base64.b64encode(_png_bytes("#8a3928")).decode("ascii")
        return _FakeResponse({"predictions": [{"bytesBase64Encoded": b64}]})

    res = generate_visuals(board_path, assets_dir=assets, opener=fake_opener)
    assert res["items"][0]["status"] == "generated"
    assert seen[0].full_url.endswith("/imagen-3.0-generate-002:predict")
    assert dict((k.lower(), v) for k, v in seen[0].header_items())["x-goog-api-key"] == "gm-imagen-key"


def test_minimax_provider_and_error(tmp_path, monkeypatch):
    monkeypatch.setenv("MINIMAX_API_KEY", "mm-secret-key")
    monkeypatch.setenv("MINIMAX_IMAGE_MODEL", "image-01")
    board_path = _make_board(tmp_path, theme="data-card")
    assets = tmp_path / "assets"
    seen = []

    def fake_opener(req, timeout=60):
        seen.append({
            "url": req.full_url,
            "headers": {k.lower(): v for k, v in req.header_items()},
            "body": json.loads(req.data.decode("utf-8")),
        })
        b64 = base64.b64encode(_png_bytes("#283299")).decode("ascii")
        return _FakeResponse({"base_resp": {"status_code": 0}, "data": {"image_base64": [b64]}})

    res = generate_visuals(board_path, assets_dir=assets, provider="minimax", opener=fake_opener)
    assert res["items"][0]["status"] == "generated"
    assert seen[0]["headers"]["authorization"] == "Bearer mm-secret-key"
    assert seen[0]["body"]["response_format"] == "base64"


def test_pillow_rejects_corrupt_bytes_before_write_or_cache(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "gm-key")
    board_path = _make_board(tmp_path)
    assets = tmp_path / "assets"

    def bad_image_opener(req, timeout=60):
        b64 = base64.b64encode(b"definitely-not-a-valid-png").decode("ascii")
        return _FakeResponse({
            "candidates": [{"content": {"parts": [{"inlineData": {"data": b64}}]}}]
        })

    with pytest.raises(ValueError, match="invalid generated image"):
        generate_visuals(board_path, assets_dir=assets, opener=bad_image_opener)
    assert not (assets / "cover.png").exists()
    assert not (assets / CACHE_FILENAME).exists()


def test_http_error_does_not_leak_api_key(tmp_path, monkeypatch):
    secret = "super-sensitive-api-key-12345"
    monkeypatch.setenv("GEMINI_API_KEY", secret)
    board_path = _make_board(tmp_path)
    assets = tmp_path / "assets"

    def err_opener(req, timeout=60):
        raise HTTPError(req.full_url, 403, "Forbidden", hdrs=None, fp=None)

    with pytest.raises(ValueError) as exc_info:
        generate_visuals(board_path, assets_dir=assets, opener=err_opener)
    assert "HTTP 403" in str(exc_info.value)
    assert secret not in str(exc_info.value)


def test_path_traversal_rejected_before_network(tmp_path):
    board_path = _make_board(
        tmp_path,
        slides=[{
            "id": "s01",
            "kind": "cover",
            "title": "Проверка пути",
            "alt_text": "Слайд 1. Проверка защиты от traversal",
            "image": {"path": "../escape.png", "layout": "cover_bg", "prompt": "test"},
        }],
    )
    with pytest.raises(ValueError, match="within"):
        generate_visuals(
            board_path,
            assets_dir=tmp_path / "assets",
            dry_run=True,
            opener=lambda *a, **kw: pytest.fail("must not call network on invalid path"),
        )


def test_cli_generate_visuals_dry_run(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    board_path = _make_board(tmp_path)
    rc = cli_main([
        "generate-visuals",
        "--input", str(board_path),
        "--assets-dir", str(tmp_path / "assets"),
        "--dry-run",
    ])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["dry_run"] is True
    assert payload["items"][0]["status"] == "would_generate"
