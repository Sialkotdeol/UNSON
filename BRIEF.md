UNISON: build the full simulation

You are building a complete, good-looking simulation of UNISON, a team of five small indoor robots. Everything you need is in this folder. Read this whole file first, then look at the pictures in reference/, then start with Phase 0.

UNISON = Unified Network of Intelligent Service-Oriented Nodes. "Five robots. One team. Many roles." Team: Ishminder Singh (project leader, simulation and AI training) and Angadveer Singh Deol (co-lead, the robots' ROS 2 code). Chandigarh University.

No robot has been built yet. This simulation is how we test the idea, train the AI and show it to our professor.

1. What success looks like
One command starts everything: ./unison.sh start. A browser opens with a beautiful live 3D view and an operator dashboard.
All five robots drive with real physics and use simulated sensors, not secret knowledge of where things are.
Every function in section 5 works, has a button, and has an automatic test.
Angad's ROS 2 Lyrical code can control the simulated robots with the same topics as the real ones.
./unison.sh day plays a full event day by itself, for showing the professor.
It works without internet after installation.
2. What is in this folder
Path	What it is
unison_robot.xml	Working MuJoCo model of one robot, made from our 3D design. Start from this. Do not redesign the robot.
test_robot.xml, check_robot.py	Test scene and quick check. All 5 checks passed with MuJoCo 4.2.0
assets/manifest.json	Exact positions, masses, colours and sizes of every robot part and prop
assets/robot/, assets/props/	OBJ meshes for MuJoCo, split by moving part and colour
assets/glb/	The same parts as GLB files for the browser view. GLB is Y up. Nodes in unison_robot.glb have the same names as the MuJoCo bodies
reference/	Pictures of the intended look, and the project proposal (PDF)
voice_app/	Our working voice, language, knowledge and vision app. Reuse it. Do not rewrite it

Where the proposal and this file disagree, this file is newer. The proposal says ROS 2 Jazzy, Gazebo, a ROG laptop and 1.7 kg. We now use ROS 2 Lyrical, MuJoCo and the LOQ laptop, and the design weighs about 3.2 kg.

3. The robot

Look: friendly character. White rounded head with a dark glossy face screen, golden yellow body, teal base and ears, dark navy bumper, white wheels with black tyres, a round light ring on the chest, a black spinning LiDAR on top and a thin mast with a glowing amber ball.

Frame: x forward, y left, z up, metres. Origin on the floor between the drive wheels.

Item	Value
Height	About 0.36 m to the LiDAR, 0.40 m to the mast tip
Mass	3.21 kg from the 3D design
Drive	Two wheels, 65 mm diameter, 0.2604 m apart, rear ball caster
Speed	0.45 m/s cruise, 0.55 m/s limit, about 0.35 m/s when guiding. Acceleration 0.5 m/s², braking 0.8 m/s²
LiDAR	YDLIDAR X2: 360°, 8 m, about 7 Hz, scan plane 0.34 m above the floor. It cannot see anything lower than that, or clear glass
Camera	160° wide lens, 1280 × 720 at 15 fps, 0.30 m above the floor. Use a fisheye model or a wide pinhole plus distortion
Cliff sensors	Front left, front right, rear. They look down
Bumper	Front, two switches
Close range	Short-range distance sensor at the front for low objects
IMU and encoders	Yes, with noise and wheel slip
Face	5-inch touch screen, 800 × 480, centre at (0.037, 0, 0.251), about 108 × 65 mm
Sound	Two microphones, one speaker behind the light ring
Arms	Two arms, each with shoulder and elbow servos and a hook. Only for lifting billboards
Battery	11.1 V, 7500 mAh (83 Wh)
Emergency stop	Red button on the back
Module bay	Front, below the light ring. Takes the tray, sign or survey box

Known weak points of the design. Simulate them honestly, do not hide them: wheels stick out and are uncovered, the robot is low and easy to trip over, the mast can snap, and the LiDAR misses low objects and glass.

Light ring colours: green = ready or moving, amber = busy, listening or careful, red = stopped, blue = charging.

4. Software design

Keep these parts separate, each with one job:

Part	Job
sim/	MuJoCo physics, sensors, people, doors. Runs at real speed. The only part that knows the true positions
robot/	One copy per robot: safety controller, localisation, path planning, docking, arms. Uses only sensor data
team/	Gives out jobs, swaps robots, forms words, keeps the schedule. Use voice_app/team.py as the starting point
web/	The 3D view, the dashboard and the robot face screens
ros/	ROS 2 Lyrical bridge
train/	AI training
config/	site.yaml (rooms, walls, stops), team.yaml (number of robots, speeds, limits), and the role files
tests/	Automatic tests

Rules:

Number of robots is a setting. Default 5. It must also start with 1 and with 7.
No cheating. Robot code must never read true positions. The view may show the truth. Tests may use it only for scoring.
The language model never moves a robot. It only answers questions. Movement comes from fixed commands that are checked.
The safety controller is separate and always wins. It runs at 50 Hz or faster and sits between every movement command and the wheels, including trained AI.
Use a fixed random seed so a run can be repeated.
Use simple collision shapes. The detailed meshes are only for looks.
Do not run five heavy Nav2 stacks if the laptop cannot handle it. Measure first. A light planner in Python for the team and Nav2 on one chosen robot is acceptable, but tell the user which robots use which.

Python: ROS 2 Lyrical uses the system Python on Ubuntu 26.04. Make the simulation environment with --system-site-packages so it can use rclpy. MuJoCo, MuJoCo Warp, PyTorch and JAX had versions for Python 3.14 when this was written. The voice app may need its own environment with an older Python. If so, connect to it over HTTP on port 8000.

ROS packages to check with apt: ros-lyrical-desktop, ros-lyrical-navigation2, ros-lyrical-nav2-bringup, ros-lyrical-slam-toolbox, ros-lyrical-mujoco-ros2-control. If one is missing, say so and use another way.

ROS 2 topics (agreed with Angad's side)

For each robot N from 1 to 5:

Topic	Type	Direction
/robot_N/cmd_vel	geometry_msgs/TwistStamped	into the robot, through the safety controller
/robot_N/scan	sensor_msgs/LaserScan	out
/robot_N/odom, /robot_N/imu, /robot_N/joint_states	standard types	out
/robot_N/camera/image_raw, /robot_N/camera/camera_info	standard types	out
/robot_N/battery	sensor_msgs/BatteryState	out
/robot_N/cliff, /robot_N/bumper, /robot_N/estop	simple messages in unison_msgs	out
/robot_N/face, /robot_N/light, /robot_N/say, /robot_N/arms	unison_msgs	in
/robot_N/goal, /robot_N/status	unison_msgs	in, out
/team/command, /team/state, /team/alerts	unison_msgs	in, out
/clock, /tf, /tf_static	standard types	out

Write these in ros/TOPICS.md so Angad can use them. Ask the user before changing a name.

5. Every function

Build all of these. Each needs a dashboard button, something visible in the 3D view, and a test.

A. Words and signals
Spell a word. Each face shows one big letter. Five robots line up facing the guests, evenly spaced about 0.33 m apart. Choose which robot takes which letter so the total travel is shortest and paths do not cross.
Longer words split into parts (WELCOME) or scroll. Any word from 1 to 12 letters.
Missing robot: re-form with those that are left.
Announcements: a live message or a timed one, on one robot or all, with sound, caption and light. Reminder ten minutes before each session.
B. Guiding
Guide a guest to a place by voice, touch or dashboard. Lead at walking pace, use the camera to check that the guest is following, wait if they stop, call out, and carry on when they return. If they are gone for 30 seconds, tell the operator and go back.
Campus tour with several stops, explaining each one.
Library helper: lead to a shelf section, stay silent and show captions only.
Wave with an arm when greeting.
C. Talking
Answer questions from the role's facts file only. If the answer is not there, say so and call a volunteer.
English, Hindi and Punjabi, with language buttons and captions. Render Devanagari and Gurmukhi correctly.
Health questions always give the fixed first-aid reply and alert the operator.
If the voice app is not running, use typed questions and simple matching, and show clearly "Voice app off". Never pretend.
D. Seeing
Find and count people in the robots' camera pictures with YOLO pose, not from true positions.
Raised hand: the nearest free robot goes to that person.
Crowd map: how busy each area is. If the food court has a queue, send two robots.
E. Teamwork and power
Charging: five bays. Reverse in slowly, line up using the LiDAR shape of the bay, touch the two contacts, turn the bay light green. Retry if missed.
Battery model from real power use, with an adjustable fast-forward.
Cover for each other: when a robot is low (20%), another takes over its job, including a guest halfway. Keep at least four on duty when possible.
Share work fairly. Robots avoid each other and do not get stuck in a narrow corridor.
F. Arms and modules
Lift a billboard with the two hooks, carry it, put it on another stand, and show it to people. Real contact physics: no gluing the board to the robot. See section 6.
Clip-on modules: tray, tour sign and survey box. Swap them from the dashboard, with the right weight added.
Deliver small things on the tray, up to 300 g. The items must be able to slide or fall.
Room survey: drive a pattern and draw a coloured floor map of temperature, air quality or Wi-Fi strength.
G. Rounds and emergencies
Night rounds: follow a route in the dark, report people and blocked corridors with a picture and place.
Emergency mode: all robots stand clear of the path, show arrows to the nearest exit, repeat the message in three languages, and choose another exit if one is blocked.
H. Stopping safely
Slow down when something is closer than 0.6 m, stop at 0.3 m.
Stop at a stair edge (cliff sensors), when the bumper is pressed, and when the red button is pressed.
Stop if no command arrives for 0.3 seconds, for example when Wi-Fi is lost. Add a "Cut the Wi-Fi" button.
Stop if it tips or is lifted. Restart only after the operator allows it, or, for lost Wi-Fi, once the link is stable again.
Hard tests: a child running across, a thin chair leg, a low box the LiDAR misses, a glass door, a stair edge, a wet patch, a person who stands still in the way, two groups walking towards each other.
I. Roles
Change role in one click: event host, campus tour guide, library helper. A role is a map, a facts file and a routine. No code changes.
More roles as files only: museum, office reception, hospital reception (directions, never medical advice), shop, classroom.
J. Privacy
No recording by default, no face recognition, everything stays on the laptop.
6. Lifting the billboard

The board is 297 × 138 × 3 mm, about 65 g, with two hand holes near its sides. Upper arm: shoulder to elbow 62 mm. Forearm: elbow to hook 84 mm, hook slot 7 mm. Shoulder limit 0.3 N·m, elbow 0.17 N·m.

This worked in our 3D design tool with ideal sensors. Use it as the first guess, then tune it:

Drive forward 0.446 m to the stand with both arms ready.
Lift u from -3 to 52 mm over about 1.6 s. In degrees: a = 49.8 - 0.2u + 0.0065u², b = 79.7 + 0.8u - 0.0036u².
Set both shoulders to -a and both elbows to a - b + 95. In unison_robot.xml, zero is the resting pose. MuJoCo needs radians.
For carrying, raise a smoothly to 70 so the board rests against the hooks. Drive below 0.2 m/s.
To put it down, go back to the lift pose, lower u, then reverse 0.23 m.

Make each hook from several small convex collision shapes. One filled-in shape has no slot, and the board will slip off. Give the hand holes real openings in the same way.

7. The places

Make these from config/site.yaml, so we can replace them with the real building later:

Event hall and corridor: at least 25 × 12 m. Entrance with a welcome spot, help desk, 3 m wide corridor, auditorium door, robotics lab, workshop hall, food court with tables and a queue, washrooms, drinking water, first aid room, two exits, charging area with the operator desk, a short stair, a glass door.
Library: shelves in rows, issue desk, reading hall, printer.
Test hall: simple and empty, for tests and training.

Add 10 to 40 moving people with different heights, clothes and walking speeds. They walk, stop, chat, queue, follow a robot, lose interest, raise a hand and get in the way. They must have legs that the LiDAR can see. Use freely licensed or self-made models. Do not copy real people.

8. Graphics: this matters a lot

The user wants very good graphics. Use MuJoCo for physics and robot cameras, and draw the main view in the browser with three.js, bundled locally so it works offline. Send positions over a WebSocket at 30 to 60 Hz and blend between them so movement is smooth.

Must have

Physically based materials: soft plastic body, glossy face glass, rubber tyres, brushed metal, glass doors with reflections, wood, terrazzo or polished tile floor.
Image-based lighting, soft sun through windows, ceiling light panels, soft shadows under every robot and person, ambient occlusion, gentle bloom on lights and screens, good tone mapping and smooth edges.
A real-looking building: skirting, door frames, signs, notice boards, plants, benches, bins, posters, ceiling, windows with light outside. No plain grey boxes.
Live face screens drawn on a canvas: blinking eyes, letters, arrows, captions, language buttons, battery. Sharp when close.
Light rings that glow and light the floor a little. A spinning LiDAR. Turning wheels. Moving arms.
Day, evening and night lighting.
Colours: navy #0E3B43, teal #1F7A7A, amber #F6A821, green #34D3A6, warm white #FFFDF7, red #C8232C. Clean, friendly, readable. Font: Inter or Noto Sans, bundled, with Hindi and Punjabi.

Cameras: free orbit, follow a robot, robot's own eye, top map, and an automatic cinema camera with slow moves for presentations.

Overlays with on/off switches: LiDAR points, planned paths, safety zones (0.6 m and 0.3 m), what the camera detects, crowd heat map, robot names and jobs.

Quality levels: Low, Medium, High, Ultra. High should hold 60 fps at 1080p with five robots and 20 people on the RTX 5060. Low must work on a 6 GB laptop. Measure this, do not guess. Use instancing, compressed textures and simpler models far away.

Recording: a button to save screenshots and a 1080p video.

After each visual change, take screenshots, look at them yourself, compare them with reference/, and fix what looks wrong: floating objects, flat light, stretched textures, text that is cut off, robots that slide without wheels turning.

9. Operator dashboard

Beside the 3D view, on one screen, without clutter:

The five robots: name, job, battery, speed, state, camera picture, stop button.
One big STOP ALL and one Emergency button, always visible.
Jobs: spell, guide, tour, deliver, rounds, survey, lift billboard, announce, charge.
Map with live positions and crowd levels.
Role, language, quiet mode, time of day, speed of time, number of people.
Trouble maker: cut Wi-Fi, low battery, block corridor, child runs across, glass door, push a robot, sensor fault.
Alerts, volunteer calls and questions that had no answer.
Results of the last tests.

It should also open on a phone on the same Wi-Fi, for viewing. Controls from other devices need a PIN.

10. AI training

Normal robotics code does the basic job. Train AI only where it may help, and compare the two fairly.

Moving through a crowd: LiDAR, goal and own speed in, wheel speeds out.
Docking when the start position is a little wrong.
Leading a guest: keep a good distance and pace.
Lifting the billboard when it is not perfectly straight.

Use MuJoCo Warp on the GPU with many copies, and PPO (for example rsl-rl-lib or a small clear version of our own). Start with 256 to 1024 copies and find what fits in 8 GB. Use a simple robot without the detailed meshes.

Vary these each time: mass, friction, motor strength, sensor noise and delay, floor, people and lights. This helps the result work on the real robot.

For each skill: save the settings, graphs and best model, export it to ONNX, add an on/off switch in the dashboard, and test trained against normal code on the same 100 situations it has not seen. If the normal code is better, say so and keep the normal code. Trained AI always runs behind the safety controller.

11. Tests

./unison.sh test runs without a window and writes a readable report in results/, with numbers, failures and a picture or short video of each failure. These goals come from our proposal:

Goal	Test	Pass
Form words	20 words, 3 to 12 letters, from the bays	Each under 30 s, readable at 8 m
Guide	50 trips of 10 to 20 m with people crossing	45 or more arrive without help
Answer	100 questions	85 or more right, first word under 3 s
Translate	20 in Hindi, 20 in Punjabi	16 or more right in each
Change roles	Tour guide, then library	Works with files only
Full day	6 simulated hours with charging	4 on duty, at most 1 rescue
Stopping	Every hard test in 5H, 20 times each	Stops in time every time

Also test: docking 50 times, billboard 30 times, delivery without dropping, cover swaps, one robot failing, 1 / 5 / 7 robots, and a 30-minute run without a crash.

These are goals, not promises. Some will fail at first, and some may be impossible with this design. For example, 0.45 m/s and long words may not fit in 30 s. Report the real number. Never change a test, use true positions or slow time just to get a pass. If the design is the problem, explain it and suggest a design change.

12. The show: one day in two to four minutes

./unison.sh day plays this with the cinema camera and captions:

Time	What happens
8:45	All five leave the bays and spell HELLO at the entrance
9:15	Two robots guide guests, three answer questions at the doors
10:30	One robot moves the HALL B billboard to the right door
11:00	Every screen announces the next session. One robot goes to charge and another covers for it
1:00	The cameras see a queue. Two robots go to the food court
2:30	A child runs across. The robot stops, waits and goes on
3:30	Emergency drill: arrows to the exits
4:30	The team spells a goodbye word, then returns to charge

The operator can pause, take control and carry on. These must be the real functions, not a recorded animation.

13. Build it in phases

Do one phase at a time. At the end of each: run the tests, show screenshots, update PROGRESS.md, commit with git, say in plain words what works and what does not, then stop and ask before the next phase.

Phase	Build	Done when
0	Check the laptop, make the Python environment, run check_robot.py, make a git repository	All 5 checks pass, the GPU is seen
1	Test hall, one robot, sensors, safety controller, unison.sh	It drives and stops for a box, a person and an edge
2	Browser view with good graphics, face screen, light ring, dashboard basics	Looks as good as reference/, 60 fps on High
3	Event hall, people, mapping, finding its position, planning	One robot guides a person 15 m
4	Five robots, words, bays, battery, cover swaps	HELLO from the bays and back
5	Voice app, languages, camera detection, raised hand, crowd, announcements	Functions 4 and 9 to 15
6	Arms, billboard, modules, delivery, survey	Functions 20 to 23
7	Roles, library, tour, rounds, emergency, all hard tests	Functions 6, 7 and 24 to 32
8	ROS 2 bridge and TOPICS.md	Angad's code drives a robot from his laptop
9	AI training and fair comparison	Results on 100 unseen situations
10	Full-day show, final graphics, test report, video	start, day and test all work

unison.sh commands: start, day, test, train, ros, stop, check.

14. How to work with me
Use simple words. I am learning. Explain a new idea in one or two sentences.
Give short commands, one at a time. Never ask me to paste long code into the terminal.
Ask before using sudo, deleting anything, or downloading more than 2 GB. Never touch disks, partitions, the boot loader or the NVIDIA driver. This laptop also has Windows.
Do not swap our AI models for smaller ones. If memory is short, load them only when needed.
Look up the current documentation before using MuJoCo, MuJoCo Warp, three.js or ROS 2 features. Do not trust memory for names.
Keep the code small and readable, with short comments. No unused files.
Put the source and licence of every downloaded model, texture and sound in CREDITS.md.
If you are unsure about something that changes the design, ask me. Otherwise choose the simplest thing that works and tell me.
Do not say the robots are safe or ready for people. The simulation can show problems, but someone qualified must check the real robot.

Start now with Phase 0. First tell me in a few lines what you understood, then begin.
