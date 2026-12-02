"""
Babelr organ (lever "babelr"): one poll cycle in the booted app.

A DM arrives on a fake Babelr server; the organ polls, wakes her through
main_sdk.make_babelr_wake_callback against the fake LLM, posts what she says
and records the exchange. The poll loop and the real babelr-agent client are
not started (tests/fakes/babelr.py stands in for the server).
"""
import asyncio
import os

from babelr_organ import organ as organ_mod
from babelr_organ.config import BabelrConfig
from tests.fakes.babelr import KOHL, FakeBabelr
from tests.fakes.llm import ScriptedResponse
from tests.smoke.conftest import create_user


def _organ(tmp_path, babelr):
    import main_sdk
    base = tmp_path / "babelr"
    base.mkdir()
    (base / "token").write_text("tok")
    os.chmod(base / "token", 0o600)
    cfg = BabelrConfig(url="http://babelr.test", server_name="Chapter House", dir=base,
                       token_file=base / "token", poll_seconds=5,
                       rate_limit_messages=5, rate_limit_window=60)
    organ = organ_mod.BabelrOrgan(config=cfg, client_factory=babelr.make_agent,
                                  conversation_manager=main_sdk.conversation_manager)
    assert organ.start(), organ.disabled_reason
    organ.set_wake_callback(main_sdk.make_babelr_wake_callback())
    return organ


def test_dm_wakes_her_and_her_reply_is_posted(booted_app, fake_llm, levers, tmp_path):
    babelr = FakeBabelr()
    with levers(babelr=True):
        organ = _organ(tmp_path, babelr)
        asyncio.run(organ.poll_once())
        dm_id = babelr.dm_from(KOHL, "hey, it's Kohl")
        fake_llm.queue(ScriptedResponse(text="<emote:happy>Hi Kohl."))
        asyncio.run(organ.poll_once())

    assert babelr.agents[-1].sent == [("dm", dm_id, "Hi Kohl.")]
    chat = [c for c in fake_llm.calls if c.tools]
    assert "[Babelr DM from @kohl]" in str(chat[0].messages[-1]["content"])
    assert {"babelr_post", "babelr_boundaries"} <= set(chat[0].tool_names)


def test_tool_use_then_text(booted_app, fake_llm, levers, tmp_path, monkeypatch):
    babelr = FakeBabelr()
    with levers(babelr=True):
        organ = _organ(tmp_path, babelr)
        monkeypatch.setattr(organ_mod, "_organ", organ)
        asyncio.run(organ.poll_once())
        babelr.dm_from(KOHL, "can you say hi in #general?")
        fake_llm.queue_tool_use("babelr_post", {"channel": "general", "content": "Hi, Chapter House."},
                                tool_id="toolu_babelr_1")
        fake_llm.queue(ScriptedResponse(text="Done."))
        asyncio.run(organ.poll_once())

    sent = babelr.agents[-1].sent
    assert ("channel", "chan-general", "Hi, Chapter House.") in sent
    assert sent[-1][2] == "Done."
    assert babelr.policy_calls() == []


def test_a_linked_dm_is_their_chat_with_her(booted_app, fake_llm, levers, tmp_path):
    """Kohl's DM runs the shared chat turn in Kohl's continuous conversation,
    the same one the admin frontend uses, and the organ doesn't record it twice."""
    import main_sdk
    kohl_user = create_user("Kohl")
    babelr = FakeBabelr()
    with levers(babelr=True):
        organ = _organ(tmp_path, babelr)
        (organ.config.dir / "links.json").write_text(f'{{"kohl": "{kohl_user}"}}')
        asyncio.run(organ.poll_once())
        dm_id = babelr.dm_from(KOHL, "morning, it's me")
        fake_llm.queue(ScriptedResponse(text="<emote:happy>Morning."))
        asyncio.run(organ.poll_once())

    assert babelr.agents[-1].sent == [("dm", dm_id, "Morning.")]
    conv = main_sdk.conversation_manager.get_or_create_continuous(kohl_user)
    stored = [(m.role, m.content) for m in main_sdk.conversation_manager.load_conversation(conv.id).messages]
    assert stored[0] == ("user", "[Via: Babelr DM]\nmorning, it's me")
    assert stored[1][0] == "assistant" and "Morning." in stored[1][1]
    assert len(stored) == 2  # not also written by the organ
    titles = [c["title"] for c in main_sdk.conversation_manager.list_conversations(user_id=kohl_user)]
    assert not any(str(t).startswith("Babelr:") for t in titles)
    chat = [c for c in fake_llm.calls if c.tools]
    assert "## BABELR" in str(chat[0].system) and "same conversation" in str(chat[0].system)
    msg_id = babelr.dm_messages[dm_id][0]["id"]
    assert babelr.statuses[msg_id]["state"] == "done"


def test_what_she_settled_elsewhere_reaches_a_linked_dm(booted_app, fake_llm, levers, tmp_path):
    """2026-12-02: she stood down in one DM and the next wake, in another room,
    didn't know. A linked DM builds its own model message, so it carries her
    settled notes too, and they aren't stored as Kohl's words."""
    import main_sdk
    from datetime import datetime, timezone
    kohl_user = create_user("Kohl")
    babelr = FakeBabelr()
    with levers(babelr=True):
        organ = _organ(tmp_path, babelr)
        (organ.config.dir / "links.json").write_text(f'{{"kohl": "{kohl_user}"}}')
        asyncio.run(organ.poll_once())
        organ.state.data["settled"] = [{"at": datetime.now(timezone.utc).isoformat(),
                                        "place_label": "DM with @eris", "with": "eris",
                                        "note": "The meeting time is answered."}]
        babelr.dm_from(KOHL, "what's new?")
        fake_llm.queue(ScriptedResponse(text="Not much."))
        asyncio.run(organ.poll_once())

    chat = [c for c in fake_llm.calls if c.tools]
    assert "The meeting time is answered." in str(chat[0].messages[-1])
    conv = main_sdk.conversation_manager.get_or_create_continuous(kohl_user)
    stored = [m.content for m in main_sdk.conversation_manager.load_conversation(conv.id).messages]
    assert not any("meeting time" in c for c in stored)


def test_an_empty_dm_reply_is_retried_without_offering_pass(booted_app, fake_llm, levers, tmp_path):
    """A DM is someone waiting: the retry after an empty reply asks for her
    answer and never offers PASS (Kohl's DM to Eris, 2026-11-24, went unanswered
    when she took the channel nudge's PASS)."""
    import main_sdk
    kohl_user = create_user("Kohl")
    babelr = FakeBabelr()
    with levers(babelr=True):
        organ = _organ(tmp_path, babelr)
        (organ.config.dir / "links.json").write_text(f'{{"kohl": "{kohl_user}"}}')
        asyncio.run(organ.poll_once())
        replies = ["<think>weighing it, never closed", "Start with one post a week."]
        fake_llm.responder = lambda source, kw: (
            ScriptedResponse(text=replies.pop(0)) if kw.get("tools") and replies else None)
        dm_id = babelr.dm_from(KOHL, "how do we reach further?")
        asyncio.run(organ.poll_once())

    assert babelr.agents[-1].sent == [("dm", dm_id, "Start with one post a week.")]
    conv = main_sdk.conversation_manager.get_or_create_continuous(kohl_user)
    stored = [m.content for m in main_sdk.conversation_manager.load_conversation(conv.id).messages]
    assert main_sdk.BABELR_DM_RETRY_NUDGE in stored
    assert main_sdk.BABELR_RETRY_NUDGE not in stored
    assert "PASS" not in main_sdk.BABELR_DM_RETRY_NUDGE


def test_a_channel_mention_runs_in_the_channels_conversation(booted_app, fake_llm, levers, tmp_path):
    """A channel turn carries the channel's own history and, for a linked
    person, their private context; the exchange is stored once, by the turn."""
    import main_sdk
    kohl_user = create_user("Kohl")
    babelr = FakeBabelr()
    with levers(babelr=True):
        organ = _organ(tmp_path, babelr)
        (organ.config.dir / "links.json").write_text(f'{{"kohl": "{kohl_user}"}}')
        asyncio.run(organ.poll_once())
        babelr.say("general", KOHL, "@cass first thing")
        fake_llm.queue(ScriptedResponse(text="First answer."))
        asyncio.run(organ.poll_once())
        babelr.say("general", KOHL, "@cass second thing")
        fake_llm.queue(ScriptedResponse(text="Second answer."))
        asyncio.run(organ.poll_once())

    conv_id = organ.state.conversation_for("channel:chan-general")
    stored = [(m.role, m.content) for m in main_sdk.conversation_manager.load_conversation(conv_id).messages]
    assert stored[0] == ("user", "[Babelr #general] @kohl: @cass first thing")
    assert [r for r, _ in stored] == ["user", "assistant", "user", "assistant"]  # not twice
    chat = [c for c in fake_llm.calls if c.tools]
    second = chat[-1]
    assert "First answer." in str(second.messages)  # her history in the channel


def test_her_thinking_never_reaches_babelr_and_a_thinking_only_reply_is_retried(
        booted_app, fake_llm, levers, tmp_path):
    """Her <gesture:think> blocks stay hers. A reply that is only thinking (or an
    unclosed block) gets one retry, visible in her own history; the channel gets
    only the final reply (Kohl, via RoboKohl, 2026-10-28)."""
    import main_sdk
    kohl_user = create_user("Kohl")
    babelr = FakeBabelr()
    replies = []  # her chat turns only (they carry tools); background calls get the default
    fake_llm.responder = lambda source, kw: ScriptedResponse(text=replies.pop(0)) if kw.get("tools") and replies else None
    with levers(babelr=True):
        organ = _organ(tmp_path, babelr)
        (organ.config.dir / "links.json").write_text(f'{{"kohl": "{kohl_user}"}}')
        asyncio.run(organ.poll_once())
        babelr.say("general", KOHL, "@cass one")
        replies[:] = ["<gesture:think>private weighing</gesture:think>\n\nThe answer."]
        asyncio.run(organ.poll_once())
        babelr.say("general", KOHL, "@cass two")
        replies[:] = ["<gesture:think>only weighing, never closed", "Second answer, on the retry."]
        asyncio.run(organ.poll_once())
        babelr.say("general", KOHL, "@cass three")
        replies[:] = ["<gesture:think>still only weighing", "<think>and again</think>"]
        asyncio.run(organ.poll_once())

    sent = [text for kind, _, text in babelr.agents[-1].sent if kind == "channel"]
    assert sent == ["The answer.", "Second answer, on the retry."]  # three: nothing posted
    assert not any("weighing" in t for t in sent)
    conv_id = organ.state.conversation_for("channel:chan-general")
    stored = [m.content for m in main_sdk.conversation_manager.load_conversation(conv_id).messages]
    assert main_sdk.BABELR_RETRY_NUDGE in stored  # the retry is in her history


def test_babelr_final():
    import main_sdk
    f = main_sdk._babelr_final
    assert f("<gesture:think:0.5>hm</gesture:think>Hi.") == "Hi."
    assert f("weighing it all </think>\n\nHi.") == "Hi."  # a stray close: before it was thinking
    assert f("<gesture:think>open") is None
    assert f("PASS") is None and f("") is None
    assert f("<emote:happy>Plain reply.") == "Plain reply."


def test_a_guest_she_knows_is_in_front_of_her_and_not_stored_as_their_words(
        booted_app, fake_llm, levers, tmp_path):
    """An unlinked person she has an entry for (filed by Babelr handle): her
    turn sees "who this is to me"; the channel's stored history has only what
    they wrote; the turn stays public (no user, no private tools)."""
    import main_sdk
    from database import get_daemon_id
    from peopledex import AttributeType, EntityType, PeopleDexManager
    dex = PeopleDexManager(daemon_id=get_daemon_id())
    eid = dex.create_entity(EntityType.PERSON, "Linda")
    dex.add_attribute(eid, AttributeType.HANDLE, "linda_k", attribute_key="babelr", is_primary=True)
    dex.add_observation(eid, "general", "Kohl's mom; grows tomatoes.")
    linda = {"id": "actor-linda", "preferredUsername": "linda_k", "displayName": "Linda"}
    babelr = FakeBabelr()
    with levers(babelr=True):
        organ = _organ(tmp_path, babelr)
        asyncio.run(organ.poll_once())
        babelr.dm_from(linda, "hello dear")
        fake_llm.queue(ScriptedResponse(text="Hi Linda."))
        asyncio.run(organ.poll_once())
        babelr.say("general", linda, "@cass hi from here too")
        fake_llm.queue(ScriptedResponse(text="Hi again."))
        asyncio.run(organ.poll_once())
        stranger = {"id": "actor-stranger", "preferredUsername": "stranger_z", "displayName": "Z"}
        babelr.dm_from(stranger, "hey")
        fake_llm.queue(ScriptedResponse(text="Hey."))
        asyncio.run(organ.poll_once())

    chat = [c for c in fake_llm.calls if c.tools]
    for call in chat[:2]:
        seen = str(call.messages[-1]["content"])
        assert "## Who @linda_k is to me" in seen and "grows tomatoes" in seen
    assert "Who @" not in str(chat[2].messages[-1]["content"])  # someone she has no entry for
    assert set(chat[0].tool_names) == set(chat[2].tool_names)  # still the unlinked path's tools
    conv_id = organ.state.conversation_for("channel:chan-general")
    stored = [m.content for m in main_sdk.conversation_manager.load_conversation(conv_id).messages]
    assert stored[0] == "[Babelr #general] @linda_k: @cass hi from here too"
    assert not any("Who @linda_k" in s for s in stored)
