import json
from pathlib import Path

import pytest

from carousel_studio.schema import load, asset_path

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def board():
    return json.loads((FIXTURES/"sample_engineering_ru.json").read_text(encoding="utf-8"))


def save(tmp_path, board):
    x = tmp_path/"input.json"
    x.write_text(json.dumps(board, ensure_ascii=False), encoding="utf-8")
    return x


def test_ru():
    assert load(FIXTURES/"sample_engineering_ru.json")[0]["variant"] == "dark"


@pytest.mark.parametrize("case", ["empty","title","alt","bluesky","marked","traversal","wintraversal","duplicate","invalid-date","extra","data-card"])
def test_invalid(tmp_path, board, case):
    s = board["slides"][0]
    match case:
        case "empty": board["slides"] = []
        case "title": s["title"] = "one "*11
        case "alt": del s["alt_text"]
        case "bluesky": board["posts"]["bluesky"] = "😌"*301
        case "marked":
            for x in board["slides"]: x["bluesky_selected"] = True
        case "traversal": s["image"] = {"path":"../secret.png"}
        case "wintraversal": s["image"] = {"path":r"..\secret.png"}
        case "duplicate": board["slides"][1]["id"] = s["id"]
        case "invalid-date": board["date"] = "2026-02-30"
        case "extra": s["arbitrary"] = True
        case "data-card": board["theme"] = "data-card"
    with pytest.raises(ValueError):
        load(save(tmp_path, board))


def test_style(tmp_path, board):
    board["slides"][0]["body"] = "В современном мире мы проверяем данные."
    path = save(tmp_path, board)
    assert load(path)[2]
    with pytest.raises(ValueError, match="style cliché"):
        load(path, strict_style=True)


def test_graphemes(tmp_path, board):
    board["posts"]["bluesky"] = "👨‍👩‍👧‍👦"*300
    assert load(save(tmp_path, board))[0]["posts"]["bluesky"]


def test_symlink_escape(tmp_path):
    root = tmp_path/"root"
    root.mkdir()
    outside = tmp_path/"other.png"
    outside.touch()
    try:
        (root/"image.png").symlink_to(outside)
    except OSError:
        pytest.skip("symlink creation unavailable on this runner")
    with pytest.raises(ValueError, match="within"):
        asset_path(root, "image.png")


def test_visual_composition_rules(tmp_path, board):
    img_file = tmp_path / "bg.png"
    img_file.write_bytes(b"placeholder")
    svg = '<svg viewBox="0 0 400 200"><rect x="10" y="10" width="100" height="50" fill="var(--accent)"/></svg>'

    # chart + svg_inline -> rejected
    b1 = json.loads(json.dumps(board))
    b1["slides"][2]["svg_inline"] = svg
    with pytest.raises(ValueError, match="cannot be combined"):
        load(save(tmp_path, b1))

    # framed (default and explicit) + chart -> rejected
    for layout in (None, "framed", "split_top"):
        b2 = json.loads(json.dumps(board))
        img = {"path": "bg.png"}
        if layout is not None:
            img["layout"] = layout
        b2["slides"][2]["image"] = img
        with pytest.raises(ValueError, match="cannot be combined"):
            load(save(tmp_path, b2), assets_dir=tmp_path)

    # framed / split_top + svg_inline -> rejected
    for layout in ("framed", "split_top"):
        b3 = json.loads(json.dumps(board))
        b3["slides"][1]["svg_inline"] = svg
        b3["slides"][1]["image"] = {"path": "bg.png", "layout": layout}
        with pytest.raises(ValueError, match="cannot be combined"):
            load(save(tmp_path, b3), assets_dir=tmp_path)

    # cover_bg + chart and cover_bg + svg_inline -> allowed
    b4 = json.loads(json.dumps(board))
    b4["slides"][2]["image"] = {"path": "bg.png", "layout": "cover_bg"}
    b4["slides"][1]["svg_inline"] = svg
    b4["slides"][1]["image"] = {"path": "bg.png", "layout": "cover_bg", "prompt": "В современном мире"}
    loaded, assets, warnings = load(save(tmp_path, b4), assets_dir=tmp_path, strict_style=True)
    assert loaded["slides"][1]["svg_inline"].startswith("<svg ")
    assert "s02" in assets and "s03" in assets
    assert warnings == []

    # unsafe svg_inline rejected during schema load
    b5 = json.loads(json.dumps(board))
    b5["slides"][1]["svg_inline"] = '<svg viewBox="0 0 100 100"><script>alert(1)</script></svg>'
    with pytest.raises(ValueError, match="disallows tag"):
        load(save(tmp_path, b5))

