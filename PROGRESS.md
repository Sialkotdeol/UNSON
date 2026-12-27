# UNISON progress

Simulation only. No real robot exists yet, and nothing here shows that a robot is safe near people. A qualified person must check the real one.

**The complete test set has not finished yet.** It stopped after 38 of 482 trials. [results/report.md](results/report.md) is from one small quick test only. `./unison.sh test` writes the full report.

## Changes from the brief
- The folder had no robot model, pictures or voice app, so everything is made from scratch.
- English only. Hindi and Punjabi were removed on request.
- AI training is paused. Another team member trains the models. How to plug one in: [train/README.md](train/README.md).
- Built and measured on the ROG Flow X13 (RTX 4050, 6 GB), not the LOQ (RTX 5060, 8 GB).
- The show takes about 8 minutes, not 2 to 4. The robots really drive the way at 0.45 m/s.

## What each part does

| Phase | State |
|---|---|
| 0 Robot model | Done. All 5 checks pass |
| 1 Sensors and safety controller | Done |
| 2 Browser view and dashboard | Done |
| 3 Halls, people, finding its position, planning | Done |
| 4 Words, bays, battery, cover swaps | Works. Several words need a little more than 30 s |
| 5 Answers, camera detection, raised hand, queue | Works with typed questions. There is no speech-to-text |
| 6 Billboard, modules, delivery, survey | Works |
| 7 Roles, library, tour, rounds, emergency, hard tests | Works. The unknown edge below is not solved |
| 8 ROS 2 bridge, Nav2 and SLAM on one robot | Works |
| 9 AI training | Paused |
| 10 Day show, tests, pictures | Works |

The team uses a light planner in Python. Nav2 can drive one chosen robot (`./unison.sh nav2 1`).

## Weak points of the design
- **Unknown edge.** At 0.45 m/s the robot cannot always stop at a drop that is not on the floor plan. At 0.35 m/s or less it did. Stairs that are on the plan are fine.
- **Balance.** The balance point is only about 17 mm behind the wheels in our model, so it nods when it brakes hard or carries something in front. Moving the battery back would help.
- **Tight word line.** Robots stand 0.33 m apart, but two turning robots with their hooks out need about 0.35 m. Sometimes one touches its neighbour and stops. A spacing of 0.40 m would help.
- **LiDAR.** It misses low boxes and glass, and has a small blind slice behind the mast.
- **Camera.** It sits 0.30 m high. The head of a person closer than about 1 m is outside the picture.

## Guesses to check against the real design
- Weight of each part (only the 3.21 kg total was given), and so the balance point.
- Shoulder position: 0.020 m forward, 0.125 m to the side, 0.165 m up.
- Caster position, sensor positions on the base, body shape.
- Motor strength (0.5 N m per wheel), tyre and hook friction.
