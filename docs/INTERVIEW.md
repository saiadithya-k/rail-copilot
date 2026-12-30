# Interview notes

Version 1 (one line, Orai to Jhansi) has its own notes in `INTERVIEW_VERSION1.md`.

## 30-second pitch
"When two trains want the same track, a controller decides who goes first. I simulated every listed train that touches the five
southern states, about 2,600 a day on 14,000 km of railway, and trained an agent to make that choice. On 84 unseen simulated days it cut
weighted delay by 21.8% against the best simple rule I found, with no safety violations. An agent trained only on Tamil Nadu got 21%,
so it learned the skill and not the map. A second web page follows the real clock and shows real delays."

## Questions you should expect

**How do you know no train is missing?** I joined two 2026 timetable copies, kept every train whose route touches the
state, even without stopping, and wrote a file that says what happened to each of the 4,858. A test fails if an
active train is not in the simulation. The honest limit: a train missing from both sources would be missing here too.

**How do you know the simulator is realistic?** With no simulated bad luck, 97.5% of trains arrive within 15 minutes of the
real timetable, with all of them on the line together. Alone, every train on the weekday I tested stays within 4 minutes. I did
not have real delay records, so the delays themselves are simulated.

**What is your baseline, and why?** Fixed priority never waits, so it is easy to beat. My first agent looked 30% better
because of that. I built a tougher rule that waits a few minutes for a more important train, tuned it on
validation days, and used it as the baseline. Against it, the gain is 6.3% in Tamil Nadu and
21.8% in the five states.

**How is the agent trained?** At a choice, I copy the nearby railway, try every option, and measure the delay. A small network
learns to prefer the better options. Then the improved network plays the next round. This is policy iteration
with rollouts, a kind of reinforcement learning.

**Why not PPO, like version 1?** With 200 trains running, one statewide reward cannot show which choice helped. Trying the
options side by side in a local copy gives each choice its own clear score.

**When does it help least?** In a cyclone: 15 to 19% in the five states, and only 2 to 5% in Tamil Nadu. It never trained on one, and when a whole region is limited to
30 km/h, the order of trains matters less.

**How do you prevent collisions and deadlock?** Plain code checks each move. The track must be free and the next station must have a
free line. If the move takes the last line, it checks that every full station can still let a train out. A
separate audit re-reads each finished day. Random choices also passed the test without a deadlock.

**Why is the co-pilot weaker than the agent alone (4.2% against 6.3% in Tamil Nadu, 8.4% against 21.8% in a small five-state test)?** It overrides the simple rule only when a simulation
shows a clear gain. That simulation continues with the simple rule, so it undervalues some of the agent's ideas. In return, every
override comes with a reason a person can check.

**Can the LLM do harm?** No. It only words a choice that is already made. Code compares its numbers, train numbers and
rule references with the facts, and uses a fixed text if anything does not match.

**Did you test that with a real model?** Yes, Llama 3.1 8B on my laptop. My first checker accepted some wrong answers: in one,
the model reversed the advice, and in another it dropped the word "better". I read the accepted texts myself, turned those mistakes
into tests, and made the checker stricter. The model also dropped parts of safety rules when it rephrased them, so code now adds
the rule word for word. In the last trial (18 decisions, 3 times each), 47 of 54 answers were accepted at the first try. One more passed on the
second try but was wrong, so I added a check for it. The other 6 were refused, and the app showed its own text. The lesson: a checker catches only
the mistakes you thought of, so read the output.

**What was the hardest bug?** Eight late-night locals had a date error in the source, so they stood in Chennai for 24 hours and
delayed everyone. Averages hid it. I found it because a test looked for impossible gaps between stations.

**Does it work on a railway it has never seen?** Yes, in simulation. I trained an agent on Tamil Nadu only and ran it on five states without
any change: 21.0% less weighted delay than the best simple rule there. Training on the new states added about 1%. It works because the
agent sees only local facts, such as lateness, train type and free lines, and never a station name.

**Why is the gain 22% in five states but 6% in Tamil Nadu?** I do not know for certain, and I say so. The two networks differ in traffic, in track
and in how much of the network one storm covers. What I checked: the gain is spread evenly, no single station gives more
than 3% of it, and it goes mainly to long-distance trains. The simple rule was tuned again for each network.

**Who loses?** Freight. It runs 2.7 minutes later on average in the five states, because fast trains pass it more often. If freight matters more,
change its weight and train again.

**How do you know the first result was not luck?** I trained a second agent from another random start. It cut Tamil Nadu delay by
6.9%, against 6.3% for the first, on the same 84 days.

**What is real on the live page?** The clock and the timetable. A train gets a colour only when RailRadar reports its real delay. All others
are hollow. The advice for the next hour is for study: the page does not know about freight, signals or track repairs.

**How do you live with 500 free requests a month?** One question about a big station returns every train due there, so I pick the two or three
stations that cover the most trains. Answers are reused for ten minutes, nothing is asked without a button press, and the program counts
requests and stops before the limit. The key stays on the server and never reaches the browser.

**What was hard about going from one state to five?** The deadlock check slowed down sharply with more trains, because it started again after
each step. I made each pass do more work, which cut a heavy day from 220 to 20 seconds under the profiler with exactly the same results.

**Who are the three pages for?** The simulator is for the controller, who decides one choice at a time. The monitor is for the supervisor, who
needs to know where to look: it ranks alerts by minutes late times importance, and shows if each train is getting better or worse. The live
page shows the real clock. The monitor never counts a train as on time if nobody has reported it, and gives no percentage for fewer than
five reports.

**What would you do next?** Get real delay records, link each rake's trips so that a late train delays its next trip, and test
the screen with a real section controller.

**Why a master and zone agents, and did it help?** Real railways are run by zones, so one agent that sees five states is not realistic.
Each zone agent sees only its own zone, and the master settles choices with trains that will soon cross a border. On 84 unseen days the
team had 0.4% less weighted delay than one agent, with a 95% interval from -1.0 to +0.1%. So I say it is as good, not better. The gain is
that no zone needs the other zones' data.

**What went wrong in training?** The first version had too few examples and got worse. With more, single choices looked better on days
kept aside, but whole days did not always improve, because a choice that helps nearby can hurt further away. So I kept a retrained zone agent only
if 40 whole validation days improved, and gave the single agent the same extra training as a fair comparison.

**What does "real time" mean here?** The clock and timetable are real. Real delays come from RailRadar when a key is set, for the stations the master asks.
Without a key, practice mode uses invented delays and says so. It gives advice only.

## Resume points
- Built a simulator of the South Indian rail network (1,768 stations, 14,050 km) running 4,337 real services from two joined public
  timetables; 97.5% of trains keep time with no simulated delays.
- Trained a reinforcement learning dispatcher in PyTorch that cut priority-weighted delay by 21.8% (95% interval 20.8 to 23.0%)
  against a tuned rule on 84 unseen simulated days, with 0 safety violations.
- Showed that the agent transfers: trained on one state only, it cut delay by 21.0% across five states.
- Built two web pages (FastAPI, JavaScript canvas): a control room with what-if tests, and a live page that joins real delay reports to
  the timetable within a budget of 500 requests a month.
- Tested a local language model for explanations and wrote a checker that rejects wrong ones.

Say "in simulation" whenever you give these numbers.
