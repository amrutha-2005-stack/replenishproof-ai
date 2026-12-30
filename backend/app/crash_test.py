"""Contracts only. No scoring or simulation is run here."""
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Decision:
    store: str
    item: str
    order_units: int
    unit_cost_cents: int
    reported_stock: int
    lead_days: int
    budget_cents: int
    daily_demand: tuple[int, ...]


@dataclass(frozen=True)
class Scenario:
    # Identity defaults describe the baseline. Changes can be combined.
    demand_percent: int = 100
    extra_lead_days: int = 0
    actual_minus_reported_units: int = 0
    budget_cap_cents: int | None = None


@dataclass(frozen=True)
class Outcome:
    unmet_units: int
    overspend_cents: int
    reasons: tuple[str, ...]


class CrashTester(Protocol):
    def evaluate(self, decision: Decision, scenario: Scenario) -> Outcome: ...
