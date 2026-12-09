"""Reflection and research sessions reach her self-model.

From 2025-12-14 (414d2c8c, the move to SQLite) until 2026-12-09, both runners'
get_data_dir() raised AttributeError: the managers had lost storage_dir and
data_dir. complete_session saved a file copy first, so it died before
_integrate_session_into_self_model ran. The exception was in a background
task nobody awaited, so it was silent. Found by the Part B autonomy cells:
20 completed reflections, 0 self-model writes.
"""
import asyncio
from types import SimpleNamespace

from research_session_runner import ResearchSessionRunner
from solo_reflection_runner import SoloReflectionRunner


def _bare(cls):
    return cls.__new__(cls)


def test_both_runners_have_a_data_dir():
    from config import DATA_DIR
    assert SoloReflectionRunner.get_data_dir(_bare(SoloReflectionRunner)) == DATA_DIR / "solo_reflections"
    assert ResearchSessionRunner.get_data_dir(_bare(ResearchSessionRunner)) == DATA_DIR / "research" / "sessions"


def test_reflection_integrates_even_when_the_file_copy_fails(monkeypatch):
    monkeypatch.setenv("CASS_STRICT", "0")  # the failure is the point; production only logs it
    runner = _bare(SoloReflectionRunner)
    done = SimpleNamespace(status="completed", session_id="s1")
    runner.manager = SimpleNamespace(get_session=lambda sid: done, end_session=lambda **k: done)
    runner._session_data = None
    runner.build_session_result = lambda *a: (_ for _ in ()).throw(OSError("disk"))
    called = []

    async def integrate(session):
        called.append(session)
        return {"observations_created": [{"id": 1}]}

    runner._integrate_session_into_self_model = integrate
    asyncio.run(runner.complete_session(done, session_state=None))
    assert called == [done]


def test_research_integrates_even_when_the_file_copy_fails(monkeypatch):
    monkeypatch.setenv("CASS_STRICT", "0")
    runner = _bare(ResearchSessionRunner)
    final = {"status": "completed", "session_id": "r1"}
    runner.session_manager = SimpleNamespace(get_session=lambda sid: final, complete_session=lambda **k: final, get_current_session=lambda: None,
                                             get_active_session=lambda: None)
    runner._session_data = None
    runner.build_session_result = lambda *a: (_ for _ in ()).throw(OSError("disk"))
    called = []

    async def integrate(session):
        called.append(session)
        return {}

    runner._integrate_session_into_self_model = integrate
    session = SimpleNamespace(session_id="r1")
    try:
        asyncio.run(runner.complete_session(session, session_state=None))
    except Exception:
        pass  # later steps (journal, notes) need a real app; integration is what this checks
    assert called == [final]


def test_a_session_file_copy_with_datetimes_saves(tmp_path):
    """The second bug behind the first: once the directory existed, the copy
    failed on a datetime in the result."""
    from datetime import datetime
    runner = _bare(SoloReflectionRunner)
    runner.get_data_dir = lambda: tmp_path
    result = SimpleNamespace(session_id="s1", to_dict=lambda: {"started_at": datetime(2026, 12, 9, 3, 29)})
    runner.save_session_result(result)
    assert "2026-12-09" in (tmp_path / "session_s1.json").read_text()
