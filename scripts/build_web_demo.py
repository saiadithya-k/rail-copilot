"""Build the public demo as plain files that run entirely in the visitor's browser.

There is no server, so nothing falls asleep. Python itself runs in the browser with Pyodide,
using the same simulator, agent and pages as the normal program.

    python scripts/build_web_demo.py [--out site] [--pyodide FOLDER_OR_URL]
"""
import argparse
import hashlib
import re
import shutil
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYODIDE = "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/"
NOTE = {"sample": "Demo with invented trains.", "south": "Study tool. Real timetable, simulated delays."}
LINK = ' <a href="https://github.com/saiadithya-k/rail-copilot" target="_blank" rel="noopener">Code and results</a></p>'


def build(site: Path, pyodide: str = PYODIDE, region: str = "sample"):
    """Everything but index.html goes in a folder named after its content, so browsers never mix old and new files."""
    shutil.rmtree(site, ignore_errors=True)
    out = site / "new"
    out.mkdir(parents=True)
    sample = region == "sample"
    demo, static = ROOT / "web_demo", ROOT / "src/railcopilot/web/static"
    shutil.copytree(static, out / "static", ignore=shutil.ignore_patterns("*.html"))
    for page, name in (("index", "simulator"), ("monitor", "monitor"), ("live", "live"), ("agents", "agents"), ("story", "story")):
        text = (static / f"{page}.html").read_text(encoding="utf-8").replace('"/static/', '"static/')
        text = re.sub(r'<body(?: class="([\w ]+)")?>', lambda m: f'<body class="{m[1] or ""}{" is-sample" if sample else ""} on-web">\n<p id="sample">{NOTE[region] if sample or name != "live" else "Study tool. Real 2026 timetable."}{LINK}\n<script src="page.js"></script>', text, count=1)
        (out / f"{name}.html").write_text(text, encoding="utf-8")
    shutil.copy(demo / "page.js", out / "page.js")
    worker = (demo / "worker.js").read_text(encoding="utf-8").replace("./PYODIDE/", pyodide).replace("PYODIDE_INDEX", pyodide).replace('"REGION"', f'"{region}"')
    (out / "worker.js").write_text(worker, encoding="utf-8")
    (site / ".nojekyll").write_text("")
    # Only what the demo needs, listed by name, so keys and private files can never slip in.
    files = [p for p in (ROOT / "src/railcopilot").rglob("*.py")] + sorted((ROOT / "data" / region).iterdir())
    files += [ROOT / "data/rules.json", ROOT / "models/south_agent.npz", ROOT / "models/south_team.npz", ROOT / "results/south_summary.csv", ROOT / "results/south_coverage.json", ROOT / "results/story.json", ROOT / "results/headline.json"]
    with zipfile.ZipFile(out / "app.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for p in files:
            add(z, p, p.relative_to(ROOT))
        add(z, demo / "shim.py", "shim.py")
    mark = hashlib.sha256()
    for p in sorted(p for p in out.rglob("*") if p.is_file()):
        mark.update(p.read_bytes())
    name = "v" + mark.hexdigest()[:10]
    out.rename(site / name)
    index = (demo / "index.html").read_text(encoding="utf-8").replace("FILES/", name + "/").replace("KIND", "with invented trains" if sample else "with the public timetable")
    (site / "index.html").write_text(index, encoding="utf-8")
    return site


def add(z, path, name):
    z.writestr(zipfile.ZipInfo(str(name)), path.read_bytes(), zipfile.ZIP_DEFLATED)      # no dates, so the same files give the same name


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=ROOT / "site")
    ap.add_argument("--pyodide", default=PYODIDE)
    ap.add_argument("--region", default="south", choices=("sample", "south"))
    a = ap.parse_args()
    size = sum(p.stat().st_size for p in build(a.out, a.pyodide, a.region).rglob("*") if p.is_file())
    print(f"{a.out}: {size / 1e6:.1f} MB, plus Python from {a.pyodide}")
