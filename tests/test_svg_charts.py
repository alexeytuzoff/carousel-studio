from xml.etree import ElementTree as ET
import pytest
from carousel_studio.svg_charts import render_chart


@pytest.mark.parametrize("chart",[
    {"type":"bar","data":[{"label":'<&>"'+"'", "value":0}]},
    {"type":"comparison","data":[{"left":'<&>"'+"'", "right":"B"}]},
    {"type":"timeline","data":[{"when":"2025", "label":'<&>"'+"'"}]*3},
    {"type":"kpi_grid","data":[{"value":-3,"label":'<&>"'+"'"}]*2},
])
def test_svg(chart):
    raw = render_chart(chart)
    assert all(q in raw for q in ("&lt;", "&gt;", "&amp;", "&quot;", "&#x27;"))
    svg = ET.fromstring(raw)
    assert svg.get("viewBox").startswith("0 0 840 ")


def test_negative_bar():
    with pytest.raises(ValueError, match="nonnegative"):
        render_chart({"type":"bar","data":[{"label":"pressure","value":-2}]})
