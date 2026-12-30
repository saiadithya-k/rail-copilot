"""Draw the control chart for the daily plan."""
from pathlib import Path

import pandas as pd

from railcopilot.chart import draw
from railcopilot.section import Section
from railcopilot.timetable import find_conflicts

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "processed"

if __name__ == "__main__":
    section = Section.load(DATA / "section.json")
    daily = pd.read_csv(DATA / "timetable_daily.csv", dtype={"train": str})
    kinds = find_conflicts(daily).kind.value_counts()
    out = ROOT / "results" / "day1_control_chart.png"
    draw(section, daily,
         "Orai to Jhansi: the public timetable is not yet a workable single-line plan",
         f"{daily.train.nunique()} assumed daily passenger trains, 2016 timetable. Trains share a block "
         f"{kinds.sum()} times ({kinds.get('head-on', 0)} head-on, {kinds.get('following', 0)} following).",
         out)
    print(f"saved {out}")
