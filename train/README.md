# Trained AI beside the normal code

Four trained models drive **side by side with the normal code**. At each step both work out an answer:

1. The trained AI gives its answer.
2. The normal code gives its own answer and checks the AI's.
3. If the AI answer is close enough to the normal one, the robot uses it. If not, it uses the normal one.
4. The safety controller checks the result, as always.

| NAME | Job | The AI answer is used if |
|---|---|---|
| `crowd` | Drive through people | its path is clear, and costs at most 0.4 more than the best normal path |
| `dock` | Reverse into a charging bay | it turns within 0.3 rad/s of the normal answer |
| `stand` | Line up with the billboard stand | the same |
| `lead` | Keep a good distance to a guest | its pace is within 0.3 of the normal one (1 = full pace) |

The limits are called `trust` in `policy.py`. The list `ai_drivers` in `config/team.yaml` says which models are on at the start. The dashboard (tab "World") switches each one on and off, and shows how often its answer was used.

## Results on 100 situations nobody trained on

| Job | Normal code | AI alone | Side by side | AI answer used |
|---|---|---|---|---|
| Moving through people | 99 | 98 | 98 | 27% |
| Charging bay | 96, 1.6 mm off | 96, 0.6 mm off | 96, 0.5 mm off | 93% |
| Billboard stand | 100, 1.8 mm off | 100, 0.6 mm off | 100, 0.6 mm off | 96% |
| Leading a guest | 100 | 100 | 100 | 99% |

So the AI lines up about three times more exactly. In a crowd and when leading a guest it is no better than the normal code: one trial more or less is chance.

How they learned: [curves.png](../results/training/curves.png).

## Use your own model

Save it as `models/policy_NAME.onnx` and restart. `./unison.sh train compare` runs the comparison again. `./unison.sh train` trains new models into `results/training/`; copy a good one to `models/`.

The network has one input `obs` (shape 1 x N, float32) and one output `act` (shape 1 x M, about -1 to 1). The exact numbers are in `policy.py`.

| NAME | Job | N in | M out |
|---|---|---|---|
| `crowd` | Drive through people | 102: 48 LiDAR sectors now, 48 before, target x and y, distance left, own speeds, top speed | 2: speed, turning |
| `dock` | Reverse into a charging bay | 5: distance left, sideways error, angle, own speeds | 2: speed, turning |
| `stand` | Line up with the billboard stand | the same 5 | 2: speed, turning |
| `lead` | Keep a good distance to a guest | 5: gap, change of gap, own speed, 0, 1 | 1: how fast |

A model with other inputs needs its own small class in `policy.py`.
