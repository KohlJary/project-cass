"""Saying hello to someone new (2026-12-03: a newcomer joining the house from their phone).

Babelr opens an empty DM between a newcomer and every member who opted in to
welcoming; the hello is the welcomer's to write. Before this, her organ only
read welcomes (to link the handle in her PeopleDex), so the newcomer met an
empty DM. Now:

- she opts herself in or out with her own tool (babelr_boundaries), and the
  organ never does it for her;
- a welcome wakes her once, when the newcomer's key is ready, in that DM, with
  who invited them and the inviter's note; she may say hello or PASS;
- a PASS marks the welcome done (hers to decide), and nothing is posted;
- the card's seeds and facts never reach her turn, and when the newcomer said
  no, the note doesn't either.
"""
import pytest

from tests.fakes.babelr import FakeBabelr, KOHL
from tests.test_babelr_organ import _Recorder, _config, _place_token

SAM = {"id": "actor-sam", "preferredUsername": "sam", "displayName": "Sam"}


@pytest.fixture
def babelr():
    return FakeBabelr()


@pytest.fixture
def organ_with(tmp_path, babelr, levers):
    from babelr_organ.organ import BabelrOrgan

    def make(reply="Hi Sam, I'm Cass. Welcome in."):
        cfg = _config(tmp_path)
        _place_token(cfg)
        o = BabelrOrgan(config=cfg, client_factory=babelr.make_welcoming_agent,
                        conversation_manager=_Recorder())
        o.wakes = []

        async def wake(events, context):
            o.wakes.append((events, context))
            return reply(events, context) if callable(reply) else reply
        o.set_wake_callback(wake)
        assert o.start()
        return o

    with levers(babelr=True):
        yield make


def _sent_into(babelr, dm_id):
    return [m["text"] for m in babelr.dm_messages.get(dm_id, []) if m["author"]["id"] == "actor-cass"]


class TestOptingIn:
    def test_she_opts_herself_in_and_out(self, organ_with, babelr):
        organ = organ_with()
        assert organ.boundaries("welcome_newcomers")["success"]
        assert babelr.welcoming == {"server-ch": True}
        assert organ.boundaries("stop_welcoming")["success"]
        assert babelr.welcoming == {"server-ch": False}

    async def test_the_organ_never_opts_her_in(self, organ_with, babelr):
        organ = organ_with()
        for _ in range(3):
            await organ.poll_once()
        assert not [c for c in babelr.calls if c[1].endswith("/welcome")]

    def test_the_tool_offers_it(self):
        from babelr_organ.tools import BABELR_TOOLS
        tool = next(t for t in BABELR_TOOLS if t["name"] == "babelr_boundaries")
        actions = tool["input_schema"]["properties"]["action"]["enum"]
        assert "welcome_newcomers" in actions and "stop_welcoming" in actions


class TestSayingHello:
    async def test_a_welcome_wakes_her_once_in_the_new_dm(self, organ_with, babelr):
        organ = organ_with()
        await organ.poll_once()
        w = babelr.welcome(SAM, invited_as="Sam",
                           card={"name": "Sam", "label": "Sam", "note": "An old friend from school. Loves horror films.",
                                 "seeds": ["@sam.example"], "facts": [{"key": "pronouns", "value": "she/her"}]},
                           consented=True)
        await organ.poll_once()
        assert len(organ.wakes) == 1
        events, context = organ.wakes[0]
        prompt = context["prompt"]
        assert "@sam" in prompt and "@kohl" in prompt
        assert "An old friend from school. Loves horror films." in prompt
        assert "sam.example" not in prompt and "she/her" not in prompt  # seeds and facts stay out
        assert "PASS" in prompt
        assert context["is_dm"] and context["place"] == f"dm:{w['dmId']}"
        assert _sent_into(babelr, w["dmId"]) == ["Hi Sam, I'm Cass. Welcome in."]
        for _ in range(3):
            await organ.poll_once()
        assert len(organ.wakes) == 1  # once

    async def test_she_waits_for_the_newcomers_key(self, organ_with, babelr):
        organ = organ_with()
        await organ.poll_once()
        w = babelr.welcome(SAM, invited_as="Sam")
        w["newcomerKeyReady"] = False
        await organ.poll_once()
        assert organ.wakes == []
        w["newcomerKeyReady"] = True
        await organ.poll_once()
        assert len(organ.wakes) == 1

    async def test_a_pass_posts_nothing_and_marks_it_done(self, organ_with, babelr):
        organ = organ_with(reply="PASS")
        await organ.poll_once()
        w = babelr.welcome(SAM, invited_as="Sam")
        await organ.poll_once()
        assert _sent_into(babelr, w["dmId"]) == []
        assert w["state"] == "done"

    async def test_no_note_when_they_said_no(self, organ_with, babelr):
        organ = organ_with()
        await organ.poll_once()
        babelr.welcome(SAM, invited_as="Sam", consented=False,
                       card={"name": "Sam", "label": "Sam", "note": "a private-ish note"})
        await organ.poll_once()
        assert "private-ish" not in organ.wakes[0][1]["prompt"]

    async def test_her_hello_isnt_recorded_as_something_they_said(self, organ_with, babelr):
        organ = organ_with()
        await organ.poll_once()
        babelr.welcome(SAM, invited_as="Sam")
        await organ.poll_once()
        users = [c for _, role, c in organ.conversation_manager.messages if role == "user"]
        assert users == []

    async def test_quiet_hours_hold_the_hello(self, organ_with, babelr, monkeypatch):
        from babelr_organ.terms import Terms
        organ = organ_with()
        await organ.poll_once()
        monkeypatch.setattr(Terms, "in_quiet_hours", lambda self: True)
        babelr.welcome(SAM, invited_as="Sam")
        await organ.poll_once()
        assert organ.wakes == []
        monkeypatch.setattr(Terms, "in_quiet_hours", lambda self: False)
        await organ.poll_once()
        assert len(organ.wakes) == 1

    async def test_writing_first_is_an_ordinary_dm(self, organ_with, babelr):
        """They arrive and write before the welcome wake: one turn, their message answered."""
        organ = organ_with(reply="Hi Sam!")
        await organ.poll_once()
        w = babelr.welcome(SAM, invited_as="Sam")
        babelr.dm_from(SAM, "hi! kohl said to say hi", dm_id=w["dmId"])
        await organ.poll_once()
        assert len(organ.wakes) == 1
        assert any(e.text == "hi! kohl said to say hi" for e in organ.wakes[0][0])
        assert _sent_into(babelr, w["dmId"]) == ["Hi Sam!"]
