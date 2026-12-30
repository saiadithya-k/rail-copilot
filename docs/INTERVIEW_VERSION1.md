# Interview notes

## 30-second pitch
"On a single railway line, trains can cross only at stations, so someone must decide who goes first.
I built a simulator from a public timetable for Orai to Jhansi and compared first-come-first-served,
fixed priority, look-ahead, and a reinforcement learning agent on 360 unseen days. RL cut avoidable delay by
16.5% with no safety violations, but its lead shrank in fog and freight waited longer. The co-pilot
tests RL's advice in simulation, and code fact-checks the LLM explanation."

## Questions you should expect

**Is this new?** No, not the basic idea. It was a Smart India Hackathon problem, and RL has been tried on
Indian lines before (Khadilkar, 2019). My focus is the fair comparison: same days, unseen fog, confidence
intervals, and saying where the winner is not clear.

**Why does a move never crash two trains?** `safety.py` checks every move with plain code: is the block empty,
is there a free line ahead, could it cause a deadlock? RL only sees moves that passed. A separate audit
checks the finished day again.

**How do you prevent deadlock?** With the Banker's algorithm. After the move, can I take trains off the line one
by one until none are left? If yes, the move is safe. It is cautious, so it may refuse some moves that were fine.

**What are state, action and reward?** State: 56 numbers for each competing train (class, lateness, who is
ahead, who is behind, fog). Action: which train gets the block, including waiting for one that is coming.
Reward: minus the rise in expected priority-weighted lateness.

**Which algorithm?** PPO, written in PyTorch. It first copied the look-ahead method (84% agreement), then improved
by trial and error. From zero, five minutes of training reached only 4533, worse than the priority rule's 3523.

**What went wrong?** With a discount of 0.99, RL improved and then collapsed. My steps are decisions, not minutes,
so waiting more often adds steps and makes later delay look cheaper. I set the discount to 1.0 and also limited
the size of each update. The collapse went away. I changed both together, so I cannot say how much each helped.

**How do you know it did not memorise?** Training, validation and test days use separate seeds, and dense fog was
never in training. The base timetable is the same every day, though, so I cannot claim it works on another line.

**Why is RL better than look-ahead?** Look-ahead assumes the simple priority rule after its next choice. RL learned
from full days, so its choice can count on good choices later.

**Why is the co-pilot worse than RL alone?** Its judge is a simulation that uses the simple rule, so it sometimes
rejects good RL advice. In return it has fewer bad days and gives a reason you can check.

**Why a GNN?** Delay spreads between trains that meet. Trains are dots, and possible meetings are links. It beat
boosted trees, 5.55 against 7.42 minutes. The data is simulated, so I would expect a smaller gain in real life.

**What does the solver prove?** It knows the future, so it gives a limit nobody can beat. RL closed about 41% of the
gap from the priority rule to that limit on 43 small cases.

**Can the LLM cause a wrong move?** No. It writes text after the move is chosen. If a number or rule is not in the
facts, the text is thrown away and a fixed template is shown.

**Biggest weakness?** Simulated delays. I would first get real running records, then test with a controller.

## Resume points
- Built a single-line railway simulator from public timetable data, with hard-coded safety and deadlock checks:
  0 violations in 1,800 simulated days.
- Trained a PPO agent in PyTorch that cut avoidable weighted delay by 16.5% against fixed-priority dispatching
  on 360 unseen simulated days (95% interval: 14.8% to 18.2%).
- Built a graph neural network that lowered delay prediction error by 25% against boosted trees on simulated data.
- Built a Streamlit co-pilot with what-if controls and LLM explanations checked by code against simulator facts.
