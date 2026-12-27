#!/usr/bin/env bash
# Builds unison_msgs once. Runs again only when a message changed.
cd "$(dirname "$0")" || exit 1
[ -f install/setup.bash ] && [ -z "$(find unison_msgs -newer install/setup.bash)" ] && exit 0
echo "Building the ROS 2 messages (about a minute) ..."
source /opt/ros/lyrical/setup.bash
colcon --log-base ../.run/colcon build --base-paths unison_msgs --build-base ../.run/colcon_build --install-base install --cmake-args -DPython3_EXECUTABLE=/usr/bin/python3 >../.run/colcon.log 2>&1 && touch install/setup.bash || { tail -20 ../.run/colcon.log; exit 1; }
