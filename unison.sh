#!/usr/bin/env bash
# UNISON simulation. Run ./unison.sh without a word to see the commands.
cd "$(dirname "$(readlink -f "$0")")" || exit 1
PY=.venv/bin/python
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MUJOCO_GL=egl
mkdir -p .run results

running() { [ -f ".run/$1" ] && kill -0 "$(cat ".run/$1")" 2>/dev/null; }
launch() { # name, command...
  local n=$1; shift
  running "$n" && return
  nohup "$@" >".run/$n.log" 2>&1 & echo $! >".run/$n"
}
up() {
  launch voice $PY -m voice_app.server
  [ -x .venv-speech/bin/python ] && launch speech nice -n 10 .venv-speech/bin/python -m voice_app.speech
  CHAT=voice_app/model/chat
  [ -f $CHAT/qwen.gguf ] && launch chat nice -n 5 $CHAT/llama/llama-server -m $CHAT/qwen.gguf --host 127.0.0.1 --port 8002 -c 2048 -np 1 -t 4 -cram 0 --no-repack --offline
  launch sim $PY -m web.server "$@"
  for _ in $(seq 30); do
    curl -s -o /dev/null http://localhost:8080/ && { echo "UNISON is at http://localhost:8080"; [ -z "$NO_BROWSER" ] && (xdg-open http://localhost:8080 >/dev/null 2>&1 &); return; }
    running sim || { echo "It did not start. Last lines:"; tail -15 .run/sim.log; exit 1; }
    sleep 0.5
  done
  echo "It is slow to start. See .run/sim.log"
}
down() {
  for n in nav ros sim chat speech voice; do
    running $n && kill "$(cat .run/$n)" && echo "stopped $n"
    rm -f ".run/$n"
  done
}
case "$1" in
  start) shift; up "$@" ;;
  day) down >/dev/null; shift; up --day "$@" ;;
  nav2) launch nav ros/shell.sh ros2 launch ros/nav2/nav2.launch.py robot:="${2:-1}"; echo "Nav2 starts on robot ${2:-1}. Log: .run/nav.log" ;;
  slam) launch nav ros/shell.sh ros2 launch ros/nav2/slam.launch.py robot:="${2:-1}"; echo "SLAM starts on robot ${2:-1}. Map topic: /slam_map" ;;
  ros) [[ " $* " == *" --wifi "* ]] && export UNISON_LAN=1
       running sim && ! grep -q -- --ros "/proc/$(cat .run/sim)/cmdline" 2>/dev/null && down >/dev/null; shift
       up --ros "$@"; ros/build.sh && launch ros ros/run.sh && echo "ROS 2 bridge is running. Try: ros2 topic list" ;;
  test) shift
       CAP=(); systemd-run --user --scope -q true 2>/dev/null && CAP=(systemd-run --user --scope -q -p MemoryMax=10G -p MemorySwapMax=1G)   # if memory runs out, only the test stops
       "${CAP[@]}" $PY -m tests.run "$@" ;;
  train) shift; $PY -m train.run "$@" ;;
  check) $PY check_robot.py ;;
  stop) down ;;
  *) cat <<T
./unison.sh start          start the simulation and open the browser
./unison.sh start --wifi   also let phones on this Wi-Fi look (controls need the PIN in config/team.yaml)
./unison.sh day            play one event day by itself
./unison.sh ros            start with ROS 2 topics
./unison.sh nav2 1         after "ros": Nav2 on robot 1 (slam 1: draw a new map)
./unison.sh test           run the tests and write results/report.md  (add: quick)
./unison.sh train          train the AI skills and compare them
./unison.sh check          quick check of the robot model
./unison.sh stop           stop everything
T
esac
