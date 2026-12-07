"""Offline HTML composition, browser snapshots and stable PDF assembly."""
import base64
from io import BytesIO
from html import escape
from importlib.resources import files
from string import Template

from PIL import Image

from .qa_layout import LayoutQAError, check_dom, check_png
from .svg_charts import render_chart
from .svg_sanitize import sanitize_svg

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
        layout_class, bg_media, top_media, figure, footer_credit = "", "", "", "", ""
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
            image_cfg = slide["image"]
            layout = image_cfg.get("layout", "framed")
            caption = " · ".join(esc(image_cfg[k]) for k in ("caption", "credit") if image_cfg.get(k))
            if layout == "cover_bg":
                layout_class = "has-image layout-cover-bg"
                bg_media = f'<div class="bg-media" aria-hidden="true"><img src="data:image/png;base64,{data}" alt=""></div>'
                if caption:
                    footer_credit = f'<span class="bg-credit">{caption}</span>'
            elif layout == "split_top":
                layout_class = "has-image layout-split-top"
                top_media = f'<figure class="media-split-top"><img src="data:image/png;base64,{data}" alt="{esc(slide["alt_text"])}">'
                top_media += (f"<figcaption>{caption}</figcaption>" if caption else "") + "</figure>"
            else:
                layout_class = "has-image layout-framed"
                figure = f'<figure class="media-framed"><img src="data:image/png;base64,{data}" alt="{esc(slide["alt_text"])}">'
                figure += (f"<figcaption>{caption}</figcaption>" if caption else "") + "</figure>"
        svg_inline = sanitize_svg(slide["svg_inline"], alt_text=slide["alt_text"]) if "svg_inline" in slide else ""
        result.append(template.substitute(
            css=css,
            language=esc(board["language"]),
            variant=esc(board["variant"]),
            aspect=esc(aspect),
            kind=esc(slide["kind"]),
            layout_class=layout_class,
            bg_media=bg_media,
            top_media=top_media,
            kicker=esc(slide.get("kicker", "")),
            number=f'{i:02} / {len(board["slides"]):02}',
            title=esc(slide["title"]),
            body=body,
            bullets=bullets,
            figure=figure,
            chart=render_chart(slide["chart"]) if "chart" in slide else "",
            svg_inline=svg_inline,
            footer=esc(board.get("brand_footer", "")),
            footer_credit=footer_credit,
        ))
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
