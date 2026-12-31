"""Draw every new chart from the saved result tables: the headline, the changed assumptions, the stress tests and the ablation."""
import json
import tempfile
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib import font_manager

ROOT = Path(__file__).resolve().parents[1]
RESULTS, IMAGES = ROOT / "results", ROOT / "docs" / "images"
DARK, INK, SOFT, GREY, LAMP, BLUE = "#0b1020", "#ffffff", "#b4bfdc", "#8390b3", "#ffb52e", "#2fd6c0"
SHOW = {"Index rule": ("Best tuned simple rule", GREY, "o"), "Points card": ("Points card, 3 lines", BLUE, "s"), "Neural agent": ("Learned agent", LAMP, "D")}


def use_font():
    """The same typeface as the pages, when fontTools can unpack it."""
    try:
        from fontTools.ttLib import TTFont
        from fontTools.varLib.instancer import instantiateVariableFont
        for weight, width in ((400, 100), (700, 85)):
            f = TTFont(ROOT / "src/railcopilot/web/static/anek-tamil-latin-standard-normal.woff2")
            instantiateVariableFont(f, {"wght": weight, "wdth": width}, inplace=True)
            f.flavor = None
            for n in f["name"].names:
                if n.nameID in (1, 16):
                    n.string = f"Anek{weight}"
            path = Path(tempfile.gettempdir()) / f"anek{weight}.ttf"
            f.save(path)
            font_manager.fontManager.addfont(path)
        plt.rcParams["font.family"] = ["Anek400", "DejaVu Sans"]
        return "Anek700"
    except Exception:
        return "DejaVu Sans"


def canvas(title, note, height, left, top=1.55):
    fig, ax = plt.subplots(figsize=(12, height), facecolor=DARK)
    ax.set_facecolor(DARK)
    fig.subplots_adjust(left=left, right=.93, top=1 - top / height, bottom=.75 / height)
    fig.text(.045, 1 - .72 / height, title, fontsize=27, color=INK, family=BOLD, weight="bold" if BOLD.startswith("Dej") else "normal")
    fig.text(.045, 1 - 1.12 / height, note, fontsize=14.5, color=SOFT)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.tick_params(length=0, colors=INK, labelsize=15)
    return fig, ax


def headline():
    """Side by side: delays fitted to real trains, and the lighter delays we first guessed."""
    real = pd.read_csv(RESULTS / "measured_summary.csv")
    days = json.loads((RESULTS / "headline.json").read_text())
    base = next(r["delay"] for r in days["rows"] if r["name"].startswith("Importance"))
    first = {"Index rule": "Best tuned simple rule", "Points card": "Points card (3 lines)", "Neural agent": "Learned agent"}
    light = {m: 100 * (next(r["delay"] for r in days["rows"] if r["name"] == n) / base - 1) for m, n in first.items()}
    real = real[real.case == real.case.iloc[0]].set_index("method").change_pct
    fig, axes = plt.subplots(1, 2, figsize=(12, 6), facecolor=DARK, sharey=True)
    fig.subplots_adjust(left=.235, right=.97, top=.63, bottom=.05, wspace=.1)
    fig.text(.045, .895, "The later the trains, the harder it gets", fontsize=29, color=INK, family=BOLD)
    fig.text(.045, .83, "Change in weighted delay against the usual rule. Left of the line is better.", fontsize=15, color=SOFT)
    for ax, title, note, v in ((axes[0], "Delays like real trains", f"{days['real']['days']} unseen days, matched to 196 trains", real), (axes[1], "Our first guess: light delays", f"{days['days']} unseen days", light)):
        ax.set_facecolor(DARK)
        ax.set_title(title, loc="left", fontsize=20, color=INK, family=BOLD, pad=31)
        ax.text(0, 1.035, note, transform=ax.transAxes, fontsize=13.5, color=SOFT)
        for i, (m, (label, colour, _)) in enumerate(reversed(SHOW.items())):
            ax.barh(i, v[m], color=colour, height=.58)
            ax.text(v[m] + (1 if v[m] > 0 else -1) * .7, i + .02, f"{v[m]:+.1f}%".replace("-", "−"), va="center", ha="left" if v[m] > 0 else "right", fontsize=21, color=colour, family=BOLD)
        ax.axvline(0, color=INK, lw=1.4)
        ax.set_xlim(-31, 17); ax.set_xticks([]); ax.set_ylim(2.5, -.5)
        ax.set_yticks(range(3), [x[0] for x in reversed(SHOW.values())], fontsize=16, color=INK); ax.tick_params(length=0)
        for x in ax.spines.values():
            x.set_visible(False)
    fig.savefig(IMAGES / "results.png", dpi=150, facecolor=DARK); plt.close(fig)


def dots(name, title, note, picture):
    s = pd.read_csv(RESULTS / f"{name}_summary.csv")
    s = s[s.method.isin(SHOW)]
    cases = list(dict.fromkeys(s.case))
    fig, ax = canvas(title, note, 3.0 + .56 * len(cases), .31, 1.85)
    for i, c in enumerate(cases):
        for j, (m, (label, colour, mark)) in enumerate(SHOW.items()):
            r = s[(s.case == c) & (s.method == m)]
            if r.empty or pd.isna(r.change_pct.iloc[0]):
                continue
            r, y = r.iloc[0], i + (j - 1) * .24
            ax.plot([r.low, r.high], [y, y], color=colour, lw=2, alpha=.8)
            ax.plot(r.change_pct, y, mark, color=colour, ms=8.5, mec=DARK, mew=1.2, label=label if i == 0 else None)
        if i:
            ax.axhline(i - .5, color="#1c2440", lw=1)
    ax.axvline(0, color=SOFT, lw=1.2)
    ax.set_yticks(range(len(cases)), cases); ax.invert_yaxis()
    ax.tick_params(axis="x", colors=SOFT, labelsize=13); ax.xaxis.set_major_formatter(lambda v, _: f"{v:+.0f}%".replace("-", "−") if v else "0")
    ax.set_xlabel("Weighted delay against the old rule (importance, may wait a little). Left is better.", color=SOFT, fontsize=13.5)
    leg = ax.legend(ncols=3, loc="lower right", bbox_to_anchor=(1.02, 1.0), frameon=False, fontsize=14, handletextpad=.3)
    for t in leg.get_texts():
        t.set_color(INK)
    fig.savefig(IMAGES / picture, dpi=150, facecolor=DARK); plt.close(fig)


def ablation():
    s = pd.read_csv(RESULTS / "ablation_summary.csv").set_index("method")
    rows = [("Learned agent", "Neural agent", LAMP), ("without lateness", "Agent without lateness", GREY), ("without track time", "Agent without track time", GREY), ("without importance", "Agent without importance", GREY),
            ("without station congestion", "Agent without congestion", GREY), ("Points card, 3 lines", "Points card", BLUE), ("without lateness", "Card without lateness", GREY),
            ("without importance and track time", "Card without importance and track time", GREY), ("without the waiting penalty", "Card without the waiting penalty", GREY)]
    fig, ax = canvas("Lateness and track time do most of the work", "One kind of information removed at a time. Seven unseen simulated days. Longer bars mean a larger cut in delay.", 6.9, .33)
    for i, (label, m, colour) in enumerate(rows):
        r = s.loc[m]
        ax.barh(i, -r.change_pct, color=colour, height=.6)
        ax.plot([-r.low, -r.high], [i, i], color=INK, lw=1.4)
        ax.text(max(-r.low, 0) + .5, i + .02, f"{-r.change_pct:.1f}%", va="center", fontsize=16, color=INK, family=BOLD)
    ax.set_yticks(range(len(rows)), [r[0] for r in rows]); ax.invert_yaxis(); ax.set_xticks([]); ax.set_xlim(0, 34)
    fig.savefig(IMAGES / "ablation.png", dpi=150, facecolor=DARK); plt.close(fig)


BOLD = use_font()
if __name__ == "__main__":
    headline()
    ablation()
    for name, title, note, picture in (("assumptions", "Does the result survive if our guesses are wrong?", "Each row changes one assumption about the railway. Lines: 95% intervals.", "assumptions.png"),
                                       ("stress", "Wrong delay data is what breaks it", "Heavy demand, failed tracks, wrong and missing delay data. Lines: 95% intervals.", "stress.png")):
        if (RESULTS / f"{name}_summary.csv").exists():
            dots(name, title, note, picture)
