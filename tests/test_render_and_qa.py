import json
from pathlib import Path

import pytest
from PIL import Image, ImageDraw
from pypdf import PdfReader

from carousel_studio.package import build
from carousel_studio.qa_layout import LayoutQAError
from carousel_studio.render import compose
from carousel_studio.schema import load

FIX = Path(__file__).parent / "fixtures"


def test_dry_run(tmp_path, monkeypatch):
    import carousel_studio.package as package
    monkeypatch.setattr(package, "render_to", lambda *_: pytest.fail("dry run launched Chromium"))
    result = build(FIX/"sample_engineering_ru.json",tmp_path/"unused",dry_run=True)
    assert result["qa"] == "not_run" and not (tmp_path/"unused").exists()


def test_editorial(tmp_path):
    source = FIX/"sample_editorial_en.json"
    im = Image.new("RGB",(640, 320),"#46392b")
    ImageDraw.Draw(im).rectangle((75,55,480,243),fill="#be9f76")
    im.save(tmp_path/"archive.png")
    board, assets, _ = load(source, assets_dir=tmp_path)
    board["slides"][0]["title"] = "<em>Photo</em> & caption"
    assert "&lt;em&gt;" in compose(board,assets,"portrait")[0]
    result = build(source,tmp_path/"out",assets_dir=tmp_path)
    assert result["pdf_pages"] == 2
    image = next((tmp_path/"out").glob("*/linkedin/slide_01.png"))
    assert Image.open(image).size == (1080,1350)


def test_landscape(tmp_path):
    data = json.loads((FIX/"sample_engineering_ru.json").read_text(encoding="utf-8"))
    data.update(theme="data-card", variant="dark", slides=[data["slides"][2]])
    source = tmp_path/"card.json"
    source.write_text(json.dumps(data),encoding="utf-8")
    build(source,tmp_path/"out",aspect="landscape",packaged=False)
    img = next((tmp_path/"out").glob("*/slide_01.png"))
    assert Image.open(img).size == (1200,627)
    page, = PdfReader(img.parent/"linkedin_carousel.pdf").pages
    assert (float(page.mediabox.width), float(page.mediabox.height)) == (900,470.25)


def test_overflow(tmp_path):
    out = tmp_path/"out"
    with pytest.raises(LayoutQAError, match=r"slide 01: layout overflow.*px"):
        build(FIX/"overflow_bad.json",out)
    assert not list(out.iterdir())
