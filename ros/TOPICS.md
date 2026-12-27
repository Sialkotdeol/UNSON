# ROS 2 topics of the UNISON robots (ROS 2 Lyrical)

Robots are `robot_1` to `robot_5`. The simulated robot has the same topics as the real one.

## Start it

1. `./unison.sh ros` starts the simulation and the bridge. Topics stay on this laptop.
2. `./unison.sh ros --wifi` also shares them with other laptops on the same Wi-Fi. Use it only on a Wi-Fi you trust: anyone on it can then see the cameras and send commands.
3. In a new terminal: `source /opt/ros/lyrical/setup.bash`, then `source ros/install/setup.bash`.
4. Without `--wifi`, also run `export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST`.

Short way: `ros/shell.sh ros2 topic list` does steps 3 and 4 for one command.

**On another laptop:** copy the folder `ros/unison_msgs` into your workspace and build it with `colcon build`. Both laptops need ROS 2 Lyrical and the same `ROS_DOMAIN_ID`.

## Into the robot

| Topic | Type | Notes |
|---|---|---|
| `/robot_N/cmd_vel` | geometry_msgs/TwistStamped | `linear.x` and `angular.z`. Send it at 10 Hz or faster: the robot stops when nothing arrives for 0.3 s. It overrides the robot's own job. |
| `/robot_N/goal` | unison_msgs/Goal | A stop name (`"auditorium"`) or x, y, yaw in the map |
| `/robot_N/face` | unison_msgs/Face | mode, text, angle |
| `/robot_N/light` | unison_msgs/Light | green, amber or blue. Red belongs to the safety controller |
| `/robot_N/say` | unison_msgs/Say | text; `lang` stays in the message but is always `en` |
| `/robot_N/arms` | unison_msgs/Arms | four angles in radians |
| `/team/command` | unison_msgs/TeamCommand | name `spell`, args `{"text": "HELLO"}` |

Every movement goes through the safety controller, which can slow it or stop it.

## Out of the robot

| Topic | Type | Measured rate |
|---|---|---|
| `/robot_N/scan` | sensor_msgs/LaserScan | 7 Hz |
| `/robot_N/odom`, `imu`, `joint_states` | nav_msgs/Odometry, sensor_msgs/Imu, sensor_msgs/JointState | 50 Hz |
| `/robot_N/camera/image_raw`, `camera_info` | sensor_msgs/Image, CameraInfo | about one picture every 3 s, more often while guiding. **The real camera gives 15 per second.** |
| `/robot_N/battery` | sensor_msgs/BatteryState | 5 Hz |
| `/robot_N/cliff`, `bumper`, `estop` | unison_msgs/Cliff, Bumper, Estop | 50 Hz |
| `/robot_N/status` | unison_msgs/RobotStatus | 5 Hz |
| `/team/state` | unison_msgs/TeamState | 5 Hz |
| `/team/alerts` | unison_msgs/Alert | when something happens |
| `/clock` | rosgraph_msgs/Clock | 50 Hz. Set `use_sim_time` to true in your nodes |

Camera pictures: subscribe with **reliable** delivery (`create_subscription(Image, topic, callback, 2)`). With `qos_profile_sensor_data` the pictures get lost, because they are bigger than the default network buffer of Ubuntu.

`odom` comes from wheels and gyro, so it drifts like the real one. The true position is never sent.

## Frames

`map` → `robot_N/odom` → `robot_N/base_link` → `robot_N/laser`, `robot_N/imu`, `robot_N/camera`

x forward, y left, z up, metres. The origin of `base_link` is on the floor between the drive wheels. The LiDAR sits 30 mm behind it. The camera model is `equidistant` (160° fisheye).

## Nav2 and SLAM

Five Nav2 copies would be heavy, so the team uses our light Python planner and **Nav2 runs on one robot you choose**:

- `./unison.sh nav2` (or `./unison.sh nav2 3` for robot 3), then send a goal to `/robot_1/navigate_to_pose`
- `./unison.sh slam` draws a new map on `/slam_map` with SLAM Toolbox while robot 1 drives

## Check

`ros/shell.sh python3 ros/check_ros.py`. Add `nav2` at the end when Nav2 runs.
