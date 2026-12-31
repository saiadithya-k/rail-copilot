# What changed in each version

## 4.1.0, 1 January 2027: tested against real delays

- **Collected the average delays of 200 real trains** through RailRadar, 196 of them usable. Real trains run much later than we had guessed.
- **Set the simulator to those delays and tested again.** The agent saves 3.5% against the usual rule (95% interval 2.8 to 4.0), better on all 14 days. The points card (+4.6%) and the tuned rule (+7.8%) do worse than the usual rule there.
- **Corrected the headline** in the README, the report and the website. The earlier 21.8% and 10.2% hold only for light delays.
- New README with a moving map of the network, a skills section and new charts.
- New scripts: `collect_real_delays.py`, `compare_real_delays.py`, `robustness.py measured`, `draw_banner.py`.
- New design of all pages, from 31 December: one bar everywhere, a clearer decision card, a welcome message and a better phone layout.

**Known limits:** the averaging period of the real delays is not published, and north India had dense fog that week. Only clear, normal days were tested again. The agent was not trained again on these delays yet.

## 4.0.0, 31 December 2026: a fair test

- Tuned a stronger rule to compare with, and lowered our own headline from 21.8% to 10.2%.
- Points card: three lines that keep most of the agent's gain when delays are light.
- Tests of nine changed assumptions and nine kinds of stress, a 2-minute tour, a technical report, Docker and automatic tests.
- Real delays on the website with the visitor's own RailRadar key.

## 3.0.0, 30 December 2026: five states

- Tamil Nadu, Kerala, Karnataka, Andhra Pradesh and Telangana: 4,337 active services a week.
- A master agent and four zone agents, a live page on the real clock, a monitor page, and a website that runs the same Python in the browser.

## 2.0.0: Tamil Nadu

- Every train of one state, and the first learned agent.

## 1.0.0: one line

- Orai to Jhansi: exact solver, delay prediction with a graph neural network, and explanations. See [VERSION1.md](docs/VERSION1.md).
