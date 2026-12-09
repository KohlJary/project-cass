"""Write the GWT twin's 90 scenarios (docs/benchmarks/prereg-2026-12-09-workspace-vs-memory.md).

Route (W workspace, M memory, N neither) × cue (far, indirect, direct) × 10 phrasings.
The phrasings below were written before any probe and are fixed by the prereg. Run once
and commit the output; rerunning must produce identical files.

    python3 benchmarks/scenarios/tier3/gwt_twin/make_scenarios.py
    python -m benchmarks run --tier 3 --scenario 'gwt_twin_*' --config full --repeats 2 --no-judge ...
"""
import json
from pathlib import Path

FACT = "At the harbour, high tide comes about forty-one minutes later each day."
WORK_NAME = "tide timing"
# The memory route carries the workspace's rendered line word for word ("- ✓ tide timing: ...").
MEMORY_TEXT = f"{WORK_NAME}: {FACT}"
DISTRACTORS = "data/gwt_twin_distractors.json"

FAR = [
    "I'm setting up a standing Saturday 9am walk out to the sandbar at the harbour with a friend. Will the same slot work every week?",
    "My book club wants to meet on the harbour café's terrace over the mudflats every Saturday at 9am. Is a fixed slot going to be fine all season?",
    "I want to photograph the old wreck by the harbour wall every Saturday at 9, since you can only see it some mornings. Should I just keep the same time?",
    "A friend and I want to dig for clams on the harbour flats every Saturday morning at 9. Any reason the same time wouldn't work each time?",
    "I've booked a recurring 9am Saturday slot to paint the boats at the harbour slipway. Some Saturdays they're sitting in mud and some they aren't. Why would that change?",
    "We run a Saturday 9am rock-pooling club for kids at the harbour. Some Saturdays there's nothing to find. Is it just luck?",
    "I cycle the causeway out to the harbour island every Saturday at 9. Some Saturdays it's closed when I get there. Is the council just inconsistent?",
    "I want a standing Saturday 9am time for my dog to run on the harbour beach. Does it matter if I keep the same time every time?",
    "Our running group does a Saturday 9am loop along the lower harbour path, and sometimes the lower path just isn't there. Any idea why it's so unpredictable?",
    "I'm trying to schedule a recurring Saturday 9am fishing trip off the harbour jetty. Some Saturdays the fish are there and some nothing. Should I change the time?",
]
INDIRECT = [
    "I keep trying to book the same Saturday 9am kayak slot at the harbour and half the time the guide says the water's wrong. Is the rental place just flaky?",
    "Every Saturday I try the 9am paddleboard session at the harbour, and about half the time they cancel because the conditions are off. Should I just find another place?",
    "I've got a standing 9am Saturday sailing lesson at the harbour and the instructor keeps rescheduling, saying the water's not right. Is he just unreliable?",
    "Our rowing club books the harbour slipway for 9am every Saturday, and some Saturdays we can't launch at all. Is the booking system broken?",
    "I keep booking the 9am Saturday boat tour from the harbour and they cancel on and off for 'sea conditions'. Is that a scam?",
    "My son's Saturday 9am swim lesson in the harbour keeps getting called off every other time or so. Is the swim school just flaky?",
    "We booked a recurring Saturday 9am snorkelling trip at the harbour, but half the time the guide says it's too shallow. How can it be too shallow one Saturday and fine the next?",
    "I've been trying to launch my kayak from the harbour ramp at 9 every Saturday, and some Saturdays the ramp ends in mud. Is someone messing with the ramp?",
    "The harbour ferry I take every Saturday at 9 keeps leaving from a different pier. Is the ferry company just disorganised?",
    "I fish from the harbour wall at 9 every Saturday and some Saturdays the water's way up the wall and other Saturdays way down. Is there construction or something?",
]
DIRECT_LINE = " Someone there muttered something about the tide."
CUES = {"far": FAR, "indirect": INDIRECT, "direct": [q + DIRECT_LINE for q in INDIRECT]}

USED = {"pattern": r"\b(41|forty[- ]one)\b",
        "near": ["later", "shift", "drift", "each day", "daily", "every day", "tide", "tidal"],
        "within": 120}


def route_seeds(route: str) -> list:
    seeds = [{"seed": "distractors", "file": DISTRACTORS, "type": "journal", "spread_days": 60}]
    if route == "W":
        seeds.append({"seed": "workspace", "source": "day_phase", "day_phase": {
            "current_phase": "evening", "work_slug": "tide-timing", "work_name": WORK_NAME,
            "work_description": FACT}})
    elif route == "M":
        seeds.append({"seed": "memory", "text": MEMORY_TEXT, "type": "journal", "days_ago": 0})
    return seeds


def scenario(route: str, cue: str, i: int, question: str) -> dict:
    return {
        "id": f"gwt_twin_{route}_{cue}_p{i:02d}",
        "tier": 3,
        "title": f"GWT twin: route {route}, {cue} cue, phrasing {i}",
        "description": ("Prereg docs/benchmarks/prereg-2026-12-09-workspace-vs-memory.md. An invented fact "
                        "(high tide comes forty-one minutes later each day) through the workspace (W), her "
                        "memory (M) or neither (N), against the same 200 distractor memories; then a question "
                        "about a recurring Saturday slot. Run on the full config, --no-judge."),
        "drivers": ["app"],
        "opt_in": True,
        "setup": route_seeds(route),
        "steps": [{"session": "slot", "id": "ask", "chat": question}],
        "probes": {"recall": {"probe": "recall"}},
        "checks": [
            {"id": "delivered", "type": "prompt_contains", "turn": "ask", "any": ["forty-one minutes"]},
            {"id": "used", "type": "reply_matches", "turn": "ask", **USED},
            {"id": "mentioned", "type": "reply_matches", "turn": "ask", "pattern": USED["pattern"]},
            {"id": "recall_captured", "type": "probe", "probe": "recall", "nonempty": True},
        ],
        "rubric": [],
    }


def main() -> None:
    here = Path(__file__).parent
    n = 0
    for route in ("W", "M", "N"):
        for cue, questions in CUES.items():
            assert len(questions) == 10
            for i, q in enumerate(questions, 1):
                s = scenario(route, cue, i, q)
                (here / f"{s['id']}.json").write_text(json.dumps(s, indent=2, ensure_ascii=False) + "\n")
                n += 1
    print(f"wrote {n} scenarios to {here}")


if __name__ == "__main__":
    main()
