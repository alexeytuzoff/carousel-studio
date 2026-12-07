from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[1]


def test_workflows():
    for filename in ("ci.yml","copilot-setup-steps.yml"):
        doc = yaml.safe_load((ROOT/".github/workflows"/filename).read_text(encoding="utf-8"))
        assert doc["permissions"]["contents"] == "read"
        for name, job in doc["jobs"].items():
            assert job["timeout-minutes"] == 15
            assert next(s for s in job["steps"] if s.get("uses","").startswith("actions/checkout"))["with"]["persist-credentials"] is False
        if filename.startswith("copilot"):
            assert "copilot-setup-steps" in doc["jobs"]
        else:
            assert set(doc["on"]) == {"push","pull_request"}


def test_paths_and_data():
    for path in ("README.md","AGENTS.md",".github/copilot-instructions.md",".env.example","skills/carousel-planner.md",
                 "skills/infographic-svg.md","schemas/storyboard.schema.json"):
        assert (ROOT/path).is_file()
    data = ROOT/"src/carousel_studio/data"
    assert (data/"storyboard.schema.json").read_bytes() == (ROOT/"schemas/storyboard.schema.json").read_bytes()
    for file in (ROOT/"themes").glob("*/*"):
        assert file.read_bytes() == (data/file.relative_to(ROOT)).read_bytes()
