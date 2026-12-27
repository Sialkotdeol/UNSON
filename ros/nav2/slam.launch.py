"""Draw a new map with SLAM Toolbox while one robot drives: ros2 launch ros/nav2/slam.launch.py robot:=1
Save it with: ros2 run nav2_map_server map_saver_cli -t /slam_map -f my_map"""
import tempfile

import yaml
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, GroupAction, IncludeLaunchDescription, OpaqueFunction
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch_ros.actions import SetRemap
from ament_index_python.packages import get_package_share_directory


def setup(ctx):
    n = "robot_" + ctx.launch_configurations["robot"]
    own = dict(odom_frame=f"{n}/odom", base_frame=f"{n}/base_link", map_frame="slam_map", scan_topic=f"/{n}/scan", max_laser_range=8.0, transform_publish_period=0.0)
    f = tempfile.mkstemp(suffix=".yaml")[1]
    text = yaml.safe_load(open(get_package_share_directory("slam_toolbox") + "/config/mapper_params_online_async.yaml"))
    text["slam_toolbox"]["ros__parameters"].update(own)
    yaml.safe_dump(text, open(f, "w"))
    return [GroupAction([SetRemap("/map", "/slam_map"), SetRemap("map", "/slam_map"),
                         IncludeLaunchDescription(PythonLaunchDescriptionSource(get_package_share_directory("slam_toolbox") + "/launch/online_async_launch.py"),
                                                  launch_arguments=dict(slam_params_file=f, use_sim_time="true").items())])]


def generate_launch_description():
    return LaunchDescription([DeclareLaunchArgument("robot", default_value="1"), OpaqueFunction(function=setup)])
