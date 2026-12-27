# UNISON progress

The full plan is in [BRIEF.md](BRIEF.md).

## Changes from the brief
- The folder had no robot model, pictures or voice app, so everything is made from scratch (decided 27 Dec 2026).
- Built on the ROG Flow X13 (RTX 4050, 6 GB), not the LOQ (RTX 5060, 8 GB).
- `check_robot.py` holds our own 5 checks. The original ones were not available.

## Phase 0: done
- Python environment in `.venv` (system Python 3.14, can also use ROS 2 Lyrical).
- Robot made by `tools/build_robot.py`: MuJoCo model, OBJ and GLB meshes, manifest.
- All 5 robot checks pass. Pictures in `results/phase0/`.

| Check | Result |
|---|---|
| Size and weight | 3.210 kg, LiDAR plane 0.340 m, mast tip 0.400 m |
| Stands still | 0.00 mm in 5 s |
| Drives and brakes | 0.444 m/s when asked for 0.45, stops in 0.123 m |
| Turns on the spot | 353 degrees when asked for 360 |
| Arm lift path | hook rises 55.0 mm, sways 1.6 mm, 27% of motor limit, no load |

### Guesses to check against the real design
- Weight of each part (only the 3.21 kg total was given), and so the balance point.
- Shoulder position: 0.020 m forward, 0.125 m to the side, 0.165 m up.
- Caster position, sensor positions on the base, body shape.
- Motor strength (0.5 N m per wheel), tyre and hook friction.

### Not done yet
- LiDAR scan, fisheye camera and sensor noise (Phase 1).
- Lifting a real board (Phase 6). Only the empty arm movement is checked.

## Commands
- Rebuild the robot: `.venv/bin/python tools/build_robot.py`
- Check it: `.venv/bin/python check_robot.py --pictures`

## Next: Phase 1
Test hall, one robot, sensors, safety controller, `unison.sh`.
