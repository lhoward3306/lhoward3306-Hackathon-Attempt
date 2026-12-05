"""Monthly aggregate simulation rules."""

from __future__ import annotations

import math
import random
from collections import Counter
from typing import Dict, List, Sequence, Tuple

from .models import AGE_MONTHS, ATTRIBUTE_NAMES, RESOURCE_TYPES, Attributes, Event, SimulationState


NODE_WEIGHTS: Tuple[Tuple[str, float], ...] = (
    ("general land", 35),
    ("food", 25),
    ("water", 18),
    ("wood", 12),
    ("stone", 7),
    ("iron", 3),
)
LOSS_ORDER = ("iron", "stone", "wood", "food", "water")
FOOD_TRADE_SOURCES = (("wood", 2.0), ("stone", 4.0), ("iron", 12.0))
WATER_TRADE_SOURCES = (("food", 2.0), ("wood", 4.0), ("stone", 8.0), ("iron", 24.0))
RESOURCE_BUFFERS = {"food": 100.0, "water": 100.0, "wood": 100.0, "stone": 100.0, "iron": 25.0}
RESOURCE_PRODUCTION_MODIFIERS = {"food": 1.0, "water": 1.0, "wood": 0.5, "stone": 0.3, "iron": 0.1}
SHORTAGE_DEATH_RATES = (
    (0, 10 * 12, 0.15),
    (10 * 12, 18 * 12, 0.10),
    (18 * 12, 35 * 12, 0.05),
    (35 * 12, 51 * 12, 0.10),
    (51 * 12, AGE_MONTHS, 0.15),
)
INDICATOR_EVENT_TEXT = {
    "intelligence": {
        "low": ("A failed harvest plan", "Poor calculations sent the group to the wrong fields, and stores ran short.", "food"),
        "high": ("Cruel efficiency", "Leaders cut food support for people they judged less productive. Waste fell, but the group paid a human cost.", "food"),
        "positive": ("A careful inventory", "Clear records helped the group preserve its stores and plan a more efficient harvest.", "food"),
    },
    "aggression": {
        "low": ("An unguarded supply route", "Raiders found little resistance and carried away supplies.", "iron"),
        "high": ("A feud escalates", "An aggressive patrol provoked a neighboring group, turning a border dispute into a costly fight.", "iron"),
        "positive": ("A strong defense", "A disciplined defense repelled an attack and protected the group's stores.", "iron"),
    },
    "sociability": {
        "low": ("Trade falls quiet", "Isolated families missed a chance to exchange goods and coordinate supplies.", "wood"),
        "high": ("Conformity strains the network", "Pressure to agree drove some traders away and disrupted exchanges.", "wood"),
        "positive": ("A new trade network", "Several communities coordinated exchanges and moved useful goods where they were needed.", "food"),
    },
    "ambition": {
        "low": ("A project is abandoned", "The group stopped work on a shared improvement, leaving materials unused.", "stone"),
        "high": ("The resource race", "Competing leaders rushed ambitious construction and consumed supplies faster than planned.", "stone"),
        "positive": ("A successful public project", "A shared construction effort improved storage and made better use of materials.", "stone"),
    },
    "empathy": {
        "low": ("Aid is withheld", "Families protected their own stores while vulnerable neighbors went without help.", "food"),
        "high": ("Aid exceeds supplies", "The group shared widely, but gave away more provisions than it could comfortably replace.", "water"),
        "positive": ("A mutual-aid network", "Neighbors organized food and water for households facing shortages.", "food"),
    },
    "curiosity": {
        "low": ("A missed spring", "Few scouts ventured beyond familiar routes, and the group missed a nearby source of water.", "water"),
        "high": ("A dangerous expedition", "Scouts pushed too far into unknown land and lost supplies on the return journey.", "water"),
        "positive": ("A useful discovery", "Scouts found a promising resource site and brought back supplies and a safer route.", "water"),
    },
}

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


def _exponential_ease(value: float) -> float:
    """Exponential interpolation normalized to map 0–1 onto 0–1."""
    value = _clamp(value, 0.0, 1.0)
    curve = 2.0
    return (math.exp(curve * value) - 1) / (math.exp(curve) - 1)


def attribute_event_probabilities(score: float) -> Dict[str, float]:
    """Return mutually exclusive positive, negative, and no-event odds in percent."""
    score = _clamp(score, 0.0, 100.0)
    if score < 20:
        progress = _exponential_ease((20 - score) / 20)
        negative = 70 + 20 * progress
        positive = 100 - negative
        no_event = 0
    elif score < 50:
        progress = _exponential_ease((50 - score) / 30)
        negative = 20 + 50 * progress
        no_event = 10 * (1 - progress)
        positive = 100 - negative - no_event
    elif score <= 80:
        progress = _exponential_ease((score - 50) / 30)
        negative = 20 + 50 * progress
        no_event = 10 * (1 - progress)
        positive = 100 - negative - no_event
    else:
        progress = _exponential_ease((score - 80) / 20)
        negative = 70 + 20 * progress
        positive = 100 - negative
        no_event = 0
    return {"positive": positive, "negative": negative, "none": no_event}


def _consequence_points(score: float) -> int:
    """Scale impacts from 1 point at 50, 5 at 20/80, and 7 at 0/100."""
    distance = abs(_clamp(score, 0, 100) - 50)
    if distance <= 30:
        magnitude = 1 + 4 * distance / 30
    else:
        magnitude = 5 + 2 * (distance - 30) / 20
    return int(_clamp(math.floor(magnitude + 0.5), 1, 7))


def population_multiplier(population: int) -> float:
    if population < 1000:
        return 1.0
    if population < 5000:
        return 1.5
    if population < 10000:
        return 2.0
    if population < 20000:
        return 2.5
    return 3.0


def behavior_scores(attributes: Attributes) -> Dict[str, float]:
    """Translate attribute distributions into aggregate action propensities."""
    high = {name: trait_highness(value) for name, value in attributes.as_dict().items()}
    return {
        **high,
        "sharing": _clamp(0.01 + 0.22 * high["empathy"] + 0.14 * high["sociability"], 0.01, 0.4),
        "conflict": _clamp(0.005 + 0.16 * high["aggression"] + 0.08 * high["ambition"] - 0.05 * high["empathy"], 0.002, 0.3),
        "settlement": _clamp(0.003 + 0.09 * high["sociability"] + 0.09 * high["ambition"] - 0.035 * high["curiosity"], 0.001, 0.16),
    }


class Simulation:
    def __init__(self, attributes: Attributes | None = None, seed: int | None = None):
        self.rng = random.Random(seed)
        self.state = SimulationState(
            year=0,
            elapsed_months=0,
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

    def _apply_food_water_waste(self) -> List[str]:
        """Halve food or water reserves that exceed five times the population."""
        state = self.state
        if state.population == 0:
            return []

        wasted = []
        limit = 5 * state.population
        for resource in ("food", "water"):
            if state.reserves[resource] > limit:
                lost = state.reserves[resource] / 2
                state.reserves[resource] /= 2
                wasted.append(f"{lost:g} {resource} wasted from excess stores.")
        return wasted

    def _apply_loss_chain(self, resource: str, base_percent: int) -> Tuple[str, int]:
        """Apply a population-scaled loss, falling through resources to people."""
        state = self.state
        multiplier = population_multiplier(state.population)
        percentage = base_percent * multiplier
        start = LOSS_ORDER.index(resource)
        attempted: List[str] = []

        for candidate in LOSS_ORDER[start:]:
            attempted.append(candidate)
            applied_percent = min(100.0, percentage)
            amount = math.floor(state.reserves[candidate] * applied_percent / 100)
            if state.reserves[candidate] > 0 and amount < applied_percent:
                amount = min(state.reserves[candidate], math.ceil(applied_percent))
            if amount > 0:
                state.reserves[candidate] -= amount
                self._refresh_resource_buffers()
                fallback = "" if candidate == resource else f" {resource.title()} was unavailable, so the loss fell through to {candidate.title()}."
                return (
                    f"Lost {applied_percent:g}% of {candidate} ({amount} units).{fallback}",
                    0,
                )
            percentage *= 2

        applied_percent = percentage
        possible_deaths = math.floor(state.population * applied_percent / 100)
        possible_deaths = min(state.population, possible_deaths)
        deaths, age_sum = self._remove_people(possible_deaths)
        state.deaths_total += deaths
        state.lifespan_months_total += age_sum
        state.reserves = {key: max(0.0, value) for key, value in state.reserves.items()}
        route = " → ".join(name.title() for name in attempted) + " → People"
        return (
            f"No reserve along {route} could absorb the loss; {deaths} people died "
            f"({applied_percent:g}% of the remaining population, rounded down).",
            deaths,
        )

    def _apply_gain(self, resource: str, base_percent: int) -> str:
        """Apply a population-scaled positive resource effect without fallback."""
        state = self.state
        percentage = base_percent * population_multiplier(state.population)
        current = state.reserves[resource]
        amount = max(1, math.floor(current * percentage / 100))
        state.reserves[resource] += amount
        waste_events = self._apply_food_water_waste() if resource in ("food", "water") else []
        self._refresh_resource_buffers()
        result = f"{resource.title()} increased by {amount} units ({percentage:g}% gain)."
        if waste_events:
            result += " " + " ".join(waste_events)
        return result

    def _apply_indicator_events(self) -> Tuple[List[Event], int]:
        """Roll attribute-linked annual events and apply their effects."""
        state = self.state
        events: List[Event] = []
        event_deaths = 0
        if state.population == 0:
            return events, event_deaths

        for attribute in ATTRIBUTE_NAMES:
            if state.population == 0:
                break
            value = float(getattr(state.attributes, attribute))
            odds = attribute_event_probabilities(value)
            roll = self.rng.random() * 100
            if roll < odds["positive"]:
                title, story, resource = INDICATOR_EVENT_TEXT[attribute]["positive"]
                points = _consequence_points(value)
                new_value = min(100.0, value + points)
                state.attributes.set_value(attribute, new_value)
                impact = self._apply_gain(resource, points)
                score_note = (
                    f"{attribute.title()} stayed at 100 due to its cap."
                    if value >= 100
                    else f"{attribute.title()} rose by {new_value - value:g} point(s) to {new_value:g}."
                )
                node_note = ""
                if attribute == "curiosity":
                    found_count = points * 2
                    found_nodes = [self._add_node() for _ in range(found_count)]
                    state.territory_explored += found_count
                    node_summary = ", ".join(
                        f"{kind} ×{count}" for kind, count in sorted(Counter(found_nodes).items())
                    )
                    node_note = f" The group explored {found_count} areas and found {found_count} node(s): {node_summary}."
                events.append(Event(
                    f"{title}: {story} {score_note} {impact}{node_note}",
                    severity=5 + points,
                    major=False,
                ))
            elif roll < odds["positive"] + odds["negative"]:
                low_side = value < 50 or (value == 50 and self.rng.random() < 0.5)
                event_kind = "low" if low_side else "high"
                title, story, resource = INDICATOR_EVENT_TEXT[attribute][event_kind]
                points = _consequence_points(value)
                if value < 50:
                    new_value = min(50.0, value + points)
                elif value > 50:
                    new_value = max(50.0, value - points)
                else:
                    new_value = 50.0
                state.attributes.set_value(attribute, new_value)
                impact, deaths = self._apply_loss_chain(resource, points)
                event_deaths += deaths
                if attribute == "curiosity" and low_side:
                    nodes_to_lose = points
                    lost_nodes = self._remove_nodes(nodes_to_lose)
                    if lost_nodes:
                        node_summary = ", ".join(
                            f"{kind} ×{count}" for kind, count in sorted(Counter(lost_nodes).items())
                        )
                        impact += f" The group lost {len(lost_nodes)} known node(s): {node_summary}."
                    else:
                        impact += " No known nodes were available to lose."
                score_change = abs(new_value - value)
                score_note = (
                    f"{attribute.title()} stayed at 50, its midpoint."
                    if score_change == 0
                    else f"{attribute.title()} moved {score_change:g} point(s) toward 50 to {new_value:g}."
                )
                events.append(Event(
                    f"{title}: {story} {score_note} The event used a {points}-point consequence scale. {impact}",
                    severity=11 + points,
                    major=True,
                ))

        return events, event_deaths

    def _remove_nodes(self, count: int) -> List[str]:
        count = min(max(0, count), len(self.state.nodes))
        if count == 0:
            return []
        indices = sorted(self.rng.sample(range(len(self.state.nodes)), count), reverse=True)
        removed: List[str] = []
        for index in indices:
            removed.append(self.state.nodes.pop(index))
        return removed

    def _trade_down_for(self, resource: str, needed: float,
                        sources: Sequence[Tuple[str, float]],
                        protected_food: float = 0.0) -> List[Tuple[str, float, float]]:
        """Convert higher-tier reserves into a resource to cover its shortfall."""
        state = self.state
        shortage = max(0.0, needed - state.reserves[resource])
        trades: List[Tuple[str, float, float]] = []
        for source, output_per_unit in sources:
            available = state.reserves[source]
            if source == "food":
                available = max(0.0, available - protected_food)
            used = min(available, shortage / output_per_unit)
            if used <= 0:
                continue
            received = used * output_per_unit
            state.reserves[source] -= used
            state.reserves[resource] += received
            shortage -= received
            trades.append((source, used, received))
            if shortage <= 1e-9:
                break
        self._refresh_resource_buffers()
        return trades

    def _refresh_resource_buffers(self) -> None:
        """Unlock each reserve buffer after its reserve first exceeds its threshold."""
        state = self.state
        for resource, threshold in RESOURCE_BUFFERS.items():
            if state.reserves[resource] > threshold:
                state.reserve_buffers_unlocked[resource] = True

    def _consumption_multiplier(self) -> float:
        self._refresh_resource_buffers()
        short_resources = sum(
            1 for resource, threshold in RESOURCE_BUFFERS.items()
            if self.state.reserve_buffers_unlocked[resource]
            and self.state.reserves[resource] < threshold
        )
        return 1.1 ** short_resources

    def _apply_shortage_mortality(self) -> Tuple[int, int]:
        """Apply one shortage-trigger death rate within each age cohort."""
        deaths = 0
        lifespan_months = 0
        for first_age, end_age, rate in SHORTAGE_DEATH_RATES:
            for age in range(first_age, min(end_age, AGE_MONTHS)):
                count = self.state.age_months[age]
                if count <= 0:
                    continue
                age_deaths = _binomial(count, rate, self.rng)
                if age_deaths:
                    self.state.age_months[age] -= age_deaths
                    deaths += age_deaths
                    lifespan_months += age_deaths * age
        return deaths, lifespan_months

    def advance_year(self) -> Tuple[Event, List[Event]]:
        """Run twelve internal monthly steps and return one annual headline."""
        state = self.state
        state.year += 1
        state.population_at_year_start = state.population
        state.food_shortage_months_this_year = 0
        state.water_shortage_months_this_year = 0
        self._refresh_resource_buffers()
        all_events: List[Event] = []
        eligible_population = sum(state.age_months[18 * 12 : 36 * 12])
        births = math.ceil(
            eligible_population * 0.08 * (1 + 0.25 * math.log(1 + state.settlements))
        )
        state.age_months[0] += births
        state.births_total += births
        if births:
            all_events.append(Event(
                f"{births} birth(s) added to the youngest age group.", severity=2
            ))
        deaths = 0
        for _ in range(12):
            if state.population == 0:
                break
            events, _, month_deaths = self._advance_month()
            all_events.extend(events)
            deaths += month_deaths
        indicator_events, indicator_deaths = self._apply_indicator_events()
        all_events.extend(indicator_events)
        deaths += indicator_deaths
        if not all_events:
            if state.population == 0:
                all_events.append(Event("The civilization has no remaining population.", severity=10, major=True))
            else:
                all_events.append(Event("The group continued its journey without a notable event.", severity=0))
        headline = max(all_events, key=lambda event: (event.severity, event.major))
        state.history.append({
            "year": state.year,
            "births": births,
            "deaths": deaths,
            "population": state.population,
            "food_shortage_months": state.food_shortage_months_this_year,
            "water_shortage_months": state.water_shortage_months_this_year,
            "headline": headline.description,
        })
        return headline, all_events

    def _advance_month(self) -> Tuple[List[Event], int, int]:
        state = self.state
        state.elapsed_months += 1
        population_at_start = state.population
        if population_at_start == 0:
            event = Event("The civilization has no remaining population.", severity=10, major=True)
            return [event], 0, 0

        scores = behavior_scores(state.attributes)
        events: List[Event] = []
        node_counts = {resource: state.nodes.count(resource) for resource in RESOURCE_TYPES}
        monthly_output = {
            resource: (
                count
                * state.population_at_year_start
                * RESOURCE_PRODUCTION_MODIFIERS[resource]
                / 12
            )
            for resource, count in node_counts.items()
        }
        reserves_before_production = dict(state.reserves)
        buffers_before_production = dict(state.reserve_buffers_unlocked)

        def produce_and_cover_needs(production_multiplier: float):
            state.reserves = dict(reserves_before_production)
            state.reserve_buffers_unlocked = dict(buffers_before_production)
            for resource, amount in monthly_output.items():
                state.reserves[resource] += amount * production_multiplier
            self._refresh_resource_buffers()

            consumption_multiplier = self._consumption_multiplier()
            food_need = population_at_start * (3.0 / 12) * consumption_multiplier
            water_need = population_at_start * (3.0 / 12) * consumption_multiplier
            food_trades = self._trade_down_for(
                "food", food_need, FOOD_TRADE_SOURCES
            )
            water_trades = self._trade_down_for(
                "water", water_need, WATER_TRADE_SOURCES,
                protected_food=food_need,
            )
            food_shortage = max(0.0, food_need - state.reserves["food"])
            water_shortage = max(0.0, water_need - state.reserves["water"])
            return (food_need, water_need, food_shortage, water_shortage,
                    food_trades, water_trades)

        (food_need, water_need, food_shortage, water_shortage,
         food_trades, water_trades) = produce_and_cover_needs(1.0)
        if food_shortage or water_shortage:
            (food_need, water_need, food_shortage, water_shortage,
             food_trades, water_trades) = produce_and_cover_needs(0.9)
        for source, used, received in food_trades:
            events.append(Event(
                f"The group traded {used:g} {source} down into {received:g} food to cover demand.",
                severity=2,
            ))
        for source, used, received in water_trades:
            events.append(Event(
                f"The group traded {used:g} {source} down into {received:g} water to cover demand.",
                severity=2,
            ))
        if food_shortage:
            state.food_shortage_months_this_year += 1
        if water_shortage:
            state.water_shortage_months_this_year += 1

        state.water_shortage_streak = state.water_shortage_streak + 1 if water_shortage else 0
        state.food_shortage_months.append(bool(food_shortage))
        state.food_shortage_months = state.food_shortage_months[-8:]
        water_death_trigger = state.water_shortage_streak >= 2
        food_death_trigger = sum(state.food_shortage_months) >= 4
        food_crisis = food_shortage >= max(1.0, population_at_start * 0.15)
        water_crisis = water_shortage >= max(1.0, population_at_start * 0.15)
        state.reserves["food"] = max(0.0, state.reserves["food"] - food_need)
        state.reserves["water"] = max(0.0, state.reserves["water"] - water_need)
        waste_events = self._apply_food_water_waste()
        for description in waste_events:
            events.append(Event(description, severity=1))

        attrition_factor = 1.0
        if food_shortage:
            attrition_factor += min(5.0, food_shortage / max(1, population_at_start))
        if water_shortage:
            attrition_factor += min(8.0, 1.5 * water_shortage / max(1, population_at_start))

        deaths = 0
        lifespan_months = 0
        if water_death_trigger:
            shortage_deaths, age_sum = self._apply_shortage_mortality()
            deaths += shortage_deaths
            lifespan_months += age_sum
            events.append(Event(
                f"Dehydration mortality affected the age cohorts: {shortage_deaths} death(s).",
                severity=10,
                major=True,
            ))
        if food_death_trigger:
            shortage_deaths, age_sum = self._apply_shortage_mortality()
            deaths += shortage_deaths
            lifespan_months += age_sum
            events.append(Event(
                f"Starvation mortality affected the age cohorts: {shortage_deaths} death(s).",
                severity=10,
                major=True,
            ))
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
        if deaths:
            state.deaths_total += deaths
            state.lifespan_months_total += lifespan_months
            major = deaths >= max(3, population_at_start // 10) or food_crisis or water_crisis
            reason = "amid shortages" if food_shortage or water_shortage else "from age-related causes"
            events.append(Event(f"{deaths} people died {reason}.", severity=8 if major else 3, major=major))
        if food_shortage:
            events.append(Event("Starvation: the community did not meet its food requirement this month.", severity=9 if food_crisis else 3, major=food_crisis))
        if water_shortage:
            events.append(Event("Dehydration: the community did not meet its water requirement this month.", severity=10 if water_crisis else 4, major=water_crisis))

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

        self._refresh_resource_buffers()
        settlement_count = state.settlements
        wood_cost = 50 + 5 * settlement_count
        stone_cost = 30 + 3 * settlement_count
        wood_buffer = 100 if state.reserve_buffers_unlocked["wood"] else 0
        stone_buffer = 100 if state.reserve_buffers_unlocked["stone"] else 0
        if (
            state.reserves["wood"] >= wood_cost + wood_buffer
            and state.reserves["stone"] >= stone_cost + stone_buffer
            and state.population >= 20
        ):
            settlement_attempts = _binomial(max(1, state.population // 20), scores["settlement"], self.rng)
            if settlement_attempts:
                state.settlements += 1
                state.reserves["wood"] -= wood_cost
                state.reserves["stone"] -= stone_cost
                self._refresh_resource_buffers()
                events.append(Event("The roaming group established a settlement.", severity=8, major=True))

        state.resource_inequality = _clamp(
            state.resource_inequality
            + 1.25 * (scores["ambition"] - 0.5)
            + 1.5 * (scores["aggression"] - 0.5)
            - 2.2 * scores["empathy"] * scores["sharing"],
            0,
            100,
        )

        return events, 0, deaths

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
            "year": state.year,
            "population": state.population,
            "births": state.births_this_year,
            "deaths": state.deaths_this_year,
            "average_lifespan_years": state.average_lifespan_years,
            "reserves": {resource: round(amount) for resource, amount in state.reserves.items()},
            "reserve_buffers_unlocked": dict(state.reserve_buffers_unlocked),
            "settlements": state.settlements,
            "conflicts": state.conflicts,
            "sharing_events": state.sharing_events,
            "resource_inequality": state.resource_inequality,
            "territory_explored": state.territory_explored,
            "nodes": list(state.nodes),
            "age_bands": state.counts_by_age_band(),
            "food_shortage_months": state.food_shortage_months_this_year,
            "water_shortage_months": state.water_shortage_months_this_year,
            "attributes": state.attributes.as_dict(),
        }
