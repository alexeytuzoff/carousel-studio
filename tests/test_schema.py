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
