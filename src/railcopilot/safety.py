"""Hard safety rules. Plain code only: no learning, no LLM, no exceptions.

Every move, from every method, must pass `check_move`. The simulator refuses to run a
move that fails. `audit` then re-checks the finished day from its log, separately.
"""
from __future__ import annotations

CLEARANCE = 2   # ASSUMED minutes between one train clearing a block and the next entering


class UnsafeMove(Exception):
    pass


def check_move(sim, k: int) -> str | None:
    """Return the reason a move is unsafe, or None if it is safe."""
    train = sim.day.trains[k]
    if sim.status[k] != sim.WAIT:
        return "train is not standing at a station"
    if sim.ready[k] > sim.t:
        return "train is not ready to leave yet"
    here = sim.pos[k]
    block = min(train.path[here], train.path[here + 1])
    if sim.in_block[block] is not None:                            # General Rule 8.01
        return f"block is occupied by {sim.day.trains[sim.in_block[block]].id}"
    if sim.t < sim.clear_at[block]:
        return "block was cleared too recently"
    ahead = train.path[here + 1]
    if sim.is_inner(ahead) and sim.used[ahead] >= sim.lines[ahead]:
        return "no free line at the next station"
    if would_deadlock(sim, k):
        return "move could lead to a deadlock"
    return None


def would_deadlock(sim, mover: int) -> bool:
    """Could trains end up blocking each other for ever after this move?

    Idea (the Banker's algorithm from operating systems): pretend the move is done.
    Look for any train that could now run all the way out, take it off the line, and
    repeat. If every train can be taken off, a way out exists, so the move is safe.
    This is cautious: it may refuse a few moves that would have been fine.
    """
    used = list(sim.used)
    left = []
    for k in sim.on_line:
        path, at = sim.day.trains[k].path, sim.pos[k]
        if sim.status[k] == sim.RUN:
            at += 1                              # a running train already holds a line ahead
        if k != mover:
            left.append((path, at))
    path, at = sim.day.trains[mover].path, sim.pos[mover]
    if sim.is_inner(path[at]):
        used[path[at]] -= 1
    at += 1
    if sim.is_inner(path[at]):
        used[path[at]] += 1
    left.append((path, at))

    lines, inner = sim.lines, sim.is_inner
    while left:
        stuck = []
        for path, at in left:
            if all(used[s] < lines[s] for s in path[at + 1:-1]):
                if inner(path[at]):
                    used[path[at]] -= 1          # this train can leave: free its line
            else:
                stuck.append((path, at))
        if len(stuck) == len(left):
            return True
        left = stuck
    return False


def audit(day, log: list[dict]) -> list[str]:
    """Independent check of a finished day. An empty list means no violations."""
    problems = []
    n = len(day.section.stations)
    by_block: dict[int, list] = {}
    changes: dict[int, list] = {}
    for e in log:
        by_block.setdefault(e["block"], []).append(e)
        changes.setdefault(e["to"], []).append((e["enter"], 1))       # line reserved
        changes.setdefault(e["from"], []).append((e["enter"], -1))    # line released
    for block, runs in by_block.items():
        runs.sort(key=lambda e: e["enter"])
        for x, y in zip(runs, runs[1:]):
            if y["enter"] < x["leave"] + CLEARANCE:
                problems.append(f"block {block}: {x['train']} and {y['train']} too close")
    for s, events in changes.items():
        if 0 < s < n - 1:
            count = 0
            for _, step in sorted(events):       # releases (-1) sort before entries (+1)
                count += step
                if count > day.section.stations[s].lines:
                    problems.append(f"station {s}: more trains than lines")
    legs = {t.id: 0 for t in day.trains}
    for e in log:
        legs[e["train"]] += 1
    problems += [f"{t} did not finish" for t, c in legs.items() if c != n - 1]
    return problems
