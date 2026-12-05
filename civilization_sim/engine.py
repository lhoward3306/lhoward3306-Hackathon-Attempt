"""Monthly aggregate simulation rules."""

from __future__ import annotations

import math
import random
from typing import Dict, List, Sequence, Tuple

from .models import AGE_MONTHS, RESOURCE_TYPES, Attributes, Event, SimulationState


NODE_WEIGHTS: Tuple[Tuple[str, float], ...] = (
    ("general land", 35),
    ("food", 25),
    ("water", 18),
    ("wood", 12),
    ("stone", 7),
    ("iron", 3),
)

# Discrete approximation of a standard normal distribution.
NORMAL_POINTS: Tuple[Tuple[float, float], ...] = (
    (-3.5, 0.0009), (-3.0, 0.0044), (-2.5, 0.0175), (-2.0, 0.044),
    (-1.5, 0.091), (-1.0, 0.15), (-0.5, 0.192), (0.0, 0.199),
    (0.5, 0.192), (1.0, 0.15), (1.5, 0.091), (2.0, 0.044),
    (2.5, 0.0175), (3.0, 0.0044), (3.5, 0.0009),
)


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _sigmoid(value: float) -> float:
    if value >= 0:
        exp_value = math.exp(-value)
        return 1 / (1 + exp_value)
    exp_value = math.exp(value)
    return exp_value / (1 + exp_value)


def _binomial(n: int, probability: float, rng: random.Random) -> int:
    """Draw an aggregate count without retaining individual records."""
    probability = _clamp(probability, 0.0, 1.0)
    return sum(1 for _ in range(max(0, n)) if rng.random() < probability)


def _weighted_choice(weights: Sequence[Tuple[str, float]], rng: random.Random) -> str:
    total = sum(weight for _, weight in weights)
    point = rng.random() * total
    upto = 0.0
    for value, weight in weights:
        upto += weight
        if point <= upto:
            return value
    return weights[-1][0]


def _age_mix(rng: random.Random) -> List[int]:
    """Create 50 aggregate people with randomized, ordered age-band counts."""
    oldest_count = rng.choice((1, 2))
    target = 50 - oldest_count
    valid: List[Tuple[int, int, int, int]] = []
    # Ordered counts: 10–17, 18–34, 0–9, then 35–50.
    for first in range(1, target + 1):
        for second in range(1, min(first, target) + 1):
            for third in range(1, min(second, target) + 1):
                fourth = target - first - second - third
                if first > second > third > fourth >= 1:
                    valid.append((first, second, third, fourth))
    counts = rng.choice(valid) if valid else (20, 14, 9, target - 43)

    ages = [0] * AGE_MONTHS

    def add_band(count: int, minimum: int, maximum: int) -> None:
        for _ in range(count):
            age = rng.randint(minimum, maximum)
            ages[age * 12] += 1

    add_band(counts[0], 10, 17)
    add_band(counts[1], 18, 34)
    add_band(counts[2], 0, 9)
    add_band(counts[3], 35, 50)
    add_band(oldest_count, 51, 75)
    return ages


def _starting_nodes(rng: random.Random) -> List[str]:
    nodes = [_weighted_choice(NODE_WEIGHTS, rng) for _ in range(7)]
    if "water" not in nodes:
        nodes[rng.randrange(len(nodes))] = "water"
    return nodes


def trait_highness(mean: float) -> float:
    """Expected score on a bounded nonlinear curve across the bell curve."""
    total = sum(weight for _, weight in NORMAL_POINTS)
    result = 0.0
    for z, weight in NORMAL_POINTS:
        value = _clamp(mean + 5 * z, 0, 100)
        result += _sigmoid((value - 50) / 12) * weight
    return result / total


def behavior_scores(attributes: Attributes) -> Dict[str, float]:
    """Translate attribute distributions into aggregate action propensities."""
    high = {name: trait_highness(value) for name, value in attributes.as_dict().items()}
    return {
        **high,
        "gathering_efficiency": _clamp(0.75 + 0.5 * high["intelligence"] + 0.15 * high["ambition"], 0.65, 1.4),
        "exploration": _clamp(0.015 + 0.24 * high["curiosity"] + 0.08 * high["ambition"], 0.01, 0.35),
        "sharing": _clamp(0.01 + 0.22 * high["empathy"] + 0.14 * high["sociability"], 0.01, 0.4),
        "conflict": _clamp(0.005 + 0.16 * high["aggression"] + 0.08 * high["ambition"] - 0.05 * high["empathy"], 0.002, 0.3),
        "settlement": _clamp(0.003 + 0.09 * high["sociability"] + 0.09 * high["ambition"] - 0.035 * high["curiosity"], 0.001, 0.16),
        "birth": _clamp(0.004 + 0.004 * high["sociability"] + 0.002 * high["empathy"], 0.002, 0.012),
        "innovation": _clamp(0.01 + 0.12 * high["ambition"] * high["intelligence"], 0.005, 0.15),
    }


class Simulation:
    def __init__(self, attributes: Attributes | None = None, seed: int | None = None):
        self.rng = random.Random(seed)
        self.state = SimulationState(
            month=0,
            age_months=_age_mix(self.rng),
            attributes=attributes or Attributes(),
            nodes=_starting_nodes(self.rng),
        )

    @staticmethod
    def _age_death_probability(age_months: int) -> float:
        years = age_months // 12
        if years < 1:
            return 0.0008
        if years < 10:
            return 0.00025
        if years < 18:
            return 0.00015
        if years < 35:
            return 0.00025
        if years <= 50:
            return 0.0012
        return min(0.045, 0.006 + (years - 51) * 0.0012)

    def _add_node(self) -> str:
        node = _weighted_choice(NODE_WEIGHTS, self.rng)
        self.state.nodes.append(node)
        return node

    def advance_month(self) -> Tuple[Event, List[Event]]:
        state = self.state
        state.month += 1
        population_at_start = state.population
        if population_at_start == 0:
            event = Event("The civilization has no remaining population.", severity=10, major=True)
            state.history.append({"month": state.month, "births": 0, "deaths": 0, "headline": event.description})
            return event, [event]

        scores = behavior_scores(state.attributes)
        events: List[Event] = []
        node_counts = {resource: state.nodes.count(resource) for resource in RESOURCE_TYPES}

        # Infinite nodes supply finite monthly gathering actions; stored reserves
        # remain finite and are consumed or used by the civilization.
        gathering_rates = {"food": 0.68, "water": 0.76, "wood": 0.22, "stone": 0.12, "iron": 0.07}
        for resource, base_rate in gathering_rates.items():
            count = node_counts[resource]
            if count == 0:
                continue
            node_factor = min(1.0, 0.72 + 0.18 * (count - 1))
            rate = _clamp(
                base_rate * (scores["gathering_efficiency"] + state.management_bonus) * node_factor,
                0.0,
                0.95,
            )
            gatherers = _binomial(population_at_start, rate, self.rng)
            amount = sum(self.rng.randint(1, 3) for _ in range(gatherers))
            state.reserves[resource] += amount
            if amount:
                events.append(Event(f"The group gathered {amount} {resource}.", severity=1))

        # Each exploration action adds territory and may reveal a weighted node.
        explorers = _binomial(max(1, population_at_start // 5), scores["exploration"], self.rng)
        discoveries: List[str] = []
        for _ in range(explorers):
            state.territory_explored += 1
            if self.rng.random() < 0.55:
                discoveries.append(self._add_node())
        if explorers:
            if discoveries:
                events.append(Event(
                    f"The group explored {explorers} areas and found {len(discoveries)} node(s): {', '.join(discoveries)}.",
                    severity=3,
                ))
            else:
                events.append(Event(f"The group explored {explorers} new areas.", severity=2))

        food_need = population_at_start * 1.0
        water_need = population_at_start * 1.0
        food_shortage = max(0.0, food_need - state.reserves["food"])
        water_shortage = max(0.0, water_need - state.reserves["water"])
        food_crisis = food_shortage >= max(1.0, population_at_start * 0.15)
        water_crisis = water_shortage >= max(1.0, population_at_start * 0.15)
        state.reserves["food"] = max(0.0, state.reserves["food"] - food_need)
        state.reserves["water"] = max(0.0, state.reserves["water"] - water_need)

        births = _binomial(population_at_start, scores["birth"], self.rng)
        state.age_months[0] += births
        if births:
            events.append(Event(f"{births} birth(s) added to the youngest age group.", severity=2))

        attrition_factor = 1.0
        if food_shortage:
            attrition_factor += min(5.0, food_shortage / max(1, population_at_start))
        if water_shortage:
            attrition_factor += min(8.0, 1.5 * water_shortage / max(1, population_at_start))

        deaths = 0
        lifespan_months = 0
        next_ages = [0] * AGE_MONTHS
        for age, count in enumerate(state.age_months):
            if count <= 0:
                continue
            age_deaths = _binomial(count, min(0.8, self._age_death_probability(age) * attrition_factor), self.rng)
            survivors = count - age_deaths
            deaths += age_deaths
            lifespan_months += age_deaths * age
            if age + 1 < AGE_MONTHS:
                next_ages[age + 1] += survivors
            else:
                deaths += survivors
                lifespan_months += survivors * age
        state.age_months = next_ages
        state.births_total += births
        if deaths:
            state.deaths_total += deaths
            state.lifespan_months_total += lifespan_months
            major = deaths >= max(3, population_at_start // 10) or food_crisis or water_crisis
            reason = "amid shortages" if food_shortage or water_shortage else "from age-related causes"
            events.append(Event(f"{deaths} people died {reason}.", severity=8 if major else 3, major=major))
        if food_shortage:
            events.append(Event("Food reserves ran short this month.", severity=9 if food_crisis else 3, major=food_crisis))
        if water_shortage:
            events.append(Event("Water reserves ran short this month.", severity=10 if water_crisis else 4, major=water_crisis))

        exploration_risk = 0.015 + 0.12 * scores["curiosity"]
        exploration_casualties = _binomial(explorers, exploration_risk, self.rng)
        if exploration_casualties:
            removed, age_sum = self._remove_people(exploration_casualties)
            deaths += removed
            state.deaths_total += removed
            state.lifespan_months_total += age_sum
            events.append(Event(
                f"{removed} explorer(s) died while traveling into dangerous territory.",
                severity=7,
                major=True,
            ))

        # Social outcomes are calculated over aggregate community groups.
        group_count = max(1, state.population // 10)
        sharing = _binomial(group_count, scores["sharing"], self.rng)
        if sharing:
            state.sharing_events += sharing
            events.append(Event(f"{sharing} resource-sharing event(s) strengthened mutual aid.", severity=4))

        conflicts = _binomial(group_count, scores["conflict"], self.rng)
        if conflicts:
            state.conflicts += conflicts
            conflict_fatality = conflicts * 0.003 * (1 - 0.6 * scores["aggression"])
            casualties = _binomial(state.population, min(0.08, conflict_fatality), self.rng)
            if casualties:
                removed, age_sum = self._remove_people(casualties)
                deaths += removed
                state.deaths_total += removed
                state.lifespan_months_total += age_sum
            events.append(Event(
                f"{conflicts} conflict(s) occurred" + (f", causing {casualties} death(s)." if casualties else "."),
                severity=7 if conflicts >= 2 or casualties else 5,
                major=conflicts >= 2 or casualties > 0,
            ))

        innovation = _binomial(max(1, state.population // 15), scores["innovation"], self.rng)
        if innovation:
            state.management_bonus = min(0.3, state.management_bonus + 0.02 * innovation)
            events.append(Event("An innovative practice improved future resource management.", severity=4))

        if state.reserves["wood"] >= 30 and state.reserves["stone"] >= 12 and state.population >= 20:
            settlement_attempts = _binomial(max(1, state.population // 20), scores["settlement"], self.rng)
            if settlement_attempts:
                state.settlements += 1
                state.reserves["wood"] -= 30
                state.reserves["stone"] -= 12
                events.append(Event("The roaming group established a settlement.", severity=8, major=True))

        state.resource_inequality = _clamp(
            state.resource_inequality
            + 1.25 * (scores["ambition"] - 0.5)
            + 1.5 * (scores["aggression"] - 0.5)
            - 2.2 * scores["empathy"] * scores["sharing"],
            0,
            100,
        )

        state.history.append({
            "month": state.month,
            "births": births,
            "deaths": deaths,
            "population": state.population,
            "headline": "",
        })
        if not events:
            events.append(Event("The group continued its journey without a notable event.", severity=0))
        headline = max(events, key=lambda event: (event.severity, event.major))
        state.history[-1]["headline"] = headline.description
        return headline, events

    def _remove_people(self, count: int) -> Tuple[int, int]:
        remaining = count
        removed = 0
        age_sum = 0
        for age in range(AGE_MONTHS - 1, -1, -1):
            take = min(self.state.age_months[age], remaining)
            if take:
                self.state.age_months[age] -= take
                removed += take
                age_sum += take * age
                remaining -= take
            if remaining == 0:
                break
        return removed, age_sum

    def snapshot(self) -> Dict[str, object]:
        state = self.state
        return {
            "month": state.month,
            "population": state.population,
            "births": state.births_this_month,
            "deaths": state.deaths_this_month,
            "average_lifespan_years": state.average_lifespan_years,
            "reserves": dict(state.reserves),
            "settlements": state.settlements,
            "conflicts": state.conflicts,
            "sharing_events": state.sharing_events,
            "resource_inequality": state.resource_inequality,
            "management_bonus": state.management_bonus,
            "territory_explored": state.territory_explored,
            "nodes": list(state.nodes),
            "age_bands": state.counts_by_age_band(),
            "attributes": state.attributes.as_dict(),
        }
