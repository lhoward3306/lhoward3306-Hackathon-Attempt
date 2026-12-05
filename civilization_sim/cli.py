"""Interactive terminal interface."""

from __future__ import annotations

import argparse
import sys
from typing import Dict

from .engine import Simulation
from .models import ATTRIBUTE_NAMES, RESOURCE_TYPES, Attributes


ATTRIBUTE_LABELS: Dict[str, str] = {
    "intelligence": "Intelligence (inefficient decisions → efficient resource management)",
    "aggression": "Aggression (peaceful but vulnerable → defensive, more conflict)",
    "sociability": "Sociability (isolated → communities and trade networks)",
    "ambition": "Ambition (limited development → innovation and resource competition)",
    "empathy": "Empathy (self-preservation → resource sharing and mutual aid)",
    "curiosity": "Curiosity (stable settlements → exploration and exposure to danger)",
}


def _read_value(prompt: str, default: float | None = None) -> float:
    while True:
        suffix = f" [{default:g}]" if default is not None else ""
        raw = input(f"{prompt}{suffix}: ").strip()
        if not raw and default is not None:
            return default
        try:
            value = float(raw)
            if 0 <= value <= 100:
                return value
        except ValueError:
            pass
        print("Enter a number from 0 to 100.")


def collect_attributes() -> Attributes:
    print("Set the civilization-wide average for each attribute (0–100).")
    values = {name: _read_value(ATTRIBUTE_LABELS[name], 50) for name in ATTRIBUTE_NAMES}
    return Attributes(**values)


def _apply_attribute_changes(simulation: Simulation, raw: str) -> bool:
    """Apply comma-separated name=value edits. Return False to quit."""
    if raw.lower() in {"q", "quit", "exit"}:
        return False
    if not raw:
        return True
    for piece in (piece.strip() for piece in raw.split(",") if piece.strip()):
        if "=" not in piece:
            print(f"Ignored {piece!r}; use name=value (for example empathy=70).")
            continue
        name, raw_value = (part.strip().lower() for part in piece.split("=", 1))
        try:
            simulation.state.attributes.set_value(name, float(raw_value))
        except (ValueError, TypeError) as exc:
            print(f"Could not apply {piece!r}: {exc}")
    return True


def print_status(simulation: Simulation, headline: str | None = None) -> None:
    state = simulation.state
    if headline:
        print(f"\n{'=' * 68}\nYEAR {state.year} HEADLINE: {headline}")
    else:
        print(f"\n{'=' * 68}\nCIVILIZATION STATUS — year {state.year}")
    lifespan = state.average_lifespan_years
    lifespan_text = f"{lifespan:.1f} years" if lifespan is not None else "not enough deaths yet"
    print(f"Population: {state.population} | Births this year: {state.births_this_year} | Deaths this year: {state.deaths_this_year}")
    print(f"Average lifespan (observed deaths): {lifespan_text}")
    print("Resource reserves: " + " | ".join(f"{resource.title()}: {round(state.reserves[resource])}" for resource in RESOURCE_TYPES))
    if state.history:
        latest = state.history[-1]
        print(
            "Shortages this year: "
            f"Starvation in {latest['food_shortage_months']} month(s) | "
            f"Dehydration in {latest['water_shortage_months']} month(s)"
        )
    print(f"Settlements: {state.settlements} | Conflicts: {state.conflicts} | Sharing events: {state.sharing_events}")
    print(f"Resource inequality: {state.resource_inequality:.1f}/100 | Territory explored: {state.territory_explored}")
    print("Age cohorts: " + " | ".join(f"{band}: {count}" for band, count in state.counts_by_age_band().items()))
    print(f"Known nodes ({len(state.nodes)}): " + ", ".join(state.nodes))


def print_attribute_values(attributes: Attributes) -> None:
    print("Current averages: " + ", ".join(f"{name}={value:g}" for name, value in attributes.as_dict().items()))


def run(seed: int | None = None) -> int:
    print("Civilization Simulator")
    print("Starting roaming population: 250; no shelter or settlement.")
    attributes = collect_attributes()
    simulation = Simulation(attributes=attributes, seed=seed)
    print_status(simulation)
    print("The seven starting nodes are known immediately; at least one is water.")
    if seed is not None:
        print(f"Random seed: {seed}")

    while simulation.state.population > 0:
        raw = input("\nPress Enter to advance one year, or type q to quit: ").strip()
        if raw.lower() in {"q", "quit", "exit"}:
            print("Simulation ended by user.")
            return 0
        headline, events = simulation.advance_year()
        print_status(simulation, headline.description)
        if headline.major:
            print("MAJOR EVENT — the simulation is paused. Press Enter to review and continue.")
            input()
        else:
            other_count = max(0, len(events) - 1)
            if other_count:
                print(f"{other_count} other outcome(s) occurred this year.")
        print_attribute_values(simulation.state.attributes)
        changes = input("Change averages for next year (name=value, comma-separated), or Enter to keep them; q to quit: ")
        if not _apply_attribute_changes(simulation, changes):
            print("Simulation ended by user.")
            return 0

    print("The civilization has ended.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the terminal civilization simulator.")
    parser.add_argument("--seed", type=int, default=None, help="Use a repeatable random seed.")
    args = parser.parse_args(argv)
    try:
        return run(seed=args.seed)
    except (EOFError, KeyboardInterrupt):
        print("\nSimulation ended.", file=sys.stderr)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
