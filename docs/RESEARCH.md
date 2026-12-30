# Related work and our position

| Work | What it does | What we take from it |
|---|---|---|
| Khadilkar 2019, IEEE T-ITS, doi 10.1109/TITS.2018.2829165 | RL scheduling, shown on two Indian lines | RL on Indian lines is not new |
| Agasucci et al., arXiv 2009.00433 | Deep Q-learning for train dispatching | Compare RL against an exact solver |
| RSTGCN, arXiv 2510.01262 | Station delay forecasts for Indian Railways | GNN delay prediction is not new here |
| RIDE, arXiv 2606.05070 | Open Belgian delay benchmark | GNN 73.62 MAE vs XGBoost 76.58: expect small gains |
| DISPLIB, arXiv 2509.12254 | Open train dispatching benchmark | Version 2: test our solver on it |
| RailDSS (GitHub) | Solver-based support on real data | Reports only 0.5% less weighted delay than greedy |
| RailMentes (GitHub) | Solver-based support, fictional line | Reports about 2-5% less delay than priority rules |
| MARG-Copilot (GitHub) | Solver, delay prediction and LLM explanations | The co-pilot idea is not new |

## Our question
**Which dispatching method wins, and under what fog and traffic conditions?**

FCFS, fixed priority, RL and (on small cases) an exact solver face the same unseen
days with the same random seeds. We report where each one wins, including where RL loses.

This was a focused search on 29 December 2026, not a full literature review.

## Data for version 2 (Tamil Nadu)

| Source | Used for | Terms |
|---|---|---|
| RailGrid India snapshot, December 2026 (github.com/134shubhamyadav/railgrid-india) | Trains, stops, running days, station positions | Code is MIT. Its authors flag the timetable itself as having no confirmed open licence |
| Indian Railways GTFS by P. Radha Krishna, August 2026 (github.com/Neo2308/indianrailways-gtfs) | Cross-check, and trains missing from the first source | No licence stated |
| DataMeet India maps | State outlines | CC BY 4.0 |
| Southern Railway zone article, Wikipedia (read December 2026) | Tracks per route | CC BY-SA |
| Ministry of Railways, PIB release 2227509 | Extra lines around Chennai | Government release |

The two timetables were compared for 1,717 trains: 1,336 had the same times at every shared stop, and
1,701 of 1,725 had the same running days.

## Sources for the five-state network and the live page (read December 2026)

| What | Source |
|---|---|
| Tracks around Secunderabad, Hyderabad, Guntakal, Vijayawada and Visakhapatnam | Wikipedia pages of these railway divisions |
| Tracks in the Guntur division | South Central Railway, Guntur division operating overview |
| Tracks in Kerala | Wikipedia, Southern Railway zone; Indian Infrastructure (June 2026) for Mararikulam to Alappuzha |
| Gadag to Hotgi doubled, March 2026 | RailPost |
| Penukonda to Dharmavaram doubled, February 2026 | Deccan Herald |
| Yelahanka to Penukonda and Arsikere to Tumakuru doubled | RailPost |
| Nandyal to Gazulapalli doubled, November 2026 | Deccan Chronicle |
| Gooty to Renigunta mostly double | Lok Sabha answer 4931 (2010) |
| Live delays | RailRadar documentation and terms: own apps allowed, no resale or bulk redistribution |

Not confirmed, so taken as single: Miraj to Londa, Yesvantpur to Channasandra, Thiruvananthapuram to Nagercoil.
Taken as double from general knowledge, not a source: Hosapete to Guntakal, Birur to Hubballi in full, Hyderabad suburban lines.
