"""Explain a recommendation in plain words, and check that the words are true.

    facts (from the simulator) + rules (from search) -> LLM writes -> CHECKER -> screen
                                                                        | fails
                                                                        v
                                                              fixed template text

The LLM never chooses a move. It only describes one that is already chosen and checked.
"""
from __future__ import annotations

import json
import math
import os
import re
import urllib.request
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from .policies import forecast, priority, roll

ROOT = Path(__file__).resolve().parents[2]
CLASS_NAME = {1: "premium", 2: "superfast", 3: "mail/express", 4: "passenger", 5: "freight"}


# ---------- 1. facts: what happens if we choose A, and if we choose B? ----------
def clock(t: int) -> str:
    return f"{t // 60 % 24:02d}:{t % 60:02d}"


def compare(sim, d, horizon: int = 120, base=priority) -> list[dict]:
    """Play every option forward in a copy of the railway."""
    out = []
    before = sim.cost()
    for i, k in enumerate(d.options):
        trial = forecast(sim)
        trial.apply(d, i)
        roll(trial, base, sim.t + horizon)
        out.append({"option": i, "k": k, "train": sim.day.trains[k].id, "goes_now": d.ready[i],
                    "added_cost": trial.cost() - before,
                    "late": {sim.day.trains[o].id: trial.lateness(o) for o in d.options}})
    return out


def make_facts(sim, d, choice: int, table: list[dict]) -> dict:
    others = [r for r in table if r["option"] != choice]
    rival = min(others, key=lambda r: r["added_cost"])
    names = [s.name.title() for s in sim.day.section.stations]
    train = sim.day.trains[d.options[choice]]
    other = sim.day.trains[rival["k"]]
    me = table[choice]
    return {
        "time": clock(sim.t),
        "track": f"{names[d.block]} to {names[d.block + 1]}",
        "recommended": {"train": train.id, "type": CLASS_NAME[train.cls],
                        "action": "goes now" if d.ready[choice] else "is awaited, others hold"},
        "alternative": {"train": other.id, "type": CLASS_NAME[other.cls]},
        "opposite_directions": train.dn != other.dn,
        "late_minutes_if_followed": {i: me["late"][i] for i in (train.id, other.id)},
        "late_minutes_if_alternative": {i: rival["late"][i] for i in (train.id, other.id)},
        "weighted_delay_if_followed": me["added_cost"],
        "weighted_delay_if_alternative": rival["added_cost"],
        "difference": rival["added_cost"] - me["added_cost"],
        "fog_on_track": sim.day.fog.covers(d.block, sim.t),
    }


# ---------- 2. rules: find the few that matter ----------
def terms(text: str) -> Counter:
    """Count the words, and the pairs of neighbouring words."""
    words = re.findall(r"\w\w+", text.lower())
    return Counter(words + [f"{a} {b}" for a, b in zip(words, words[1:])])


class Rules:
    """TF-IDF search in plain Python: a word that few cards share counts for more."""
    def __init__(self, path: Path = ROOT / "data" / "rules.json"):
        self.cards = json.loads(path.read_text(encoding="utf-8"))
        docs = [terms(f"{c['title']} {c['text']} {c['tags']}") for c in self.cards]
        shared = Counter(w for doc in docs for w in doc)
        self.rarity = {w: math.log((1 + len(docs)) / (1 + n)) + 1 for w, n in shared.items()}
        self.vectors = [self.vector(doc) for doc in docs]

    def vector(self, counts: Counter) -> dict[str, float]:
        v = {w: (1 + math.log(n)) * self.rarity[w] for w, n in counts.items() if w in self.rarity}
        size = math.sqrt(sum(x * x for x in v.values())) or 1.0
        return {w: x / size for w, x in v.items()}

    def scores(self, query: str) -> list[float]:
        q = self.vector(terms(query))
        return [sum(x * v.get(w, 0.0) for w, x in q.items()) for v in self.vectors]

    def search(self, query: str, top: int = 3) -> list[dict]:
        scores = self.scores(query)
        best = sorted(range(len(scores)), key=lambda i: -scores[i])[:top]
        return [self.cards[i] for i in best if scores[i] > 0]

    def for_facts(self, f: dict) -> list[dict]:
        """The rule about the track comes first, then precedence, then fog."""
        if not f.get("single_line", True):
            query = "double line double track following"
        elif f["opposite_directions"]:
            query = "single line opposite direction crossing head-on"
        else:
            query = "preceding train arrived following same direction"
        found = self.search(query, 1)
        if f["recommended"]["type"] != f["alternative"]["type"]:
            found += self.search("order of precedence priority class superfast express passenger goods", 1)
        if f["fog_on_track"]:
            found += self.search("fog speed limit visibility", 1)
        return list({r["id"]: r for r in found}.values())


# ---------- 3. words ----------
def template(f: dict, rules: list[dict]) -> str:
    """Always true, because every value is copied straight from the facts."""
    a, b = f["recommended"], f["alternative"]
    if a["action"] == "goes now":
        head = f"Send {a['train']} ({a['type']}) first from {f['track']}."
    else:
        head = f"Hold, and wait for {a['train']} ({a['type']}) to use {f['track']} first."
    head = head.replace("first from", "first on")
    if f["difference"] > 0 and min(f["weighted_delay_if_followed"], f["weighted_delay_if_alternative"]) < 0:
        why = (f"In simulation this means {f['difference']} fewer weighted late minutes than "
               f"letting {b['train']} ({b['type']}) go first.")
    elif f["difference"] > 0:
        why = (f"In simulation this adds {f['weighted_delay_if_followed']} weighted late minutes, "
               f"against {f['weighted_delay_if_alternative']} if {b['train']} ({b['type']}) goes first.")
    elif f["difference"] == 0:
        why = f"In simulation, putting {b['train']} ({b['type']}) first gives the same result."
    else:
        why = (f"Warning: in simulation, putting {b['train']} ({b['type']}) first looks better by "
               f"{-f['difference']} weighted late minutes.")
    cite = f"Rule to remember: {rules[0]['text']} [{rules[0]['id']}]" if rules else ""
    return " ".join(x for x in (head, why, cite) if x)


SYSTEM = """You explain one train dispatching recommendation to a railway controller, in simple English.
Write exactly two short sentences and nothing else: no heading, no list, no introduction.
Sentence 1: the ADVICE, with the recommended train's number and the track.
Sentence 2: what the RESULT says, with the same number and the same train numbers. Do not turn it around.
Do not add reasons, rules, numbers or opinions of your own. Do not say that anything is safe or certain."""


def brief(f: dict) -> str:
    """The facts as plain sentences. Small models read these better than raw data."""
    a, b, d = f["recommended"], f["alternative"], f["difference"]
    first = "send {} ({}) first" if a["action"] == "goes now" else "wait for {} ({}), which goes first"
    if d > 0:
        result = f"letting {a['train']} go first gives {d} fewer weighted late minutes than letting {b['train']} go first"
    elif d == 0:
        result = f"letting {b['train']} go first instead gives the same result"
    else:
        result = f"letting {b['train']} go first instead looks better by {-d} weighted late minutes"
    return (f"ADVICE: {first.format(a['train'], a['type'])}\nTRACK: {f['track']}\n"
            f"OTHER OPTION: let {b['train']} ({b['type']}) go first\nRESULT: in simulation, {result}")


def tidy(text: str) -> str:
    """Drop an introduction such as "Here is the explanation:" and list numbers."""
    lines = [re.sub(r"^\s*(?:[-*]|\d\.)\s+", "", line).strip() for line in text.replace("**", "").splitlines()]
    if len(lines) > 1 and lines[0].endswith(":"):
        lines = lines[1:]
    return " ".join(line for line in lines if line)


def load_env(path: Path = ROOT / ".env") -> None:
    """Read settings from the .env file, which is never uploaded to GitHub."""
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                key, value = line.split("=", 1)
                if not os.environ.get(key.strip()):
                    os.environ[key.strip()] = value.strip().strip('"')


def ask_llm(messages: list[dict], timeout: float = 180) -> str:
    """Works with any service that speaks the OpenAI chat format, including local Ollama."""
    url = os.environ["LLM_BASE_URL"].rstrip("/") + "/chat/completions"
    body = {"model": os.environ["LLM_MODEL"], "temperature": 0.2, "messages": messages}
    headers = {"Content-Type": "application/json"}
    if os.environ.get("LLM_API_KEY"):
        headers["Authorization"] = f"Bearer {os.environ['LLM_API_KEY']}"
    request = urllib.request.Request(url, json.dumps(body).encode(), headers)
    with urllib.request.urlopen(request, timeout=timeout) as reply:
        return json.load(reply)["choices"][0]["message"]["content"].strip()


def warm_up() -> None:
    """A model on this computer can need a minute to load, so load it before the first question."""
    load_env()
    if re.search(r"//(localhost|127\.0\.0\.1)\b", os.environ.get("LLM_BASE_URL", "")) and os.environ.get("LLM_MODEL"):
        try:
            ask_llm([{"role": "user", "content": "Reply with OK."}])
        except Exception:
            pass                            # the button reports the problem if it is still there


# ---------- 4. the checker ----------
def check(text: str, f: dict, rules: list[dict]) -> list[str]:
    """Compare every claim we can test with the facts. An empty list means it passed."""
    problems = []
    a, b = f["recommended"]["train"], f["alternative"]["train"]
    cited = re.findall(r"\[([^\]]+)\]", text)
    known = {r["id"]: r for r in rules}
    if not cited:
        problems.append("no rule cited")
    problems += [f"cites a rule it was not given: {c}" for c in cited if c not in known]

    body = re.sub(r"\[[^\]]+\]", " ", text)
    allowed = {a, b, f["time"]}
    for key in ("weighted_delay_if_followed", "weighted_delay_if_alternative", "difference"):
        allowed.add(str(abs(f[key])))
    for key in ("late_minutes_if_followed", "late_minutes_if_alternative"):
        allowed |= {str(v) for v in f[key].values()}
    for c in cited:
        if c in known:
            allowed |= set(re.findall(r"\d+", known[c]["text"]))
    for token in re.findall(r"\b[A-Z]?\d[\d:.,]*\b", body.replace(a, " ").replace(b, " ")):
        token = token.rstrip(".,:")
        if token not in allowed:
            problems.append(f"number not in the facts: {token}")

    # Right numbers on the wrong train? The total closest to a train must be its own.
    totals = {str(f["weighted_delay_if_followed"]): a, str(f["weighted_delay_if_alternative"]): b}
    if len(totals) == 2:
        for sentence in re.split(r"(?<=[.!?])\s", body):
            spots = {n: m.start() for n in totals if (m := re.search(rf"(?<!\S){n}\b", sentence))}
            if len(spots) == 2:
                for train in (a, b):
                    if train in sentence:
                        place = sentence.index(train)
                        nearest = min(spots, key=lambda n: abs(spots[n] - place))
                        if totals[nearest] != train:
                            problems.append(f"the total {nearest} is attached to the wrong train")

    # The size of the gain must be there, and must belong to the right train.
    d = f["difference"]
    if d:
        size = str(abs(d))
        winner, loser = (a, b) if d > 0 else (b, a)
        if not re.search(rf"(?<!\S){size}\b", body) and not all(re.search(rf"(?<!\S){n}\b", body) for n in totals):
            problems.append("does not say how much the two options differ")
        late = {str(v) for key in ("late_minutes_if_followed", "late_minutes_if_alternative") for v in f[key].values()}
        if size not in late and re.search(rf"(?<!\S){size}[- ]min", body):
            problems.append(f"{size} is a weighted total, not one train's delay")
        for sentence in re.split(r"(?<=[.!?])\s", body):
            if not re.search(rf"(?<!\S){size}\b", sentence):
                continue
            if size not in late | set(totals) and not re.search(r"\b(fewer|less|better|more|worse)\b", sentence, re.I):
                problems.append(f"does not say that {size} is a difference (use fewer or better)")
            named = re.findall(rf"\b(?:{a}|{b})\b", sentence)
            if re.search(r"\b(more|worse)\b", sentence, re.I) and named and named[0] == winner:
                problems.append("gives the loss to the wrong train")
            if re.search(r"\b(fewer|less|better)\b", sentence, re.I):
                head, _, tail = re.sub(r"\b(compared (?:to|with)|than)\b", "|", sentence, flags=re.I).partition("|")
                if (loser in head and winner not in head) or (winner in tail and loser not in tail):
                    problems.append("gives the gain to the wrong train")

    first = re.split(r"(?<=[.!?])\s", body.strip())[0]
    if a not in first:
        problems.append("first sentence does not name the recommended train")
    elif b in first and first.index(b) < first.index(a) and not re.search(r"hold|wait|before|ahead", first, re.I):
        problems.append("first sentence puts the wrong train first")
    if re.search(rf"\b(send|let(ting)?)\s+(train\s+)?{b}\b|\b{b}\b[^.,]*\bgo(es)? first", first, re.I):
        problems.append(f"first sentence lets {b} go first, but {a} goes first")
    if (m := re.search(rf"\b(hold|stop|keep)\b([^.,]*?)\b{a}\b", first, re.I)) and not re.search(r"wait|for", m[2], re.I):
        problems.append(f"{a} goes first, so it is not the train to hold")
    if f["difference"] <= 0 and re.search(r"\b(saves?|reduces?|less delay|better than)\b", body, re.I) \
            and not re.search(r"warning|same|as good|alternative", body, re.I):
        problems.append("claims a benefit that the simulation does not show")
    if re.search(r"\b(guarantee[sd]?|certain(ly)?|definitely|100%)\b", body, re.I):
        problems.append("sounds more certain than a simulation can be")
    return problems


@dataclass
class Explanation:
    text: str
    source: str            # "LLM, checked" or "template"
    problems: list[str]    # why an LLM text was rejected
    rules: list[dict]
    rejected: str = ""


def explain(f: dict, book: Rules, use_llm: bool = True) -> Explanation:
    load_env()
    rules = book.for_facts(f)
    safe = template(f, rules)
    if not use_llm or not os.environ.get("LLM_BASE_URL") or not os.environ.get("LLM_MODEL"):
        return Explanation(safe, "template", [], rules)
    talk = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": brief(f)}]
    rule = f" Rule to remember: {rules[0]['text']} [{rules[0]['id']}]" if rules else ""     # word for word, never from the LLM
    text, problems = "", []
    try:
        for _ in range(2):                  # one more chance after a mistake
            said = tidy(ask_llm(talk))
            text = said + rule
            problems = check(text, f, rules)
            if not problems:
                return Explanation(text, "LLM, checked", [], rules)
            talk += [{"role": "assistant", "content": said},
                     {"role": "user", "content": f"Not accepted: {'; '.join(problems)}. Write both sentences again."}]
    except Exception as error:              # no connection, wrong key, slow model ...
        return Explanation(safe, "template", [f"LLM not available: {type(error).__name__}"], rules)
    return Explanation(safe, "template", problems, rules, rejected=text)
