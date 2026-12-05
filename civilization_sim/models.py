"""Core data structures for the civilization simulator."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List


AGE_MONTHS = 121 * 12
RESOURCE_TYPES = ("food", "water", "wood", "stone", "iron")
ATTRIBUTE_NAMES = (
    "intelligence",
    "aggression",
    "sociability",
    "ambition",
    "empathy",
    "curiosity",
)


@dataclass
class Attributes:
    """Civilization-wide attribute averages, each on a 0–100 scale."""

    intelligence: float = 50
    aggression: float = 50
    sociability: float = 50
    ambition: float = 50
    empathy: float = 50
    curiosity: float = 50

    def set_value(self, name: str, value: float) -> None:
        if name not in ATTRIBUTE_NAMES:
            raise ValueError(f"Unknown attribute: {name}")
        if not 0 <= value <= 100:
            raise ValueError("Attribute values must be between 0 and 100.")
        setattr(self, name, float(value))

    def as_dict(self) -> Dict[str, float]:
        return {name: float(getattr(self, name)) for name in ATTRIBUTE_NAMES}


@dataclass
class Event:
    description: str
    severity: int = 1
    major: bool = False


@dataclass
class SimulationState:
    year: int
    elapsed_months: int
    age_months: List[int]
    attributes: Attributes
    nodes: List[str]
    reserves: Dict[str, float] = field(
        default_factory=lambda: {resource: 0.0 for resource in RESOURCE_TYPES}
    )
    reserve_buffers_unlocked: Dict[str, bool] = field(
        default_factory=lambda: {resource: False for resource in RESOURCE_TYPES}
    )
    water_shortage_streak: int = 0
    food_shortage_months: List[bool] = field(default_factory=list)
    food_shortage_months_this_year: int = 0
    water_shortage_months_this_year: int = 0
    population_at_year_start: int = 0
    settlements: int = 0
    conflicts: int = 0
    sharing_events: int = 0
    territory_explored: int = 7
    births_total: int = 0
    deaths_total: int = 0
    lifespan_months_total: int = 0
    resource_inequality: float = 50.0
    history: List[Dict[str, object]] = field(default_factory=list)

    @property
    def population(self) -> int:
        return sum(self.age_months)

    @property
    def births_this_year(self) -> int:
        if not self.history:
            return 0
        return int(self.history[-1]["births"])

    @property
    def deaths_this_year(self) -> int:
        if not self.history:
            return 0
        return int(self.history[-1]["deaths"])

    @property
    def average_lifespan_years(self) -> float | None:
        if self.deaths_total == 0:
            return None
        return (self.lifespan_months_total / self.deaths_total) / 12

    def counts_by_age_band(self) -> Dict[str, int]:
        bands = {"0–9": 0, "10–17": 0, "18–34": 0, "35–50": 0, "51+": 0}
        for age_in_months, count in enumerate(self.age_months):
            years = age_in_months // 12
            if years < 10:
                bands["0–9"] += count
            elif years < 18:
                bands["10–17"] += count
            elif years < 35:
                bands["18–34"] += count
            elif years <= 50:
                bands["35–50"] += count
            else:
                bands["51+"] += count
        return bands
