#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Re-derive the stored underwater images from meta.json + depth_cache.

Usage:
    python verify_formula.py --dataset /path/to/UW_KUBRIC4D --levels L1,L3,L5

For every requested condition it reads
    images_clean/<name>.png     -> J (sRGB)
    depth_cache/<name>.npy      -> d_eff in [0,10]
    meta.json["water"]          -> beta_D (per m), beta_B (flat), A
and recomputes
    I = J_lin * exp(-bn * d) + A * (1 - exp(-bb * d))
with bn = beta_D * norm_ref_m / 10 and bb = mean(bn) * beta_b_scale.
The result is compared with the stored images_<level>/<name>.png in 8-bit units.
"""
import argparse
import glob
import json
import os

import numpy as np
from PIL import Image


def srgb_to_linear(x):
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)


def linear_to_srgb(x):
    x = np.clip(x, 0.0, 1.0)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * x ** (1 / 2.4) - 0.055)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", required=True)
    ap.add_argument("--levels", default="L1,L3,L5")
    ap.add_argument("--max_samples", type=int, default=24)
    args = ap.parse_args()

    levels = [s.strip() for s in args.levels.split(",") if s.strip()]
    scenes = sorted(d for d in os.listdir(args.dataset)
                    if os.path.isdir(os.path.join(args.dataset, d)))
    worst = 0.0
    for scn in scenes:
        S = os.path.join(args.dataset, scn)
        mp = os.path.join(S, "meta.json")
        if not os.path.exists(mp):
            continue
        m = json.load(open(mp))
        w = m["water"]
        A = np.asarray(w["b_inf"], np.float32)
        norm = float(m["depth"]["norm_ref_m"])
        hi = float(m["depth"].get("depth_hi", 10.0))
        bscale = float(w.get("beta_b_scale", 0.5))
        names = sorted(os.listdir(os.path.join(S, "images_clean")))[:args.max_samples]
        row = []
        for lv in levels:
            bn = np.asarray(w["beta_used_per_m"][lv], np.float32) * norm / hi
            bb = float(np.mean(bn)) * bscale
            errs = []
            for nm in names:
                dp = os.path.join(S, "depth_cache", nm[:-4] + ".npy")
                ip = os.path.join(S, "images_" + lv, nm)
                if not (os.path.exists(dp) and os.path.exists(ip)):
                    continue
                d = np.load(dp)[..., None]
                J = np.asarray(Image.open(os.path.join(S, "images_clean", nm)).convert("RGB"),
                               np.float32) / 255.0
                I = np.asarray(Image.open(ip).convert("RGB"), np.float32) / 255.0
                rec = linear_to_srgb(srgb_to_linear(J) * np.exp(-bn.reshape(1, 1, 3) * d)
                                     + A.reshape(1, 1, 3) * (1.0 - np.exp(-bb * d)))
                errs.append(float(np.abs(rec - I).max()))
            if errs:
                row.append("%s: max %.4f mean %.4f" % (lv, max(errs), float(np.mean(errs))))
                worst = max(worst, max(errs))
        print("%-10s %s" % (scn, " | ".join(row)))
    print("\nworst max abs error over all scenes: %.4f  (1/255 = 0.0039)" % worst)


if __name__ == "__main__":
    main()
