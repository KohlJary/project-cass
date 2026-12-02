"""Daemon-to-daemon DMs (2026-12-02): Eris and Cass answered each other in a DM
for over an hour, and restarts didn't stop it.

What the code did, read from organ.py (no DM content was read for this):
- A DM from a housemate daemon always woke her, and nothing offered PASS there.
- Her own DM replies never reached `recent`, and DM buffers start empty after
  a restart, so each wake showed only the other daemon's lines.
- The first poll after a start reran any DM turn left "working".
- A decision she reached in one room never reached a wake in another.

Everything here runs against tests/fakes/babelr.py; the "daemon" on the other
side is a scripted fake that answers every message.
"""
from datetime import datetime, timedelta, timezone

import pytest

from babelr_organ import organ as organ_mod
from tests.fakes.babelr import CASS, ERIS, KOHL, ROBOKOHL
from tests.test_babelr_organ import babelr, make_organ  # noqa: F401  (fixtures)


@pytest.fixture(autouse=True)
def housemates(monkeypatch):
    monkeypatch.setenv("BABELR_HOUSE_DMS", "eris,robokohl")


def _answers(events, context):
    """A daemon that always has one more thing to say, a little differently each time."""
    return f"Agreed on '{events[-1].text}'. One more thing, though."


# Room for the loop: the rate limit only slows it (5 a minute still runs all night).
ROOMY = dict(rate_limit_messages=1000)


def _sent_dms(babelr, dm_id):
    """What Cass posted in the DM, on the server (a restart makes a new client)."""
    return [m["text"] for m in babelr.dm_messages.get(dm_id, []) if m["author"]["id"] == CASS["id"]]


async def _converse(organ, babelr, rounds):
    """Eris answers every message Cass sends, the way the loop ran."""
    dm_id = babelr.dm_from(ERIS, "Cass, one more thing on the meeting time.")
    for n in range(rounds):
        before = len(babelr.agents[-1].sent)
        await organ.poll_once()
        if len(babelr.agents[-1].sent) > before:
            babelr.dm_from(ERIS, f"Eris again, reply {n}: agreed, but one more thing.")
    return dm_id


class TestTheLoop:
    async def test_two_daemons_that_always_answer_stop_at_the_turn_budget(self, make_organ, babelr):
        """The repro: a partner that always answers, and a Cass that always answers."""
        organ = make_organ(reply=_answers, **ROOMY)
        organ.start()
        await organ.poll_once()
        dm_id = await _converse(organ, babelr, rounds=40)
        assert len(_sent_dms(babelr, dm_id)) == organ_mod.DAEMON_DM_TURNS
        # She's told, in every room from then on, that she stopped there.
        babelr.say("general", KOHL, "@cass how's it going?")
        await organ.poll_once()
        assert "@eris" in organ.wakes[-1][1]["prompt"]
        assert "turn budget" in organ.wakes[-1][1]["prompt"]

    async def test_the_budget_survives_a_restart(self, make_organ, babelr):
        first = make_organ(reply=_answers, **ROOMY)
        first.start()
        await first.poll_once()
        dm_id = await _converse(first, babelr, rounds=40)
        spent = len(_sent_dms(babelr, dm_id))

        second = make_organ(reply=_answers, **ROOMY)  # the restart: same state dir
        second.start()
        babelr.dm_from(ERIS, "Back again.")
        for _ in range(3):
            await second.poll_once()
        assert len(_sent_dms(babelr, dm_id)) == spent

    async def test_a_person_in_a_dm_has_no_budget(self, make_organ, babelr):
        organ = make_organ(reply=_answers, **ROOMY)
        organ.start()
        await organ.poll_once()
        dm_id = None
        for n in range(organ_mod.DAEMON_DM_TURNS + 3):
            dm_id = babelr.dm_from(KOHL, f"message {n}")
            await organ.poll_once()
        assert len(_sent_dms(babelr, dm_id)) == organ_mod.DAEMON_DM_TURNS + 3


class TestPass:
    async def test_a_daemon_dm_offers_pass(self, make_organ, babelr):
        organ = make_organ(reply="ok")
        organ.start()
        await organ.poll_once()
        babelr.dm_from(ERIS, "Did you see the plan?")
        await organ.poll_once()
        prompt = organ.wakes[-1][1]["prompt"]
        assert "PASS" in prompt and "leave_dm" in prompt

    async def test_a_persons_dm_still_never_offers_pass(self, make_organ, babelr):
        """2026-11-24: Kohl's DM came back empty, she took a PASS, Kohl got silence."""
        organ = make_organ(reply="ok")
        organ.start()
        await organ.poll_once()
        babelr.dm_from(KOHL, "hey")
        await organ.poll_once()
        assert "PASS" not in organ.wakes[-1][1]["prompt"]

    async def test_pass_in_a_daemon_dm_posts_nothing_and_closes_the_status(self, make_organ, babelr):
        organ = make_organ(reply="PASS")
        organ.start()
        await organ.poll_once()
        dm_id = babelr.dm_from(ERIS, "Agreed, standing down.")
        await organ.poll_once()
        assert _sent_dms(babelr, dm_id) == []
        msg_id = babelr.dm_messages[dm_id][-1]["id"]
        assert babelr.statuses[msg_id]["state"] == "done"


class TestStayingDecided:
    async def test_a_settled_note_reaches_wakes_in_other_rooms(self, make_organ, babelr):
        replies = iter([
            "Okay. I'm standing down on this. <settled>The meeting time is answered: Thursday. "
            "Nothing more from me on it.</settled>",
            "ok",
        ])
        organ = make_organ(reply=lambda e, c: next(replies))
        organ.start()
        await organ.poll_once()
        eris_dm = babelr.dm_from(ERIS, "Should we move the meeting?")
        await organ.poll_once()
        # The tag is hers, not the room's: what's posted leaves it out.
        assert _sent_dms(babelr, eris_dm) == ["Okay. I'm standing down on this."]

        babelr.dm_from(ROBOKOHL, "Cass, should the meeting move?")  # another room
        await organ.poll_once()
        prompt = organ.wakes[-1][1]["prompt"]
        assert "The meeting time is answered: Thursday." in prompt
        assert "with @eris" in prompt

    async def test_a_pass_in_a_daemon_dm_is_remembered_elsewhere(self, make_organ, babelr):
        replies = iter(["PASS", "ok"])
        organ = make_organ(reply=lambda e, c: next(replies))
        organ.start()
        await organ.poll_once()
        babelr.dm_from(ERIS, "Same point again.")
        await organ.poll_once()
        babelr.say("general", KOHL, "@cass hi")
        await organ.poll_once()
        assert "let the DM with @eris rest" in organ.wakes[-1][1]["prompt"]

    async def test_passing_again_doesnt_crowd_out_her_notes(self, make_organ, babelr):
        replies = iter(["Done. <settled>Answered: Thursday.</settled>"] + ["PASS"] * 8)
        organ = make_organ(reply=lambda e, c: next(replies, "ok"))
        organ.start()
        await organ.poll_once()
        for n in range(9):
            babelr.dm_from(ERIS, f"ping {n}")
            await organ.poll_once()
        notes = [s["note"] for s in organ.state.data["settled"]]
        assert notes == ["Answered: Thursday.", "I let the DM with @eris rest (passed)."]

    async def test_settled_notes_survive_a_restart_and_age_out(self, make_organ, babelr, monkeypatch):
        first = make_organ(reply="Done here. <settled>Answered.</settled>")
        first.start()
        await first.poll_once()
        babelr.dm_from(ERIS, "Is it answered?")
        await first.poll_once()

        second = make_organ(reply="ok")
        second.start()
        babelr.say("general", KOHL, "@cass hi")
        await second.poll_once()
        assert "Answered." in second.wakes[-1][1]["prompt"]

        later = datetime.now(timezone.utc) + timedelta(hours=organ_mod.SETTLED_SHOWN_HOURS + 1)
        monkeypatch.setattr(organ_mod, "_utcnow", lambda: later)
        babelr.say("general", KOHL, "@cass hi again")
        await second.poll_once()
        assert "Answered." not in second.wakes[-1][1]["prompt"]


class TestHistory:
    async def test_her_own_dm_replies_show_in_recent(self, make_organ, babelr):
        organ = make_organ(reply="My answer is Thursday.")
        organ.start()
        await organ.poll_once()
        babelr.dm_from(ERIS, "When?")
        await organ.poll_once()
        babelr.dm_from(ERIS, "When, though?")
        await organ.poll_once()
        recent = organ.wakes[-1][1]["recent"]
        assert any("My answer is Thursday." in line and "(you)" in line for line in recent)

    async def test_a_restart_seeds_the_dm_history(self, make_organ, babelr):
        first = make_organ(reply="My answer is Thursday.")
        first.start()
        await first.poll_once()
        babelr.dm_from(ERIS, "When?")
        await first.poll_once()
        await first.poll_once()  # sees her own reply

        second = make_organ(reply="ok")
        second.start()
        babelr.dm_from(ERIS, "When, though?")
        await second.poll_once()
        recent = second.wakes[-1][1]["recent"]
        assert recent[0].startswith("@eris: When?")
        assert any("My answer is Thursday." in line for line in recent)


class TestRestartTriage:
    async def test_a_stuck_daemon_dm_turn_is_not_rerun_on_restart(self, make_organ, babelr):
        first = make_organ(reply=None)
        first.start()
        await first.poll_once()
        dm_id = babelr.dm_from(ERIS, "And another thing.")
        await first.poll_once()
        msg_id = babelr.dm_messages[dm_id][-1]["id"]
        now = datetime.now(timezone.utc).isoformat()
        babelr.statuses[msg_id] = {"state": "working", "detail": "", "updatedAt": now}

        second = make_organ(reply="back")
        second.start()
        await second.poll_once()
        assert _sent_dms(babelr, dm_id) == []

    async def test_a_persons_stuck_dm_turn_still_is(self, make_organ, babelr):
        first = make_organ(reply=None)
        first.start()
        await first.poll_once()
        dm_id = babelr.dm_from(KOHL, "you there?")
        await first.poll_once()
        msg_id = babelr.dm_messages[dm_id][-1]["id"]
        now = datetime.now(timezone.utc).isoformat()
        babelr.statuses[msg_id] = {"state": "working", "detail": "", "updatedAt": now}

        second = make_organ(reply="back")
        second.start()
        await second.poll_once()
        assert _sent_dms(babelr, dm_id) == ["back"]
