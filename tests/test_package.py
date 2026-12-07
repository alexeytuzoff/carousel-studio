import json
from hashlib import sha256
from pathlib import Path, PureWindowsPath

from PIL import Image
from pypdf import PdfReader
import pytest

from carousel_studio.package import build, choose_bluesky
from carousel_studio.schema import load

FIX = Path(__file__).parent / "fixtures"


def test_package(tmp_path):
    src = FIX/"sample_engineering_ru.json"
    result = build(src,tmp_path)
    folder, = tmp_path.iterdir()
    assert folder.name=="2026-12-07_ventilation"
    manifest = json.loads((folder/"manifest.json").read_text(encoding="utf-8"))
    assert result == manifest
    assert {"linkedin","instagram","threads","bluesky","manifest.json"} == {p.name for p in folder.iterdir()}
    assert (folder/"instagram/caption.txt").is_file()
    assert (folder/"threads/post.txt").is_file()
    assert (folder/"linkedin/post.txt").is_file()
    assert (folder/"bluesky/post.txt").is_file()
    assert len(list((folder/"instagram").glob("*.png"))) == 6
    bs = folder/"bluesky"
    alt = json.loads((bs/"alt_texts.json").read_text(encoding="utf-8"))
    assert [d["file"] for d in alt] == sorted(p.name for p in bs.glob("*.png"))
    assert len(alt) == 4
    assert alt[-1]["alt"].endswith("Измеряй, прежде чем менять")
    assert len(PdfReader(folder/"linkedin/linkedin_carousel.pdf").pages) == 6
    assert Image.open(folder/"linkedin/slide_03.png").size == (1080,1350)
    assert len(manifest["qa"]) == 6
    for rel, digest in manifest["files"].items():
        assert not Path(rel).is_absolute() and not PureWindowsPath(rel).is_absolute()
        assert digest == sha256((folder/rel).read_bytes()).hexdigest()
    with pytest.raises(ValueError, match="already exists"):
        build(src,tmp_path)


def test_marked():
    slides = load(FIX/"sample_engineering_ru.json")[0]["slides"]
    for i in [0,2,5]:
        slides[i]["bluesky_selected"] = True
    assert choose_bluesky(slides) == [0,2,5]
    assert choose_bluesky(slides[:4]) == [0,1,2,3]
