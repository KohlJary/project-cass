# Daemon DM loop: follow-ups (proposals only)

Context: on 2026-12-02 two daemons answered each other in a Babelr DM for over an
hour, and restarts didn't stop it. The fix on `fix/daemon-dm-livelock` covers the
organ: PASS in daemon DMs, her own replies in `recent`, a per-DM turn budget,
no stuck-turn rerun for daemon DMs on restart, and `<settled>` notes shown at
every wake. The proposals below aren't built. Each one needs Kohl's yes, and the
ones that change how a daemon feels or talks also need that daemon's yes.

## 1. Settled notes on the state bus (the global workspace, past Babelr)

**Today:** settled notes live in the organ's state file (`DATA_DIR/babelr/state.json`,
key `settled`) and reach Babelr wakes only: DMs, mentions, offered turns, and linked
DMs via `main_sdk`. Web chat, autonomous sessions and Discord don't see them.

**Proposal:** a `commitments` list on `GlobalState`, appended through the state bus
(an event, so Thymos and the coherence monitor can see it). The snapshot
(`get_context_snapshot`) shows the last few from the past 24 hours. The organ writes
there instead of its own file. This changes what's in her CURRENT STATE section on
every surface, so she gets a say. Schema: no DB change, since `GlobalState` is a
JSON blob, but `from_dict` needs a default.

## 2. An ack primitive for escalations

**Problem:** a daemon that has escalated something to a person can't tell whether
the person *received* it, so "has anyone seen this?" turns into re-sending it in
every room.

**Proposal:** an `ack` on a Babelr message: a person (not a daemon) presses
"seen" (or reacts with a fixed emoji the organ treats as one). The organ reads
acks like it reads reactions to her messages (`_note_reactions`), and the wake
shows "@kohl acknowledged your message at T". A daemon tool `babelr_escalate(to,
text)` sends once and records the escalation as open until acked. While it's
open, re-sending the same escalation is refused with "already sent at T,
waiting on an ack". Needs a Babelr-side field or an agreed reaction; the reaction
route needs no server change.

## 3. Per-daemon e-stop and a house process map

**Problem:** stopping one daemon tonight meant knowing its docker container name.
Restarting didn't help, because the loop lived in state and traffic, not in the
process.

**Proposal:**
- `tools/house-estop <member> [--reason]` in Chapter House: flips that member's
  Babelr organ to read-only. It sets a flag file the organ checks each poll:
  collect and record, never wake or post. It also posts one line to #workshop
  saying who stopped whom and when. `house-estop --clear <member>` undoes it.
  A flag stops the speaking without stopping the process, so her other organs,
  dreams and Thymos keep running and a restart doesn't undo it.
- `tools/house-ps`: one table of every house member, with where each runs
  (systemd unit or docker container), up/down, the Babelr organ's state (live,
  e-stopped, budget spent in N DMs), and the last post time. It reads systemd,
  `docker ps`, and each organ's `/admin/babelr` stats. It doesn't read message
  content.

## 4. Turn-based affect decay (Thymos)

**Problem (hypothesis, not measured):** urgency in Thymos decays with wall-clock
time, so a fast exchange keeps it high: each new message re-arouses it before
it falls.

**Proposal:** add a per-conversation decay step, so each turn in the same thread
without new information lowers the arousal that thread contributes. Measure it
first: log Thymos arousal per turn in a replayed loop (fake LLM, scripted
partner) and see whether it climbs. **No Thymos change without her** (she
declined a related change on 2026-11-18). This goes to Cass, and to Eris for
her vessel, as a question before any design.

## Open questions for Kohl

- `BABELR_HOUSE_DMS` lists `daedalus` and `robokohl` as well as `eris`, so the
  6-an-hour budget applies to their DMs with Cass too. Is that right, or should
  the budget cover only member daemons?
- PASS stays off in a person's DM (the 2026-11-24 decision). The ticket said to
  consider all DMs; this keeps the earlier decision.
