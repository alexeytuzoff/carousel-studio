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


def _make_synthetic_image(path, bg, accent):
    im = Image.new("RGB", (960, 720), bg)
    draw = ImageDraw.Draw(im)
    for y in range(0, 720, 48):
        draw.line((0, y, 960, y), fill=accent, width=2)
    draw.rectangle((140, 120, 820, 580), outline=accent, width=8)
    draw.ellipse((320, 200, 640, 520), fill=accent)
    im.save(path)


SAMPLE_DIAGRAM_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 840 320">'
    '<rect x="20" y="40" width="220" height="120" rx="10" fill="var(--panel)" stroke="var(--accent)" stroke-width="3"/>'
    '<text x="130" y="108" text-anchor="middle" font-size="24" fill="var(--fg)">Замер</text>'
    '<line x1="240" y1="100" x2="310" y2="100" stroke="var(--accent)" stroke-width="4"/>'
    '<rect x="310" y="40" width="220" height="120" rx="10" fill="var(--panel)" stroke="var(--rule)" stroke-width="3"/>'
    '<text x="420" y="108" text-anchor="middle" font-size="24" fill="var(--fg)">Модель</text>'
    '<line x1="530" y1="100" x2="600" y2="100" stroke="var(--accent)" stroke-width="4"/>'
    '<rect x="600" y="40" width="220" height="120" rx="10" fill="var(--panel)" stroke="var(--accent)" stroke-width="3"/>'
    '<text x="710" y="108" text-anchor="middle" font-size="24" fill="var(--fg)">Проверка</text>'
    '</svg>'
)


@pytest.mark.parametrize("theme,variant", [
    ("engineering-grid", "dark"),
    ("editorial-archive", "light"),
    ("data-card", "light"),
])
def test_visual_layouts_and_svg_inline_all_themes(tmp_path, theme, variant):
    assets = tmp_path / "assets"
    assets.mkdir()
    _make_synthetic_image(assets / "cover.png", "#1b364a", "#65ead6")
    _make_synthetic_image(assets / "split.png", "#334756", "#88d4c8")
    _make_synthetic_image(assets / "frame.png", "#233142", "#e8a87c")

    slides = [
        {
            "id": "s01",
            "kind": "cover",
            "kicker": "Обложка",
            "title": "Фоновая иллюстрация с затемнением",
            "body": "Градиент сохраняет контраст заголовка на любой фотографии.",
            "alt_text": "Слайд 1. Обложка с фоновой иллюстрацией",
            "image": {"path": "cover.png", "layout": "cover_bg", "credit": "Синтетический рендер"},
        },
        {
            "id": "s02",
            "kind": "point",
            "kicker": "Верхний кадр",
            "title": "Раскладка split_top для акцента",
            "body": "Изображение открывает слайд, заголовок и текст идут ниже.",
            "alt_text": "Слайд 2. Раскладка split_top с верхним изображением",
            "image": {"path": "split.png", "layout": "split_top", "caption": "Условный кадр"},
        },
        {
            "id": "s03",
            "kind": "point",
            "kicker": "Векторная схема",
            "title": "Безопасный встроенный SVG",
            "body": "Схема использует переменные темы и проходит DOM QA.",
            "alt_text": "Слайд 3. Схема процесса из трёх этапов",
            "svg_inline": SAMPLE_DIAGRAM_SVG,
        },
    ]
    if theme != "data-card":
        slides.append({
            "id": "s04",
            "kind": "summary",
            "kicker": "Карточка",
            "title": "Раскладка framed в рамке",
            "body": "Подходит для чертежей и снимков интерфейса с подписью.",
            "alt_text": "Слайд 4. Изображение в рамке framed",
            "image": {"path": "frame.png", "layout": "framed", "caption": "Синтетический чертёж", "credit": "Тест"},
        })

    board = {
        "schema_version": 1,
        "slug": f"visual-{theme}",
        "date": "2026-12-07",
        "language": "ru",
        "theme": theme,
        "variant": variant,
        "brand_footer": "CAROUSEL STUDIO / VISUAL",
        "slides": slides,
    }
    source = tmp_path / f"{theme}.json"
    source.write_text(json.dumps(board, ensure_ascii=False), encoding="utf-8")

    out_portrait = tmp_path / f"out_{theme}_portrait"
    res = build(source, out_portrait, assets_dir=assets, aspect="portrait", packaged=False)
    assert len(res["qa"]) == len(slides)
    assert Image.open(next(out_portrait.glob("*/slide_01.png"))).size == (1080, 1350)

    if theme == "engineering-grid":
        out_land = tmp_path / "out_land"
        res_land = build(source, out_land, assets_dir=assets, aspect="landscape", packaged=False)
        assert len(res_land["qa"]) == len(slides)
        assert Image.open(next(out_land.glob("*/slide_01.png"))).size == (1200, 627)

