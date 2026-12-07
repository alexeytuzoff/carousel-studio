import pytest

from carousel_studio.svg_sanitize import MAX_SVG_BYTES, sanitize_svg


VALID_SVG = """
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 840 360" width="999" height="999">
  <defs>
    <linearGradient id="flow-grad" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="var(--accent)" stop-opacity="0.9"/>
      <stop offset="100%" stop-color="var(--panel)" stop-opacity="0.4"/>
    </linearGradient>
    <marker id="arrow" markerWidth="10" markerHeight="10" refX="8" refY="3" orient="auto">
      <path d="M0,0 L8,3 L0,6 Z" fill="var(--accent)"/>
    </marker>
  </defs>
  <g transform="translate(20, 20)">
    <rect x="0" y="0" width="240" height="120" rx="8" fill="url(#flow-grad)" stroke="var(--rule)" stroke-width="2"/>
    <line x1="240" y1="60" x2="480" y2="60" stroke="var(--accent)" stroke-width="3" marker-end="url(#arrow)"/>
    <text x="120" y="68" text-anchor="middle" font-size="24" fill="var(--fg)">Подача воздуха</text>
  </g>
</svg>
"""


def test_sanitize_valid_svg():
    cleaned = sanitize_svg(VALID_SVG, alt_text="Схема подачи воздуха")
    assert 'viewBox="0 0 840 360"' in cleaned
    assert 'class="illustration"' in cleaned
    assert 'role="img"' in cleaned
    assert 'aria-label="Схема подачи воздуха"' in cleaned
    assert 'width="999"' not in cleaned
    assert 'height="999"' not in cleaned
    assert "url(#flow-grad)" in cleaned
    assert "Подача воздуха" in cleaned


def test_reject_oversized_utf8_before_parse(monkeypatch):
    import xml.etree.ElementTree as ET
    monkeypatch.setattr(ET, "fromstring", lambda *_: pytest.fail("parsed oversized SVG"))
    # Multi-byte Cyrillic string: fewer than 32768 chars, more than 32768 UTF-8 bytes.
    big_text = "Я" * (MAX_SVG_BYTES // 2 + 100)
    raw = f'<svg viewBox="0 0 100 100"><text x="10" y="20">{big_text}</text></svg>'
    assert len(raw) < MAX_SVG_BYTES < len(raw.encode("utf-8"))
    with pytest.raises(ValueError, match="byte limit"):
        sanitize_svg(raw)


@pytest.mark.parametrize("raw", [
    '<!DOCTYPE svg PUBLIC "-//W3C//DTD SVG 1.1//EN" "http://evil.test/dtd"><svg viewBox="0 0 10 10"/>',
    '<!DOCTYPE svg [<!ENTITY xxe "boom">]><svg viewBox="0 0 10 10"><text>&xxe;</text></svg>',
    '<?xml-stylesheet type="text/css" href="https://evil.test/a.css"?><svg viewBox="0 0 10 10"/>',
])
def test_reject_doctype_entity_before_parse(monkeypatch, raw):
    import xml.etree.ElementTree as ET
    monkeypatch.setattr(ET, "fromstring", lambda *_: pytest.fail("parsed forbidden XML declaration"))
    with pytest.raises(ValueError, match="DOCTYPE|ENTITY|xml-stylesheet"):
        sanitize_svg(raw)


@pytest.mark.parametrize("bad_svg", [
    '<svg viewBox="0 0 100 100"><script>alert(1)</script></svg>',
    '<svg viewBox="0 0 100 100"><foreignObject width="10" height="10"><div/></foreignObject></svg>',
    '<svg viewBox="0 0 100 100"><image href="https://evil.test/a.png" width="10" height="10"/></svg>',
    '<svg viewBox="0 0 100 100"><style>rect{fill:url(https://evil.test/x)}</style></svg>',
    '<svg viewBox="0 0 100 100"><rect width="10" height="10" onload="alert(1)"/></svg>',
    '<svg viewBox="0 0 100 100"><rect width="10" height="10" style="fill:red"/></svg>',
    '<svg viewBox="0 0 100 100"><rect width="10" height="10" fill="url(https://evil.test/g#a)"/></svg>',
    '<svg viewBox="0 0 100 100"><rect width="10" height="10" fill="url(javascript:alert(1))"/></svg>',
    '<svg viewBox="0 0 100 100"><defs><linearGradient id="g" href="https://evil.test/#g"/></defs></svg>',
    '<svg viewBox="0 0 100 100"><g transform="expression(1)"/></svg>',
    '<svg viewBox="0 0 100 100"><rect width="10" height="10" fill="var(evil)"/></svg>',
    '<svg xmlns:x="http://www.w3.org/1999/xlink" viewBox="0 0 100 100"><rect x:href="#a" width="10" height="10"/></svg>',
    '<svg><rect width="10" height="10"/></svg>',
    '<svg viewBox="0 0 -10 10"><rect width="10" height="10"/></svg>',
    '<g viewBox="0 0 10 10"/>',
])
def test_reject_unsafe_svg(bad_svg):
    with pytest.raises(ValueError):
        sanitize_svg(bad_svg)
