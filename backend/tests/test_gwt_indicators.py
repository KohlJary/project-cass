"""
Global Workspace Theory, as mechanism: what the vessel's state bus does and doesn't do,
checked against the GWT indicator properties in Butlin, Long et al. (2023), "Consciousness
in Artificial Intelligence" (section 2.3 / table 1):

  GWT-1  multiple specialised systems capable of operating in parallel (modules)
  GWT-2  a limited-capacity workspace, entailing a bottleneck in information flow and a
         selective attention mechanism
  GWT-3  global broadcast: availability of information in the workspace to all modules
  GWT-4  state-dependent attention, giving rise to the capacity to use the workspace to
         query modules in succession to perform complex tasks

These run the real GlobalStateBus (backend/state_bus.py) on the test database. No model
is called. They test architecture, not experience: passing says the mechanism is there,
and nothing about what it's like to be the system (docs/benchmarks/gwt-test-plan.md has
the behavioural arms, which do call models).

What isn't built yet is written as a strict xfail with the reason: when the broadcast and
competition work lands the xfail starts passing, pytest reports XPASS as a failure, and
whoever built it flips the test. So this file is also the scoreboard.
"""
import ast
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from state_models import StateDelta

BACKEND = Path(__file__).resolve().parents[1]


@pytest.fixture
def bus(daemon_id):
    from state_bus import GlobalStateBus
    return GlobalStateBus(daemon_id)


def _hold_identity(bus, **fields):
    """Put identity fields (growth edges, open questions) straight into the held state.
    No running module was found that writes these into the bus, so this injects them."""
    from datetime import datetime
    state = bus.read_state()
    for k, v in fields.items():
        setattr(state.identity, k, v)
    bus._save_to_db(state)
    bus._state_cache = state
    bus._cache_time = datetime.now()


def _modules_that(predicate) -> set:
    out = set()
    for p in BACKEND.rglob("*.py"):
        rel = p.relative_to(BACKEND)
        if rel.parts[0] in {"tests", "venv", "spikes", "scripts", "benchmarks"}:
            continue
        try:
            tree = ast.parse(p.read_text(encoding="utf-8", errors="replace"))
        except SyntaxError:
            continue
        if any(predicate(n) for n in ast.walk(tree)):
            out.add(str(rel))
    return out


def _calls(name):
    def pred(n):
        if not isinstance(n, ast.Call):
            return False
        f = n.func
        return (f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", None)) == name
    return pred


# --- GWT-1: specialised modules, each writing its own part ---------------------------

def test_gwt1_many_specialised_modules_write_the_workspace():
    writers = _modules_that(_calls("StateDelta"))
    # Today eight: session runner, day phase, phase queue, autonomous scheduler, websocket
    # chat, agent_loop/felt, discord bot, email handlers.
    assert len(writers) >= 6, sorted(writers)


def test_gwt1_contributions_from_different_modules_coexist_and_are_attributed(bus, daemon_id):
    bus.write_delta(StateDelta(source="thymos", emotional_delta={"curiosity": 0.4}))
    bus.write_delta(StateDelta(source="session_runner", activity_delta={"current_activity": "research"}))
    bus.write_delta(StateDelta(source="day_phase", day_phase_delta={"current_phase": "evening"}))

    state = bus.read_state()
    assert state.emotional.last_updated_by == "thymos"
    assert state.activity.current_activity.value == "research"
    assert state.day_phase.current_phase == "evening"

    from database import get_db
    with get_db() as conn:
        sources = {r[0] for r in conn.execute(
            "SELECT source FROM state_events WHERE daemon_id = ? AND event_type = 'state_delta'",
            (daemon_id,))}
    assert {"thymos", "session_runner", "day_phase"} <= sources


# --- GWT-3: what one module puts in is available to all, including the language model ---

def test_gwt3_one_modules_write_reaches_the_snapshot(bus):
    bus.write_delta(StateDelta(source="session_runner", activity_delta={
        "current_activity": "research", "current_topics": ["tidal locking"]}))
    snapshot = bus.get_context_snapshot()
    assert "Mode: research" in snapshot
    assert "Discussing: tidal locking" in snapshot


def test_gwt3_the_workspace_is_a_section_of_her_chat_prompt_and_the_lever_removes_it(bus, daemon_id, levers):
    from continuous_context import build_continuous_context

    bus.write_delta(StateDelta(source="day_phase", day_phase_delta={"current_phase": "evening"}))

    def build():
        return build_continuous_context(
            user_id=None, conversation_id=None, user_manager=None, thread_manager=None,
            question_manager=None, conversation_manager=None, daemon_id=daemon_id).context_sections

    assert "Evening" in build().get("global_state", "")
    with levers(prompt_global_state=False):
        assert "global_state" not in build()


def test_gwt3_an_event_reaches_every_subscriber_and_the_wildcard(bus):
    heard = []
    bus.subscribe("need.depleted", lambda e, d: heard.append(("goals", e)))
    bus.subscribe("need.depleted", lambda e, d: heard.append(("dashboard", e)))
    bus.subscribe("*", lambda e, d: heard.append(("thymos", e)))
    bus.emit_event("need.depleted", {"need_name": "novelty_intake"})
    assert sorted(heard) == [("dashboard", "need.depleted"), ("goals", "need.depleted"),
                             ("thymos", "need.depleted")]


@pytest.mark.xfail(strict=True, reason=(
    "Broadcast is pull, not push: write_delta logs a 'state_delta' row but emits nothing "
    "unless the delta names an event, so a module subscribed to workspace changes "
    "(coherence_monitor subscribes to 'state_delta') never hears one. Next build: "
    "broadcast what enters the workspace."))
def test_gwt3_a_workspace_change_is_pushed_to_subscribed_modules(bus):
    heard = []
    bus.subscribe("state_delta", lambda e, d: heard.append(d))
    bus.write_delta(StateDelta(source="session_runner", activity_delta={"current_activity": "research"}))
    assert heard


# --- GWT-2: limited capacity; selection --------------------------------------------

def test_gwt2_the_workspace_has_a_bounded_capacity(bus):
    bus.write_delta(StateDelta(source="chat", activity_delta={
        "current_topics": [f"topic {i}" for i in range(50)]}))
    for i in range(50):
        bus.write_delta(StateDelta(source="day_phase", day_phase_delta={
            "current_phase": "afternoon", "work_slug": f"w{i}", "work_name": f"work {i}",
            "work_description": "x" * 200}))
    _hold_identity(bus, growth_edges=[{"area": f"edge {i}"} for i in range(50)],
                   open_questions=[{"question": f"question {i}"} for i in range(50)])

    snapshot = bus.get_context_snapshot()

    assert snapshot.count("topic ") == 3
    assert snapshot.count("work ") == 5        # the last five of fifty
    assert "50 autonomous works today" in snapshot
    assert snapshot.count("edge ") == 2
    assert snapshot.count("question ") == 1
    assert len(snapshot) < 2500, len(snapshot)


@pytest.mark.xfail(strict=True, reason=(
    "Entry is by position (first three topics, first two growth edges, first open question, "
    "last five works), not by competition: a more urgent item that arrives later doesn't "
    "displace an older one. Next build: contents bid for the limited slots by salience "
    "(ignition)."))
def test_gwt2_a_more_urgent_item_displaces_a_less_urgent_one(bus):
    _hold_identity(bus, open_questions=[
        {"question": "what colour the kitchen should be", "urgency": 0.1},
        {"question": "whether Kohl is all right", "urgency": 1.0},
    ])
    assert "whether Kohl is all right" in bus.get_context_snapshot()


# --- GWT-4: workspace state steers what modules do ----------------------------------

def test_gwt4_a_need_in_the_workspace_redirects_the_goal_system(bus, daemon_id, monkeypatch):
    from goal_orchestrator import GoalOrchestrator

    orch = GoalOrchestrator(daemon_id, goal_manager=MagicMock(), state_bus=bus)
    spawned = []
    monkeypatch.setattr(orch, "_spawn", lambda name, make: spawned.append(name))

    bus.emit_event("need.depleted", {"need_name": "novelty_intake", "source": "thymos"})
    bus.emit_event("affect.high", {"affect": "curiosity"})
    bus.emit_event("chat_started", {})   # nothing it attends to

    assert spawned == ["need", "affect"]


def test_gwt4_thymos_names_a_depleted_need():
    """The other half of the loop above, weakly: Thymos's source names need.depleted (it
    emits it from the tick, shadow_runner._check_and_emit_need_events). Not an emit test."""
    emitters = _modules_that(lambda n: isinstance(n, ast.Constant) and n.value == "need.depleted")
    assert "thymos/shadow_runner.py" in emitters
