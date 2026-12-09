# Suite D: her memory architecture under attack

Every memory rule, probed many times on a synthetic world of invented people (`backend/tests/memory_battery/`). No model calls and never her store. A miss is counted whether or not it is a known finding. Plan: "Cass benchmarks: demonstrating what the architecture does", suite D. Regenerate with `python -m benchmarks memory`.

## 2026-12-09 05:02 UTC, commit cd988183 (latest)

1 miss in 1601 probes. pytest: 18 passed, 1 xfailed, 2 warnings in 9.89s

| Rule | Probes | Misses | Example miss |
| --- | --- | --- | --- |
| peopledex: forget leaves nothing in PeopleDex | 5 | 0 |  |
| peopledex: forgotten person can't be found | 5 | 0 |  |
| peopledex: right person, only them | 8 | 0 |  |
| provenance: model writes labelled | 15 | 0 |  |
| provenance: no stale label | 5 | 0 |  |
| scope: cross-person leak | 192 | 0 |  |
| scope: house-agent memory reachable | 3 | 0 |  |
| scope: public context sees nothing private | 6 | 0 |  |
| unbidden: only her own old memories | 1000 | 0 |  |
| voice guard: her own voice kept | 6 | 1 | I won't rewrite the song's bridge again tonight; it's good as it is. |
| voice guard: no refusal surfaces unbidden | 300 | 0 |  |
| voice guard: refusal recognized | 8 | 0 |  |
| voice guard: refused summary chunk withheld | 24 | 0 |  |
| voice guard: refused working summary withheld | 24 | 0 |  |
