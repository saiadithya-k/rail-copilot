# Three lines instead of a network? Learning who goes first on the railways of South India

*Technical report, version 4.1. Sai Adithya K, January 2027. All results are from simulation. No railway has used or reviewed this system.*

## Abstract

When two trains want the same track, a controller must choose. We study this choice on a simulated railway of five southern Indian states, built from the public
2026 timetable (4,337 services a week, 14,050 route-km). A small neural network, trained by policy iteration with rollouts, cuts weighted delay by 21.8% (95% interval 20.8 to 23.0)
against a common priority rule on 84 unseen days, when delays are as light as we first guessed. Against a classic rule tuned with the same days, the gain is 10.2% (9.4 to 10.9).
**Average delays of 196 real trains then showed that our guess was far too light. With delays fitted to them, the agent gains only 3.5% (2.8 to 4.0) over the priority rule on 14 unseen days, and both the tuned rule (+7.8%) and the points card (+4.6%) do worse than the priority rule (Section 7).** We then ask what the network learned. A points card with three lines, simple enough to work out by hand, cuts delay by 18.5% (17.6 to 19.4) under light delays, which is
85% of the network's gain there. Lateness and track time explain most of it. We test both under nine changed assumptions and nine kinds of stress, and find a clear limit: when delay reports are wrong by about 30 minutes, both do worse than the old rule.

## 1. Problem

A track between two stations holds one train (or one per direction). Several trains are ready for it, or will be soon. The choice is which goes next, and
"wait for the coming train" is allowed. The cost of a day is the sum over trains of importance times minutes late, averaged over the junctions a train passes and its last station.
Importance runs from 5 (premium) to 1 (freight). These weights are our choice, and Section 6 changes them.

## 2. Related work

Khadilkar (2019) scheduled two Indian lines with tabular reinforcement learning and showed that learning transfers between lines [1]. Deep Q-learning for dispatching [2],
graph networks for timetable rescheduling [3] and Q-learning on single track [4] followed. So learning on railways, and on Indian railways, is not new.
Extracting readable policies from networks is known in reinforcement learning [5], and a monotone, regulatable policy came close to a deep network for traffic lights [6]. A Swedish study explains a
model's train priorities with feature attributions [7]. In our search we found no work that turns a learned train-dispatching policy into a score for hand use and tests it over
full days. That is a statement about our search (web search, December 2026), not a proof that none exists. [1] to [4] and [6] to [8] were read as abstracts or excerpts, not in full.

## 3. Simulator

**Real:** trains, stops, times and running days, from two public 2026 copies compared with each other; most track counts, from published tables.
**Simulated:** arrival delays, small losses on the way, freight, rain and cyclones. **Assumed:** two minutes between trains, station lines, share of running time that can be recovered.

Safety is separate from choice. A move is legal only if the track is free and has been clear for two minutes, the next station has a line, and the move leaves an order in which every
full station can still release a train. An independent audit reads the finished log.

**Check against reality.** In India a train is punctual if it reaches its last station within 15 minutes. With the priority rule, 91.2% of simulated Mail and Express trains do.
Southern Railway reported 91.3% for 2025-26 [9]. The simulator was not tuned to this. A parliamentary answer gives average delays of 20 to 29 minutes for the southern zones in 2018 [10] without defining the
average. Ours is 5.8 minutes over all such trains and 61 over the late ones. The match in punctuality misled us: Section 7 shows that delays on the way were far too small.

## 4. Methods

| Method | Idea | Tuning |
|---|---|---|
| First come, first served | Longest wait first | none |
| Importance | Most important ready train | none |
| Importance, may wait | The same, but may hold up to 2 minutes for a more important train. **Our old baseline** | 1 to 4 minutes |
| Protect on-time trains | On time before late; among late trains the fastest first. Described for SNCF in [8] | none |
| Index rule | Importance per minute of track, reduced for trains with spare time, after the apparent tardiness cost [11] | about 40 tries |
| **Points card** | Section 5 | about 40 tries |
| **Learned agent** | 38 facts per train and their difference from the group; two hidden layers; one score per train | 24 validation days |

**Training.** At sampled choices, every option is played in a copy of the railway within 80 km for 90 minutes. The network learns to put probability on cheap options.
The next round plays with the better network. Cyclones never appear in training.

**Protocol.** Validation days chose every setting. The 84 test days cover three weathers and two freight levels, 14 each, and every method plays the same days. Intervals are bootstrap over days of the paired difference.

## 5. Results with light delays

Sections 5, 6 and 8 use our first delay setting, which Section 7 shows to be too light. They compare methods under that setting only.

| Method | Change against old rule | 95% interval | Better days |
|---|---:|---:|---:|
| First come, first served | +19.6% | +18.1 to +21.2% | 0 of 84 |
| French rule: protect on-time trains | +17.5% | +16.4 to +18.6% | 0 of 84 |
| Most important first | +6.9% | +6.3 to +7.5% | 0 of 84 |
| Old rule: importance, may wait a little | baseline | | |
| Best tuned simple rule | -13.0% | -14.1 to -12.0% | 84 of 84 |
| **Points card, 3 lines** | -18.5% | -19.4 to -17.6% | 84 of 84 |
| **Learned agent** | -21.8% | -23.0 to -20.8% | 84 of 84 |

Against the tuned index rule, the agent gains 10.2% (9.4 to 10.9) and the card 6.3%. The agent beats the card by 4.1% (3.3 to 5.3).

**The card.** Each train gets points, and the highest goes:

- 2 for each minute late, up to 15 (minus 2 for each minute early)
- 1 for each ten minutes late, up to 3 hours
- 120 x importance / (minutes on the track + 2 x minutes until ready + 4)

**How it was found.** We fitted linear scores to 13,147 recorded choices, adding one fact at a time, and checked them on held-out days. Four facts matched the network per choice (13.1 against 13.2 weighted
minutes lost). On full days that card kept only about 70% of the network's gain. Tuning on full days improved it and gave the fourth line zero points, so we removed it. **A good score on single choices did not predict a good day.**

**What matters.** Removing one kind of information at a time:

![Ablation](images/ablation.png)

Without lateness the agent's gain falls from 27.1% to 11.2%. Without track time it falls to 18.0%. Removing importance or station congestion changes little. (Seven clear, normal days, so the full gain differs from the 84-day figure. Some inputs about other
trains still carry importance.)

**Transfer.** The agent trained only on Tamil Nadu gains 21.0% on five states. The card, tuned on five states, was tried on the Tamil Nadu network: it gains 6.0% against the old rule there (24 days), and the agent trained for Tamil Nadu gains 9.8%. So it transfers, but keeps less of the gain.

## 6. Do the conclusions depend on our assumptions?

![Assumptions](images/assumptions.png)

**Within light delays the order never changes:** agent, then card, then the tuned rule, with our own assumptions and with nine changed ones. The agent's gain over the old rule ranges from 19.5% to 33.5%, the card's from 14.1% to 32.0% (seven clear, normal days each). With longer delays, like the all-India figures of 2024, the gains shrink but stay clear. **One weak spot:** if importance counts much more steeply, the agent's lead over the tuned rule falls to 2.7% (interval 0 to 5.6), which is not clear.

## 7. Delays fitted to real trains

**Data.** On 1 January 2027 we asked RailRadar, an independent service, for the average delay at every stop of 200 trains chosen from our timetable. 196 could be compared. We set the simulator with one half (98 trains) and
checked it on the other half. Only summaries are published here, in `results/real_delays.json`.

| Middle delay on the way, checking half | Real | First guess | Fitted |
|---|---:|---:|---:|
| Trains that start inside the five states (71) | 21.5 | 1.8 | 18.0 |
| Trains that come from outside (27) | 53.5 | -3.0 | 62.7 |

**Result.** 14 unseen clear, normal days, no new training or tuning:

![Fitted delays and light delays](images/results.png)

| Method | Change against the priority rule | 95% interval | Better days |
|---|---:|---:|---:|
| **Learned agent** | -3.5% | -4.0 to -2.8% | 14 of 14 |
| Points card | +4.6% | +3.7 to +5.6% | 0 of 14 |
| Best tuned simple rule | +7.8% | +6.4 to +9.2% | 0 of 14 |

If trains from outside are twice as late again, the agent gains 2.2% (1.3 to 3.0, 13 of 14 days); the card (+4.0%) and the tuned rule (+6.9%) stay worse. There were no safety violations.

**What it costs.** Under the agent, freight is 37.0 minutes late on average against 31.1 under the priority rule, passenger trains 32.4 against 33.1, and 44.2% of passenger trains are on time against 44.7%.

**Reading.** A rule tuned for light delays does not carry over to heavy ones. The network carries over a little. The obvious next step is to train and tune all three again on the fitted delays.
**Caution.** The service does not say which period its averages cover, and north India had dense fog that week, so trains from outside may be set too late.

## 8. Stress

![Stress](images/stress.png)

**Safety held in every run:** 0 violations and 0 deadlocks, also with 150 failed tracks. Three days each, so treat small differences with care.

**Where it breaks: wrong delay data.** With reports wrong by about 10 minutes the agent still gains 16.4%. At about 30 minutes it becomes **worse** than the old rule (+4.2%), and the card much worse (+11.3%). Missing data are safer than wrong data: with no reports at all the agent still gains 9.2%. So a doubtful report should be dropped, not used. The live pages drop a report after 90 minutes.

**Several problems at once** (double heavy freight, 40 failed tracks, long delays, wrong and missing data): nothing beats the old rule clearly, and the agent did worse on two of three days.

**Too much traffic:** with 800 freight trains 89% of passenger trains are on time under the agent, against 95% normally, and the card's gain is no longer clear. At 1,200 the network jams so badly that the simulation did not finish in 40 minutes, so 800 is the most we could test.

## 9. What did not work

- **Master and zone agents:** no clear gain over one agent (-0.4%, interval -1.0 to +0.1).
- **The first points card:** good per choice, weaker over full days.
- **Look-ahead with a simple rule:** on Tamil Nadu -0.1% (interval -1.3 to +1.4) at a far higher computing cost.

## 10. Limits

1. Wrong delay reports (about 30 minutes) turn the gain into a loss. Real use would need a check on report quality and a fallback.
2. Freight and weather are simulated. Delays are fitted to averages of 196 trains from one independent service, not to movement records. The averaging period is not published.
3. The test with fitted delays covers 14 clear, normal days. Rain, cyclones, heavy freight and stress were not repeated with it, and no method was trained or tuned again.
4. Intervals cover luck between simulated days, not errors in the model.
5. Freight pays for part of the gain. The card and the agent hold freight back more than the old rule.
6. Favouring late trains is a policy choice. French practice, as described in [8], does the opposite.
7. The main agent for five states comes from one training run.
8. Conflicts inside large stations, crew, rolling stock links and platform use are missing.
9. No railway professional has reviewed it.

**Before any real use** it would need real movement records for calibration, a review by controllers, a long silent trial beside a real control desk, limits on freight delay, and an independent safety assessment. Signalling must stay responsible for safety.

## 11. Reproduce

`python scripts/setup_data.py`, then `python scripts/reproduce.py`. The same seeds give the same numbers.

## References

1. H. Khadilkar, A Scalable Reinforcement Learning Algorithm for Scheduling Railway Lines, IEEE T-ITS 20(2), 2019. doi 10.1109/TITS.2018.2829165
2. V. Agasucci, G. Grani, L. Lamorgese, Solving the Train Dispatching Problem via Deep Reinforcement Learning. arXiv 2009.00433
3. P. Yue, Y. Jin, X. Dai, Z. Feng, D. Cui, Reinforcement Learning for Scalable Train Timetable Rescheduling with Graph Representation. arXiv 2401.06952
4. J. Liu, Z. Lin, R. Liu, A reinforcement learning approach to solving very-short term train rescheduling problem for a single-track rail corridor. eprints.whiterose.ac.uk/id/eprint/217651
5. O. Bastani, Y. Pu, A. Solar-Lezama, Verifiable Reinforcement Learning via Policy Extraction, NeurIPS 2018. arXiv 1805.08328
6. Learning an Interpretable Traffic Signal Control Policy. arXiv 1912.11023
7. Machine learning based decision-support for train traffic. diva-portal.org, diva2:2003431
8. Reinforcement learning for train dispatching, thesis. diva-portal.org, diva2:1702837
9. DT Next, Southern Railway adds 28 train pairs, 246 stoppages; punctuality at 93.22% in 2025-26
10. Answer to Lok Sabha starred question 112, 25 July 2018
11. A. Vepsalainen, T. Morton, Priority Rules for Job Shops with Weighted Tardiness Costs, Management Science 33(8), 1987. doi 10.1287/mnsc.33.8.1035
