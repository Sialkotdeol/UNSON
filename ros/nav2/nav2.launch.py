"""Nav2 on one robot: ros2 launch ros/nav2/nav2.launch.py robot:=1
The map and the position come from the bridge. Nav2 sends /robot_N/cmd_vel, so the safety controller still has the last word."""
import tempfile
from pathlib import Path

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, OpaqueFunction
from launch_ros.actions import Node
from nav2_common.launch import RewrittenYaml

HERE = Path(__file__).resolve().parent
NODES = [("nav2_controller", "controller_server"), ("nav2_smoother", "smoother_server"), ("nav2_planner", "planner_server"), ("nav2_behaviors", "behavior_server"), ("nav2_bt_navigator", "bt_navigator")]


def setup(ctx):
    robot = "robot_" + ctx.launch_configurations["robot"]
    f = tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False)
    f.write((HERE / "nav2.yaml").read_text().replace("ROBOT", robot))
    f.close()
    params = [RewrittenYaml(source_file=f.name, root_key=robot, param_rewrites={}, convert_types=True), {"use_sim_time": True}]
    names = ["map_server"] + [n for _, n in NODES]
    return [Node(package="nav2_map_server", executable="map_server", name="map_server", namespace=robot, remappings=[("map", "/map")],
                 parameters=[{"yaml_filename": str(HERE.parents[1] / ".run/map.yaml"), "use_sim_time": True, "topic_name": "/map"}]),
            *[Node(package=p, executable=n, name=n, namespace=robot, parameters=params) for p, n in NODES],
            Node(package="nav2_lifecycle_manager", executable="lifecycle_manager", name="lifecycle_manager", namespace=robot,
                 parameters=[{"autostart": True, "node_names": names, "use_sim_time": True, "bond_timeout": 20.0}])]


def generate_launch_description():
    return LaunchDescription([DeclareLaunchArgument("robot", default_value="1"), OpaqueFunction(function=setup)])
