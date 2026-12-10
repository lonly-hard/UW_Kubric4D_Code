#!/bin/bash
# Batch example: 20 Kubric scenes -> UW_KUBRIC4D (5 water types, 8 views x 24 frames).
#
# Water type is assigned round-robin (scene index mod 5) and the metric scale
# follows the type, so that every water type covers a comparable optical
# thickness. Adjust ROOT/OUT to your paths.
set -u

ROOT=/shared16T/lichanghuan/code/data/gcd_kubric4d_tiny
OUT=/shared16T/lichanghuan/code/data/UW_KUBRIC4D
PY=python                       # or /path/to/env/bin/python
SCRIPT=./synth_underwater.py

TYPES=(I II 1C 5C 9C)
mpu_for () { case "$1" in 5C) echo 0.40 ;; 9C) echo 0.19 ;; *) echo 0.6 ;; esac; }

for n in $(seq 2700 2719); do
  scn=$(printf "scn%05d" "$n")
  idx=$(( (n - 2700) % 5 ))
  typ=${TYPES[$idx]}
  mpu=$(mpu_for "$typ")
  echo "[run] $scn $typ mpu=$mpu"
  $PY "$SCRIPT" \
    --root "$ROOT" --out "$OUT" \
    --scenes "$scn" --types "$typ" \
    --views 0,2,4,6,8,10,12,14 --frames 0-23 \
    --levels 0.15,0.35,0.6,0.9,1.2 \
    --beta_mode both \
    --beta_b_mode flat --beta_b_scale 0.5 \
    --meters_per_unit "$mpu" --a_ref 0 \
    --seed 2026
done
