# UNISON progress

Simulation only. No real robot exists yet, and nothing here shows that a robot is safe near people. A qualified person must check the real one.

Test results: [results/report.md](results/report.md). That report was made before the four driving models were switched on. The complete test has to run again.

## Changes from the brief
- The folder had no robot model, pictures or voice app, so everything is made from scratch.
- English only. Hindi and Punjabi were removed on request.
- General questions are answered too, on request. The brief said facts file only. The language model only talks; it cannot move a robot.
- Four small trained models drive side by side with the normal code, on request. Models from the other team member can replace them: [train/README.md](train/README.md).
- Built and measured on the ROG Flow X13 (RTX 4050, 6 GB), not the LOQ (RTX 5060, 8 GB).
- The show takes about 8 minutes, not 2 to 4. The robots really drive the way at 0.45 m/s.

## What each part does

| Phase | State |
|---|---|
| 0 Robot model | Done. 3.30 kg. All 7 checks pass |
| 1 Sensors and safety controller | Done |
| 2 Browser view and dashboard | Done, see "The realistic 3D view" |
| 3 Halls, people, finding its position, planning | Done |
| 4 Words, bays, battery, cover swaps | Works. 19 of 20 words in 30 s; the slowest took 31.5 s |
| 5 Answers, camera detection, raised hand, queue | Works, typed or spoken in English |
| 6 Billboard, modules, delivery, survey | Works |
| 7 Roles, library, tour, rounds, emergency, hard tests | Works |
| 8 ROS 2 bridge, Nav2 and SLAM on one robot | Works |
| 9 AI training | Four driving models work beside the normal code. Compared on 100 new situations each: [train/README.md](train/README.md) |
| 10 Day show, tests, pictures | Works |

The team uses a light planner in Python. Nav2 can drive one chosen robot (`./unison.sh nav2 1`).

## AI models in the robots

| Job | Model | What we measured |
|---|---|---|
| See people and raised hands | YOLO26s-pose | see the report |
| Match a question to the facts file | Multilingual E5 small | 86 of 100 questions right |
| General questions | Qwen2.5-1.5B | 92 of 107 questions handled right, 0 invented answers about the place, slowest 3 s. Wording was improved with these same questions: on 32 questions seen for the first time it was 26. Answers can still be wrong |
| Notice that somebody speaks | Silero VAD | silence and noise are ignored |
| Text to speech | Kokoro-82M | our speech-to-text model wrote down all 8 test sentences word for word. In the running program one short answer ("That is 4") was heard as "for". First sound after about 2 s, a long general answer after about 4 to 9 s |
| Speech to text | Qwen3-ASR-0.6B | 12 of 12 computer-spoken sentences understood, 0.4 to 2.7 s each. Real voices in a noisy hall are not tested |
| Find a thing by name, name a lost thing | Grounding DINO tiny | about 2 to 3 s per picture |
| Stand in for a broken low sensor | Depth Anything V2 small | robot slows to 0.2 m/s. Per picture it misses about 4 in 10 low boxes or glass doors in the busy event hall, none in the plain test hall |

These models never steer a robot. Four small networks trained by us do help to steer:

| Job | Normal code | Side by side with the AI | AI answer used |
|---|---|---|---|
| Moving through people | 99 of 100 | 98 of 100 | 27% |
| Charging bay | 96 of 100, 1.6 mm off | 96 of 100, 0.5 mm off | 93% |
| Billboard stand | 100 of 100, 1.8 mm off | 100 of 100, 0.6 mm off | 96% |
| Leading a guest | 100 of 100 | 100 of 100 | 99% |

The normal code checks every AI answer and takes over when the two differ too much. The safety controller always has the last word.

Tried and left out:
- **FlowPilot-DST** (camera navigation, UCLA-VAIL). It steered around a box in 3 of 6 cases and around a standing person in 0 of 6. Our own planner is better.
- **openWakeWord.** Its ready-made words are for non-commercial use only and none is "Hey UNISON". The speech model listens for the name instead.
- **LightNav-0** (follows orders such as "go to the red door"). At least 2.7 GB, probably too big for a 6 GB graphics card, and it would steer the robot itself, which our rules forbid. Not tried. We built the same ability from parts that fit: see below.

## What the robots now do by themselves (Autopilot)
- Take the posts of the role, busiest area first, and always keep one robot free for guests.
- Look for lost things every 90 minutes by day, and do rounds every hour at night.
- Remember the guest: the person who stood in front, how they move and the colours of their clothes. No face. Forgotten after the trip.
- Obey a few spoken wishes: guide, tour, find, stop, call a volunteer, go and charge.

## With and without a floor plan
A robot can put the floor plan away (section Robot: **Work without a floor plan**) and follow directions such as "go past the bench and stop at the white column":
1. It draws its own map with the LiDAR while it drives, and finds its position on that map.
2. Grounding DINO looks for the named thing in the camera picture. The thing must beat other likely names, and have the right colour if one was named.
3. Normal code decides where to look next and drives there. Stair edges are remembered on the map.

The same orders work with the floor plan. Named places, such as the food court, then use the plan.
Known limits: it can mistake things that look alike (a bench seen from its end was taken for a table). It understands simple directions only: to, past, left, right, back.
The LiDAR map is flat. It is not a full 3D model of the room.

To make the camera test fair, plants, bins and a red door in the robots' camera view now look like those in the browser view. Before, a plant was a green tube.

## The realistic 3D view
Every technique, and where it is. "Film look" is in the picture settings (gear, top right).

| Technique | How it is used | Where |
|---|---|---|
| PBR metal/roughness, normal maps | Every surface; wood and plaster are real scans | `web/js/building.js`, `web/js/robots.js` |
| Real-world scale | 1 unit = 1 m, same as MuJoCo | everywhere |
| HDRI lighting | A photo of a garden lights the rooms and shows in reflections | `web/js/light.js` |
| Global illumination | Blender follows the bouncing light once and stores it (`web/textures/light`) | `tools/blender/` |
| Planar reflection, roughness variation | Polished floor with uneven shine | `web/js/light.js` |
| Procedural noise | Smudges and dust on the robots, haze, floor | `web/js/surface.js` |
| Subsurface scattering, Fresnel rim light | Skin; edges of people, clothes and robots | `web/js/surface.js` |
| Ambient occlusion, volumetric fog | Dark corners; sunbeams in light haze | `web/js/effects.js` |
| Depth of field, motion blur, film grain | Film look: strong in Cinema, weak in Follow and Free | `web/js/effects.js` |
| Bloom, AgX tone mapping, TAA and MSAA | Glowing lights, film colours, smooth edges | `web/js/effects.js` |
| Verlet integration | Hanging cloth banners that move with the air and passing people | `web/js/cloth.js` |
| Ray tracing | **Ray-traced photo** (camera menu, top right): Blender draws this moment with real light rays, about a minute | `web/js/raytrace.js`, `tools/blender/photo.py` |

- The live picture is not ray-traced: it uses stored ray-traced light. The photo button needs Blender and is hidden without it. If the graphics card is out of memory, the processor draws the photo, slower.
- The banners are only decoration, above everything a robot can touch. The robots' own cameras still see the simpler MuJoCo picture.
- **People** are 22 detailed computer-made characters from Microsoft Rocketbox. They move with recorded human movements, and their steps match what the robots' sensors see.
- After changing a floor plan, run `tools/blender/build.sh light` (about 6 minutes, needs Blender). Without it the view still works, with simpler light.
- Speed on the RTX 4050 at 1920 x 1080, 5 robots, 20 people, without the screen's 60 fps limit: Low 215 to 265, Medium 114 to 203, High 62 to 127 fps, depending on the camera. Ultra was not measured again after the last changes. If the laptop cannot keep up, the picture is drawn a little smaller.
- `results/show.mp4` was made before these changes.

## The crowd and the physics
- People plan their steps ahead: they look about 50 ways to walk next, keep to the right, slow down for others and never walk through each other, a wall or a robot. Measured with 20 and 40 people: no touching at all (before: 48 to 182 seconds of touching per minute).
- Legs move in small steps between two moments, so a leg pushes a robot and does not jump into it.
- The low box, the cardboard box, the chair and the suitcase are loose: a robot can push them. Barriers and glass stand firm.
- The wheel motors are strong when they turn slowly and weak when they turn fast, like real ones, and weaker on a low battery.
- Things that lie still use no computing time. Things a robot can carry never "sleep".

## The dashboard
- On top: time, robots on duty, battery, Emergency and STOP ALL. On the left seven sections: Jobs, Talk, Robot, Map, World, Trouble, Alerts. Under the picture: one card per robot with its own Stop.
- In the picture, top right: camera, layers, photo and video, picture settings.

## Changes to the 3D design. Please check them
- Floor sensor that looks ahead, wide low sensor in front, wheel covers, bending mast, arms that fold in, battery 7 cm behind the wheels. Weight 3.30 kg instead of 3.21 kg.

## Changes to tests
- Stair edge: passes when the robot stops at least 10 cm before the edge. The old rule expected an emergency lock, which is no longer needed.
- A few trials started with a person standing inside the robot, or the robot inside a wall. Those starts were fixed.

## What the last complete test found (36 of 41 goals)
**This test is older than the four AI driving models, the new people and the new physics. It has to run again.** Since then only smaller checks were done: hard stops 28 of 28, raised hand and queue 10 of 10, guiding 6 of 6, ROS 2 5 of 5.

- **Finding a named thing.** It took a cardboard box for a suitcase. Fixed after the test: the thing must now beat other likely names and have the right colour. The 6 test cases then all passed, and 4 of 6 new ones.
- **Four robots on duty.** 81% of the 6-hour day, the goal is 95%. The 60 W charger is part of the reason: one trial with 80 W gave 89%, one with 100 W gave 87%.
- **Following directions with a floor plan.** 6 of 9. It still takes other things for a round table.
- **Words.** 19 of 20 in 30 s, the slowest took 31.5 s.
- **Day show.** 2 of 3. In one show a person touched a robot.

## Weak points of the design
- **Word line.** Robots stand 0.33 m apart and must line up carefully, so the longest words can need a little more than 30 s. A spacing of 0.40 m would help.
- **LiDAR.** It misses low boxes and glass, and has a small blind slice behind the mast. The low sensor in front covers this. Behind the robot nothing does.
- **Camera.** It sits 0.30 m high. The head of a person closer than about 1 m is outside the picture.

## Guesses to check against the real design
- Weight of each part (only the total was given), and so the balance point.
- Shoulder position: 0.020 m forward, 0.125 m to the side, 0.165 m up.
- Caster position, sensor positions on the base, body shape.
- Motor strength (0.5 N m per wheel), tyre and hook friction.
