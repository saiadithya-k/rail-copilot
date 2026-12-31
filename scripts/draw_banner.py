"""Draw the moving banner of the README: the real network in the colours of its four zones, with trains running on it.

GitHub shows an SVG picture with its animation, so no video is needed. The typefaces are cut down to keep the file small.
"""
import base64
import io
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

from railcopilot.net.world import world
from railcopilot.net.zones import zone_of

ROOT = Path(__file__).resolve().parents[1]
FONTS = ROOT / "src/railcopilot/web/static"
COLOUR = ["#ffb52e", "#b48cff", "#2fd6c0", "#ff7eb0"]          # Southern, South Western, South Central, South Coast
RUNS = [("MAS", "TVC", 26), ("MAS", "BZA", 17), ("SC", "SBC", 24), ("SBC", "MAS", 14), ("VSKP", "BZA", 15), ("UBL", "SBC", 18), ("ERS", "MAS", 25), ("MDU", "MAS", 20), ("SC", "BZA", 16), ("SBC", "ERS", 22), ("BZA", "MAS", 19), ("TVC", "ERS", 12), ("GTL", "SC", 17), ("MAQ", "ERS", 19)]
CITIES = {"MAS": ("Chennai", "r"), "SBC": ("Bengaluru", "l"), "SC": ("Secunderabad", "l"), "BZA": ("Vijayawada", "r"), "TVC": ("Thiruvananthapuram", "r"), "VSKP": ("Visakhapatnam", "b"), "MDU": ("Madurai", "r"), "UBL": ("Hubballi", "l"), "ERS": ("Kochi", "l")}
BOARDS = [("tamil", "சென்னை", "Chennai"), ("kannada", "ಬೆಂಗಳೂರು", "Bengaluru"), ("telugu", "విజయవాడ", "Vijayawada"), ("malayalam", "എറണാകുളം", "Ernakulam")]


def font(file, text, name):
    f = TTFont(FONTS / file)
    if name != "anek":
        instantiateVariableFont(f, {"wght": 700, "wdth": 88}, inplace=True)
    o = subset.Options()
    o.flavor, o.layout_features = "woff2", ["*"]
    s = subset.Subsetter(o)
    s.populate(text=text) if name == "anek" else s.populate(unicodes=list(f.getBestCmap()))
    s.subset(f)
    f.flavor = "woff2"
    out = io.BytesIO()
    f.save(out)
    return f"@font-face{{font-family:{name};src:url(data:font/woff2;base64,{base64.b64encode(out.getvalue()).decode()});font-weight:100 800;font-stretch:75% 125%}}"


def draw():
    w = world()
    zone = zone_of()
    at = lambda i: ((w.xy[i][0] - 73.6) * 53 + 632, (19.7 - w.xy[i][1]) * 54 + 14)
    path = lambda pts: "M" + "L".join(f"{x:.0f} {y:.0f}" for x, y in pts)
    lines = {}
    for (a, b) in w.link:
        if a < b:
            wide = w.link[a, b][2] not in w.single
            lines.setdefault((zone[a], wide), []).append(path([at(a), at(b)]))
    tracks = "".join(f'<path d="{"".join(p)}" stroke="{COLOUR[c]}" stroke-width="{2.6 if wide else 1.5}" opacity="{.85 if wide else .5}"/>' for (c, wide), p in sorted(lines.items()))
    trains = ""
    for n, (a, b, s) in enumerate(RUNS):
        way = path([at(i) for i in w.route(w.code[a], w.code[b])])
        trains += f'<g><circle r="7" fill="#fff" opacity=".22"/><circle r="3.6" fill="#fff"/><animateMotion dur="{s}s" begin="-{n * 2.3:.1f}s" repeatCount="indefinite" path="{way}" keyPoints="0;1;0" keyTimes="0;.5;1" calcMode="linear"/></g>'
    names = ""
    for c, (label, side) in CITIES.items():
        x, y = at(w.code[c])
        dx, dy, anchor = {"r": (11, 5, "start"), "l": (-11, 5, "end"), "b": (0, 24, "middle")}[side]
        names += f'<circle cx="{x:.0f}" cy="{y:.0f}" r="4.6" fill="#0b1020" stroke="#fff" stroke-width="2.2"/><text x="{x + dx:.0f}" y="{y + dy:.0f}" text-anchor="{anchor}" class="c">{label}</text>'
    say = ["Rail co-pilot", "When two trains want the same track,", "who goes first? An AI agent learned to", "choose, on 4,337 real train services."]
    boards, x = "", 62
    for script, local, label in BOARDS:
        wide = 128
        boards += f'<g transform="translate({x} 474)"><rect x="-4" y="-4" width="{wide + 8}" height="66" rx="6" fill="#ffcf0d"/><rect width="{wide}" height="58" rx="3" fill="#ffcf0d" stroke="#14171a" stroke-width="3"/>'
        boards += f'<text x="{wide / 2}" y="28" class="b" style="font-family:{script};font-size:18px">{local}</text><text x="{wide / 2}" y="47" class="b">{label}</text></g>'
        x += wide + 20
    keys = "".join(f'<circle cx="{66 + i * 142}" cy="414" r="6" fill="{c}"/><text x="{79 + i * 142}" y="420" class="k">{n}</text>' for i, (c, n) in enumerate(zip(COLOUR, ("Southern", "South Western", "South Central", "South Coast"))))
    text = "".join(say) + "".join(v[0] for v in CITIES.values()) + "".join(b[2] for b in BOARDS) + "Southern Western Central Coast"
    css = font("anek-tamil-latin-standard-normal.woff2", text, "anek") + "".join(font(f"anek-{s}-{s}-standard-normal.woff2", t, s) for s, t, _ in BOARDS)
    css += "text{font-family:anek,system-ui,sans-serif;fill:#fff}.h{font-size:134px;font-weight:750;font-stretch:78%;fill:#ffb52e}"
    css += ".p{font-size:29px;font-weight:450;fill:#e8ecf8}.c{font-size:16.5px;font-weight:650;paint-order:stroke;stroke:#0b1020;stroke-width:5px}.b{font-size:15px;font-weight:700;font-stretch:88%;fill:#14171a;text-anchor:middle}.k{font-size:17px;font-weight:500;fill:#c9d2ea}"
    body = f'<text x="56" y="172" class="h">{say[0]}</text>' + "".join(f'<text x="60" y="{246 + i * 41}" class="p">{t}</text>' for i, t in enumerate(say[1:]))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 700" role="img" aria-label="Rail co-pilot. When two trains want the same track, who goes first? An AI agent learned to choose, on 4,337 real train services.">'
            f'<style>{css}</style><rect width="1280" height="700" rx="14" fill="#0b1020"/><g fill="none" stroke-linecap="round">{tracks}</g>{trains}{names}{body}{keys}{boards}</svg>')


if __name__ == "__main__":
    svg = draw()
    (ROOT / "docs/images/banner.svg").write_text(svg, encoding="utf-8")
    print(len(svg) // 1024, "KB")
