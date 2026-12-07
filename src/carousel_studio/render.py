"""Offline HTML composition, browser snapshots and stable PDF assembly."""
import base64
from io import BytesIO
from html import escape
from importlib.resources import files
from string import Template

from PIL import Image

from .qa_layout import LayoutQAError, check_dom, check_png
from .svg_charts import render_chart

ASPECTS = {"portrait": (1080, 1350), "square": (1080, 1080), "landscape": (1200, 627)}


def compose(board, assets, aspect):
    w, h = ASPECTS[aspect]
    theme = files(__package__).joinpath("data/themes", board["theme"])
    template = Template(theme.joinpath("template.html").read_text(encoding="utf-8"))
    css = f":root{{--slide-width:{w}px;--slide-height:{h}px}}\n" + theme.joinpath("style.css").read_text(encoding="utf-8")
    esc = lambda s: escape(str(s), quote=True)
    result = []
    for i, slide in enumerate(board["slides"], 1):
        body = f'<p>{esc(slide["body"])}</p>' if slide.get("body") else ""
        bullets = "<ul>" + "".join(f"<li>{esc(b)}</li>" for b in slide["bullets"]) + "</ul>" if slide.get("bullets") else ""
        figure = ""
        if slide["id"] in assets:
            from PIL import ImageOps
            try:
                with Image.open(assets[slide["id"]]) as image:
                    if image.width * image.height > 25_000_000:
                        raise ValueError("image exceeds 25 megapixels")
                    rgb = ImageOps.exif_transpose(image).convert("RGBA")
                    rgb.thumbnail((1600, 1600))
                    buf = BytesIO()
                    rgb.save(buf, format="PNG")
            except (OSError, ValueError, Image.DecompressionBombError) as exc:
                raise LayoutQAError(f"slide {i:02}: invalid image ({exc})") from exc
            data = base64.b64encode(buf.getvalue()).decode("ascii")
            caption = " · ".join(esc(slide["image"][k]) for k in ("caption", "credit") if slide["image"].get(k))
            figure = f'<figure><img src="data:image/png;base64,{data}" alt="{esc(slide["alt_text"])}">'
            figure += (f"<figcaption>{caption}</figcaption>" if caption else "") + "</figure>"
        result.append(template.substitute(css=css, language=esc(board["language"]), variant=esc(board["variant"]),
                            aspect=esc(aspect), kind=esc(slide["kind"]), kicker=esc(slide.get("kicker","")),
                            number=f'{i:02} / {len(board["slides"]):02}', title=esc(slide["title"]), body=body,
                            bullets=bullets, figure=figure, chart=render_chart(slide["chart"]) if "chart" in slide else "",
                            footer=esc(board.get("brand_footer",""))))
    return result


def render_to(html, destination, aspect):
    from playwright.sync_api import sync_playwright
    from pypdf import PdfReader, PdfWriter

    w, h = ASPECTS[aspect]
    pdf = PdfWriter()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        context = browser.new_context(viewport={"width": w, "height": h}, device_scale_factor=1,
                                      offline=True, service_workers="block")
        context.route("**/*", lambda route: route.abort())
        page = context.new_page()
        try:
            for i, document in enumerate(html, 1):
                page.set_content(document, wait_until="load")
                page.evaluate("document.fonts.ready")
                check_dom(page, i, w, h)
                png = destination / f"slide_{i:02}.png"
                page.screenshot(path=str(png), animations="disabled")
                check_png(png, i, w, h)
                page.emulate_media(media="screen")
                raw = PdfReader(BytesIO(page.pdf(width=f"{w}px", height=f"{h}px", print_background=True,
                       margin={k: "0px" for k in ("top","bottom","left","right")})))
                if len(raw.pages) != 1:
                    raise LayoutQAError(f"slide {i:02}: expected one PDF page, got {len(raw.pages)}")
                box = raw.pages[0].mediabox
                if abs(float(box.width)-w*.75) > 1 or abs(float(box.height)-h*.75) > 1:
                    raise LayoutQAError(f"slide {i:02}: incorrect PDF page dimensions")
                raw.pages[0].mediabox.upper_right = (w*.75, h*.75)
                pdf.add_page(raw.pages[0])
        finally:
            browser.close()
    pdf.add_metadata({"/Producer": "Carousel Studio"})
    with (destination / "linkedin_carousel.pdf").open("wb") as file:
        pdf.write(file)
    return [{"slide": i, "dom": "pass", "png": "pass", "pdf": "pass"} for i in range(1,len(html)+1)]
