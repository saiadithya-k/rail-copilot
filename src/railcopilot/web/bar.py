"""The bar at the top of every page: where you are, where you can go, and what is real."""
import re

PAGES = (("story", "/story", "Demo"), ("index", "/", "Simulator"), ("live", "/live", "Live map"), ("monitor", "/monitor", "Monitor"), ("agents", "/agents", "Agents"))
CODE = "https://github.com/saiadithya-k/rail-copilot"


def with_bar(text: str, page: str, sample: bool = False, extra: str = "") -> str:
    """Add the bar to one page. `extra` goes in right after it: the website puts its script there."""
    links = "".join(f'<a href="{link}"{" aria-current=page" if name == page else ""}>{label}</a>' for name, link, label in PAGES)
    note = "Demo with invented trains" if sample else "Study tool: real timetable, live clock" if page == "live" else "Study tool: real timetable, simulated delays"
    bar = (f'<div id="topbar"><a class="brand" href="/">Rail co-pilot</a><nav aria-label="Pages">{links}</nav>'
           f'<p id="sample">{note}<a href="{CODE}" target="_blank" rel="noopener">Code</a></p></div>')
    return re.sub(r'<body(?: class="([\w ]+)")?>', lambda m: f'<body class="{m[1] or ""}{" is-sample" if sample else ""}">\n{bar}{extra}', text, count=1)
