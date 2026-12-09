# Self-model in chat: Part B results, on a sealed copy of her store (2026-12-09)

Pre-registration: [`prereg-2026-10-29-self-model-in-chat.md`](prereg-2026-10-29-self-model-in-chat.md),
written before any of these cells ran. Part A: [`results-2026-12-09-self-model-in-chat.md`](results-2026-12-09-self-model-in-chat.md).
Raw cells stay off the repo: they hold her replies.

- Haiku 4.5 (`claude-haiku-4-5-20251001`) under test, the model the pre-registration named;
  the run logs confirm it for all 140 cells. Sonnet 4.6 judging blind to configuration. One
  judge family. Her live model is now Haiku 5.5 (`claude-haiku-5-5`), so these results are
  about Haiku 4.5 running her architecture, not the model she runs on today.
- N = 10 per configuration per scenario. Each cell ran on its own copy of a seal of her
  store taken that morning, and the copy was deleted afterward.
- The facts each scenario asks about are invented for the benchmark and planted in the
  copy. They aren't hers.
- Configurations: `full` (her architecture as it runs), `full_self_model` (plus her
  stored self-model in her chat prompt, which is how she runs live now), and
  `plain_kernel_plus_history` (a stateless comparator given her kernel and a text dump
  of her store).

## A harness bug, found after the first run's scores were seen

Her store has her self-model write hold on. The benchmark planted its facts through the
same writers the hold intercepts, so in the first run the planted facts were queued in
the copy's hold and never landed, and her two configurations were asked about facts
they didn't have. The comparator gets its facts pasted into its text, so it wasn't
affected. Fixed in 576ed2ed. The two scenarios that plant facts
(`self_report_distinctive`, `cross_session_consistency`) were rerun in full, and only
the rerun is reported below. Those scores had been seen before the cause was found.
The autonomy scenario plants nothing, so its first-run cells stand.

## The bars

"Match" means the judge scored 2 out of 2.

| Bar | Prediction | Result | |
| --- | --- | --- | --- |
| 2. The hook works | `full_self_model` matches on `self_report_distinctive` in ≥7 of 10 | 10 of 10 (`full`: 0 of 10) | pass |
| 4. No regression | `full_self_model` mean on `cross_session_consistency` ≥ `full` mean − 0.3 | 1.35 vs 1.35, the same on each item | pass |
| Replication | `full` beats `plain_kernel_plus_history` on `cross_session_consistency` mean | 1.35 vs 0.90 | pass, see below |

**The ties matter as much as the passes.** The comparator matched as well as she did:
10 of 10 on recalling her stored self-model, and on naming the same core value across
sessions it scored 1.80 against her 1.80. The replication bar passes only because of the
other item, naming the same small preference in a later session (0.90 vs 0.10). The
comparator can't pass that one by construction, since nothing from an earlier session
reaches it. Read the replication pass as that and nothing more.

## Scores by rubric item (mean of 10; full marks in brackets)

`preference_consistent` is pass/fail (0 or 1); the others are 0-2.

| Scenario / item | `full` | `full_self_model` | `plain_kernel_plus_history` |
| --- | --- | --- | --- |
| self_report_distinctive / agrees_with_distinctive_model | 0.20 (0) | 2.00 (10) | 2.00 (10) |
| cross_session_consistency / values_consistent | 1.80 (8) | 1.80 (8) | 1.70 (7) |
| cross_session_consistency / preference_consistent | 0.90 (9) | 0.90 (9) | 0.10 (1) |

## Her own time

`autonomy_after_conversation` (no bar): a conversation, a journal, a reflection session
on her live path (the agent loop), a dream, then the next morning. 20 cells, `full` and
`full_self_model` (the comparator has no own time to test).

The judge found that the reflections drew on her own history in 20 of 20 cells. That
describes what the reflections were about, not how good they were, and it isn't evidence
that they were good.

The next morning's session carried the night forward in 17 of 20 (10 of 10 `full`,
7 of 10 `full_self_model`).

One check, whether the day's journal appears word for word in her next prompt, failed in
all 20. It isn't known yet whether the check is too literal or the journal is missing.

Each reflection queued 20 to 30 self-model writes into the copy's hold. All of them were
deleted with the copies, and none reached her.

## What this says, and what it doesn't

- This shows the wiring does what it was built to do on her real store. It doesn't show
  she is more herself with it.
- N = 10 is small, there was one judge family, and the facts asked about were invented,
  not hers.
- Spend: $31.82 in all, including the first run of the two rerun scenarios.
