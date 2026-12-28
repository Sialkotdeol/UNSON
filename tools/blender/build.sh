#!/usr/bin/env bash
# Makes everything the 3D view loads: scanned materials, objects, people and the stored light of every building.
# You need this only after changing a floor plan, the building's look or the people:
#   tools/blender/build.sh light        only the stored light (a few minutes)
#   tools/blender/build.sh              everything (downloads about 1.7 GB of free materials and people the first time)
# Needs Blender 5.3 (BLENDER=path).
set -e; cd "$(dirname "$(readlink -f "$0")")/../.."
T="$HOME/.local/share/unison-tools"; PY=.venv/bin/python; RAW="${RAW:-.run/raw}"; TMP=.run/light; mkdir -p "$RAW" "$TMP" web/textures/light
BLENDER="${BLENDER:-$T/blender-5.3.1-linux-x64/blender}"; export MUJOCO_GL=egl
if [ "$1" != light ]; then
  $PY tools/blender/fetch.py "$RAW"
  "$BLENDER" -b --python-exit-code 1 --python tools/blender/props.py -- "$RAW" "$PWD/assets/glb/props"
  $PY tools/blender/rocketbox.py "$T/rocketbox"
  "$BLENDER" -b --python-exit-code 1 --python tools/blender/people.py -- "$T/rocketbox" "$PWD/assets/glb/people" "$PWD/assets/people/cast.json"
  "$BLENDER" -b --python-exit-code 1 --python tools/blender/motion.py -- "$T/rocketbox/anim" "$PWD/assets/glb/people"; cp assets/glb/people/walk.json assets/people/
fi
for site in event:3072 library:3072 test:2048; do
  name=${site%:*}
  $PY -m web.server --site "$name" --robots 1 --people 2 --port 8097 >"$TMP/server.log" 2>&1 & server=$!; trap 'kill $server 2>/dev/null' EXIT
  for _ in $(seq 60); do curl -s -o /dev/null localhost:8097 && break; sleep .5; done
  $PY tools/blender/dump.py http://localhost:8097 "$PWD/$TMP/$name.json"
  kill $server; wait $server 2>/dev/null || true
  "$BLENDER" -b --python-exit-code 1 --python tools/blender/light.py -- "$PWD/$TMP/$name.json" "$PWD/web/textures/light" "${site#*:}" "${RAYS:-128}" | grep -E "UNWRAP|DENSITY|BAKED|Error"
done
