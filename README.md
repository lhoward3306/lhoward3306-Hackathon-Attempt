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

Advance one month at a time by pressing Enter. After each month, the simulator displays one headline and the updated civilization indicators. Major events pause for acknowledgment. Attribute averages can be changed between months with comma-separated assignments, for example:

```text
empathy=70, curiosity=45, aggression=30
```

Press Enter at the change prompt to keep the current averages, or enter `q` to quit.

## Model notes

- The population is stored as aggregate counts by age in months, not as individual records. The starting counts follow the requested age-band ranking, with one or two people over 50.
- Attribute variation uses an approximate bell curve centered on each input average, with a 5-point standard deviation and values bounded to 0–100.
- Attribute effects use bounded nonlinear curves with diminishing returns.
- Starting and newly discovered node types use fixed weights: general land 35%, food 25%, water 18%, wood 12%, stone 7%, iron 3%. If the seven-node starting draw has no water node, one node is replaced with water.
- Resource nodes are infinite sources; stored food, water, wood, stone, and iron reserves are tracked separately.
- Average lifespan is the observed mean age at death and is shown as unavailable until a death occurs.
- Resource inequality is a civilization-level model index influenced by ambition, aggression, empathy, and sharing; the first version does not assign private inventories to individuals.
