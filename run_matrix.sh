#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# Runs repro_sit_slide.py over a few setups, one Isaac Sim process each, and prints the slide ranges of each.
set -u
cd "$(dirname "$0")"
PY=${PY:-python}
run() {  # name, args...
  local name=$1; shift
  OMNI_KIT_ACCEPT_EULA=YES "$PY" repro_sit_slide.py --out "out/$name" "$@" > "out/$name.log" 2>&1
  echo "== $name (exit $?): $*"
  grep "\[repro\] summary" "out/$name.log" | cut -c1-600
}
mkdir -p out
# Isaac Sim's own chair (the main case). --settle 1: wait 1 s after move_to succeeds, then issue sit.
CHAIR="--feet --seat-asset /Isaac/Environments/Office/Props/SM_Chair.usd --hips-height 0.43"
run std_chair               $CHAIR
run std_chair_settle        $CHAIR --settle 1
run std_chair_front         $CHAIR --spawn 3.0,0.0
run std_chair_front_settle  $CHAIR --spawn 3.0,0.0 --settle 1
run std_chair_side          $CHAIR --spawn 0.6,3.0
run std_chair_side_settle   $CHAIR --spawn 0.6,3.0 --settle 1
# Box-shaped seat (0.5 x 0.5 x 0.45 m), see Additional information.
run default
run default_again
run from_front     --spawn 3.0,0.0
run from_side      --spawn 0.6,3.0
run direct         --approach direct
run direct_front   --approach direct --spawn 3.0,0.0
run hips_world     --hips world
run hips_052       --hips-height 0.52
run seat_yaw90     --seat-yaw 90 --spawn 1.5,-3.0
