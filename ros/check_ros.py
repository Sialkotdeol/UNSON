"""Checks the bridge like a real user: drive with /robot_N/cmd_vel and look at what comes back.
Run it with: ros/shell.sh python3 ros/check_ros.py   (add: nav2, when Nav2 runs on robot 1)"""
import math
import sys
import time

import rclpy
from geometry_msgs.msg import TwistStamped
from nav2_msgs.action import NavigateToPose
from nav_msgs.msg import Odometry
from rclpy.action import ActionClient
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import BatteryState, CameraInfo, Image, Imu, JointState, LaserScan
from unison_msgs.msg import Bumper, Cliff, Estop, Goal, RobotStatus, TeamCommand, TeamState

rclpy.init()
n = rclpy.create_node("check_ros")
got, last = {}, {}


def sub(t, name, q=qos_profile_sensor_data):
    def f(m):
        got[name] = got.get(name, 0) + 1
        last[name] = m
    n.create_subscription(t, name, f, q)


def spin(sec, until=lambda: False):
    end = time.time() + sec
    while time.time() < end and not until():
        rclpy.spin_once(n, timeout_sec=.02)


def say(ok, text):
    print("PASS" if ok else "FAIL", text, flush=True)
    return ok


R = "/robot_1/"
for t, k in ((LaserScan, "scan"), (Odometry, "odom"), (Imu, "imu"), (JointState, "joint_states"), (CameraInfo, "camera/camera_info"),
             (BatteryState, "battery"), (Cliff, "cliff"), (Bumper, "bumper"), (Estop, "estop"), (RobotStatus, "status")):
    sub(t, R + k)
sub(Image, R + "camera/image_raw", 2)                    # reliable: with "best effort" these big pictures get lost
sub(TeamState, "/team/state")
if "nav2" in sys.argv:
    spin(2)
    a = ActionClient(n, NavigateToPose, R + "navigate_to_pose")
    if not say(a.wait_for_server(timeout_sec=30), "Nav2 answers"):
        sys.exit(1)
    g = NavigateToPose.Goal()
    g.pose.header.frame_id, g.pose.pose.position.x, g.pose.pose.position.y, g.pose.pose.orientation.w = "map", 12.0, 6.0, 1.0
    f = a.send_goal_async(g)
    spin(10, f.done)
    res = f.result().get_result_async()
    t0 = time.time()
    spin(110, res.done)
    s = last[R + "status"]
    d = math.hypot(s.x - 12, s.y - 6)
    ok = say(res.done() and res.result().status == 4 and d < .5, f"Nav2 drove robot 1 to (12, 6): {d:.2f} m off after {time.time() - t0:.0f} s")
    sys.exit(not ok)
spin(6, lambda: len(got) == 12)
c = dict(got)
t0 = time.time()
spin(5)
rate = {k: (got[k] - c.get(k, 0)) / (time.time() - t0) for k in got}
ok = say(len(got) == 12, "topics seen: " + ", ".join(f"{k.replace(R, '')} {v:.1f}/s" for k, v in sorted(rate.items())))
o = last[R + "odom"].pose.pose.position
x0, y0 = o.x, o.y
pub = n.create_publisher(TwistStamped, R + "cmd_vel", 10)
for k in range(60):                                    # 3 s at 0.3 m/s
    m = TwistStamped()
    m.twist.linear.x = .3
    pub.publish(m)
    spin(.05)
top = last[R + "odom"].twist.twist.linear.x
spin(1.5)
o = last[R + "odom"].pose.pose.position
d = math.hypot(o.x - x0, o.y - y0)
ok &= say(.5 < d < 1.2 and top > .2, f"cmd_vel drove robot 1 for {d:.2f} m at {top:.2f} m/s")
ok &= say(abs(last[R + "odom"].twist.twist.linear.x) < .02, "it stopped by itself when the commands ended")
g = n.create_publisher(Goal, "/robot_2/goal", 10)
sub(RobotStatus, "/robot_2/status")
spin(1)
g.publish(Goal(stop="help_desk"))
spin(2, lambda: last["/robot_2/status"].job == "goto")
ok &= say(last["/robot_2/status"].job == "goto", "robot 2 accepts a goal")
t = n.create_publisher(TeamCommand, "/team/command", 10)
spin(1)
t.publish(TeamCommand(name="spell", args='{"text": "HI"}'))
spin(3, lambda: last["/team/state"].word == "HI")
ok &= say(last["/team/state"].word == "HI", "the team accepts a command")
sys.exit(not ok)
