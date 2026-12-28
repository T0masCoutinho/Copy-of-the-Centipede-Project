# Centipede AI Agent

> **Note:** this is a copy of a university project, shared here only as part of my portfolio. The original repository belongs to a University of Aveiro organisation and couldn't be forked, so I copied it. I don't own the base game or the original repository.

An autonomous agent that plays a clone of the arcade game **Centipede** with no human input. It reads the game state every frame, predicts where enemies will move, maps out dangerous tiles, and picks one action per frame through a state machine.

Group project for the **Artificial Intelligence** course at the **University of Aveiro** (2025/2026), by a team of three:

- Tomás Coutinho
- Pedro Laredo
- Tiago Ferreira

The game itself (server, viewer and game logic) was provided by the course and is © Diogo Gomes (MIT License). **Our work is the agent in `student.py`.**

<!-- Replace with a GIF of the agent playing, e.g. agent_demo.gif -->
![Agent playing Centipede](agent_demo.gif)

---

## How the agent works

The agent is a **reactive, rule-based agent with a world model**, split into three layers.

### 1. Perception
Each frame (10 per second), the server sends the full game state over a WebSocket: the player's position, every centipede segment, the mushrooms, fleas and the spider. The agent reads and organizes it.

### 2. World model
- **Movement prediction:** for each centipede head, the agent simulates its next 5 moves using the game's own rules. Centipedes move sideways, and when they hit a mushroom or a wall they drop a row and turn around.
- **Danger zones:** every frame, the agent builds a set of unsafe tiles: the area around each centipede segment and the spider, the column below each falling flea, and the centipedes' predicted positions.
- **Stuck detection:** the agent keeps a short history of its own positions and of the centipedes'. If it has barely moved for 20 frames, it counts as stuck. A centipede looping in place is flagged the same way.

### 3. Decision layer (state machine)
The agent switches between strategies depending on the threat level:

| State | When | Behaviour |
|---|---|---|
| **Defensive** | A centipede is within 5 tiles and at or below the player's height | Retreat to the safe zone at the bottom |
| **Aggressive – normal** | No immediate threat | Pick the best target, line up under it and shoot |
| **Aggressive – stuck targeting** | A centipede is trapped in a loop | Lock onto it and finish it off |

On top of the states there's a **priority list**: the checks run in order, and the first one that fires decides the frame's action.

1. Escape being trapped between centipede segments on the bottom row
2. Emergency dodge when a centipede or flea is within 3 tiles
3. Retreat when in the defensive state
4. Shoot out of a mushroom cage
5. Escape when trapped sideways between mushrooms
6. Attack: align, step down once, shoot
7. Fallback: drift back toward the centre

### Techniques used
- **Breadth-first search (BFS):** floods outward from the player (capped at 15 tiles) to measure how much free space is reachable. If 5 tiles or fewer are free, the agent knows it's boxed in and shoots its way out.
- **Utility scoring for targets:** every enemy gets a score based on height, whether it's a centipede head, horizontal distance, whether the firing line is clear, and whether it matches a predicted position. Fleas get top priority. The highest score is the target.
- **Safe-move evaluation:** each possible move is checked against walls, mushrooms and danger zones, then ranked by distance to the nearest threat, staying in the safe zone and the preferred direction.
- **Manhattan distance** for all distance checks.

---

## Running it

Requires **Python 3.11–3.13**.

```bash
python -m venv venv
# Windows (PowerShell):  .\venv\Scripts\Activate.ps1
# macOS / Linux:         source venv/bin/activate
pip install -r requirements.txt
```

Then open three terminals (activate the venv in each) and run, in this order:

```bash
python server.py     # starts the game
python viewer.py     # opens the game window
python student.py    # the agent joins and starts playing
```

Useful options:
- `python server.py --seed 5`: use a fixed seed to get the same map every time
- `python viewer.py --scale 2`: shrink the window to half size

The server runs one game per agent. To watch another game, restart the server and the agent.

---

## What we'd improve

The agent reacts one step at a time. The next step would be **real path planning**, for example A* towards a safe firing position that avoids danger zones. Predicting the spider's movement, as we already do for centipedes, would also help.