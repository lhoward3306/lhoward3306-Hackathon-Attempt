"""Dependency-free local HTTP server and browser-facing simulation adapter."""

from __future__ import annotations

import json
import random
from collections import Counter
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from .engine import Simulation
from .models import ATTRIBUTE_NAMES, Attributes


STATIC_DIR = Path(__file__).with_name("web_static")
ART_PATH = Path(__file__).resolve().parent.parent / "Resource Node Hexagon Designs.png"
RESOURCE_NAMES = ("food", "water", "wood", "stone", "iron", "general land")


def _hex_ring(radius: int) -> list[tuple[int, int]]:
    if radius == 0:
        return [(0, 0)]
    points = []
    for q in range(-radius, radius + 1):
        for r in range(-radius, radius + 1):
            if max(abs(q), abs(r), abs(q + r)) == radius:
                points.append((q, r))
    points.sort(key=lambda point: (point[1], point[0]))
    return points


def _distance(point: tuple[int, int]) -> int:
    q, r = point
    return max(abs(q), abs(r), abs(q + r))


class HUDSimulation(Simulation):
    """Simulation with stable hex positions and artwork variants for each node."""

    def __init__(self, attributes: Attributes | None = None, seed: int | None = None):
        super().__init__(attributes=attributes, seed=seed)
        self.map_rng = random.Random(None if seed is None else seed ^ 0xA17F1C)
        self.node_positions = [(0, 0)] + _hex_ring(1)
        self.node_positions = self.node_positions[:len(self.state.nodes)]
        self.node_variants = [self.map_rng.randrange(3) for _ in self.state.nodes]
        self.chart_history: list[dict[str, Any]] = []
        self._record_chart_point(0, 0, 0)

    def _available_position(self) -> tuple[int, int]:
        occupied = set(self.node_positions)
        radius = max((_distance(position) for position in occupied), default=0)
        candidates = [point for point in _hex_ring(radius) if point not in occupied]
        if not candidates:
            candidates = [point for point in _hex_ring(radius + 1) if point not in occupied]
        return self.map_rng.choice(candidates)

    def _add_node(self) -> str:
        node = super()._add_node()
        self.node_positions.append(self._available_position())
        self.node_variants.append(self.map_rng.randrange(3))
        return node

    def _remove_nodes(self, count: int) -> list[str]:
        removed: list[str] = []
        for _ in range(min(max(0, count), len(self.state.nodes))):
            edge_radius = max(_distance(position) for position in self.node_positions)
            edge_indices = [
                index for index, position in enumerate(self.node_positions)
                if _distance(position) == edge_radius
            ]
            index = self.map_rng.choice(edge_indices)
            removed.append(self.state.nodes.pop(index))
            self.node_positions.pop(index)
            self.node_variants.pop(index)
        return removed

    def _record_chart_point(self, year: int, births: int, deaths: int) -> None:
        self.chart_history.append({
            "year": year,
            "population": self.state.population,
            "settlements": self.state.settlements,
            "births": births,
            "deaths": deaths,
            "average_lifespan_years": self.state.average_lifespan_years,
        })

    def advance_year(self):
        headline, events = super().advance_year()
        record = self.state.history[-1]
        record["settlements"] = self.state.settlements
        record["reserves"] = dict(self.state.reserves)
        self._record_chart_point(self.state.year, int(record["births"]), int(record["deaths"]))
        return headline, events

    def browser_snapshot(self) -> dict[str, Any]:
        snapshot = self.snapshot()
        snapshot["tiles"] = [
            {"id": index, "type": node, "q": point[0], "r": point[1], "variant": variant}
            for index, (node, point, variant) in enumerate(
                zip(self.state.nodes, self.node_positions, self.node_variants)
            )
        ]
        snapshot["chart_history"] = self.chart_history
        snapshot["food_shortage_last_eight"] = sum(self.state.food_shortage_months)
        snapshot["water_shortage_streak"] = self.state.water_shortage_streak
        snapshot["history"] = self.state.history
        snapshot["node_counts"] = dict(Counter(self.state.nodes))
        return snapshot


class HUDApplication:
    def __init__(self, seed: int | None = None):
        self.seed = seed
        self.simulation = HUDSimulation(seed=seed)
        self._reset_event_log()

    def _reset_event_log(self) -> None:
        self.event_log: list[dict[str, Any]] = [{
            "year": 0,
            "events": [
                "Simulation initialized.",
                "250 humans created.",
                "Seven starting nodes placed on the map.",
            ],
        }]

    def reset(self) -> dict[str, Any]:
        self.simulation = HUDSimulation(seed=self.seed)
        self._reset_event_log()
        return self.state()

    def state(self) -> dict[str, Any]:
        return {"snapshot": self.simulation.browser_snapshot(), "event_log": self.event_log}

    def advance(self) -> dict[str, Any]:
        deaths_before = self.simulation.state.deaths_total
        _, events = self.simulation.advance_year()
        year = self.simulation.state.year
        annual_deaths = self.simulation.state.deaths_total - deaths_before
        suppressed_topics = ("trade", "death", "conflict", "sharing")
        visible_events = [
            event.description
            for event in events
            if not any(topic in event.description.casefold() for topic in suppressed_topics)
        ]
        if annual_deaths:
            visible_events.append(
                f"Survival alert: {annual_deaths} people died this year."
            )
        self.event_log.append({"year": year, "events": visible_events})
        return self.state()

    def set_attributes(self, values: dict[str, Any]) -> dict[str, Any]:
        for name in ATTRIBUTE_NAMES:
            if name in values:
                self.simulation.state.attributes.set_value(name, float(values[name]))
        return self.state()


def serve(host: str = "127.0.0.1", port: int = 8000, seed: int | None = None) -> None:
    app = HUDApplication(seed)

    class Handler(SimpleHTTPRequestHandler):
        def __init__(self, *args: Any, **kwargs: Any):
            super().__init__(*args, directory=str(STATIC_DIR), **kwargs)

        def log_message(self, format: str, *args: Any) -> None:
            print(f"[browser-ui] {self.address_string()} {format % args}")

        def _json(self, payload: dict[str, Any], status: int = 200) -> None:
            data = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:
            path = urlsplit(self.path).path
            if path == "/api/state":
                self._json(app.state())
                return
            if path == "/assets/nodes.png":
                try:
                    data = ART_PATH.read_bytes()
                except OSError:
                    self.send_error(404, "Node artwork not found")
                    return
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(data)
                return
            self.path = "/index.html" if path == "/" else path
            super().do_GET()

        def do_POST(self) -> None:
            path = urlsplit(self.path).path
            length = int(self.headers.get("Content-Length", "0"))
            try:
                body = json.loads(self.rfile.read(length) or b"{}")
                if path == "/api/advance":
                    self._json(app.advance())
                elif path == "/api/reset":
                    self._json(app.reset())
                elif path == "/api/attributes":
                    self._json(app.set_attributes(body))
                else:
                    self._json({"error": "Unknown API endpoint"}, 404)
            except (ValueError, TypeError) as exc:
                self._json({"error": str(exc)}, 400)

    server = ThreadingHTTPServer((host, port), Handler)
    port = server.server_address[1]
    browser_host = "127.0.0.1" if host in {"0.0.0.0", "::"} else host
    if ":" in browser_host and not browser_host.startswith("["):
        browser_host = f"[{browser_host}]"
    url = f"http://{browser_host}:{port}"
    print(f"Civilization Simulator browser UI: {url}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nBrowser UI stopped.")
    finally:
        server.server_close()
