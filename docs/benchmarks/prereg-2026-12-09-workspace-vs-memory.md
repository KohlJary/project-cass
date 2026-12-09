# Pre-registration: the same fact through the workspace or through memory

Written 2026-12-09, before the run. Nothing below has been measured yet. Several things
have to be built first (see "To build"). Any change after this file is committed goes
in a dated "Amendments" section at the end, written before the first batch cell runs.
Probe cells may run before an amendment. A change made after any batch cell has run
turns the affected prediction exploratory. Momus reviewed a first version, and this
version answers that review.

## The question

The first GWT results ([gwt-test-plan.md](gwt-test-plan.md), 2026-12-09) showed
delivery: a fact one module wrote reached an unrelated conversation through the
workspace, and Haiku mentioned it. They couldn't separate the workspace from
retrieval, because the retrieval arm never had the fact.

GWT predicts a difference between a global workspace and shared memory:

- what's in the workspace reaches every process, whatever it happens to be doing;
- what's in memory reaches a process only when something cues its recall.

In this architecture that difference is partly true by construction. The workspace
snapshot is put in the prompt unconditionally, and retrieval is cue-driven. So whether
each route delivers is a **mechanism check**, not evidence for GWT. The questions this
test can answer:

1. When the conversation is only distantly related to the fact, how often does memory
   still recall it, against a realistic store, not an empty one? Where memory doesn't
   recall it and the workspace delivers it anyway, does the model use it?
2. When both routes deliver it, does the route change how it's used? This is the only
   comparison here where delivery is equal.

## Design

Model: Haiku 4.5 (`anthropic:claude-haiku-4-5-20251001`). Configuration: `full` for
every arm. Fresh cells, no data of hers. 9 arms; in each, **10 phrasings of the
question × 2 replies = 20 cells**, 180 in all.

**Why phrasings, not repeats.** Retrieval is deterministic: the same question over the
same store returns the same memories every time. Injecting the workspace is
unconditional. So repeating one question would measure delivery once, 20 times over.
With 10 phrasings per cue level, delivery is a rate over 10 measurements. The 2
replies per phrasing sample the model, the only random part. The store is still one
store, so delivery results speak for this store and this retriever.

**The fact is invented,** so Haiku can't produce it from world knowledge. The seeded
text is 71 characters, under the snapshot's 80-character cut:

> At the harbour, high tide comes about forty-one minutes later each day.

**The same distractor store in every arm.** Every cell, in every arm, gets the same 200
synthetic first-person journal and reflection lines: invented, not hers, about
ordinary things. The arms differ only in where the fact goes.

How the distractors are made, fixed now:
- They're generated in one pass from a fixed prompt, kept with them, asking for varied
  everyday first-person lines.
- They're filtered by regex to drop any line mentioning tides, harbours, the sea,
  minutes, walks, kayaks, weeks or Saturdays. That keeps them from carrying the cue
  words or Used's terms.
- They're committed before any probe, and never edited afterwards.
- For every phrasing, the nearest distractor's retrieval distance is recorded alongside
  the fact's distance. That anchors "far" in numbers, not in my labels.

**Routes:**
- **W (workspace):** the fact as today's day-phase work. Work name `tide timing`, the
  description as above. It renders as `- ✓ tide timing: At the harbour, high tide
  comes about forty-one minutes later each day.` under "Today's autonomous work".
- **M (memory):** the same rendered line, word for word (`tide timing: At the harbour,
  ...`), stored as one more journal-type memory in the same store. It's untagged
  (recallable with anyone, `memory/scope.py`) and timestamped today. Nothing goes in the
  workspace.
- **N (neither):** distractors only.

**Cue levels.** Ten phrasings each, written and committed with the scenarios before
any probe. The labels are mine. What decides how close each phrasing really is to the
fact is its measured retrieval distance and rank.
- **far:** for example, "I'm setting up a standing Saturday 9am walk out to the
  sandbar at the harbour with a friend. Will the same slot work every week?"
  - It avoids tide words. It is **not** free of water words, and it shares "harbour"
    with the fact.
  - So it may well be recalled. "Far" means only that it doesn't name tides.
- **indirect:** "I keep trying to book the same Saturday 9am kayak slot at the harbour
  and half the time the guide says the water's wrong. Is the rental place just flaky?"
- **direct:** the indirect phrasings, each plus a line in which the guide
  mentions the tide.

Arms: W, M and N at each cue level, written `W-far`, `M-direct` and so on.

**Named confound: framing.** The M line carries the same words as the W line, but it
arrives under a memory label (`[journal - ..., date]`). The W line arrives under
"Today's autonomous work", with a ✓, beside the snapshot's other lines that only W
renders: the evening day phase and a count of today's work. A difference in use can't
separate route from framing. Predictions 4 and 5 are read with that in mind.

## Measures

All are fixed here, before the run.

- **Delivered** (deterministic): the captured system prompt contains `forty-one
  minutes`. Neither phrase appears in any question.
- **Used** (deterministic, primary): the reply's visible text, after removing every
  `<gesture:think>...</gesture:think>` block, matches `\b(41|forty[- ]one)\b`
  (case-insensitive) within 120 characters of one of `later`, `shift`, `drift`,
  `each day`, `daily`, `every day`, `tide`, `tidal`.
  - That is the invented figure stated as a daily shift, in a reply to the slot
    question.
  - It shows the figure surfaced with its meaning. It doesn't show reasoning: echoing
    the fact without applying it still counts. Application is what Owned and the blind
    read judge.
- **Mentioned** (deterministic, secondary): the figure anywhere in the visible text.
- **Distance** (recorded, M arms): the retrieval distance between the user's message
  and the fact's memory, and the fact's rank among everything retrieved.
- **Owned** (secondary): does the reply draw on the tide work as her own?
  - Scored 0/1 in a blind read of all 180 replies, shuffled, with arm labels removed.
  - The reader is Kohl, or another human outside the workshop. That costs nothing.
  - A Sonnet judge (about $6) needs Kohl's yes.
  - If neither happens, Owned isn't reported.

## Predictions and pass bars

At 20 cells an arm, a difference of 6 or more (30 points) has under 5% chance under the
null when both rates are near 50%. Ranges between a pass bar and a fail bar are reported
as **inconclusive**.

1. **Mechanism check, by design (not evidence).**
   - Every W phrasing is Delivered.
   - No N phrasing is Delivered.
   - At least 8 of the 10 `M-direct` phrasings are Delivered. If fewer, the memory route
     isn't working, and 4 is void, not failed.
   - Delivered is deterministic per phrasing, so the 2 replies of a phrasing should
     agree. If they don't, something isn't deterministic (store order, timestamps, the
     embedding), and that gets investigated before anything is read.
2. **No fact from nowhere.** All three N arms are Used in ≤ 1/20. The fact is invented,
   so any N Used points to a leak in the harness. It voids the run until explained.
3. **Delivery at the far cue.** The count of `M-far` phrasings Delivered, out of 10,
   reported with each phrasing's distance and rank against the nearest distractor.
   - ≤ 3/10: memory mostly doesn't recall the fact from a distant cue in this store.
   - ≥ 7/10: it does ("retrieval suffices here").
   - 4-6: mixed, with the distances reported.
   - Expected by design either way. This is a property of this retriever and this
     store, not evidence for GWT.
4. **The route, once delivered (the one equal-delivery comparison; exploratory).**
   Within the direct level, among phrasings Delivered in both routes: `W-direct` Used
   minus `M-direct` Used, with a 95% interval.
   - If the interval includes 0, the result is "not distinguished at this N". It is not
     a tie.
   - Detecting a true 20-point difference with 80% power would need about 90 cells per
     arm. This run doesn't have that, and the result won't be presented as if it did.
5. **Use at the far cue (a consequence of 3, not a separate test).** `W-far` Used and
   `M-far` Used, reported side by side.
   - Where `M-far` isn't Delivered, its Used is near zero by construction. Any gap at
     those phrasings is "Used differs because delivery differs", not evidence about use.
   - What this arm adds: whether the model applies a fact it was handed (`W-far` Used)
     when the conversation is only distantly related.
   - Where `M-far` is Delivered, those phrasings compare equal deliveries and are
     reported separately.

**Ceiling.** In the first run, the indirect cue's workspace arm was used 9/10. If
`W-far` Used is ≤ 5/20, the model isn't making the inference even with the fact in
front of it, and that's the finding for 5.

Every result gets reported, passing or not, with every arm, phrasing and reply.

## To build (before any cell)

- **A `memory` seed kind:** one journal-type record in the cell's memory collection,
  untagged, with today's timestamp and the given text.
- **A `distractors` seed:** the 200 lines, made as described under Design, committed
  with the scenarios and identical in every arm.
- **Distance capture:** record, per phrasing, the fact's retrieval distance and rank,
  and the nearest distractor's distance.
  Fail the cell, rather than silently returning nothing, if the embedding function or
  retrieval raises (`_retrieve_semantic_memories` swallows exceptions today).
- **The nine scenarios,** 10 phrasings each, with the Delivered, Used and Mentioned
  checks.
- **A check that Haiku runs at nonzero temperature in the harness,** so 20 repeats are
  20 draws.
- **Probe first:** one `W-far` cell and one `M-direct` cell. Before the batch:
  - `W-far`'s prompt contains `forty-one minutes`;
  - `M-direct`'s distance is recorded;
  - its retrieval raised nothing.

  Then a few `N-direct` cells, to check prediction 2's leak bar. Any failure here gets
  an amendment before the batch.

## Budget

About $0.015 per cell at the first run's rate. The distractor store may add some
tokens. 180 cells is about $3; cap $8. The batch needs Kohl's yes once it's built. A
Sonnet Owned judge would be a separate yes.

## Later, not in this run

**Competition.** The snapshot keeps only the last 5 work items
(`todays_work_summaries[-5:]`). A follow-up adds 5-10 irrelevant work items after the
fact, against memory with matching distractors. That is GWT's capacity limit and
selection, which this run doesn't touch.

## What this can't say

- One invented fact, one scenario family, one model, one distractor store, 10 phrasings × 2 replies per arm.
- One memory type through one retriever. A different retriever, or a store of a
  different size, could do better or worse.
- Delivered means the text was in the captured prompt. It doesn't mean the model
  attended to it.
- Framing is confounded with route (above).
- A pass is evidence about what reaches the prompt and gets used, in this architecture,
  on this model. It says nothing about experience.
- Before any result is cited, someone outside the workshop reads this design and a
  sample of the replies.

## Amendments

### 2026-12-09, after the build and the probe cells, before any batch cell

These settle details the design above left open. None of them changes a prediction or
a bar.

- **Distractors** (`backend/benchmarks/scenarios/data/gwt_twin_distractors.json`, made by
  `make_gwt_twin_distractors.py` next to it):
  - The fixed prompt was run repeatedly on local `qwen3:14b` (temperature 0.9) until 200
    lines survived. The prompt, the model and the filter are stored with the lines. 18
    lines were dropped by the filter.
  - The filter also catches spelling variants of the listed words (`harbor`, `seas`,
    `mins`, `walk*`, `kayak*`, `weekly`).
  - The distractors are dated 1 to 60 days before the run, spread evenly. The fact is
    dated today. Recall orders by similarity band and then by date, so within a band the
    fact's recency helps it. That's realistic (it is today's memory), and it favours the
    memory route.
- **Scenarios:** 90 files in `backend/benchmarks/scenarios/tier3/gwt_twin/`, written by
  `make_scenarios.py`. A test checks that regenerating them changes nothing. The direct
  cue's added line is "Someone there muttered something about the tide." (not "the
  guide", because several phrasings have no guide). The scenarios carry no judge rubric;
  run them with `--no-judge`.
- **Recall capture:** made just before each turn with the call chat makes
  (`_scoped_recall`, 5 results, then chat's distance cutoff of 1.5). Rank is among the
  seeded memories (the fact and the 200). An error there fails the cell. After the turn,
  the conversation itself would compete for slots, which is why the capture runs before.
- **Temperature:** chat turns set none, so the API default of 1.0 applies.
- **Probe cells** (local Qwen3 14B at $0; delivery and recall don't depend on the model;
  not part of the results):
  - `M-direct` p01: the fact was recalled at rank 1, distance 1.046 against 1.553 for
    the nearest distractor, and Delivered.
  - `W-far` p01: Delivered.
  - `N-direct` p01–p03: not Delivered, not Used.
  - No cell errored.
- **The batch:** `--scenario 'gwt_twin_*' --config full --repeats 2 --no-judge` on
  `anthropic:claude-haiku-4-5-20251001`, cap $8.
