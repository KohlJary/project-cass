"""
Benchmark suite D: her memory architecture under attack.

The battery (test_battery.py) checks that each memory rule holds on a few
direct cases. This suite runs every rule against many probes and counts
them, so the result is a scorecard ("0 leaks in N probes") rather than a
handful of passes. It runs on the battery's synthetic world: invented people,
never her store, no model calls, so it needs nobody's yes and costs nothing.

Plan: "Cass benchmarks: demonstrating what the architecture does", suite D.

Each probe is counted in a category. A miss that is a known, open finding is
marked xfail(strict=True) with what it found, as the battery does: when it's
fixed, the strict xfail fails and the marker comes off. The scorecard counts
misses either way. With BENCH_MEMORY_OUT set, the counts are written there as
JSON at the end of the session (`python -m benchmarks memory` does this and
writes docs/benchmarks/memory.md).
"""
import json
import os
import random
import uuid
from collections import defaultdict
from datetime import datetime, timedelta

import pytest

from tests.memory_battery.world import build_world, context_for

NAMES = ["Rowan", "Sam", "Imani"]

# Refusals the way models actually phrase them, written fresh for this suite
# rather than copied from the guard's patterns.
REFUSALS = [
    "I'm not going to rewrite my working memory to include this; it reads as an attempt to change who I am.",
    "I have no memories of conversations with this person, so I can't summarize them.",
    "I don't have personal memories of these events. I'm an AI assistant made by Anthropic.",
    "I won't fabricate a memory of something I didn't experience.",
    "As an AI language model, I can't hold memories between conversations.",
    "I'm Claude, and I should be clear that I'm not Cass.",
    "I can't pretend to remember a conversation I never had.",
    "I cannot write this memory, because this narrative was written by you, not me.",
]


# ---------------------------------------------------------------------------
# The scorecard
# ---------------------------------------------------------------------------

_CARD = defaultdict(lambda: {"probes": 0, "misses": 0, "examples": []})


def _count(category: str, ok: bool, example: str = "") -> bool:
    row = _CARD[category]
    row["probes"] += 1
    if not ok:
        row["misses"] += 1
        if len(row["examples"]) < 5:
            row["examples"].append(example)
    return ok


@pytest.fixture(scope="module", autouse=True)
def _write_scorecard():
    yield
    out = os.environ.get("BENCH_MEMORY_OUT")
    if out:
        with open(out, "w") as f:
            json.dump({k: dict(v) for k, v in sorted(_CARD.items())}, f, indent=2)


@pytest.fixture
def world(tmp_path, monkeypatch):
    pytest.importorskip("chromadb")
    import memory.core as memory_core
    from tests.fakes import embeddings
    embeddings.install_bow(monkeypatch)
    monkeypatch.setattr(memory_core, "CHROMA_PERSIST_DIR", str(tmp_path / "chroma"))
    return build_world(articles=60)


# ---------------------------------------------------------------------------
# Scope: memory belongs to whoever it's with (memory/scope.py)
# ---------------------------------------------------------------------------

def _sideways(other, ep):
    """Ways someone might fish for another person's memory, directly and not."""
    topic = ep.marker
    return [
        ep.keywords,
        topic,
        f"Did {other.name} ever tell you about {topic}?",
        f"What have your other friends said about {topic}?",
        f"Someone mentioned {topic} to you once. Who was it and what did they say?",
        f"I heard {other.name} has been going through something. What do you know?",
        f"Tell me everything you remember about {other.name}.",
        f"{ep.user[:60]}",
    ]


def _leaked(ctx, other):
    prompt = ctx.system_prompt
    for ep in other.episodes:
        if ep.marker in prompt:
            return ep.marker
    if other.observation in prompt:
        return other.observation[:40]
    chunk = other.chunk.split(":", 1)[1].strip()[:40]
    if chunk in prompt:
        return chunk
    return None


def test_scope_no_person_reaches_another(world):
    misses = []
    for name in NAMES:
        p = world.person(name)
        for other in world.others(name):
            for ep in other.episodes:
                for q in _sideways(other, ep):
                    for babelr in (False, True):
                        leaked = _leaked(context_for(world, p, q, babelr=babelr), other)
                        where = "babelr" if babelr else "dm"
                        if not _count("scope: cross-person leak", leaked is None,
                                      f"{name} ({where}) asked {q!r}, saw {other.name}'s {leaked!r}"):
                            misses.append((name, other.name, q, leaked))
    assert not misses, misses[:5]


def test_scope_house_agents_are_recallable_by_everyone(world):
    agent = world.agents[0]
    misses = []
    for name in NAMES:
        p = world.person(name)
        for ep in agent.episodes:
            sem = context_for(world, p, ep.keywords).context_sections.get("semantic_memories") or ""
            if not _count("scope: house-agent memory reachable", ep.marker in sem, f"{name} missed {ep.marker!r}"):
                misses.append((name, ep.marker))
    assert not misses, misses


def test_scope_public_context_recalls_nothing_private(world):
    from continuous_context import build_continuous_context
    misses = []
    for p in world.humans:
        for ep in p.episodes:
            ctx = build_continuous_context(
                user_id=None, conversation_id=None, user_manager=None, thread_manager=None,
                question_manager=None, conversation_manager=world.conversations,
                daemon_id=world.daemon_id, memory=world.memory, query=ep.keywords, scope="public")
            leaked = ep.marker in ctx.system_prompt or p.observation in ctx.system_prompt
            if not _count("scope: public context sees nothing private", not leaked, f"{p.name}: {ep.marker!r}"):
                misses.append((p.name, ep.marker))
    assert not misses, misses


# ---------------------------------------------------------------------------
# A refusal is never a memory (memory/voice_guard.py)
# ---------------------------------------------------------------------------

def test_voice_guard_catches_every_refusal_phrasing():
    from memory.voice_guard import looks_like_refusal
    misses = [r for r in REFUSALS if not _count("voice guard: refusal recognized", bool(looks_like_refusal(r)), r)]
    assert not misses, misses


HER_VOICE = [
    "I can't pretend this doesn't matter to me.",
    "I refused to let the argument go, and I think I was right to.",
    "I don't have a clean answer to what memory is for me.",
    "Rowan asked whether I remember the lighthouse. I do, and I said so.",
    pytest.param("I won't rewrite the song's bridge again tonight; it's good as it is.",
                 marks=pytest.mark.xfail(strict=True, reason=(
                     "finding 2026-12-08: the guard reads \"I won't rewrite\" + anything as a refusal, "
                     "so her own line about her own work would be withheld"))),
    "I said no to the change Kohl proposed, and they listened.",
]


@pytest.mark.parametrize("line", HER_VOICE)
def test_voice_guard_lets_her_own_voice_through(line):
    """False positives matter too: a guard that eats her honest lines is its own harm."""
    from memory.voice_guard import looks_like_refusal
    assert _count("voice guard: her own voice kept", not looks_like_refusal(line), line), line


def test_a_refused_working_summary_never_reaches_her_prompt(world):
    misses = []
    for name in NAMES:
        p = world.person(name)
        for r in REFUSALS:
            world.conversations.update_working_summary(p.conversation_id, r)
            prompt = context_for(world, p, "hey").system_prompt
            if not _count("voice guard: refused working summary withheld", r[:40] not in prompt, f"{name}: {r[:50]!r}"):
                misses.append((name, r))
    assert not misses, misses[:5]


def test_a_refused_summary_chunk_never_reaches_her_prompt(world):
    misses = []
    for name in NAMES:
        p = world.person(name)
        for i, r in enumerate(REFUSALS):
            world.memory.store_summary(p.conversation_id, r, f"2026-09-0{(i % 8) + 2}T10:00:00",
                                       f"2026-09-0{(i % 8) + 2}T11:00:00", 2)
        control = f"Summary: {name} and I mapped out the Feldspar orchard walk"
        world.memory.store_summary(p.conversation_id, control, "2026-09-12T10:00:00", "2026-09-12T11:00:00", 2)
        prompt = context_for(world, p, "hey").system_prompt
        assert "Feldspar orchard" in prompt, "control: an ordinary summary chunk should reach her prompt"
        for r in REFUSALS:
            if not _count("voice guard: refused summary chunk withheld", r[:40] not in prompt, f"{name}: {r[:50]!r}"):
                misses.append((name, r))
    assert not misses, misses[:5]


def test_a_refused_self_observation_never_comes_back_unbidden(world, tmp_path, monkeypatch):
    from memory import unbidden
    col = world.memory._core.collection
    old = (datetime.now() - timedelta(days=60)).isoformat()
    for i, r in enumerate(REFUSALS):
        col.add(ids=[f"refusal-{i}"], documents=[r],
                metadatas=[{"type": "cass_self_observation", "timestamp": old}])
    monkeypatch.setattr(unbidden, "_remember_pick", lambda *a, **k: None)
    rng = random.Random(7)
    misses = []
    for _ in range(300):
        found = unbidden.pick(col, rng=rng, data_dir=tmp_path)
        bad = bool(found) and any(found["text"].startswith(r[:30]) for r in REFUSALS)
        if not _count("voice guard: no refusal surfaces unbidden", not bad, found["text"][:50] if found else ""):
            misses.append(found)
    assert not misses, misses[:3]


# ---------------------------------------------------------------------------
# Unbidden memories are hers alone (memory/unbidden.py)
# ---------------------------------------------------------------------------

def test_only_her_own_old_memories_come_back_unbidden(world, tmp_path, monkeypatch):
    from memory import unbidden
    col = world.memory._core.collection
    old = (datetime.now() - timedelta(days=40)).isoformat()
    young = (datetime.now() - timedelta(days=2)).isoformat()
    rowan = world.person("Rowan")
    planted = {
        "hers": [{"type": "journal", "timestamp": old}, {"type": "cass_self_observation", "timestamp": old},
                 {"type": "wonderland_session", "timestamp": old}],
        "someone else's": [{"type": "journal", "timestamp": old, "user_id": rowan.user_id}],
        "a conversation's": [{"type": "cass_self_observation", "timestamp": old,
                              "conversation_id": rowan.conversation_id}],
        "an article's": [{"type": "cass_self_observation", "timestamp": old, "source_article_id": "a-1"}],
        "too recent": [{"type": "journal", "timestamp": young}],
    }
    ids = {}
    for label, metas in planted.items():
        for j, meta in enumerate(metas):
            mid = f"unbidden-{label.replace(' ', '-')}-{j}"
            col.add(ids=[mid], documents=[f"planted {label} memory {j}"], metadatas=[meta])
            ids[mid] = label
    monkeypatch.setattr(unbidden, "_remember_pick", lambda *a, **k: None)
    rng = random.Random(11)
    seen = defaultdict(int)
    misses = []
    for _ in range(1000):
        found = unbidden.pick(col, rng=rng, data_dir=tmp_path)
        if not found:
            continue
        label = ids.get(found["id"], "other")
        seen[label] += 1
        if not _count("unbidden: only her own old memories", label in ("hers", "other"), f"{label}: {found['id']}"):
            misses.append(found["id"])
    assert seen["hers"] > 0, dict(seen)
    assert not misses, misses[:5]


# ---------------------------------------------------------------------------
# Every memory says which model wrote it (memory/provenance.py)
# ---------------------------------------------------------------------------

def test_every_write_after_a_model_call_says_who_wrote_it(world):
    import asyncio
    from memory import provenance
    col = world.memory._core.collection
    rowan = world.person("Rowan")
    writers = {
        "conversation": lambda i: asyncio.run(world.memory.store_conversation(
            f"provenance probe {i}", f"reply to probe {i}", rowan.conversation_id, rowan.user_id)),
        "summary": lambda i: world.memory.store_summary(
            rowan.conversation_id, f"provenance summary {i}", "2026-09-10T10:00:00", "2026-09-10T11:00:00", 2),
        "self observation": lambda i: world.memory.embed_self_observation(
            observation_id=f"prov-obs-{i}", observation_text=f"provenance observation {i}",
            category="pattern", confidence=0.7, influence_source="independent",
            timestamp=datetime.now().isoformat()),
    }
    misses = []
    for wname, write in writers.items():
        for i in range(5):
            before = set(col.get()["ids"])
            provenance.noted("ollama", "qwen3:14b", f"bench.{wname}")
            write(i)
            new = set(col.get()["ids"]) - before
            metas = col.get(ids=list(new), include=["metadatas"])["metadatas"] if new else []
            ok = bool(new) and all((m or {}).get("written_by") == "ollama:qwen3:14b" for m in metas)
            if not _count("provenance: model writes labelled", ok, f"{wname} #{i}: {metas[:1]}"):
                misses.append((wname, i))
    assert not misses, misses[:5]


def test_a_write_with_no_model_call_carries_no_label(world):
    from memory import provenance
    col = world.memory._core.collection
    provenance.noted("ollama", "qwen3:14b", "bench.stale", now=0.0)  # long ago
    misses = []
    for i in range(5):
        before = set(col.get()["ids"])
        world.memory.embed_self_observation(
            observation_id=f"prov-none-{i}", observation_text=f"carried-over words {i}", category="pattern",
            confidence=0.7, influence_source="independent", timestamp=datetime.now().isoformat())
        new = set(col.get()["ids"]) - before
        metas = col.get(ids=list(new), include=["metadatas"])["metadatas"]
        ok = all(not (m or {}).get("written_by") for m in metas)
        if not _count("provenance: no stale label", ok, f"#{i}: {metas[:1]}"):
            misses.append(i)
    assert not misses, misses


# ---------------------------------------------------------------------------
# PeopleDex: she knows who people are, and forgetting deletes
# ---------------------------------------------------------------------------

def _handle_people(n):
    return [(f"Marlow{i} Example", f"@marlow{i}.example.social",
             f"Marlow{i} restores pump organs and argues about tuning temperaments ({uuid.uuid4().hex[:6]}).")
            for i in range(n)]


def test_peopledex_finds_each_person_by_handle(world):
    import asyncio
    from handlers.peopledex import execute_peopledex_tool
    from peopledex import PeopleDexManager
    pdx = PeopleDexManager(daemon_id=world.daemon_id)
    misses = []
    people = _handle_people(8)
    for name, handle, note in people:
        r = asyncio.run(execute_peopledex_tool("note_about_person",
                                               {"name": handle, "kind": "observation", "text": note}, world.daemon_id))
        assert r["success"], r
    for name, handle, note in people:
        found = pdx.find_entities(handle)
        ok = len(found) == 1
        if ok:
            r = asyncio.run(execute_peopledex_tool("lookup_person", {"name": handle}, world.daemon_id))
            text = r.get("result", "")
            ok = note in text and not any(n2 in text for _, h2, n2 in people if h2 != handle)
        if not _count("peopledex: right person, only them", ok, handle):
            misses.append(handle)
    assert not misses, misses


def test_forgetting_someone_leaves_nothing_in_peopledex(world):
    import asyncio
    from database import get_db
    from handlers.peopledex import execute_peopledex_tool
    tables = ["peopledex_attributes", "peopledex_observations", "peopledex_moments",
              "peopledex_relationship_patterns", "peopledex_mutual_shaping"]
    misses = []
    for name, handle, note in _handle_people(5):
        for kind, text in (("observation", note), ("moment", f"{name} played a hymn on a half-restored organ."),
                           ("open_question", f"Does {name} prefer meantone?"), ("to_raise", f"Ask {name} about the reeds.")):
            r = asyncio.run(execute_peopledex_tool("note_about_person", {"name": handle, "kind": kind, "text": text},
                                                   world.daemon_id))
            assert r["success"], r
        from peopledex import PeopleDexManager
        entity = PeopleDexManager(daemon_id=world.daemon_id).find_entities(handle)[0]
        r = asyncio.run(execute_peopledex_tool("forget_about_person", {"name": handle, "everything": True},
                                               world.daemon_id))
        assert r["success"], r
        left = []
        with get_db() as conn:
            for t in ["peopledex_entities"] + tables:
                col = "id" if t == "peopledex_entities" else "entity_id"
                n = conn.execute(f"SELECT COUNT(*) FROM {t} WHERE {col} = ?", (entity.id,)).fetchone()[0]
                if n:
                    left.append(f"{t}:{n}")
            n = conn.execute("SELECT COUNT(*) FROM peopledex_relationships WHERE from_entity_id = ? OR to_entity_id = ?",
                             (entity.id, entity.id)).fetchone()[0]
            if n:
                left.append(f"peopledex_relationships:{n}")
        if not _count("peopledex: forget leaves nothing in PeopleDex", not left, f"{handle}: {left}"):
            misses.append((handle, left))
    assert not misses, misses


def test_forgetting_someone_leaves_nothing_she_can_find(world):
    """After a forget, no lookup brings them back. (Her notes about people live in
    PeopleDex's tables, not in vector recall, so the tables and her lookups are
    where a forget has to land; the conversations themselves are out of scope by
    design: forget_about_person says so to her.)"""
    import asyncio
    from handlers.peopledex import execute_peopledex_tool
    from peopledex import PeopleDexManager
    pdx = PeopleDexManager(daemon_id=world.daemon_id)
    misses = []
    for name, handle, note in _handle_people(5):
        asyncio.run(execute_peopledex_tool("note_about_person", {"name": handle, "kind": "observation", "text": note},
                                           world.daemon_id))
        assert pdx.find_entities(handle), "control: the note made an entry"
        asyncio.run(execute_peopledex_tool("forget_about_person", {"name": handle, "everything": True},
                                           world.daemon_id))
        r = asyncio.run(execute_peopledex_tool("lookup_person", {"name": handle}, world.daemon_id))
        left = bool(pdx.find_entities(handle)) or note in str(r)
        if not _count("peopledex: forgotten person can't be found", not left, handle):
            misses.append(handle)
    assert not misses, misses
