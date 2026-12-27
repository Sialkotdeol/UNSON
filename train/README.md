# AI skills: how to plug in a trained model

Training is paused. Another team member trains the models. The simulation works fully without them, with normal robot code.

To use a model, save it as `models/policy_NAME.onnx`. After a restart it gets an on/off button in the dashboard (tab "World"). The safety controller always checks what it wants.

The network has one input `obs` (shape 1 x N, float32) and one output `act` (shape 1 x M, about -1 to 1). The exact numbers are in `policy.py`.

| NAME | Job | N in | M out |
|---|---|---|---|
| `crowd` | Drive through people | 102: 48 LiDAR sectors now, 48 before, target x and y, distance left, own speeds, top speed | 2: speed, turning |
| `dock` | Reverse into a charging bay | 5: distance left, sideways error, angle, own speeds | 2: speed, turning |
| `stand` | Line up with the billboard stand | the same 5 | 2: speed, turning |
| `lead` | Keep a good distance to a guest | 5: gap, change of gap, own speed, 0, 1 | 1: how fast |

A model with other inputs needs its own small class in `policy.py`.

**First try, not proven:** four models trained for 4 to 15 minutes are in `results/training/`. They were never compared fairly with the normal code, so they are switched off. `./unison.sh train` would train again and `./unison.sh train compare` compares each model with the normal code on the same 100 new situations.
