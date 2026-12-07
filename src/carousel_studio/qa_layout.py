"""Reject overflow, missing images and invalid raster output."""
from PIL import Image


class LayoutQAError(ValueError):
    pass


def check_dom(page, i, width, height):
    result = page.evaluate("""([w,h]) => {
        const doc = document.documentElement;
        const rects = [...document.querySelectorAll('main, main h1, main p, main li, main svg, main figure, .mast, .footer')].map(n=>n.getBoundingClientRect());
        const bounds = {
          right: Math.max(0, doc.scrollWidth-doc.clientWidth, ...rects.map(r=>r.right-(w-32))),
          bottom: Math.max(0, doc.scrollHeight-doc.clientHeight, ...rects.map(r=>r.bottom-(h-32))),
          left: Math.max(0,...rects.map(r=>32-r.left)),
          top: Math.max(0,...rects.map(r=>32-r.top))
        };
        const footer = document.querySelector('.footer').getBoundingClientRect();
        const main = document.querySelector('main').getBoundingClientRect();
        bounds.overlap = Math.max(0, main.bottom-footer.top);
        for (const t of document.querySelectorAll('svg text')) {
          const r=t.getBoundingClientRect(), s=t.ownerSVGElement.getBoundingClientRect();
          bounds.chart = Math.max(bounds.chart||0, r.right-s.right, r.bottom-s.bottom, s.left-r.left, s.top-r.top);
        }
        const emptySvg = [...document.querySelectorAll('main svg')].some(s => {
          const r = s.getBoundingClientRect();
          return r.width <= 0 || r.height <= 0;
        });
        return {bounds, broken:[...document.images].some(n=>!n.complete || !n.naturalWidth), emptySvg};
    }""", [width, height])
    overflow = {k: round(v, 2) for k, v in result["bounds"].items() if v > 0.02}
    if overflow:
        raise LayoutQAError(f"slide {i:02}: layout overflow {overflow} px")
    if result["broken"]:
        raise LayoutQAError(f"slide {i:02}: broken image")
    if result["emptySvg"]:
        raise LayoutQAError(f"slide {i:02}: SVG has zero rendered size")


def check_png(path, i, width, height):
    try:
        with Image.open(path) as im:
            im.load()
            if im.size != (width, height):
                raise LayoutQAError(f"slide {i:02}: PNG {im.size}, expected {(width,height)} px")
            if not any(hi-lo >= 24 for lo,hi in im.convert("RGB").getextrema()):
                raise LayoutQAError(f"slide {i:02}: PNG has no visible contrast")
    except OSError as exc:
        raise LayoutQAError(f"slide {i:02}: PNG unreadable") from exc
