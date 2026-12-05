# Civilization Simulator

A civilization simulator built with Python's standard library, with terminal and browser interfaces.

## Run it

### Terminal UI

```sh
python3 run_simulator.py
```

For a repeatable randomized start and run, pass a seed:

```sh
python3 run_simulator.py --seed 42
```

At startup, enter six civilization-wide attribute averages from 0 to 100. The simulation begins with 250 people, no shelter or settlement, and seven known nearby nodes. The age mix and node types are randomized; the starting nodes always include water.

Advance one year at a time by pressing Enter. Each annual turn processes twelve internal monthly steps, then displays one headline and the updated civilization indicators. Major events pause for acknowledgment. Attribute averages can be changed between years with comma-separated assignments, for example:

```text
empathy=70, curiosity=45, aggression=30
```

Press Enter at the change prompt to keep the current averages, or enter `q` to quit.

### Browser UI

```sh
python3 run_ui.py
```

After the server starts, open the URL printed in the terminal in your browser. To use a different port:

```sh
python3 run_ui.py --port 8080
```

Stop the browser UI with `Ctrl+C` in the terminal where it is running.

For a repeatable browser simulation, pass a seed:

```sh
python3 run_ui.py --seed 42
```

## Model notes

- The population is stored as aggregate counts by age in months, not as individual records. The starting counts follow the requested age-band ranking, with one or two people over 50. The CLI advances and reports in years.
- Annual births equal the count aged 18–35 at year start × 0.08 × (1 + 0.25 × ln(1 + settlements)), rounded up.
- Attribute variation uses an approximate bell curve centered on each input average, with a 5-point standard deviation and values bounded to 0–100.
- Attribute effects use bounded nonlinear curves with diminishing returns.
- Starting and newly discovered node types use fixed weights: general land 35%, food 25%, water 18%, wood 12%, stone 7%, iron 3%. If the seven-node starting draw has no water node, one node is replaced with water.
- Monthly production is based on the matching resource-node count × population at year start × the resource modifier, divided across twelve months. Modifiers are 1.0 for food and water, 0.5 for wood, 0.3 for stone, and 0.1 for iron. If full-rate production and trading still leave food or water demand unmet, that month's production is multiplied by 0.9 for every resource. Yearly reports round reserves to whole numbers.
- Each person uses 3 food and 3 water per year, consumed evenly by month. Shortages are covered automatically by trading down: 1 iron = 3 stone, 1 stone = 2 wood, 1 wood = 2 food, and 1 food = 2 water. Food demand is covered first, and food needed for upkeep is reserved before any surplus is traded for water.
- If food or water reserves exceed five times the population, half of that reserve is lost to waste.
- Food, water, wood, and stone have 100-unit reserve thresholds; iron has a 25-unit threshold. Each threshold activates after the reserve first exceeds it. Shortages below activated thresholds multiply food and water use by 1.1 per short resource, up to 1.1⁵, until each reserve recovers. Automatic trades and event losses can pass below the thresholds.
- Once the wood and stone thresholds are active, a settlement is built only if paying its costs leaves at least 100 of each. Costs are 50 + 5 × existing settlements for wood and 30 + 3 × existing settlements for stone.
- A missed monthly food or water requirement is reported as starvation or dehydration. Two consecutive water-short months trigger monthly cohort death rates; food shortage in at least four of the previous eight months does the same. Rates are 15% for ages 0–9 and 51+, 10% for ages 10–17 and 35–50, and 5% for ages 18–34.
- Average lifespan is the observed mean age at death and is shown as unavailable until a death occurs.
- Resource inequality is a civilization-level model index influenced by ambition, aggression, empathy, and sharing; the first version does not assign private inventories to individuals.
- Annual event odds use exponential interpolation between score anchors: at 50, positive 70%, negative 20%, no event 10%; at 20 or 80, positive 30%, negative 70%, no event 0%; at 0 or 100, positive 10%, negative 90%, no event 0%.
- Event impact points scale from 1 at score 50, to 5 at 20 or 80, to 7 at 0 or 100. Positive events raise the related score; negative events move it toward 50. Scores stay within 0–100.
- A resource changes by the same percentage as the event impact points, scaled by population: ×1 below 1,000; ×1.5 below 5,000; ×2 below 10,000; ×2.5 below 20,000; and ×3 at or above 20,000. Positive gains apply directly to the linked reserve.
- Negative resource losses round down, but when that would remove fewer units than the applied percentage, they remove the percentage amount rounded up (limited to the reserve available). Empty reserves fall through iron → stone → wood → food → water → people, doubling the percentage at each step. Population losses cannot exceed the remaining population.
- Curiosity events control exploration without counting individual explorers. A positive event adds twice its impact points in areas and nodes. A low-curiosity negative event removes its full impact-point count in random known nodes, up to the number known. Every explored area creates one weighted node.
