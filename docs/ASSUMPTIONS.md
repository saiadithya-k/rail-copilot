# What is real and what is assumed

## Version 1: Orai to Jhansi

| Item | Status | Detail |
|---|---|---|
| Station names, order, positions | Public data | datameet/railways, CC0, last updated August 2016 |
| Passenger train times | Public data | Same source. Times at stations where a train does not stop may be estimates |
| Single line | Public record | Lok Sabha answers call Jhansi-Kanpur a single-line section. It appears to have been doubled since, so this is a historic layout |
| Distances | Approximate | Straight line between station positions, not track distance |
| Which trains run daily | **Assumed** | The data has no running days. One train is kept per 10-minute slot |
| Lines at each station | **Assumed** | Main line plus loops: Orai 4, Ait/Moth/Chirgaon 3, Jhansi 8, others 2 |
| Shortest running times | **Partly assumed** | Fastest scheduled run, but never faster than 100 km/h |
| Priority classes | **Simplified** | From a second-hand copy of the order of precedence. To confirm in an official manual |
| Freight trains | **Simulated** | 4 or 12 a day at random times, 60% slower, due after 1.5 times their clear-road time |
| Delays | **Simulated** | About 55% of trains enter 0-5 min late; the rest average 25 min (45 on foggy days), at most 180. Small random run and stop delays, and a 1% chance of 10-30 min on each block |
| Fog | **Simulated** | Night and morning, 5 to 10 blocks. Limits of 75 km/h (light) and 60 km/h (dense) follow the published figures |
| End stations | **Simplified** | Orai and Jhansi have unlimited space, as the edge of the model |
| Block clearing | **Assumed** | 2 minutes between trains, plus 2 minutes lost when a stopped train restarts |
| Controller's view | **Assumed** | Sees trains due at a block within 15 minutes. A train is held for at most about 45 minutes in total |
| Priority weights | **Our choice** | One late minute costs 5 (premium), 4 (superfast), 3 (mail/express), 2 (passenger), 1 (freight) |

## Version 2: Tamil Nadu

| Item | Status | Detail |
|---|---|---|
| Trains, stops, times, running days | Public copies, 2026 | Two sources, compared train by train. 52 specials had impossible speeds in the source, so their times were corrected |
| Passing times where a train does not stop | Estimated | Shared out by distance between its stops |
| Route between stops | Estimated | Shortest way on a network built from all trains' neighbouring stops |
| Trains listed twice or running joined | Merged | 160 trains share a movement with another. Both numbers can be searched |
| Tracks per line | Published | Wikipedia route table and the Railway Ministry project list. Lines not listed are taken as single |
| Tambaram to Chengalpattu | Simplified | Three real lines, modelled as two each way |
| Lines at stations | **Assumed** | Single line: 2 shared. Double line: 2 each way. Junctions: 4. Small halts: 1 |
| Freight trains | **Simulated** | 40 or 100 a day between random junctions |
| Delays | **Simulated** | Local trains start late 12% of the time (8 minutes on average), others 40% (25 minutes). 30% more in bad weather |
| Heavy rain, cyclone | **Simulated** | 60 km/h within 70 km, or 30 km/h within 130 km, for 5 to 10 hours |
| Fairness | **Our rule** | A ready train that has waited 45 minutes goes next |
| Priority | **Simplified** | Vande Bharat, Rajdhani and similar 5, superfast 4, express 3, passenger and suburban 2, freight 1 |

This is a study tool. It is not a signalling or safety system.

## Five states (version 3)

| Item | What we use | Status |
|---|---|---|
| Trains, times, days | The same two 2026 timetable copies. 4,858 trains touch the five states; 521 are withdrawn or renumbered | Public copies, no confirmed licence |
| Number of tracks | Section tables of the railway divisions and commissioning reports (list in `scripts/build_network.py`) | Published, but some pages are out of date |
| "Double and triple" sections, such as Vijayawada to Gudur | Taken as double | Cautious assumption: the real line has more room |
| Lines being doubled, such as Mararikulam to Alappuzha and Baiyyappanahalli to Hosur | Taken as single until reported complete | Cautious assumption |
| Freight | 160 (normal) or 400 (heavy) trains a day, the same density as in Tamil Nadu | Simulated |
| Weather | One rain area or one cyclone a day, as in Tamil Nadu, so it touches a smaller share of the network | Simulated |
| Simple rule | Waits up to 2 minutes; the best of 1 to 4 on validation days | Tuned |

## Live page

- A train without a real report is drawn hollow at its timetable position. The page never guesses a delay.
- A real delay comes from RailRadar, an independent service. It is kept for 90 minutes and assumed to stay the same until a newer report.
- The page knows nothing about freight trains, signals, speed limits or track repairs, so its advice for the next hour is for study only.
- Two trains can appear on one single track, because timetable positions are estimates. Then the later one is shown waiting at the station behind.

## The agent team

- Zones and divisions are the official ones since the South Coast Railway started on 1 June 2026. The division of each station comes from the 2026 station list. A station that differs from all its neighbours follows them.
- Short pieces of other zones are looked after by a neighbour: the Kalaburagi line by South Central, the Konkan line by South Western, the lines towards Odisha by South Coast.
- The master joins when a border is at most 60 minutes away. A choice goes to a person when the what-if check rates another option at least 60 weighted late minutes better.
- "Practice delays" are invented and stay the same all day. Real delays need a RailRadar key.
- The team works only while the page is open, so it spends no questions unseen.

## The website

The website runs in the visitor's own browser (`scripts/build_web_demo.py`), so there is no server to fall asleep. It has the five-state railway with the
public 2026 timetable copies, which have no confirmed licence. Delays, freight and weather are simulated. It uses RailRadar only with a key the visitor types in, and never a language model.

`--region sample` builds the same site with 680 invented trains instead (`scripts/make_sample.py`): towns are real with approximate positions, and the stops
between towns, track counts, train numbers, times and running days are made up. The agent was not tested formally on that railway.

## Version 4: tested assumptions

`scripts/robustness.py` changes these one at a time: how many trains are late and by how much, small losses on the way, freight, importance, and lines at stations. The results are in the
[report](REPORT.md). One published figure was compared with the simulator (`scripts/check_realism.py`): 91.2% of simulated Mail and Express trains are punctual, against 91.3% reported by Southern Railway for 2025-26.
Published average delays are not defined well enough to compare.

**Version 4.1:** the average delays of 196 real trains showed that our delays were far too light on the way. The fitted setting is `MEASURED` in `scripts/robustness.py`, and Section 7 of the report has the comparison. The website and the
simulator pages still play the lighter delays, because the agent was trained on them.

On the website, a visitor may use their own RailRadar key. It stays in the browser and is sent only to RailRadar.
