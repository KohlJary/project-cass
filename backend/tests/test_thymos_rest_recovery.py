"""Rest recovery (fix/thymos-rest-recovery, 2026-12-09).

cognitive_rest decayed 24/7, nothing ever applied idle.period, and coupling ran
once per tick plus once per bus event, unscaled, so high_fatigue and
low_cognitive_rest pinned rest at 0 and fatigue at 1 through a conversation.
Meanwhile every dip below 0.60 auto-approved an "Address cognitive fatigue"
goal, about six a day. Synthetic state only: persistence is stubbed out.
"""
import asyncio

import pytest

from thymos import persistence
from thymos import shadow_runner as sr
from thymos.dynamics import AffectNeedDynamics
from thymos.affect_vector import AffectVector
from thymos.needs_register import NeedsRegister


@pytest.fixture
def runner(monkeypatch):
    monkeypatch.setattr(persistence, "load_thymos_state", lambda *a, **k: None)
    monkeypatch.setattr(persistence, "save_thymos_state", lambda *a, **k: None)
    monkeypatch.setattr(persistence, "save_thymos_snapshot", lambda *a, **k: None)
    monkeypatch.setattr(sr, "_is_night", lambda: False)
    r = sr.ThymosRunner(daemon_id="test", auto_care_enabled=False)
    clock = {"t": 0.0}
    r._clock = lambda: clock["t"]
    r._last_conversation_at = 0.0
    r._clock_state = clock
    return r


def _advance(r, minutes):
    r._clock_state["t"] += minutes * 60


class _Bus:
    def __init__(self):
        self.events = []

    def emit_event(self, event_type, data):
        self.events.append((event_type, data))


# --- coupling ---------------------------------------------------------------

@pytest.mark.unit
def test_coupling_scales_with_elapsed_time():
    affect, needs = AffectVector(), NeedsRegister()
    affect.state.fatigue = 0.9
    d = AffectNeedDynamics(coupling_strength=0.1)
    _, one_min = d.apply_coupling(affect, needs, hours=1 / 60)
    _, unscaled = d.apply_coupling(affect, needs)
    _, one_hour = d.apply_coupling(affect, needs, hours=1.0)
    assert one_min.deltas["cognitive_rest"] == pytest.approx(unscaled.deltas["cognitive_rest"])
    assert one_hour.deltas["cognitive_rest"] == pytest.approx(60 * one_min.deltas["cognitive_rest"])
    assert one_hour.deltas["cognitive_rest"] == pytest.approx(-0.18)


@pytest.mark.unit
def test_events_no_longer_run_coupling(runner):
    runner.affect.state.fatigue = 0.95
    runner.needs.state.cognitive_rest.current = 0.5
    for _ in range(50):
        asyncio.run(runner.process_event("memory.conversation.stored", {}))
    # An unmapped bus event changes nothing; before, each one drained rest.
    assert runner.needs.state.cognitive_rest.current == pytest.approx(0.5)
    assert runner.affect.state.fatigue == pytest.approx(0.95)


@pytest.mark.unit
def test_a_conversation_exchange_costs_only_its_event_deltas(runner):
    runner.affect.state.fatigue = 0.95
    runner.needs.state.cognitive_rest.current = 0.5
    asyncio.run(runner.process_event("conversation.message_added", {"role": "user"}))
    asyncio.run(runner.process_event("conversation.message_added", {"role": "assistant"}))
    assert runner.needs.state.cognitive_rest.current == pytest.approx(0.5 - 0.02 - 0.03)


# --- idle recovery ----------------------------------------------------------

@pytest.mark.unit
def test_idle_period_once_per_thirty_quiet_minutes(runner):
    applied = []
    real = runner.process_event

    async def spy(event_type, data):
        if event_type == "idle.period":
            applied.append(data)
        await real(event_type, data)

    runner.process_event = spy
    _advance(runner, 29)
    asyncio.run(runner._apply_idle_recovery())
    assert applied == []
    _advance(runner, 1)
    asyncio.run(runner._apply_idle_recovery())
    asyncio.run(runner._apply_idle_recovery())  # same stretch: not twice
    assert len(applied) == 1
    _advance(runner, 60)  # two more periods, even if ticks were missed
    asyncio.run(runner._apply_idle_recovery())
    assert len(applied) == 3


@pytest.mark.unit
def test_idle_period_restores_rest_and_eases_fatigue(runner):
    runner.needs.state.cognitive_rest.current = 0.4
    runner.affect.state.fatigue = 0.5
    _advance(runner, 30)
    asyncio.run(runner._apply_idle_recovery())
    assert runner.needs.state.cognitive_rest.current == pytest.approx(0.5)
    assert runner.affect.state.fatigue == pytest.approx(0.4)


@pytest.mark.unit
def test_conversation_resets_the_idle_clock(runner):
    _advance(runner, 25)
    asyncio.run(runner.process_event("conversation.message_added", {"role": "user"}))
    _advance(runner, 25)
    rest = runner.needs.state.cognitive_rest.current
    asyncio.run(runner._apply_idle_recovery())
    assert runner.needs.state.cognitive_rest.current == pytest.approx(rest)


@pytest.mark.unit
def test_other_events_do_not_reset_the_idle_clock(runner):
    _advance(runner, 20)
    asyncio.run(runner.process_event("memory.summary_stored", {}))
    _advance(runner, 10)
    rest = runner.needs.state.cognitive_rest.current
    asyncio.run(runner._apply_idle_recovery())
    assert runner.needs.state.cognitive_rest.current == pytest.approx(rest + 0.1)


@pytest.mark.unit
def test_a_quiet_hour_of_ticks_recovers_rest(runner):
    """An hour with nobody talking, at 60s ticks: decay -0.05, two idle periods +0.2."""
    runner.needs.state.cognitive_rest.current = 0.4
    runner.affect.state.fatigue = 0.3
    for _ in range(60):
        _advance(runner, 1)
        asyncio.run(runner.tick())
    assert runner.needs.state.cognitive_rest.current == pytest.approx(0.4 - 0.05 + 0.2, abs=1e-6)


@pytest.mark.unit
def test_a_tick_applies_one_minute_of_coupling(runner):
    """A 60s tick with fatigue high: decay 0.05/60 plus high_fatigue's 0.003,
    the same as one old per-tick coupling step, and nothing more per event."""
    runner.needs.state.cognitive_rest.current = 0.5
    runner.affect.state.fatigue = 0.9
    asyncio.run(runner.tick())
    assert 0.5 - runner.needs.state.cognitive_rest.current == pytest.approx(0.05 / 60 + 0.003, abs=1e-6)


# --- night ------------------------------------------------------------------

@pytest.mark.unit
def test_rest_decays_at_half_rate_at_night(runner, monkeypatch):
    runner.needs.state.cognitive_rest.current = 0.7
    runner.needs.state.social_connection.current = 0.7
    monkeypatch.setattr(sr, "_is_night", lambda: True)
    runner.tick_interval = 3600.0
    runner._last_conversation_at = runner._clock()  # no idle recovery in this check
    runner._idle_periods_applied = 10
    asyncio.run(runner.tick())
    assert runner.needs.state.cognitive_rest.current == pytest.approx(0.7 - 0.025)
    assert runner.needs.state.social_connection.current == pytest.approx(0.7 - 0.03)


@pytest.mark.unit
def test_needs_register_rate_scale_is_per_need():
    needs = NeedsRegister()
    needs.state.cognitive_rest.current = 0.7
    needs.state.novelty_intake.current = 0.7
    needs.apply_decay(hours=1.0, rate_scale={"cognitive_rest": 0.5})
    assert needs.state.cognitive_rest.current == pytest.approx(0.675)
    assert needs.state.novelty_intake.current == pytest.approx(0.66)


# --- need.urgent ------------------------------------------------------------

@pytest.mark.unit
def test_rest_emits_urgent_when_it_crosses_threshold_after_depletion(runner):
    bus = _Bus()
    runner.attach_state_bus(bus)
    rest = runner.needs.state.cognitive_rest
    rest.current = 0.55
    runner._check_and_emit_need_events()
    rest.current = 0.4
    runner._check_and_emit_need_events()
    rest.current = 0.2
    runner._check_and_emit_need_events()
    runner._check_and_emit_need_events()  # still urgent: not again
    rest_events = [e for e, d in bus.events if d["need_name"] == "cognitive_rest"]
    assert rest_events == ["need.depleted", "need.urgent"]
    # Back above threshold + margin re-arms it
    rest.current = 0.31
    runner._check_and_emit_need_events()
    rest.current = 0.2
    runner._check_and_emit_need_events()
    rest_events = [e for e, d in bus.events if d["need_name"] == "cognitive_rest"]
    assert rest_events == ["need.depleted", "need.urgent", "need.urgent"]


@pytest.mark.unit
def test_other_needs_keep_their_single_event(runner):
    bus = _Bus()
    runner.attach_state_bus(bus)
    social = runner.needs.state.social_connection
    social.current = 0.45
    runner._check_and_emit_need_events()
    social.current = 0.1
    runner._check_and_emit_need_events()
    assert [e for e, d in bus.events if d["need_name"] == "social_connection"] == ["need.depleted"]
