"""The co-pilot = a proposal, a second opinion from simulation, and a rule for staying quiet."""
from __future__ import annotations

from .explain import compare, make_facts
from .policies import priority

MARGIN = 10   # weighted late minutes that must be gained before we override the simple rule


def recommend(sim, d, agent=None, margin: int = MARGIN) -> dict:
    """agent proposes, simulation tests the proposal, the normal rule is the default."""
    table = compare(sim, d)
    rule = priority(sim, d)
    proposal = agent(sim, d) if agent else min(range(len(table)), key=lambda i: table[i]["added_cost"])
    gain = table[rule]["added_cost"] - table[proposal]["added_cost"]
    override = proposal != rule and gain >= margin
    choice = proposal if override else rule
    return {"choice": choice, "rule": rule, "proposal": proposal, "gain": gain, "override": override,
            "table": table, "facts": make_facts(sim, d, choice, table)}


class Gated:
    """The co-pilot as a dispatching method, so it can be tested like the others."""
    def __init__(self, agent, margin: int = MARGIN):
        self.agent, self.margin = agent, margin

    def __call__(self, sim, d) -> int:
        if self.agent(sim, d) == priority(sim, d):
            return priority(sim, d)
        return recommend(sim, d, self.agent, self.margin)["choice"]
