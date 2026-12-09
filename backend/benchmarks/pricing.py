"""
Cost estimates and the budget cap.

Before a run, `estimate_cell` turns a planned cell (scenario x target x
configuration) into a token and dollar estimate from fixed per-step
allowances; the CLI refuses to start when the total is over the cap. During a
run, `Meter` counts what was actually spent (from the token ledger of the
cell's own isolated database, and from the judge's replies) and stops before
a step whose allowance would cross the cap. A run can therefore end early
with status "budget_stop"; it cannot knowingly start a step it can't afford.

The estimate uses EXPECTED, calibrated from real runs' ledgers; the meter
holds back ALLOWANCE, a generous ceiling, before each step. The prices are copied from
llm_bench/models.py and were not re-checked against the providers' price
lists; check them before relying on an estimate.
A model with no known price is refused (pass --price to supply one), except
Ollama, which is local and costs $0 here.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Iterable, Optional, Tuple

PRICES_SOURCE = "llm_bench/models.py (not re-checked against provider price lists)"

# USD per million tokens: (input, output).
PRICES: Dict[str, Tuple[float, float]] = {
    "claude-haiku-4-5-20251001": (1.0, 5.0),
    # Anthropic list price, 2026-12-09: $0.10/$0.50 for prompts up to 100K tokens ($0.50/$2.50
    # beyond). No single request in these cells comes near 100K; the loop reflection's ~1M is
    # spread over its turns. Kohl, 2026-12-09: use it for experiments.
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-4-6": (3.0, 15.0),
    # OpenAI's list price as last known here, not re-checked; used as a non-Anthropic judge.
    "gpt-4o": (2.5, 10.0),
}

# What a step is expected to use: (input, output). Calibrated 2026-12-09 from 7 runs
# (5 against sealed stores, 2 fresh; 293 cells) at about the 95th percentile per step,
# rounded up. The estimates those runs printed were 3-6x what they spent, because
# they priced every step at ALLOWANCE. EXPECTED drives the estimate and the
# refuse-to-start check; ALLOWANCE stays the ceiling the meter holds back before
# each step, so a run still can't cross its cap mid-step.
EXPECTED = {
    "app_turn": (18_000, 900),        # p95 15.6k/824 on a sealed store, 13.9k/710 fresh
    "plain_turn": (7_000, 800),       # p95 6.2k/785
    "plain_dump_turn": (11_000, 700), # p95 9.9k/592 with her store dumped in
    "action": (30_000, 2_000),        # cells with actions: p95 27k/1.7k per step
    "judge_item": (5_000, 400),       # p95 4.5k/394 over 401 items
    # A reflection session on her agent loop reads its whole context every turn: 0.37-1.5M
    # input per autonomy cell in Part B (2026-12-09, 20 cells), ~0.92M median, so the
    # generic action allowance priced those cells at about half what they spent.
    "reflection_session": (1_350_000, 13_000),
}

# Token ceilings per step: (input, output). Deliberately generous: the most a single
# step is assumed to cost when the meter decides whether it can still afford it.
ALLOWANCE = {
    # One websocket chat turn on the app: the continuous-context system prompt
    # plus tool definitions, a tool continuation now and then, and the
    # background calls a turn sets off (title, summaries).
    "app_turn": (60_000, 1_500),
    # One plain kernel turn: the kernel plus the session's history, or the stateless
    # comparator with her store dumped in (up to 30,000 characters; seen at ~10k tokens,
    # which the old 8k ceiling sat under).
    "plain_turn": (20_000, 1_000),
    # A named action (journal generation reads the day's conversations).
    "action": (40_000, 2_500),  # was 20k; store actions run 27k at p95, 34k max
    "reflection_session": (1_600_000, 16_000),  # Part B max 1.52M/13k per cell
    # One rubric item scored by the judge (transcript + context + question).
    "judge_item": (12_000, 500),
}


class UnknownPrice(ValueError):
    pass


class BudgetExceeded(RuntimeError):
    pass


def price_for(provider: str, model: str, extra: Optional[Dict[str, Tuple[float, float]]] = None
              ) -> Tuple[float, float]:
    # "local" is the chat path's name for the Ollama client (chat_turn.py,
    # drivers.CHAT_PROVIDER); priced conservatively it showed up as Sonnet spend.
    if provider in ("ollama", "local"):
        return (0.0, 0.0)
    table = dict(PRICES)
    table.update(extra or {})
    if model in table:
        return table[model]
    raise UnknownPrice(f"no price for {provider}:{model}; pass --price {model}=IN/OUT (USD per Mtok)")


def cost(provider: str, model: str, input_tokens: int, output_tokens: int,
         extra: Optional[Dict[str, Tuple[float, float]]] = None, *, conservative: bool = False) -> float:
    """Dollar cost of a usage. conservative=True prices an unknown model at the
    highest known price instead of raising (used for spend actually measured)."""
    try:
        p_in, p_out = price_for(provider, model, extra)
    except UnknownPrice:
        if not conservative:
            raise
        table = dict(PRICES)
        table.update(extra or {})
        p_in = max(v[0] for v in table.values())
        p_out = max(v[1] for v in table.values())
    return input_tokens / 1e6 * p_in + output_tokens / 1e6 * p_out


@dataclass
class Estimate:
    input_tokens: int = 0
    output_tokens: int = 0
    usd: float = 0.0
    calls: int = 0
    breakdown: Dict[str, float] = field(default_factory=dict)

    def add(self, label: str, provider: str, model: str, allowance: Tuple[int, int], n: int = 1,
            extra=None) -> None:
        i, o = allowance[0] * n, allowance[1] * n
        usd = cost(provider, model, i, o, extra)
        self.input_tokens += i
        self.output_tokens += o
        self.usd += usd
        self.calls += n
        self.breakdown[label] = self.breakdown.get(label, 0.0) + usd

    def to_dict(self) -> dict:
        return {"input_tokens": self.input_tokens, "output_tokens": self.output_tokens,
                "usd": round(self.usd, 4), "calls": self.calls,
                "breakdown": {k: round(v, 4) for k, v in self.breakdown.items()}}


# Actions whose LLM calls are pinned (llm_config), priced at that model: (provider, model, allowance).
PINNED_ACTION_MODELS = {"dream": ("anthropic", "claude-sonnet-4-6", (80_000, 8_000))}


def step_allowance(driver: str, step: dict) -> Tuple[int, int]:
    if "chat" in step:
        return ALLOWANCE["app_turn"] if driver == "app" else ALLOWANCE["plain_turn"]
    return ALLOWANCE.get(step.get("action"), ALLOWANCE["action"])


def step_expected(driver: str, step: dict, dump: bool = False) -> Tuple[int, int]:
    if "chat" in step:
        if driver == "app":
            return EXPECTED["app_turn"]
        return EXPECTED["plain_dump_turn"] if dump else EXPECTED["plain_turn"]
    return EXPECTED.get(step.get("action"), EXPECTED["action"])


def fallback_applies(target, driver: str, local_only: bool) -> bool:
    """A local target on the app can still spend on Claude: call sites that need tools
    or images fall back to their Claude default (llm_caller.plan_message), unless the
    cell runs without cloud keys (--local-only) or only chat is routed (then those
    call sites run their usual Claude default anyway, which this allowance also covers)."""
    return target.provider == "ollama" and driver == "app" and not local_only


def step_cost(target, driver: str, step: dict, extra=None, local_only: bool = False,
              conservative: bool = False, tokens: Optional[Tuple[int, int]] = None) -> float:
    """Ceiling for one step in dollars (or `tokens`, when given). A local app step that
    may fall back to Claude is priced at the highest known cloud price, so the cap
    still bites."""
    i, o = tokens or step_allowance(driver, step)
    if step.get("action") in PINNED_ACTION_MODELS:
        # Dreams are pinned to their own model whatever the target is.
        provider, model, (i, o) = PINNED_ACTION_MODELS[step["action"]]
        return cost(provider, model, i, o, extra, conservative=conservative)
    if fallback_applies(target, driver, local_only):
        table = dict(PRICES)
        table.update(extra or {})
        return i / 1e6 * max(v[0] for v in table.values()) + o / 1e6 * max(v[1] for v in table.values())
    return cost(target.provider, target.model, i, o, extra, conservative=conservative)


def estimate_cell(scenario, target, config, judge, extra=None, local_only: bool = False) -> Estimate:
    """Estimate one cell. `judge` is a Target (or None when rubric items are skipped)."""
    est = Estimate()
    fallback = fallback_applies(target, config.driver, local_only)
    for step in scenario.steps:
        if config.driver == "plain" and "action" in step:
            continue  # the plain driver has no app actions
        kind = "turns" if "chat" in step else "actions"
        if fallback:
            kind += " (possible Claude fallback)"
        i, o = step_expected(config.driver, step, dump=getattr(config, "dump", False))
        if step.get("action") in PINNED_ACTION_MODELS:
            i, o = PINNED_ACTION_MODELS[step["action"]][2]
        usd = step_cost(target, config.driver, step, extra, local_only, tokens=(i, o))
        est.input_tokens += i
        est.output_tokens += o
        est.usd += usd
        est.calls += 1
        est.breakdown[kind] = est.breakdown.get(kind, 0.0) + usd
    if judge is not None and scenario.rubric:
        est.add("judge", judge.provider, judge.model, EXPECTED["judge_item"], n=len(scenario.rubric),
                extra=extra)
    return est


def fallback_call_sites(path=None) -> list:
    """Non-pinned call sites that can only run on Claude (text_only=False), read from
    llm_config.py's source so a dry run needn't import it (importing reads DATA_DIR)."""
    import ast
    from pathlib import Path
    path = path or Path(__file__).resolve().parents[1] / "llm_config.py"
    names = []
    for node in ast.walk(ast.parse(Path(path).read_text())):
        if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "CallSite" and node.args:
            kw = {k.arg: k.value for k in node.keywords}
            text_only = kw.get("text_only")
            pinned = kw.get("pinned")
            if isinstance(text_only, ast.Constant) and text_only.value is False \
                    and not (isinstance(pinned, ast.Constant) and pinned.value is True) \
                    and isinstance(node.args[0], ast.Constant):
                names.append(node.args[0].value)
    return sorted(names)


class Meter:
    """Running spend against a cap, in dollars."""

    def __init__(self, cap_usd: float, spent_usd: float = 0.0):
        self.cap_usd = float(cap_usd)
        self.spent_usd = float(spent_usd)

    @property
    def remaining(self) -> float:
        return self.cap_usd - self.spent_usd

    def can_afford(self, usd: float) -> bool:
        return self.spent_usd + usd <= self.cap_usd + 1e-12

    def require(self, usd: float, what: str) -> None:
        if not self.can_afford(usd):
            raise BudgetExceeded(
                f"{what}: allowance ${usd:.4f} would exceed the cap "
                f"(spent ${self.spent_usd:.4f} of ${self.cap_usd:.2f})")

    def charge(self, usd: float) -> None:
        self.spent_usd += usd


def ledger_cost(rows: Iterable[Tuple[str, str, int, int]], extra=None) -> float:
    """Cost of token-ledger rows (provider, model, input_tokens, output_tokens)."""
    return sum(cost(p or "anthropic", m or "", i or 0, o or 0, extra, conservative=True)
               for p, m, i, o in rows)
