"""Build the public demo as plain files that run entirely in the visitor's browser.

There is no server, so nothing falls asleep. Python itself runs in the browser with Pyodide,
using the same simulator, agent and pages as the normal program, with invented trains only.

    python scripts/build_web_demo.py [--out site] [--pyodide FOLDER_OR_URL]
"""
import argparse
import re
import shutil
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYODIDE = "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/"
BANNER = '<p id="sample">Demo with invented trains. <a href="https://github.com/saiadithya-k/rail-copilot" target="_blank" rel="noopener">See the full project</a></p>'


def build(out: Path, pyodide: str = PYODIDE):
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    demo, static = ROOT / "web_demo", ROOT / "src/railcopilot/web/static"
    shutil.copytree(static, out / "static", ignore=shutil.ignore_patterns("*.html"))
    for page, name in (("index", "simulator"), ("monitor", "monitor"), ("live", "live")):
        text = (static / f"{page}.html").read_text(encoding="utf-8").replace('"/static/', '"static/')
        text = re.sub(r'<body(?: class="(\w+)")?>', lambda m: f'<body class="{m[1] or ""} is-sample">\n{BANNER}\n<script src="page.js"></script>', text, count=1)
        (out / f"{name}.html").write_text(text, encoding="utf-8")
    for name in ("index.html", "page.js"):
        shutil.copy(demo / name, out / name)
    worker = (demo / "worker.js").read_text(encoding="utf-8").replace("./PYODIDE/", pyodide).replace("PYODIDE_INDEX", pyodide)
    (out / "worker.js").write_text(worker, encoding="utf-8")
    (out / ".nojekyll").write_text("")
    # Only what the demo needs, listed by name, so the real timetable can never slip in.
    files = [p for p in (ROOT / "src/railcopilot").rglob("*.py")] + sorted((ROOT / "data/sample").iterdir())
    files += [ROOT / "data/rules.json", ROOT / "models/tamilnadu_agent.npz", ROOT / "results/south_summary.csv", ROOT / "results/south_coverage.json"]
    with zipfile.ZipFile(out / "app.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for p in files:
            z.write(p, p.relative_to(ROOT))
        z.write(demo / "shim.py", "shim.py")
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=ROOT / "site")
    ap.add_argument("--pyodide", default=PYODIDE)
    a = ap.parse_args()
    size = sum(p.stat().st_size for p in build(a.out, a.pyodide).rglob("*") if p.is_file())
    print(f"{a.out}: {size / 1e6:.1f} MB, plus Python from {a.pyodide}")
