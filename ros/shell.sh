#!/usr/bin/env bash
# Runs one command with ROS 2 and our messages ready, e.g. ros/shell.sh ros2 topic list
D="$(dirname "$(readlink -f "$0")")"
source /opt/ros/lyrical/setup.bash && source "$D/install/setup.bash"
[ -z "$UNISON_LAN" ] && export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
exec "$@"
