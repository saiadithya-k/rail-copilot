"""Attack the fact checker: break true explanations on purpose and count what it catches."""
import json
import random
import re
from pathlib import Path

from railcopilot.copilot import recommend
from railcopilot.explain import Rules, check, template
from railcopilot.scenario import make_day
from railcopilot.sim import Sim

book, rng = Rules(), random.Random(0)


def wrong_number(t, f, r):
    n = str(f["weighted_delay_if_followed"])
    return re.sub(rf"adds {n}\b", f"adds {int(n) + rng.randint(1, 40)}", t)


def invented_rule(t, f, r):
    return t.replace(f"[{r[0]['id']}]", f"[GR {rng.randint(10, 18)}.{rng.randint(1, 30):02d}]")


def swapped_trains(t, f, r):
    a, b = f["recommended"]["train"], f["alternative"]["train"]
    return t.replace(a, "@").replace(b, a).replace("@", b)


def swapped_numbers(t, f, r):
    a, b = f["weighted_delay_if_followed"], f["weighted_delay_if_alternative"]
    return t.replace(f"adds {a} ", "adds @ ").replace(f"against {b} ", f"against {a} ").replace("@", str(b))


def overclaim(t, f, r):
    return t + " This will definitely work."


if __name__ == "__main__":
    attacks = [wrong_number, invented_rule, swapped_trains, swapped_numbers, overclaim]
    tried, caught, false_alarm, clean = {a.__name__: 0 for a in attacks}, {a.__name__: 0 for a in attacks}, 0, 0
    for seed in range(60):
        sim = Sim(make_day(seed, ["none", "light", "dense"][seed % 3], "heavy"))
        while (d := sim.next_decision()) is not None:
            r = recommend(sim, d)
            f = r["facts"]
            if f["difference"] > 0:
                rules = book.for_facts(f)
                text = template(f, rules)
                clean += 1
                false_alarm += bool(check(text, f, rules))
                for a in attacks:
                    bad = a(text, f, rules)
                    if bad != text:
                        tried[a.__name__] += 1
                        caught[a.__name__] += bool(check(bad, f, rules))
            sim.apply(d, r["choice"])
    report = {"true texts": clean, "true texts rejected": false_alarm,
              "caught %": {k: round(100 * caught[k] / tried[k], 1) for k in tried}, "tried": tried}
    out = Path(__file__).resolve().parents[1] / "results" / "checker.json"
    out.write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
