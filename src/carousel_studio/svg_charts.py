"""Theme-aware SVG with no scripts or external assets."""
from html import escape
from math import isfinite


def e(value):
    return escape(str(value), quote=True)


def _text(x, y, value, css="label", anchor="start"):
    return f'<text x="{x}" y="{y}" class="{css}" text-anchor="{anchor}">{e(value)}</text>'


def _wrap(parts, height):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 840 {height}" class="chart" role="img" '
            f'aria-label="Chart">{"".join(parts)}</svg>')


def _lines(value, limit):
    result = []
    for w in str(value).split():
        while len(w) > limit:
            result.append(w[:limit])
            w = w[limit:]
        if result and len(result[-1]) + len(w) + 1 <= limit:
            result[-1] += " " + w
        else:
            result.append(w)
    return result or [""]


def _label(x, y, value, limit):
    return "".join(_text(x, y + i * 28, line) for i, line in enumerate(_lines(value, limit)))


def render_chart(chart):
    kind, data = chart["type"], chart["data"]
    if kind == "bar":
        values = [d["value"] for d in data]
        if any(v < 0 or not isfinite(v) for v in values):
            raise ValueError("bar values must be finite and nonnegative")
        top = max(values, default=0) or 1
        parts, y = [], 18
        for d in data:
            label = _lines(d["label"], 50)
            for i, line in enumerate(label):
                parts.append(_text(8, y+23+i*28, line))
            y += 28*len(label)
            parts.extend((f'<rect class="track" x="8" y="{y+6}" width="610" height="16" rx="2"/>',
                          f'<rect class="accent-fill" x="8" y="{y+6}" width="{(d["value"]/top)*610:.3f}" height="16" rx="2"/>',
                          _text(830, y+24, f'{d["value"]:g} {chart.get("unit","")}'.strip(), "metric", "end")))
            y += 45
        return _wrap(parts, y)
    if kind == "comparison":
        parts = [_text(20, 40, chart.get("left_label", "A"), "metric"), _text(430, 40, chart.get("right_label", "B"), "metric")]
        y = 60
        for d in data:
            parts.append(f'<line class="rule" x1="20" x2="820" y1="{y}" y2="{y}"/>')
            parts.extend((_label(20, y+32, d["left"], 29), _label(430, y+32, d["right"], 29)))
            y += 36 + 28*max(len(_lines(d[k], 29)) for k in ("left","right"))
        return _wrap(parts, y)
    if kind == "timeline":
        parts, y = [], 24
        for d in data:
            parts.append(f'<circle class="accent-fill" cx="22" cy="{y+5}" r="6"/>')
            parts.extend((_label(50, y+14, d["when"], 18), _label(310, y+14, d["label"], 38)))
            y += 28 + 28*max(len(_lines(d["when"], 18)), len(_lines(d["label"],38)))
        parts.insert(0, f'<line class="rule" x1="22" x2="22" y1="25" y2="{y-35}"/>')
        return _wrap(parts, y)
    if kind == "kpi_grid":
        parts, y = [], 0
        for i in range(0, len(data), 2):
            height = 0
            for j, item in enumerate(data[i:i+2]):
                x = 12 + j*420
                value = f'{item["value"]} {item.get("unit", "")}'.strip()
                values, labels = _lines(value, 23), _lines(item["label"], 28)
                height = max(height, 55+32*len(values)+28*len(labels))
                parts.append(f'<line class="rule" x1="{x}" x2="{x+390}" y1="{y+15}" y2="{y+15}"/>')
                parts.extend(_text(x, y+53+k*32, v, "metric") for k,v in enumerate(values))
                parts.append(_label(x, y+59+32*len(values), item["label"], 28))
            y += height
        return _wrap(parts, y+10)
    raise ValueError(f"unsupported chart type: {kind}")
