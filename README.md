# UNISON

Five small indoor robots that work as one team, in a live simulation. Unified Network of Intelligent Service-Oriented Nodes.

![The robots spell HELLO in the event hall](results/pictures/hello.jpg)

## Start

| Command | What it does |
|---|---|
| `./unison.sh start` | Starts everything and opens the browser at http://localhost:8080 |
| `./unison.sh day` | Plays one event day by itself, for showing |
| `./unison.sh stop` | Stops everything |
| `./unison.sh ros` | Starts it with ROS 2 topics. See [ros/TOPICS.md](ros/TOPICS.md) |
| `./unison.sh nav2 1` | After `ros`: Nav2 drives robot 1 |
| `./unison.sh test` | Runs all tests and writes [results/report.md](results/report.md) |
| `./unison.sh train` | Trains the four driving models again. How they work beside the normal code: [train/README.md](train/README.md) |
| `./unison.sh check` | Quick check of the robot model |

## Talking to the robots

Hold **Hold to talk**, or switch on **Listen for "Hey UNISON"**. Examples: "Hey UNISON, take me to the auditorium", "find my blue suitcase", "give us a tour", "go past the bench and stop at the green plant", "stop". Spoken orders become one of a few fixed commands. No AI model steers a robot, and no sound is stored.

The robots speak through the laptop's speaker, each with its own voice. The switch **Robot voices on this laptop** (section Talk) turns this off. Browsers allow sound only after you click once in the page. The voices are listed in `config/team.yaml`.

Questions: the facts file of the role comes first, sums go to a calculator, and other general questions ("how tall is Mount Everest?") go to a small language model. Its answers are marked as AI and can be wrong. About the building, the guest or the news it does not guess: the robot calls a volunteer.

Phones on the same Wi-Fi can look with `./unison.sh start --wifi`. Controls from a phone need the PIN in `config/team.yaml`.

In the 3D view: drag to turn, scroll to zoom, arrow keys to drive the chosen robot, space bar to stop all.

The menus at the top right of the picture: camera, layers, photo and video, picture settings. **Film look** switches lens blur, motion blur, haze and film grain on and off. **Ray-traced photo** draws the moment you see with real light rays (about a minute). It needs Blender 5.3; set `BLENDER` to its path if the button is missing.

![Ray-traced photo of the corridor](results/pictures/raytraced.jpg)

## On a new laptop

1. Install Ubuntu 26.04, ROS 2 Lyrical and `uv`.
2. `uv venv --system-site-packages .venv`
3. `uv pip install -r requirements.txt`
4. `tools/get_model.sh` downloads the smaller AI models once (345 MB). `tools/get_model.sh chat` also gets the model for general questions (1.2 GB), and `tools/get_model.sh all` gets everything, with speech to text, the voices and the camera backup (about 5.5 GB). After that no internet is needed.

## Folders

| Folder | Job |
|---|---|
| `sim/` | MuJoCo physics, sensors, people. The only part that knows the true positions |
| `robot/` | One robot: safety controller, localisation, driving, docking, arms. Sensor data only |
| `team/` | Jobs, words, cover swaps, camera detection, the day show |
| `voice_app/` | Answers from the role's facts file, speech to text, and spoken orders, in English |
| `web/` | Server, 3D view, dashboard, robot faces |
| `ros/` | ROS 2 bridge, messages, Nav2 and SLAM |
| `train/` | AI training and the fair comparison |
| `config/` | Buildings, roles, speeds and limits. Change these without touching code |
| `tests/` | All automatic tests |
| `tools/blender/` | Makes the materials, people and stored light of the 3D view (`build.sh`) |

Status and known problems: [PROGRESS.md](PROGRESS.md). Sources and licences: [CREDITS.md](CREDITS.md).

This is a simulation. It cannot show that a real robot is safe near people: a qualified person must check that.
