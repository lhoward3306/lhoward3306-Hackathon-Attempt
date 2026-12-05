# Civilization Simulator

A terminal-based civilization simulator built with Python's standard library.

## Run it

```sh
python3 run_simulator.py
```

For a repeatable randomized start and run, pass a seed:

```sh
python3 run_simulator.py --seed 42
```

At startup, enter six civilization-wide attribute averages from 0 to 100. The simulation begins with 50 people, no shelter or settlement, and seven known nearby nodes. The age mix and node types are randomized; the starting nodes always include water.

Advance one year at a time by pressing Enter. Each annual turn processes twelve internal monthly steps, then displays one headline and the updated civilization indicators. Major events pause for acknowledgment. Attribute averages can be changed between years with comma-separated assignments, for example:

```text
empathy=70, curiosity=45, aggression=30
```

Press Enter at the change prompt to keep the current averages, or enter `q` to quit.

## Model notes

- The population is stored as aggregate counts by age in months, not as individual records. The starting counts follow the requested age-band ranking, with one or two people over 50. The CLI advances and reports in years.
- Attribute variation uses an approximate bell curve centered on each input average, with a 5-point standard deviation and values bounded to 0–100.
- Attribute effects use bounded nonlinear curves with diminishing returns.
- Starting and newly discovered node types use fixed weights: general land 35%, food 25%, water 18%, wood 12%, stone 7%, iron 3%. If the seven-node starting draw has no water node, one node is replaced with water.
- Resource nodes are infinite sources; stored food, water, wood, stone, and iron reserves are tracked separately.
- Average lifespan is the observed mean age at death and is shown as unavailable until a death occurs.
- Resource inequality is a civilization-level model index influenced by ambition, aggression, empathy, and sharing; the first version does not assign private inventories to individuals.
- Annual event odds use exponential interpolation between score anchors: at 50, positive 70%, negative 20%, no event 10%; at 20 or 80, positive 30%, negative 70%, no event 0%; at 0 or 100, positive 10%, negative 90%, no event 0%.
- Event impact points scale from 1 at score 50, to 5 at 20 or 80, to 7 at 0 or 100. Positive events raise the related score; negative events move it toward 50. Scores stay within 0–100.
- A resource changes by the same percentage as the event impact points, scaled by population: ×1 below 1,000; ×1.5 below 5,000; ×2 below 10,000; ×2.5 below 20,000; and ×3 at or above 20,000. Positive gains apply directly to the linked reserve.
- If a negative resource loss rounds down to zero, it falls through iron → stone → wood → food → water → people, doubling the percentage at each step. Losses round down; population losses cannot exceed the remaining population.
- Curiosity events control exploration without counting individual explorers. A positive event adds twice its impact points in areas and nodes. A low-curiosity negative event removes half its impact points in random known nodes, rounded down. Every explored area creates one weighted node.
