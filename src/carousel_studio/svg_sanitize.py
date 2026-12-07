"""Strict allowlist sanitizer for inline vector SVG illustrations."""
from math import isfinite
import re
import xml.etree.ElementTree as ET

SVG_NS = "http://www.w3.org/2000/svg"
MAX_SVG_BYTES = 32 * 1024

ALLOWED_TAGS = frozenset({
    "svg", "g", "path", "rect", "circle", "ellipse", "line",
    "polyline", "polygon", "text", "tspan", "defs",
    "linearGradient", "radialGradient", "stop", "marker",
    "clipPath", "title", "desc",
})

ALLOWED_ATTRS = frozenset({
    "id", "class", "role", "aria-label", "aria-hidden",
    "viewBox", "preserveAspectRatio", "transform",
    "x", "y", "x1", "y1", "x2", "y2", "dx", "dy",
    "cx", "cy", "r", "rx", "ry", "fx", "fy", "fr",
    "width", "height", "d", "points",
    "fill", "fill-opacity", "fill-rule",
    "stroke", "stroke-width", "stroke-linecap", "stroke-linejoin",
    "stroke-miterlimit", "stroke-dasharray", "stroke-dashoffset", "stroke-opacity",
    "opacity", "vector-effect", "paint-order",
    "font-family", "font-size", "font-weight", "font-style",
    "letter-spacing", "text-anchor", "dominant-baseline",
    "clip-path", "clip-rule",
    "marker-start", "marker-mid", "marker-end",
    "markerWidth", "markerHeight", "markerUnits", "refX", "refY", "orient",
    "offset", "stop-color", "stop-opacity",
    "gradientUnits", "gradientTransform", "spreadMethod",
    "clipPathUnits",
})

LOCAL_ID_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.-]*$")
LOCAL_REF_RE = re.compile(r"^#[A-Za-z_][A-Za-z0-9_.-]*$")
CLASS_TOKEN_RE = re.compile(r"^[A-Za-z_-][A-Za-z0-9_-]*$")
RAW_FORBIDDEN_RE = re.compile(r"<!\s*(?:doctype|entity|element|attlist)\b|<\?\s*xml-stylesheet\b", re.IGNORECASE)
FORBIDDEN_SCHEME_RE = re.compile(r"(?:javascript|vbscript|data|https?|file)\s*:|//|@import|expression\s*\(", re.IGNORECASE)
URL_CALL_RE = re.compile(r"url\s*\(([^)]*)\)", re.IGNORECASE)
VAR_CALL_RE = re.compile(r"var\s*\(([^)]*)\)", re.IGNORECASE)
VALID_VAR_INNER_RE = re.compile(r"^\s*--[A-Za-z0-9_-]+(?:\s*,\s*[^()]+)?\s*$")
TRANSFORM_FUNC_RE = re.compile(r"([A-Za-z]+)\s*\(")
ALLOWED_TRANSFORMS = frozenset({"translate", "scale", "rotate", "skewX", "skewY", "matrix"})


def _split_tag(tag):
    if not isinstance(tag, str):
        raise ValueError("svg_inline contains unsupported XML node")
    if tag.startswith("{"):
        ns, _, local = tag[1:].partition("}")
        if ns != SVG_NS:
            raise ValueError(f"svg_inline disallows XML namespace: {ns}")
        return local
    return tag


def _validate_viewbox(raw_vb):
    parts = re.split(r"[\s,]+", raw_vb.strip())
    if len(parts) != 4:
        raise ValueError("svg_inline root <svg> requires viewBox with four numbers")
    try:
        nums = [float(p) for p in parts]
    except ValueError as exc:
        raise ValueError("svg_inline viewBox must contain finite numbers") from exc
    if any(not isfinite(n) for n in nums) or nums[2] <= 0 or nums[3] <= 0:
        raise ValueError("svg_inline viewBox width and height must be positive finite numbers")
    return " ".join(f"{n:g}" for n in nums)


def _check_attr_value(tag, attr, value):
    compact = re.sub(r"[\x00-\x20]+", "", value)
    if FORBIDDEN_SCHEME_RE.search(compact) or FORBIDDEN_SCHEME_RE.search(value):
        raise ValueError(f"svg_inline attribute {attr!r} contains forbidden URL or script reference")
    if "url(" in value.lower() or re.search(r"url\s*\(", value, re.IGNORECASE):
        matches = list(URL_CALL_RE.finditer(value))
        if not matches:
            raise ValueError(f"svg_inline attribute {attr!r} contains malformed url()")
        for match in matches:
            target = match.group(1).strip().strip("\"'")
            if not LOCAL_REF_RE.fullmatch(target):
                raise ValueError(f"svg_inline attribute {attr!r} only allows local #id references in url()")
    if re.search(r"var\s*\(", value, re.IGNORECASE):
        var_matches = list(VAR_CALL_RE.finditer(value))
        if not var_matches:
            raise ValueError(f"svg_inline attribute {attr!r} contains malformed var()")
        for match in var_matches:
            if not VALID_VAR_INNER_RE.fullmatch(match.group(1)):
                raise ValueError(f"svg_inline attribute {attr!r} contains invalid CSS var()")
    if attr == "id" and not LOCAL_ID_RE.fullmatch(value.strip()):
        raise ValueError(f"svg_inline invalid id {value!r}")
    if attr == "class":
        tokens = value.split()
        if any(not CLASS_TOKEN_RE.fullmatch(tok) for tok in tokens):
            raise ValueError(f"svg_inline invalid class {value!r}")
    if attr == "href":
        if tag not in ("linearGradient", "radialGradient") or not LOCAL_REF_RE.fullmatch(value.strip()):
            raise ValueError(f"svg_inline attribute 'href' is only allowed as local #id on gradients")
    if attr == "transform":
        funcs = TRANSFORM_FUNC_RE.findall(value)
        if not funcs or any(fn not in ALLOWED_TRANSFORMS for fn in funcs):
            raise ValueError(f"svg_inline unsupported transform in {value!r}")


def _clean_element(node, *, is_root=False, alt_text=None):
    local = _split_tag(node.tag)
    if is_root and local != "svg":
        raise ValueError("svg_inline root element must be <svg>")
    if local not in ALLOWED_TAGS:
        raise ValueError(f"svg_inline disallows tag <{local}>")

    clean_attrs = {}
    for raw_name, raw_value in node.attrib.items():
        if raw_name.startswith("{"):
            raise ValueError(f"svg_inline disallows namespaced attribute {raw_name!r}")
        lower = raw_name.lower()
        if lower.startswith("on") or lower == "style":
            raise ValueError(f"svg_inline disallows attribute {raw_name!r}")
        if raw_name == "href":
            _check_attr_value(local, raw_name, raw_value)
            clean_attrs["href"] = raw_value.strip()
            continue
        if raw_name not in ALLOWED_ATTRS:
            raise ValueError(f"svg_inline disallows attribute {raw_name!r} on <{local}>")
        if is_root and raw_name in ("width", "height"):
            continue
        _check_attr_value(local, raw_name, raw_value)
        clean_attrs[raw_name] = raw_value

    if is_root:
        if "viewBox" not in clean_attrs:
            raise ValueError("svg_inline root <svg> requires a viewBox attribute")
        clean_attrs["viewBox"] = _validate_viewbox(clean_attrs["viewBox"])
        classes = clean_attrs.get("class", "").split()
        if "illustration" not in classes:
            classes.append("illustration")
        clean_attrs["class"] = " ".join(classes)
        clean_attrs["role"] = "img"
        label = (alt_text or clean_attrs.get("aria-label") or "Illustration").strip()
        clean_attrs["aria-label"] = label

    out = ET.Element(f"{{{SVG_NS}}}{local}", clean_attrs)
    out.text = node.text
    out.tail = node.tail
    for child in node:
        out.append(_clean_element(child, is_root=False))
    return out


def sanitize_svg(raw, *, alt_text=None):
    """Validate and sanitize raw inline SVG markup before embedding in HTML."""
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("svg_inline must be a non-empty SVG string")
    if len(raw.encode("utf-8")) > MAX_SVG_BYTES:
        raise ValueError(f"svg_inline exceeds {MAX_SVG_BYTES} byte limit")
    if RAW_FORBIDDEN_RE.search(raw):
        raise ValueError("svg_inline disallows DOCTYPE, ENTITY, and xml-stylesheet declarations")
    try:
        root = ET.fromstring(raw.strip())
    except ET.ParseError as exc:
        raise ValueError(f"svg_inline is not well-formed XML: {exc}") from exc

    clean_root = _clean_element(root, is_root=True, alt_text=alt_text)
    ET.register_namespace("", SVG_NS)
    return ET.tostring(clean_root, encoding="unicode")
