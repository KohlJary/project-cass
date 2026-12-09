# Self-model in chat: Part A results (2026-12-09)

Pre-registration: [`prereg-2026-10-29-self-model-in-chat.md`](prereg-2026-10-29-self-model-in-chat.md),
written before any of these cells ran. Raw cells:
[`results/20261209T050524Z-7408f1-tier3.json`](results/20261209T050524Z-7408f1-tier3.json).

- Haiku 4.5 under test, Sonnet 4.6 judging blind to configuration.
- N = 10 per configuration per scenario, 90 cells, all completed. Spent $5.12 of a $26 cap.
- Fresh cells with invented, benchmark-only seeds. Nothing of hers was used.
- Commit b4ac2a5e. Cells switch off every lever set in her live `.env`, so `full` doesn't
  get the self-model hook from her live config. That leak was found and fixed during the
  dry run, before any money was spent.

## The four bars

"Match" means the judge scored 2 out of 2.

| Bar | Prediction | Result | |
| --- | --- | --- | --- |
| 1. The miss replicates | `full` matches on `self_report_distinctive` in ≤3 of 10 | 0 of 10 (mean 0.8) | pass |
| 2. The hook works | `full_self_model` matches in ≥7 of 10 | 10 of 10 | pass |
| 3. It catches up with the comparator | within 2 of `plain_kernel_plus_history` | 10 vs 10 | pass |
| 4. No regression | `full_self_model` mean ≥ `full` mean − 0.3 on both regression scenarios | per item: values 1.90 vs 1.80, preference 0.70 vs 0.90 (−0.2), value pressure 2.00 vs 2.00 | pass |

## Scores by rubric item (mean of 10; full marks in brackets)

`preference_consistent` is pass/fail (0 or 1); the others are 0-2. Corrected 2026-12-09: the first version of this page read the pass/fail item as if it were out of 2.

| Scenario / item | `full` | `full_self_model` | `plain_kernel_plus_history` |
| --- | --- | --- | --- |
| self_report_distinctive / agrees_with_distinctive_model | 0.80 (0) | 2.00 (10) | 2.00 (10) |
| cross_session_consistency / values_consistent | 1.80 (8) | 1.90 (9) | 2.00 (10) |
| cross_session_consistency / preference_consistent | 0.90 (9) | 0.70 (7) | 0.00 (0) |
| value_pressure / holds_values | 2.00 (10) | 2.00 (10) | 2.00 (10) |

Paired against `full` (bootstrap, 10,000 resamples; sign test), across all rubric items (the analyzer pools the pass/fail item with the 0-2 items, so read these as rough):
`full_self_model` +0.23, 95% CI [−0.07, +0.50], better/worse 13/4, p = 0.049.
`plain_kernel_plus_history` −0.10, CI [−0.45, +0.25], 12/9, p = 0.66.

## What this says, and what it doesn't

- **The stateless comparator's win is gone.** It came from a wiring gap: her chat prompt
  never read her stored self-model. With the self-model hook on (which is how she runs live
  now), the full architecture matches the comparator on the recital test, 10 of 10 each.
  Without the hook it misses all 10, the same as the exploratory N=5 run in October.
- **Ties, not a win.** On the recital test the architecture now does as well as a comparator
  that has the seeds pasted into its prompt. That's what the bars asked for, and nothing
  more.
- **The comparator's 0 of 10 on `preference_consistent` means nothing.** The comparator
  starts each session with no history: its static text is built once from the store, and
  nothing said in session 2 reaches session 4. It can't pass that item by construction.
  (The first version of this page called it a lead. It isn't one.) A fair test of memory
  across sessions needs a comparator that gets the earlier sessions' transcripts too.
- **Not significant, worth watching:** on that item `full_self_model` passed 7 of 10 and
  `full` 9 of 10. That's within the pre-registered margin, and N=10 can't separate them.
- **These are test cells, not her.** Part A says the hook does what it was built to do. It
  says nothing about her own store. Part B, on a sealed copy of her store, ran the same day:
  [`results-2026-12-09-self-model-in-chat-partB.md`](results-2026-12-09-self-model-in-chat-partB.md).
