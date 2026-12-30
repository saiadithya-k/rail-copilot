"""Version 1 screen, one line only. Start: python -m streamlit run app_orai_jhansi.py"""
from dataclasses import replace

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from railcopilot.copilot import MARGIN, recommend
from railcopilot.delay import MODEL as DELAY_MODEL, DelayPredictor
from railcopilot.explain import CLASS_NAME, Rules, clock, explain
from railcopilot.policies import forecast, priority, roll
from railcopilot.rl import MODEL as RL_MODEL, RLPolicy
from railcopilot.scenario import Fog, make_day
from railcopilot.sim import Sim

st.set_page_config(page_title="Orai to Jhansi", page_icon="🚆", layout="wide")
st.html("<style>[data-testid=stMainBlockContainer]{padding-top:3.5rem}</style>")
BLUE, ORANGE, GREY, LINE = "#257de0", "#f47230", "#8a8a8a", "#c9c9c9"
COLOUR = {True: BLUE, False: ORANGE}


@st.cache_resource
def tools():
    return (RLPolicy() if RL_MODEL.exists() else None,
            DelayPredictor() if DELAY_MODEL.exists() else None, Rules())


agent, predictor, rules = tools()


def new_day(seed, fog, traffic):
    sim = Sim(make_day(seed, fog, traffic))
    st.session_state.update(sim=sim, decision=sim.next_decision(), settings=(seed, fog, traffic), history=[])
    st.session_state.pop("explained", None)


def play(choice, who):
    s = st.session_state
    d, train = s.decision, s.sim.day.trains[s.decision.options[choice]]
    s.history.append({"time": clock(s.sim.t), "train": train.id,
                      "action": "sent" if d.ready[choice] else "waited for", "decided by": who})
    s.sim.apply(d, choice)
    s.decision = s.sim.next_decision()
    s.pop("explained", None)


def skip(minutes):
    s = st.session_state
    until = s.sim.t + minutes
    while s.decision is not None and s.sim.t < until:
        play(recommend(s.sim, s.decision, agent)["choice"], "co-pilot (skipped ahead)")


# ---------- side panel ----------
with st.sidebar:
    st.header("Simulated day")
    seed = st.number_input("Day number", 0, 999, 9)
    fog = st.selectbox("Fog", ["none", "light", "dense"], 2,
                       format_func={"none": "No fog", "light": "Light (75 km/h)", "dense": "Dense (60 km/h)"}.get)
    traffic = st.selectbox("Freight traffic", ["normal", "heavy"], 1,
                           format_func={"normal": "Normal (4 trains)", "heavy": "Heavy (12 trains)"}.get)
    if "sim" not in st.session_state or st.button("Start this day", type="primary", width="stretch"):
        new_day(int(seed), fog, traffic)
    st.divider()
    use_llm = st.toggle("Explain with an LLM", False, help="Needs a .env file. Every LLM text is checked before you see it.")
    st.caption("Study tool. Passenger times: public 2016 timetable. Freight, delays and fog are simulated.")

s = st.session_state
sim, d = s.sim, s.decision
trains, stations = sim.day.trains, sim.day.section.stations
names = [x.name.title() for x in stations]

st.title("Rail co-pilot: Orai to Jhansi")
weather = sim.day.fog
fog_text = "No fog" if weather.level == "none" else (
    f"{weather.level.title()} fog {clock(weather.start)} to {clock(weather.end)}, "
    f"{names[weather.first_block]} to {names[weather.last_block + 1]}")
a, b, c, e = st.columns(4)
a.metric("Time", clock(sim.t))
b.metric("Trains on the line", len(sim.on_line))
c.metric("Trains finished", f"{sum(x is not None for x in sim.exit)} of {len(trains)}")
e.metric("Weighted late minutes", f"{sim.cost():,}", help="Each late minute counts 1 (freight) to 5 (premium).")
st.caption(fog_text)


# ---------- live map ----------
def live_map():
    fig = go.Figure()
    lon, lat = [x.lon for x in stations], [x.lat for x in stations]
    fig.add_scatter(x=lon, y=lat, mode="lines", line=dict(color=LINE, width=5), hoverinfo="skip", showlegend=False)
    if weather.level != "none" and weather.start <= sim.t < weather.end:
        i, j = weather.first_block, weather.last_block + 2
        fig.add_scatter(x=lon[i:j], y=lat[i:j], mode="lines", line=dict(color="rgba(130,130,130,.35)", width=24),
                        name="Fog now", hoverinfo="skip")
    fig.add_scatter(x=lon, y=lat, mode="markers+text", marker=dict(size=9, color="white", line=dict(color=GREY, width=2)),
                    text=names, textposition=["top left" if n == "Garhmau" else "bottom right" for n in names], textfont=dict(color=GREY, size=11), showlegend=False,
                    hovertext=[f"{n}: {sim.used[i]} of {x.lines} lines used" if sim.is_inner(i) else n
                               for i, (n, x) in enumerate(zip(names, stations))], hoverinfo="text")
    for dn, label in ((True, f"To {names[-1]}"), (False, f"To {names[0]}")):
        xs, ys, ids, tips = [], [], [], []
        stack = {}
        for k in sim.active:
            t = trains[k]
            if t.dn != dn:
                continue
            i, share = sim.pos[k], 0.0
            if sim.status[k] == sim.RUN:
                start = next(e["enter"] for e in reversed(sim.log) if e["train"] == t.id)
                share = min(0.92, max(0.08, (sim.t - start) / max(1, sim.expect[k] - start)))
            p, q = stations[t.path[i]], stations[t.path[min(i + 1, sim.last)]]
            key = (t.path[i], share == 0)
            stack[key] = stack.get(key, 0) + (share == 0)
            shift = (0.022 if dn else -0.03) + (0.022 if dn else -0.022) * max(0, stack[key] - 1)
            xs.append(p.lon + (q.lon - p.lon) * share)
            ys.append(p.lat + (q.lat - p.lat) * share + shift)
            ids.append(t.id)
            tips.append(f"{t.id} {t.name}<br>{CLASS_NAME[t.cls]}, expected {sim.lateness(k)} min late")
        fig.add_scatter(x=xs, y=ys, mode="markers+text", name=label, text=ids, hovertext=tips, hoverinfo="text",
                        textposition="top left" if dn else "bottom right", textfont=dict(size=11),
                        marker=dict(size=13, color=COLOUR[dn], symbol="triangle-left" if dn else "triangle-right"))
    fig.update_xaxes(visible=False, range=[min(lon) - .08, max(lon) + .1])
    fig.update_yaxes(visible=False, range=[min(lat) - .12, max(lat) + .12])
    fig.update_layout(height=460, margin=dict(l=0, r=0, t=0, b=0), legend=dict(orientation="h", y=1.05),
                      plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)")
    return fig


def control_chart(plan):
    """Solid = what happened. Dotted = the co-pilot's expected plan."""
    fig = go.Figure()
    km = [x.km for x in stations]
    shown, direction = set(), {t.id: t.dn for t in trains}
    for log, dash, now in ((sim.log, "solid", True), (plan, "dot", False)):
        paths = {}
        for r in log:
            p = paths.setdefault(r["train"], [])
            x0, y0, x1, y1 = r["enter"], km[r["from"]], r["leave"], km[r["to"]]
            if now and x1 > sim.t:                 # still running: draw only up to this minute
                share = min(0.95, (sim.t - x0) / max(1, x1 - x0))
                x1, y1 = sim.t, y0 + (y1 - y0) * share
            p += [(x0, y0), (x1, y1)]
        for id, pts in paths.items():
            if pts[-1][0] < sim.t - 180:
                continue
            dn = direction[id]
            fig.add_scatter(x=[p[0] for p in pts], y=[p[1] for p in pts], mode="lines", hovertext=id, hoverinfo="text",
                            line=dict(color=COLOUR[dn], width=2, dash=dash), legendgroup=str(dn),
                            name=f"To {names[-1] if dn else names[0]}", showlegend=now and dn not in shown)
            if now:
                shown.add(dn)
    fig.add_vline(x=sim.t, line=dict(color=GREY, width=1))
    ticks = list(range((sim.t - 180) // 30 * 30, sim.t + 151, 30))
    fig.update_xaxes(range=[sim.t - 180, sim.t + 120], tickvals=ticks, ticktext=[clock(t) for t in ticks], gridcolor="rgba(130,130,130,.2)")
    fig.update_yaxes(tickvals=km, ticktext=names, autorange="reversed", gridcolor="rgba(130,130,130,.2)")
    fig.update_layout(height=460, margin=dict(l=0, r=0, t=0, b=0), legend=dict(orientation="h", y=1.08),
                      plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)")
    return fig


left, right = st.columns([3, 2], gap="large")
with left:
    tab_map, tab_chart = st.tabs(["Live map", "Control chart"])
    tab_map.plotly_chart(live_map(), width="stretch", key="map")

if d is None:
    right.success("The day is finished.")
    tab_chart.plotly_chart(control_chart([]), width="stretch", key="chart")
    st.dataframe(pd.DataFrame(s.history), width="stretch", hide_index=True)
    st.stop()

advice = recommend(sim, d, agent)
trial = forecast(sim)
trial.apply(d, advice["choice"])
trial.keep_log = True
trial.log = [r for r in sim.log if trains[d.options[0]].id == "never"]
roll(trial, priority, sim.t + 120)
tab_chart.plotly_chart(control_chart(trial.log), width="stretch", key="chart")

# ---------- recommendation ----------
with right:
    pick = trains[d.options[advice["choice"]]]
    verb = "Send" if d.ready[advice["choice"]] else "Wait for"
    st.subheader(f"{verb} {pick.id} first")
    st.caption(f"Track in question: {names[d.block]} to {names[d.block + 1]}")
    yes, later = st.columns(2)
    yes.button("Accept", type="primary", width="stretch", on_click=play, args=(advice["choice"], "co-pilot, accepted"))
    later.button("Skip 1 hour", width="stretch", on_click=skip, args=(60,))
    if advice["override"]:
        st.info(f"The co-pilot disagrees with the normal priority rule. Expected gain: {advice['gain']} weighted late minutes.")
    elif advice["proposal"] == advice["rule"]:
        st.caption("The RL agent agrees with the normal priority rule.")
    else:
        st.caption(f"The RL agent suggested {trains[d.options[advice['proposal']]].id}, but the simulated gain was "
                   f"{advice['gain']}. Below {MARGIN}, the co-pilot keeps the normal priority rule.")
    key = (sim.t, d, use_llm)
    if s.get("explained", (None,))[0] != key:
        with st.spinner("Writing the explanation"):
            s.explained = (key, explain(advice["facts"], rules, use_llm))
    note = s.explained[1]
    st.write(note.text)
    st.caption("Text: " + ("written by the LLM, passed the fact check" if note.source != "template" else "fixed template"))
    if note.problems:
        st.warning("The LLM text was not used: " + "; ".join(note.problems))
    with st.expander("Rules used"):
        for r in note.rules:
            st.markdown(f"**{r['id']}: {r['title']}.** {r['text']}  \n_{r['source']}_" + (f" [Link]({r['url']})" if r["url"] else ""))
    st.dataframe(pd.DataFrame([{
        "Option": ("Send " if r["goes_now"] else "Wait for ") + r["train"], "Type": CLASS_NAME[trains[r["k"]].cls],
        "Late": f'{r["late"][r["train"]]} min', "Added cost": r["added_cost"]}
        for r in advice["table"]]), hide_index=True, width="stretch")
    st.caption("Late: this train at the end of the section. Added cost: extra weighted late minutes for all trains.")
    other = st.selectbox("Or choose yourself", range(len(d.options)), advice["choice"],
                         format_func=lambda i: ("Send " if d.ready[i] else "Wait for ") + trains[d.options[i]].id)
    st.button("Use my choice", width="stretch", on_click=play, args=(other, "controller"))

# ---------- forecast and what-if ----------
low, high = st.columns([3, 2], gap="large")
with low:
    st.subheader("Delay forecast")
    guess = predictor(sim) if predictor else {}
    rows = [{"Train": trains[k].id, "Type": CLASS_NAME[trains[k].cls],
             "Going to": names[-1] if trains[k].dn else names[0], "Clear road": sim.lateness(k),
             "Forecast": round(guess.get(k, sim.lateness(k)))} for k in sim.active]
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    st.caption("Minutes late at the end of the section. The forecast also counts likely waiting for other trains. It was trained on simulated days.")

with high:
    st.subheader("What if?")
    level = st.selectbox("Fog on the whole line for the next 3 hours", ["no change", "none", "light", "dense"])
    movable = [k for k in sim.active if sim.status[k] == sim.WAIT]
    who = st.selectbox("Hold a train at its station", [None, *movable],
                       format_func=lambda k: "nobody" if k is None else f"{trains[k].id} ({CLASS_NAME[trains[k].cls]})")
    minutes = st.slider("Hold for (minutes)", 0, 60, 20, 5, disabled=who is None)

    def outcome(change):
        w = forecast(sim)
        if change:
            if level != "no change":
                w.day = replace(w.day, fog=Fog(level, sim.t, sim.t + 180, 0, sim.last - 1))
            if who is not None:
                w.ready[who] = sim.t + minutes
        choice = w.next_decision()
        while choice is not None and w.t < sim.t + 180:
            w.apply(choice, priority(w, choice))
            choice = w.next_decision()
        return w.cost()

    now, then = outcome(False), outcome(True)
    st.metric("Expected weighted late minutes", f"{then:,}", f"{then - now:+,} compared with now", delta_color="inverse")
    st.caption("Runs 3 hours ahead in a copy, using the priority rule. The live day does not change.")

with st.expander("Decision history"):
    st.dataframe(pd.DataFrame(s.history[::-1]), hide_index=True, width="stretch")
