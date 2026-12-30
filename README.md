<p align="center"><img src="docs/images/banner.png" alt="Rail co-pilot, South India. When two trains want the same track, who goes first? An agent that learned to choose, on 4,337 real train services." width="100%"></p>

<div align="center">

![less delay: 21.8%](https://img.shields.io/badge/less_delay-21.8%25-ffb52e?style=for-the-badge&labelColor=0d1216)
![trains: 4,337 a week](https://img.shields.io/badge/trains-4%2C337_a_week-4fb0f5?style=for-the-badge&labelColor=0d1216)
![agents: 1 master, 4 zones](https://img.shields.io/badge/agents-1_master_%2B_4_zones-b9a5f0?style=for-the-badge&labelColor=0d1216)
![safety violations: 0](https://img.shields.io/badge/safety_violations-0-2e9e5b?style=for-the-badge&labelColor=0d1216)
![tests: 125 passing](https://img.shields.io/badge/tests-125_passing-2e9e5b?style=for-the-badge&labelColor=0d1216)

### [Open the live demo](https://saiadithya-k.github.io/rail-copilot/) &nbsp;|&nbsp; [Meet the agent team](https://saiadithya-k.github.io/rail-copilot/#/agents)

**[See it](#see-it)** &nbsp;|&nbsp; **[Agent team](#the-agent-team)** &nbsp;|&nbsp; **[Results](#results)** &nbsp;|&nbsp; **[How it works](#how-it-works)** &nbsp;|&nbsp; **[Technology](#technology)** &nbsp;|&nbsp; **[Run it](#run-it)** &nbsp;|&nbsp; **[Limits](#limits)**

</div>

Railway controllers decide, many times an hour, which train gets a track first. One poor choice spreads delay down the line.
This project rebuilds the railway of **Tamil Nadu, Kerala, Karnataka, Andhra Pradesh and Telangana** in a simulator and trains agents to make those
choices. A master agent and four zone agents plan the next hour on the real clock, and a person decides the doubtful cases.

> [!IMPORTANT]
> This is a study tool. It is not connected to Indian Railways. Trains, stations and times come from public 2026 timetable copies.
> **Delays, freight and weather in the tests are simulated**, so every result below is a result in simulation.

## See it

The [live demo](https://saiadithya-k.github.io/rail-copilot/) has all four pages and all 4,337 trains, and runs entirely in your browser. The first visit downloads about 12 MB.
Explanations written by a language model and real delays need the version on your own computer.

![A tour of the simulator, the monitor and the live page](docs/images/tour.gif)

| Page | Who it is for | What it does |
|---|---|---|
| **Simulator** `/` | The controller | Runs a whole day. The clock stops when a choice in your area matters. You see each option's cost and the reason, then decide. Includes what-if tests, a train search and a control chart |
| **Monitor** `/monitor` | The supervisor | Ranks what needs attention, compares states and train types, shows trouble spots and whether delays are growing |
| **Agent team** `/agents` | The supervisor | A master agent and four zone agents plan the next hour on the real clock. They decide the clear cases, hand the doubtful ones to you, and follow your orders |
| **Trains right now** `/live` | Anyone | Follows the real clock. Shows where the timetable puts every train, and the hard choices of the next hour |

<table>
<tr>
<td width="50%"><img src="results/control_room.png" alt="Simulator with a recommendation"></td>
<td width="50%"><img src="results/monitor.png" alt="Monitor dashboard"></td>
</tr>
</table>

Longer video: [results/control_room_demo.mp4](results/control_room_demo.mp4)

## The agent team

![A master agent above four zone agents. A what-if check tests their choices. The agents decide the clear ones and a person decides the doubtful ones](docs/images/agent_team.png)

One **master** works above four **zone agents**: Southern, South Western, South Central and South Coast Railway.
Their areas follow the official divisions, and three short pieces of other zones are looked after by a neighbour.

- **A zone agent** decides inside its zone. What lies beyond its border is hidden from it.
- **The master** sees all zones. It joins only when a train in the choice will cross a border within an hour, about 6% of choices. It also decides which station to ask for real delays, because the free plan allows 500 questions a month.
- **A person** gets the choices where the what-if check strongly disagrees with the team.

![The agents page at work on the real clock](results/agents.png)

**Two kinds of delay.** *Practice delays* are invented, so the agents always have work, and the page says so. *Real delays* come from RailRadar when a key is set.

**Is a team better than one agent?**

| 84 unseen days | Weighted delay against one agent for everything | 95% interval |
|---|---:|---:|
| One agent, with the same extra training | +0.1% | -0.3 to +0.4% |
| Zone agents alone | 0.0% | -0.6 to +0.5% |
| **Master and zone agents** | **-0.4%** | -1.0 to +0.1% |

**In plain words:** the team is as good as the single agent, not clearly better. What it adds is structure: each zone needs only its own information, as in a real railway. There were no safety violations. A first version, trained on too few examples, was worse, so a retrained agent was kept only if whole validation days improved.

## Results

![The agent cuts weighted delay by 21.8 percent on 84 unseen simulated days](docs/images/results.png)

**Weighted delay** is minutes late multiplied by the importance of the train, from 5 for premium trains to 1 for freight. The baseline is the
best simple rule we found: the most important train goes first, and a train may wait a few minutes for a more important one.

| Five states, 84 unseen days | Weighted delay | 95% interval | Better days | On time |
|---|---:|---:|---:|---:|
| First come, first served | +19.6% | +18.1 to +21.2% | 0 of 84 | 88.7% |
| Fixed priority | +6.9% | +6.3 to +7.5% | 0 of 84 | 89.5% |
| Priority that can wait 2 min | baseline | | | 89.3% |
| Co-pilot (agent + check), 6 days only | -8.4% | -8.8 to -7.9% | 6 of 6 | |
| Agent trained only on Tamil Nadu | -21.0% | -22.2 to -20.0% | 84 of 84 | 91.9% |
| **Agent trained on five states** | **-21.8%** | -23.0 to -20.8% | **84 of 84** | **92.0%** |

**What we learned**

- **The skill transfers.** The agent sees only local facts, never a station name. Trained on Tamil Nadu alone, it cut delay by 21% on a network more than
  three times as long. Training on the new states added about 1%.
- **It was not luck.** On Tamil Nadu alone the gain is smaller, and two separate training runs agreed: 6.3% and 6.9% on the same 84 days.
- **Freight pays.** Freight runs 2.7 minutes later on average in the five states. Express and premium trains gain most.
- **It helps least in cyclones**, a kind of weather it never trained on: 15 to 19% in the five states, 2 to 5% in Tamil Nadu.

<details>
<summary><b>Results by weather, and for Tamil Nadu alone</b></summary>

![Results by weather](results/south_who_wins.png)

| Tamil Nadu, 84 unseen days | Weighted delay | 95% interval | Better days |
|---|---:|---:|---:|
| First come, first served | +10.1% | +9.4 to +10.8% | 0 of 84 |
| Fixed priority | +5.7% | +5.2 to +6.3% | 0 of 84 |
| Priority that can wait 4 min | baseline | | |
| Look-ahead simulation | -0.1% | -1.3 to +1.4% | 16 of 24 |
| Co-pilot (agent + check) | -4.2% | -4.7 to -3.6% | 24 of 24 |
| **Learning agent, first training run** | **-6.3%** | -6.8 to -5.7% | 81 of 84 |
| **Learning agent, second run** | **-6.9%** | -7.3 to -6.4% | 84 of 84 |

The co-pilot gains less than the agent alone because it overrides the simple rule only when a simulation shows a clear benefit. The web pages use it
for that caution.

</details>

## What is inside

| | Five states | Tamil Nadu only |
|---|---:|---:|
| Active trains in a week | **4,337** | 2,606 |
| Train movements a day | about 2,580 | about 1,470 |
| Stations | 1,768 | 550 |
| Route-km | 14,050 | 3,984 |
| Active trains lost by mistake | **0** | **0** |
| On time with no simulated bad luck | 97.5% | 96.9% |

Every train found in the two timetable sources is listed in `data/<region>/every_train.csv` with what happened to it. 521 trains are left out of the five states
because the 2026 data marks them as withdrawn or renumbered.

## How it works

![How it works. The timetable becomes a network and a simulator. The simulator, guarded by safety checks, asks the learning agent, whose proposal is tested in a copy, explained with the matching railway rule, and shown to the controller. The live and monitor pages can also use real delays.](docs/images/how_it_works.png)

1. **Simulate.** Trains leave, stop, wait and cross on single, double and four-track lines, with station lines and two-minute gaps.
2. **Learn.** At a choice, the simulator tries every option in a copy of the nearby railway and measures the delay. A small neural network learns to
   prefer the better options, then plays the next round. This is policy iteration with rollouts, a form of reinforcement learning.
3. **Stay safe.** Plain code checks every move. The track must be free, the next station needs a free line, and the move must not lead to a deadlock.
   Neither the agent nor the language model can skip this.
4. **Work as a team.** Each zone has its own network. The master adds its opinion only near a border, and a choice goes to a person when the what-if check
   rates another option at least 60 weighted late minutes better.
5. **Explain.** A language model may word the advice. Code adds the railway rule word for word, checks the numbers and trains, and uses its own text if
   anything is wrong.

## Technology

![Python](https://img.shields.io/badge/Python-3776ab?style=for-the-badge&logo=python&logoColor=white) ![PyTorch](https://img.shields.io/badge/PyTorch-ee4c2c?style=for-the-badge&logo=pytorch&logoColor=white) ![NumPy](https://img.shields.io/badge/NumPy-013243?style=for-the-badge&logo=numpy&logoColor=white) ![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white) ![JavaScript](https://img.shields.io/badge/JavaScript-f7df1e?style=for-the-badge&logo=javascript&logoColor=black) ![HTML Canvas](https://img.shields.io/badge/HTML_Canvas-e34f26?style=for-the-badge&logo=html5&logoColor=white) ![CSS](https://img.shields.io/badge/CSS-1572b6?style=for-the-badge&logo=css&logoColor=white) ![pandas](https://img.shields.io/badge/pandas-150458?style=for-the-badge&logo=pandas&logoColor=white) ![scikit-learn](https://img.shields.io/badge/scikit--learn-f7931e?style=for-the-badge&logo=scikitlearn&logoColor=black) ![Ollama](https://img.shields.io/badge/Ollama-000000?style=for-the-badge&logo=ollama&logoColor=white) ![pytest](https://img.shields.io/badge/pytest-0a9edc?style=for-the-badge&logo=pytest&logoColor=white)

| Part | Technology | Why |
|---|---|---|
| Railway simulator | Pure Python, event-driven | A normal five-state day of 3,400 trains runs in under 10 seconds |
| Agent team | Five small networks: one master, four zones | Follows the real structure of the railway, and splits the work |
| Learning agent | PyTorch to train, NumPy to run | The app does not need PyTorch, so it starts fast and installs small |
| Exact solver (version 1) | OR-Tools CP-SAT | Shows how close each method gets to the best possible plan |
| Delay prediction (version 1) | Graph neural network in PyTorch, compared with boosted trees in scikit-learn | Mean error 5.55 minutes against 7.42 |
| Network building | NetworkX, Shapely | Routes, borders and distances |
| Server | FastAPI, Uvicorn | Serves the four pages and their data |
| Live demo | Pyodide, GitHub Pages | The same Python code runs in the browser, so there is no server to pay for or wake up |
| Pages | Plain JavaScript, Canvas, CSS | No framework and no build step |
| Explanations | Rule search in plain Python, Llama 3.1 8B through Ollama | Runs on your own computer, free |
| Real delays (optional) | RailRadar API | One question covers every train due at a big station |
| Typeface | Anek, in Latin, Tamil, Telugu, Kannada and Malayalam | Station boards in their own script |
| Statistics and charts | pandas, Matplotlib, bootstrap intervals | Every comparison uses the same days for both methods |

## Run it

You need Python 3.10 or newer. No GPU is needed.

```powershell
git clone https://github.com/saiadithya-k/rail-copilot.git
cd rail-copilot
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe scripts\setup_data.py      # fetches the timetable once
.\.venv\Scripts\python.exe -m railcopilot.web
```

| Page | Address | Or double-click, after the steps above |
|---|---|---|
| Simulator | http://127.0.0.1:8000 | `start.bat` |
| Monitor | http://127.0.0.1:8000/monitor | `monitor.bat` |
| Agent team | http://127.0.0.1:8000/agents | `start.bat`, then **Agents** |
| Trains right now | http://127.0.0.1:8000/live | `live_trains.bat` |

Add `--region tamilnadu` for Tamil Nadu only. On Linux or macOS, use `.venv/bin/python` instead.

**Optional settings.** Copy `.env.example` to `.env`. Git ignores `.env`, so your key stays on your computer.

| Setting | What it adds |
|---|---|
| `RAIL_API_KEY` | Real delays, with a free [RailRadar](https://railradar.in/docs) key. The app asks when you press the button, or when you let the master ask while the agents page is open. It reuses answers for ten minutes and stops before the monthly limit. `check_live.bat` tells you whether the key works |
| `LLM_BASE_URL`, `LLM_MODEL` | AI-written explanations. [Ollama](https://ollama.com) works without a key |

<details>
<summary><b>Tests, training and experiments</b></summary>

```powershell
.\.venv\Scripts\python.exe -m pytest
$env:RAIL_REGION = "south"        # or "tamilnadu"
.\.venv\Scripts\python.exe scripts\check_railway.py      # is it realistic, and is any train missing?
.\.venv\Scripts\python.exe scripts\train_network.py      # one to two hours on two processor cores
.\.venv\Scripts\python.exe scripts\evaluate_network.py   # look-ahead and co-pilot take much longer
.\.venv\Scripts\python.exe scripts\draw_network.py

# the agent team, five states only
.\.venv\Scripts\python.exe scripts\train_team.py         # about an hour: plays days and learns
.\.venv\Scripts\python.exe scripts\pick_team.py          # keeps what helped, then trains the master
.\.venv\Scripts\python.exe scripts\evaluate_team.py

# the website
.\.venv\Scripts\python.exe scripts\build_web_demo.py
```

Trained models are included, so you can use the app without training.

</details>

<details>
<summary><b>Project structure</b></summary>

```text
src/railcopilot/net/     network, simulator, zones, agents and live positions
src/railcopilot/web/     server and the four pages
src/railcopilot/         version 1: one line, exact solver, delay prediction, explanations
web_demo/                runs the same Python inside the browser
scripts/                 build the data, train, test and draw
models/                  trained agents
results/                 every table and chart in this README
tests/                   125 automated tests
docs/                    assumptions, research, interview notes, version 1
```

</details>

## Limits

- Real delays have been checked with one real station answer so far. The free plan covers only a few stations at a time, so most trains are shown on time until a report arrives.
- The agents give advice. They control nothing.
- Freight, delays and weather are simulated. Real delay records could change the ranking.
- Station layouts and most running-time margins are assumed. Conflicts inside large junctions are not modelled.
- Track counts come from public pages, some out of date. Lines whose doubling we could not confirm are taken as single.
- A late rake does not delay its next trip here, as it would in real life.
- The live page does not know about freight, signals or track repairs, and assumes a delay stays the same until the next report.
- No railway controller has tested it.

More detail: [assumptions](docs/ASSUMPTIONS.md), [research and sources](docs/RESEARCH.md), [version 1](docs/VERSION1.md).

## Data and credits

| Data | Source |
|---|---|
| Timetable | [RailGrid India](https://github.com/134shubhamyadav/railgrid-india) (December 2026) and the [GTFS by P. Radha Krishna](https://github.com/Neo2308/indianrailways-gtfs) (August 2026). The timetable has no confirmed open licence. The code here does not include it: `setup_data.py` fetches it. The demo website carries a processed copy of the five-state timetable. If you own this data and object, please open an issue and it will be removed |
| Version 1 timetable | [DataMeet railways](https://github.com/datameet/railways), CC0 |
| State outlines | [DataMeet maps](https://github.com/datameet/maps), CC BY 4.0 |
| Stations by zone and division | RailGrid India, as above |
| Real delays | [RailRadar](https://railradar.in), an independent service |
| Typeface | [Anek](https://github.com/EkType/Anek), SIL Open Font License |

Built by [Sai Adithya K](https://github.com/saiadithya-k).
