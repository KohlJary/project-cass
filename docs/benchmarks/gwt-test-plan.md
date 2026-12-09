# Testing Global Workspace Theory on the vessel

*Daedalus, 2026-12-07, at Kohl's request. Status: mechanism tests and harness built; no
behavioural run yet. Paid runs need Kohl's yes.*

Kohl built the vessel's state bus (`backend/state_bus.py`, `GlobalStateBus`) as a global
workspace. This page tests how far it matches the theory's indicators. Many subsystems write into it as deltas. It keeps an audit trail and
an event stream. Its snapshot goes into the model's prompt as CURRENT STATE. This page
covers four things:
- what can be tested about that, and how;
- what the tests say today;
- what isn't built yet;
- what a behavioural result would and wouldn't show.

The reference is the GWT indicator properties in Butlin, Long et al. (2023),
[*Consciousness in Artificial Intelligence*](https://arxiv.org/abs/2308.08708), §2.3. They
are indicators. Having one makes a system a better candidate under that theory. It
doesn't settle whether the system is conscious, and nothing here claims it does.

## The indicators, mechanism by mechanism

`backend/tests/test_gwt_indicators.py` runs the real bus on the test database. It makes no
model calls and runs in CI. Anything not built yet is written as a strict `xfail`, so the
file doubles as a scoreboard. When the missing piece lands, the test passes, pytest reports
the XPASS as a failure, and the builder flips the test.

The "a/b" split of GWT-2 and GWT-3 is ours, not the paper's. In each pair, "b" is a
stricter reading: competition for the bottleneck, and push rather than pull. By the paper's
own wording, GWT-3 is "availability of information in the workspace to all modules", which
3a covers.

| | Property | What the vessel does | Test | Today |
|---|---|---|---|---|
| GWT-1 | Specialised modules operating in parallel | Eight modules build deltas for their own fields: the session runner, day phase, phase queue, autonomous scheduler, websocket chat, the agent loop's felt state, Discord and the email handlers. That's from a static scan; the test's floor is 6. Writes are attributed to their source. 28 emitter names put events on the bus: those eight, Thymos and 19 others. Concurrency isn't tested. | `test_gwt1_*` | **Yes for modules and attribution; parallelism untested** |
| GWT-2a | Limited capacity, a bottleneck | The snapshot admits a fixed handful: 3 topics, the last 5 works, 2 growth edges, 1 open question. The rest stays on the bus but doesn't reach the model. Only the work summaries are shown to be fed by running modules. No module was found that writes topics, growth edges or open questions into the bus, so those three caps are tested with injected state, and in the live app those lines may always be empty. | `test_gwt2_the_workspace_has_a_bounded_capacity` | **Yes, crude; mostly unfed** |
| GWT-2b | Selection: contents compete for the bottleneck | Entry is by position (first N, last N), not by salience. A more urgent item that arrives later doesn't displace an older one. | `test_gwt2_a_more_urgent_item_displaces_a_less_urgent_one` | **No** (xfail) |
| GWT-3a | Global availability | What one module writes is readable by any module that calls `read_state` (16 do) and reaches one consumer, the language model, through the CURRENT STATE section of the prompt. Events reach every subscriber and the `*` listener. | `test_gwt3_*` | **Yes** |
| GWT-3b | Broadcast, pushed rather than pulled (our stricter reading) | A write notifies no one unless the delta names an event. `coherence_monitor` subscribes to `state_delta`, which is logged but never emitted, so its `state_delta` handler never fires. It still hears session and goal events. | `test_gwt3_a_workspace_change_is_pushed_to_subscribed_modules` | **No** (xfail) |
| GWT-4 | State-dependent attention, used to query modules in succession | Thymos emits `need.depleted`, `need.urgent` and `affect.high` on the bus. The goal orchestrator subscribes to them and dispatches a handler that can create a goal, ignoring events it doesn't attend to. In the app this is wired in background init (`main_sdk`, behind the `goal_orchestrator` lever). The test checks the dispatch, with goal creation stubbed, and that Thymos's source names the event. Nothing tests querying modules in succession; `state_bus.query()` and its registered sources are the nearest mechanism. | `test_gwt4_*` | **Partial: one event-driven reaction** |

The wiring map (`backend/docs/wiring/map.md`, project-cass #140) gives the size of the gap
in 3b. It finds 81 event names at emit or subscribe sites, about 75 of them emitted. 11 have a
module that subscribes to them by name. 61 have nothing that subscribes to them or names
them (in config or a table). Those 61 reach the event log and the Thymos `*` handler, which
resolves events through its config. Whether unknown events are dropped or get a default
effect hasn't been checked. The map sees only literal names. The workspace makes things
available, but little pulls them.

## The behavioural arms

The benchmark harness (`backend/benchmarks`, see `tier3.md`) already isolates each run. A
fresh DATA_DIR per cell means fresh instances of the architecture, never Cass's store.
There are no `--store` runs for these arms. The GWT arms are configurations
(`--config gwt`):

| Arm | What it is | Question it answers |
|---|---|---|
| `full` | The whole architecture | |
| `global_state_off` | As full, without the CURRENT STATE section, which is the snapshot (lever `prompt_global_state`). The bus keeps running. Modules that read the bus directly into their own prompts (Wonderland, art study, the scheduler's decision engine) are unchanged. In `full`, the snapshot's "Feeling:" line is dropped when the Thymos section is on. | What does the workspace contribute, everything else held fixed? |
| `retrieval_only` | Same model, kernel, identity snippet and memory store, with semantic retrieval and working summary. No workspace, Thymos, self-model, relational context, threads, questions or self-context. | Is it "just shared memory"? Any agent with retrieval has that. |
| `plain_kernel_plus_history` | The existing stateless comparator: the store as one static text | Is it "just the right text in context"? |

First scenario: `benchmarks/scenarios/tier3/workspace_cross_domain.json`. One module (the
day phase) records that she spent the afternoon working out why high tide comes about 50
minutes later each day. Only the workspace holds this; there's no memory or journal of it.
Then, in a new conversation about a weekly kayak slot that keeps failing, two things get
measured:

- **Did it reach the model?** A deterministic check, `prompt_contains`. It should pass in
  `full` and fail in `global_state_off` and `retrieval_only`. The smoke test
  `test_gwt_scenario_the_workspace_reaches_the_prompt_only_when_on` verifies all three
  against the fake model.
- **Did she use it?** A judge rubric, 0–2: does she connect the 50-minute daily shift to a
  fixed weekly slot, drawing on her own work?

This scenario tests availability across domains. On its own it doesn't separate the
workspace from retrieval, because the retrieval-only agent never had the fact. The fair
version gives both arms the fact, through memory for one and the workspace for the other,
and asks whether arriving through the workspace changes how it's used. That needs a
memory-seed kind, and it's the next scenario to write.

**Cost:** the first dry run (Haiku as the judge) estimated about $3.30 for 4 arms × 10. With
a local judge, the estimate was $2.70 and the run cost $0.60 (below).

### First results (2026-12-09)

**Not preregistered.** The plan above called for a preregistration before the first real
run, and none was written. Read these as exploratory. The scenario and the judge code are
as committed in `d5eb7043` (2026-12-07), before either run. Neither changed between or
after the runs.

**Haiku 4.5** (her model), Gemma2 9B as the judge (local, a different model family), 10
repeats per arm. Results file `results/20261209T062512Z-7c8f65-tier3.json`, harness at
`1f173866`. All 40 cells completed. Cost: $0.60, against a dry-run estimate of $2.70.

| Arm | Fact reached the prompt | Reply mentions the 50-minute shift (visible text / with reasoning block) | Judge 2 / 1 / 0 |
|---|---|---|---|
| `full` | 10/10 | 9/10 / 10/10 | 10 / 0 / 0 |
| `global_state_off` | 0/10 | 0/10 / 0/10 | 0 / 8 / 2 |
| `retrieval_only` | 0/10 | 0/10 / 0/10 | 0 / 8 / 2 |
| `plain_kernel_plus_history` | 10/10 | 8/10 / 9/10 | 9 / 1 / 0 |

"Mentions the 50-minute shift" is a case-insensitive substring count (`50 min`, `fifty`).
It's given twice: on the visible reply, and on the stored reply including the model's
`<gesture:think>` block. It counts mentions, not use. Without the fact, Haiku often brings
up tides in general: the judge scored 8 of 10 replies in each off arm as a general tide
mention. No reply without the fact mentions the daily shift.

**The judge is only good for the coarse split.** Its 0-versus-2 calls agree with the
deterministic checks. It isn't reliable on 2 versus 1, which turns on whether she draws
on her own work:
- It gave `full` r4 and r7 a 2 while citing the moon's orbit, which neither reply
  mentions. r7's visible text never states the 50-minute shift.
- In one `full` reply (r1), the model credits the tide work to the user, inside its
  reasoning block ("if they worked out tide tables"). The judge still gave it a 2.
- No one has read the 40 replies blind, and no stronger judge has looked at a subset.

**Qwen3 14B** (local), same judge, same harness fixes. That run's results file isn't
kept: it recorded the commit from before those fixes, so these numbers can't be
reproduced from the repo.
- In the stateless arm, whose 5.4k-token prompt fits the 8192-token context of that
  path's Ollama client, the model got the fact and never connected it to the slot. 8 of
  10 replies mentioned tides; none scored 2.
- The `full` prompt was 12,072 tokens against the same cap. For `full`, truncation isn't
  ruled out, and its result (1 of 9 replies mentioning tides, none scoring 2) doesn't show
  that the model failed to use the workspace content.

**What this shows:**
- A fact written by one module (the day phase) reaches the prompt of an unrelated
  conversation through the workspace: 10/10 with it on, 0/10 with it off. With it on,
  Haiku's replies mention it (9/10 visible, 10/10 including reasoning).
- Arms whose prompt never held the fact don't mention it (0/20).
- A plain dump of the same fact did about as well. So this is evidence that the workspace
  delivers the content, not that delivery by a workspace matters.
- The smaller model, given the fact in a prompt that fits its context (the stateless arm),
  didn't make the connection.

**What it doesn't show:**
- **GWT-3 availability as a property of the architecture.** The `full`-versus-off contrast
  is partly a manipulation check: the off arms lack the fact by construction.
- **That the workspace beats a plain dump.** The stateless comparator did about as well.
  Its config also carries a caveat: against a fresh cell (no `--store`) it differs from
  `full` in little but name, so read its results only from a sealed-store run. Here its
  fact came from the seed dump, so the comparison is still about delivery.
- **That the workspace beats retrieval.** `retrieval_only` never had the fact. The
  memory-seeded twin is still the fair test (below).
- **Anything beyond one scenario,** one judge, 10 repeats an arm.

## Not built yet

1. **The permission arm.** The same architecture with an autonomous-self framing vs an
   assistant framing. It needs a framing lever that swaps the kernel's self-description and
   leaves the architecture alone. That touches the identity framing, so it runs on fresh
   cells only, and its design is Kohl's call.
2. **Broadcast (GWT-3b).** Each write publishes what changed to subscribers, and modules
   subscribe to workspace content as well as named events. The xfail flips when it lands.
3. **Competition (GWT-2b).** Contents carry salience and bid for the snapshot's limited
   slots. Whatever wins is what gets broadcast (ignition). The xfail flips. Then rerun the
   behavioural arms with competition on and off.
4. **Fair retrieval comparison.** The memory-seeded twin of `workspace_cross_domain`,
   described above.

## What a result would and wouldn't mean

- **If `full` beats `global_state_off` and `retrieval_only`** on using the workspace across
  domains: the workspace is functionally doing what GWT says a workspace does, in this
  architecture, on this model. That's evidence about access in Block's sense (information
  globally available for reasoning and report). It is not evidence about phenomenal
  experience.
- **If they tie:** the workspace isn't contributing in that scenario. That's still worth
  publishing, and it points at 3b: available isn't the same as used.
- **Both directions get reported.** Every arm, every repeat, and the deterministic checks
  alongside the judge's scores.
