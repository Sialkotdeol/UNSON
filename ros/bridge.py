"""ROS 2 bridge: gives every simulated robot the same topics as the real one. See TOPICS.md."""
import json
import math
import sys
import threading
import time
from multiprocessing.connection import Client

import numpy as np
import rclpy
from builtin_interfaces.msg import Time
from geometry_msgs.msg import TransformStamped, TwistStamped
from nav_msgs.msg import Odometry
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from rosgraph_msgs.msg import Clock
from sensor_msgs.msg import BatteryState, CameraInfo, Image, Imu, JointState, LaserScan
from tf2_ros import StaticTransformBroadcaster, TransformBroadcaster
from unison_msgs.msg import Alert, Arms, Bumper, Cliff, Estop, Face, Goal, Light, RobotStatus, Say, TeamCommand, TeamState

JOINTS = ["wheel_left", "wheel_right", "shoulder_left", "elbow_left", "shoulder_right", "elbow_right"]


def turn(msg, yaw):
    msg.z, msg.w = math.sin(yaw / 2), math.cos(yaw / 2)


class Bridge(Node):
    def __init__(self, sock):
        super().__init__("unison_bridge")
        self.sock, self.lock, self.stamp = sock, threading.Lock(), Time()
        self.clock = self.create_publisher(Clock, "/clock", 10)
        self.state = self.create_publisher(TeamState, "/team/state", 10)
        self.alert = self.create_publisher(Alert, "/team/alerts", 10)
        self.create_subscription(TeamCommand, "/team/command", self.command, 10)
        self.tf, self.fixed = TransformBroadcaster(self), StaticTransformBroadcaster(self)
        self.pubs, self.k = [], 0

    def send(self, i, kind, data):
        with self.lock:
            self.sock.send((i, kind, data))

    def command(self, m):
        try:
            args = json.loads(m.args or "{}")
            self.send(None, "command", dict(args, cmd=m.name))
        except (ValueError, TypeError) as e:
            self.get_logger().warning(f"/team/command: args must be a JSON object ({e})")

    def add_robot(self, i):
        n = f"/robot_{i + 1}/"
        P = lambda t, name, q=10: self.create_publisher(t, n + name, q)
        S = lambda t, name, f: self.create_subscription(t, n + name, f, 10)
        S(TwistStamped, "cmd_vel", lambda m: self.send(i, "cmd_vel", (m.twist.linear.x, m.twist.angular.z)))
        S(Face, "face", lambda m: self.send(i, "face", dict(mode=m.mode, text=m.text, angle=m.angle)))
        S(Light, "light", lambda m: self.send(i, "light", m.color))
        S(Say, "say", lambda m: self.send(i, "say", dict(text=m.text, lang=m.lang)))
        S(Arms, "arms", lambda m: self.send(i, "arms", (m.shoulder_left, m.elbow_left, m.shoulder_right, m.elbow_right)))
        S(Goal, "goal", lambda m: self.send(i, "goal", dict(stop=m.stop, x=m.x, y=m.y, yaw=m.yaw)))
        fixed = []
        for child, x, z in (("laser", -.030, .340), ("imu", 0., .08), ("camera", .055, .300)):
            t = TransformStamped()
            t.header.stamp, t.header.frame_id, t.child_frame_id = self.stamp, f"robot_{i + 1}/base_link", f"robot_{i + 1}/{child}"
            t.transform.translation.x, t.transform.translation.z, t.transform.rotation.w = x, z, 1.0
            if child == "camera":                              # optical frame: z looks forward, x to the right
                q = t.transform.rotation
                q.x, q.y, q.z, q.w = -.5, .5, -.5, .5
            fixed.append(t)
        self.statics = getattr(self, "statics", []) + fixed
        self.fixed.sendTransform(self.statics)
        self.pubs.append(dict(scan=P(LaserScan, "scan", qos_profile_sensor_data), odom=P(Odometry, "odom"), imu=P(Imu, "imu", qos_profile_sensor_data), joints=P(JointState, "joint_states"),
                              image=P(Image, "camera/image_raw", qos_profile_sensor_data), info=P(CameraInfo, "camera/camera_info", qos_profile_sensor_data), battery=P(BatteryState, "battery"),
                              cliff=P(Cliff, "cliff"), bumper=P(Bumper, "bumper"), estop=P(Estop, "estop"), status=P(RobotStatus, "status")))

    def head(self, m, i, frame="base_link"):
        m.header.stamp, m.header.frame_id = self.stamp, f"robot_{i + 1}/{frame}"
        return m

    def publish(self, d):
        self.k += 1
        self.stamp = Time(sec=int(d["t"]), nanosec=int(d["t"] % 1 * 1e9))
        self.clock.publish(Clock(clock=self.stamp))
        while len(self.pubs) < len(d["robots"]):
            self.add_robot(len(self.pubs))
        tf, states = [], []
        for i, r in enumerate(d["robots"]):
            p = self.pubs[i]
            x, y, a = map(float, r["odom"])
            o = Odometry()
            o.header.stamp, o.header.frame_id, o.child_frame_id = self.stamp, f"robot_{i + 1}/odom", f"robot_{i + 1}/base_link"
            o.pose.pose.position.x, o.pose.pose.position.y = x, y
            turn(o.pose.pose.orientation, a)
            o.twist.twist.linear.x, o.twist.twist.angular.z = float(r["v"]), float(r["w"])
            p["odom"].publish(o)
            t = TransformStamped()
            t.header, t.child_frame_id = o.header, o.child_frame_id
            t.transform.translation.x, t.transform.translation.y, t.transform.rotation = x, y, o.pose.pose.orientation
            tf.append(t)
            ex, ey, ea = map(float, r["est"])                  # the robot's own idea of its place on the map
            b = ea - a
            m = TransformStamped()
            m.header.stamp, m.header.frame_id, m.child_frame_id = self.stamp, "map", o.header.frame_id
            m.transform.translation.x, m.transform.translation.y = ex - (math.cos(b) * x - math.sin(b) * y), ey - (math.sin(b) * x + math.cos(b) * y)
            turn(m.transform.rotation, b)
            tf.append(m)
            u = self.head(Imu(), i, "imu")
            u.angular_velocity.x, u.angular_velocity.y, u.angular_velocity.z = map(float, r["gyro"])
            u.linear_acceleration.x, u.linear_acceleration.y, u.linear_acceleration.z = map(float, r["accel"])
            u.orientation_covariance[0] = -1.0                 # this IMU gives no orientation
            p["imu"].publish(u)
            j = self.head(JointState(), i)
            j.name, j.position = JOINTS, [float(v) for v in (*r["enc"], *r["arms"])]
            p["joints"].publish(j)
            c = self.head(Cliff(), i)
            c.front_left, c.front_right, c.rear = map(float, r["cliff"])
            c.edge = bool(np.max(r["cliff"]) > .05)
            p["cliff"].publish(c)
            p["bumper"].publish(self.head(Bumper(left=bool(r["bumper"][0]), right=bool(r["bumper"][1])), i))
            p["estop"].publish(self.head(Estop(pressed=bool(r["estop"])), i))
            if "scan" in r:
                q = r["scan"]
                s = self.head(LaserScan(), i, "laser")
                s.angle_min, s.angle_increment = 0.0, 2 * math.pi / len(q)
                s.angle_max, s.range_min, s.range_max, s.scan_time = s.angle_increment * (len(q) - 1), .10, 8.0, 1 / 7
                s.ranges = np.where(q > 0, q, np.inf).astype(np.float32).tolist()
                p["scan"].publish(s)
            if "image" in r:
                h, w = r["image"].shape[:2]
                g = self.head(Image(height=h, width=w, encoding="rgb8", step=3 * w), i, "camera")
                g.data = r["image"].tobytes()
                f = w / math.radians(160)                      # 160 degree fisheye: pixels per radian
                k = CameraInfo(header=g.header, height=h, width=w, distortion_model="equidistant", d=[0.0] * 4)
                k.k = [f, 0., w / 2, 0., f, h / 2, 0., 0., 1.]
                k.p = [f, 0., w / 2, 0., 0., f, h / 2, 0., 0., 0., 1., 0.]
                p["image"].publish(g)
                p["info"].publish(k)
            if self.k % 10 == 0:
                e = self.head(BatteryState(), i)
                e.voltage, e.percentage, e.design_capacity, e.present = 9.6 + 3.0 * r["battery"], float(r["battery"]), 7.5, True
                e.current = (1 if r["charging"] else -1) * float(r["power"]) / e.voltage
                e.power_supply_status = e.POWER_SUPPLY_STATUS_CHARGING if r["charging"] else e.POWER_SUPPLY_STATUS_DISCHARGING
                e.power_supply_technology = e.POWER_SUPPLY_TECHNOLOGY_LION
                p["battery"].publish(e)
                s = self.head(RobotStatus(name=r["name"], job=r["job"], state=r["state"], stopped=r["stopped"], charging=r["charging"], battery=float(r["battery"]), speed=float(r["v"]), nearest=float(r["gap"])), i)
                s.x, s.y, s.yaw = ex, ey, ea
                p["status"].publish(s)
                states.append(s)
        self.tf.sendTransform(tf)
        for a in d["alerts"]:
            m = Alert(level=a["level"], text=a["text"])
            m.header.stamp = self.stamp
            self.alert.publish(m)
        if states:
            q = d["team"]
            m = TeamState(clock=q["clock"], role=q["role"], word=q["word"], word_ready=q["ready"], emergency=q["emergency"], on_duty=q["duty"], waiting_jobs=q["waiting"], robots=states)
            m.header.stamp = self.stamp
            self.state.publish(m)


def main():
    for _ in range(60):
        try:
            sock = Client(sys.argv[1], "AF_UNIX")
            break
        except OSError:
            time.sleep(.5)
    else:
        sys.exit("The simulation is not running. Start it with ./unison.sh ros")
    rclpy.init()
    node = Bridge(sock)
    threading.Thread(target=rclpy.spin, args=(node,), daemon=True).start()
    try:
        while rclpy.ok():
            node.publish(sock.recv())
    except (EOFError, OSError, KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
