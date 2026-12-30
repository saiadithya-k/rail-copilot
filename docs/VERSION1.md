# Version 1: one line, Orai to Jhansi

On a single railway line, trains can pass each other only at stations. When two trains want the
same track, who goes first? This project compares five ways to decide on the same simulated days,
and builds a co-pilot screen for the section controller.

**Section:** Orai to Jhansi, 11 stations, historic single-line layout.

> Study tool only, not a safety system. Passenger times come from a public 2016 timetable.
> **Freight, delays and fog are simulated.** See [docs/ASSUMPTIONS.md](ASSUMPTIONS.md).

![Dashboard](../results/dashboard.png)

Demo: [results/demo.mp4](../results/demo.mp4)

## Main result

360 unseen days, the same days for every method. *Avoidable delay* is the priority-weighted delay left
after removing what each train would suffer even with the line to itself.

| Method | Avoidable delay | Change vs priority rule (95% interval) | Days better / worse | Freight delay |
|---|---:|---:|---:|---:|
| First come, first served | 2337 | +164 (135 to 196) | 88 / 262 | 2.2 min |
| Fixed priority | 2173 | baseline | | 5.6 min |
| Look-ahead simulation | 1946 | -227 (-255 to -200) | 299 / 60 | 7.3 min |
| **RL agent** | **1815** | **-358 (-395 to -321)** | **309 / 51** | 12.4 min |
| Co-pilot (RL + simulation check) | 1922 | -251 (-278 to -224) | 315 / 43 | 6.6 min |

There were **0 safety violations** in all 1,800 simulated days (360 days x 5 methods).

![Who wins](../results/who_wins.png)

- **RL cuts avoidable delay by 16.5%** compared with the priority rule (8.9% of total weighted delay).
- **Its lead depends on conditions.** Without fog it cuts 21 to 28%. In fog it cuts 11 to 18%.
- **It is not a clear win everywhere.** In two foggy conditions (light fog with heavy freight, dense fog
  with normal freight) RL's lead over plain look-ahead is not statistically clear.
- **Freight pays part of the price:** its average delay rises from 5.6 to 12.4 minutes.
- **The co-pilot is more cautious.** It keeps about 70% of RL's gain, has fewer bad days, and treats
  freight almost as well as the priority rule.

**Added later:** a tougher rule that may wait 2 minutes for a more important train scores 2096, so RL still beats the best
simple rule by 13.4%.

### How far from perfect?
On 43 small cases an exact solver, which knows the whole future, reached an average cost of 379.
Priority scored 505 and RL 453, so RL closed about 41% of the gap. No method ever beat the solver.

### Delay prediction (average error in minutes)

| Model | Seen weather | Dense fog, never trained on |
|---|---:|---:|
| Clear-road estimate | 14.61 | 23.27 |
| Boosted trees | 7.42 | 11.58 |
| **Graph neural network** | **5.55** | **9.13** |

The GNN learned from this simulator, so expect a smaller advantage on real railway data.

### Fact checker for explanations
The LLM never chooses a move. It only describes one, and code checks its text before it is shown.
We broke 5,695 true explanations in five ways: wrong number (98% caught), invented rule, swapped trains,
swapped numbers and false certainty (each 100%). No true text was rejected. These attacks were made by
a script from template text. Results with a real LLM are not measured yet.

## How it works

```mermaid
flowchart LR
  T[Public timetable] --> D[Simulated day]
  D --> S[Simulator]
  S -->|safe moves only| M[FCFS, priority, look-ahead, RL]
  M --> C[Co-pilot]
  C --> K[Hard-coded safety check] --> S
  C --> F[Facts from what-if runs] --> L[LLM + rules] --> X[Fact checker] --> U[Dashboard]
  S --> G[GNN delay forecast] --> U
```

## Run it (Windows PowerShell)

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m streamlit run app_orai_jhansi.py
```

Trained models are included. A GPU is not needed. For LLM explanations, copy `.env.example` to `.env`.

## Repeat the experiments

```powershell
.\.venv\Scripts\python.exe scripts\train_delay.py
.\.venv\Scripts\python.exe scripts\train_rl.py --minutes 10
.\.venv\Scripts\python.exe scripts\evaluate.py
.\.venv\Scripts\python.exe scripts\draw_results.py
.\.venv\Scripts\python.exe scripts\test_checker.py
```

RL training stops on a clock, so a new run will give slightly different numbers. A second seed reached
3179 on validation days, against 3137 for the model used here and 3523 for the priority rule.

## Limits
- One section, a repeating 2016 timetable, assumed loops, simulated freight, delays and fog.
- The priority weights (5 to 1) are our choice. Other weights could change the ranking.
- No real controller has tested it.
