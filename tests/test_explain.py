import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from railcopilot.copilot import recommend
from railcopilot.explain import Rules, check, explain, template
from railcopilot.scenario import make_day
from railcopilot.sim import Sim

BOOK = Rules()


def example():
    sim = Sim(make_day(7, "dense", "heavy"))
    while (d := sim.next_decision()) is not None:
        r = recommend(sim, d)
        if r["facts"]["difference"] > 20:
            return r["facts"]
        sim.apply(d, r["choice"])


F = example()
RULES = BOOK.for_facts(F)
GOOD = template(F, RULES)


def test_template_always_passes():
    assert check(GOOD, F, RULES) == []


def test_invented_number_is_caught():
    assert check(GOOD + " It saves 9999 minutes.", F, RULES)


def test_invented_rule_is_caught():
    assert check(GOOD + " [GR 99.99]", F, RULES)


def test_missing_rule_is_caught():
    assert "no rule cited" in check(GOOD.split("Rule to remember")[0], F, RULES)


def test_rule_search_finds_fog():
    assert BOOK.search("fog speed limit")[0]["id"] == "FOG-75"


def with_fake_llm(monkeypatch, answer):
    class Fake(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            body = json.dumps({"choices": [{"message": {"content": answer}}]}).encode()
            self.send_response(200); self.end_headers(); self.wfile.write(body)

        def log_message(self, *a):
            pass
    server = HTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("LLM_BASE_URL", f"http://127.0.0.1:{server.server_port}/v1")
    monkeypatch.setenv("LLM_MODEL", "fake")
    try:
        return explain(F, BOOK)
    finally:
        server.shutdown()


def test_true_llm_text_is_shown(monkeypatch):
    assert with_fake_llm(monkeypatch, GOOD).source == "LLM, checked"


def test_false_llm_text_is_replaced(monkeypatch):
    out = with_fake_llm(monkeypatch, "Send 99999 first, it saves 500 minutes. [GR 1.1]")
    assert out.source == "template" and out.text == GOOD and out.problems


def test_no_connection_still_works(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "http://127.0.0.1:9/v1")
    monkeypatch.setenv("LLM_MODEL", "x")
    assert explain(F, BOOK).text == GOOD


# Mistakes that a real model (Llama 3.1 8B) made on real decisions from this project.
LATE = {"20677": 90, "43703": 62}
REAL = {"time": "06:07", "track": "Basin Bridge Jn to Vyasarpadi Jeeva",
        "recommended": {"train": "20677", "type": "premium", "action": "is awaited, others hold"},
        "alternative": {"train": "43703", "type": "passenger"}, "opposite_directions": False,
        "late_minutes_if_followed": LATE, "late_minutes_if_alternative": LATE,
        "weighted_delay_if_followed": 9708, "weighted_delay_if_alternative": 9693, "difference": -15,
        "fog_on_track": False, "single_line": False}
WAIT = "Wait for 20677 (premium), which goes first. "


@pytest.mark.parametrize("words, ok", [
    (WAIT + "Letting 43703 go first instead looks better by 15 weighted late minutes.", True),
    ("Hold 20677 (premium), and let 43703 go first. Letting 43703 go first looks better by 15 weighted late minutes.", False),
    ("Hold the 20677 and let it go first. Letting 43703 go first looks better by 15 weighted late minutes.", False),
    (WAIT + "Letting 43703 go first instead results in 15 weighted late minutes.", False),
    (WAIT + "Letting 43703 go first gives a 15-minute delay for 43703, which is better.", False),
    (WAIT + "Letting 20677 go first looks better by 15 weighted late minutes than letting 43703 go first.", False),
    (WAIT + "The other train may also go.", False),
    (WAIT + "Letting 43703 go first would result in 15 more late minutes for 20677.", False),
    (WAIT + "Letting 20677 go first gives 15 more weighted late minutes than letting 43703 go first.", True),
])
def test_mistakes_of_a_real_model(words, ok):
    rules = BOOK.for_facts(REAL)
    assert (check(f"{words} [{rules[0]['id']}]", REAL, rules) == []) == ok


def test_a_rejected_answer_gets_one_more_try(monkeypatch):
    import railcopilot.explain as ex
    answers = iter(["Send 99999 first.", WAIT + "Letting 43703 go first instead looks better by 15 weighted late minutes."])
    monkeypatch.setenv("LLM_BASE_URL", "http://fake"); monkeypatch.setenv("LLM_MODEL", "fake")
    monkeypatch.setattr(ex, "ask_llm", lambda talk: next(answers))
    out = explain(REAL, BOOK)
    assert out.source == "LLM, checked" and out.rules[0]["text"] in out.text
