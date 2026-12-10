"""UW_KUBRIC4D v5: Jerlov-table driven synthesis (Priority 1 + 2).

Priority 1 -- beta from the ORIGINAL Jerlov table
    Kd(lambda) at 450/550/650 nm, source `jerlov1976` (Austin & Petzold 1986
    table as tabulated by Jerlov 1976), queried through the `jerlov` package.
    Mapping:  R <- 650 nm,  G <- 550 nm,  B <- 450 nm.
    Types used (one per scene):  I, II, 1C, 5C, 9C  (open ocean -> turbid coast).

Priority 2 -- kappa derived from beta instead of hand-set
    The ambient light travels down to the object and back to the camera, while
    the viewing ray travels only once.  Using the same broadband coefficient for
    both, the model becomes

        I_c = J_c * exp(-2*beta_c*d) + A_c*(1 - exp(-beta_B,c*d)) * exp(-beta_c*d)

    which is exactly our compositing formula with  kappa = beta  (no free range).

A_c chroma is no longer hand-picked either: the veiling light is the ambient
light scattered back from a water column of length d_ref, so

        A_chroma ∝ exp(-beta_c * d_ref),  d_ref = 3 m,  normalised to sum 1

and only its magnitude comes from the measured range of real underwater images.
"""
import argparse
import json
import os

import numpy as np
from PIL import Image

# --- Jerlov 1976 Kd table (m^-1) at 650 / 550 / 450 nm, queried from `jerlov` ---
JERLOV_KD = {
    "I":   [0.360, 0.063, 0.019],
    "IA":  [0.370, 0.067, 0.026],
    "IB":  [0.375, 0.072, 0.036],
    "II":  [0.400, 0.089, 0.068],
    "III": [0.445, 0.120, 0.135],
    "1C":  [0.450, 0.120, 0.250],
    "3C":  [0.460, 0.190, 0.390],
    "5C":  [0.540, 0.300, 0.560],
    "7C":  [0.630, 0.460, 0.890],
    "9C":  [0.760, 0.630, 1.600],
}
TYPE_ORDER = ["I", "IA", "IB", "II", "III", "1C", "3C", "5C", "7C", "9C"]
TYPE_CAP = {"9C": 1.0, "7C": 1.1}     # strongest types saturate earlier
D_REF_A = 1.5            # m, scattering distance that sets the veiling chroma


def srgb_to_linear(x):
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)


def linear_to_srgb(x):
    x = np.clip(x, 0.0, 1.0)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * x ** (1 / 2.4) - 0.055)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="/shared16T/lichanghuan/code/data/gcd_kubric4d_tiny")
    ap.add_argument("--out", default="/shared16T/lichanghuan/code/data/UW_KUBRIC4D")
    ap.add_argument("--scenes", default="scn02700")
    ap.add_argument("--types", default="", help="comma list, one Jerlov type per scene")
    ap.add_argument("--views", default="0,3,6,9,12,15")
    ap.add_argument("--frames", default="0-11")
    ap.add_argument("--levels", default="0.25,0.45,0.7,1.0,1.3",
                    help="single-pass optical thickness tau_R (J gets 2*tau)")
    ap.add_argument("--beta_mode", default="both", choices=["rand", "ladder", "both"])
    ap.add_argument("--beta_b_mode", default="single", choices=["single", "flat"])
    ap.add_argument("--beta_b_scale", type=float, default=0.5)
    ap.add_argument("--a_ref", type=float, default=1.5, help="veiling reference distance (m)")
    ap.add_argument("--a_mag", default="0.30,0.55", help="A magnitude range (RGB sum, measured)")
    ap.add_argument("--meters_per_unit", type=float, default=0.25)
    ap.add_argument("--far_margin", type=float, default=0.02)
    ap.add_argument("--norm_pct", type=float, default=95.0)
    ap.add_argument("--depth_hi", type=float, default=10.0)
    ap.add_argument("--tv", type=float, default=0.0)
    ap.add_argument("--srgb", type=int, default=1)
    ap.add_argument("--seed", type=int, default=2026)
    args = ap.parse_args()

    f0, _, f1 = args.frames.partition("-")
    frames = list(range(int(f0), int(f1 if f1 else f0) + 1))
    views = [int(v) for v in args.views.split(",")]
    scenes = [s for s in args.scenes.split(",") if s]
    types = [t for t in args.types.split(",") if t]
    levels = [float(x) for x in args.levels.split(",")]
    a_lo, a_hi = [float(x) for x in args.a_mag.split(",")]
    os.makedirs(args.out, exist_ok=True)

    for si, scn in enumerate(scenes):
        sdir = os.path.join(args.root, scn)
        if not os.path.isdir(sdir):
            continue
        sid = int("".join(c for c in scn if c.isdigit())[-4:] or 0)
        rng = np.random.default_rng(args.seed + sid)

        jtype = types[si] if si < len(types) and types[si] in JERLOV_KD else \
            TYPE_ORDER[(si * 3) % len(TYPE_ORDER)]
        beta_table = np.array(JERLOV_KD[jtype], np.float64)          # R, G, B  (1/m)

        # ---- depth statistics ----
        dmax, samples = 0.0, []
        for v in views:
            for fi in frames:
                p = os.path.join(sdir, "frames_p0_v%d" % v, "depth_%05d.tiff" % fi)
                if os.path.exists(p):
                    d = np.asarray(Image.open(p), np.float32)
                    dmax = max(dmax, float(d.max()))
                    samples.append(d[d < 0.98 * dmax][::29])
        if not samples:
            continue
        dvalid = np.concatenate(samples) * args.meters_per_unit
        dvalid = dvalid[dvalid > 1e-3]
        norm_ref_m = float(dvalid.max())          # fill [0,10] like Sea3R
        d_med = float(np.median(dvalid))

        # ---- A chroma from the same water type (veiling of a d_ref column) ----
        a_ref_eff = (float(np.clip(1.0 / np.mean(beta_table), 0.5, 6.0))
                     if args.a_ref <= 0 else args.a_ref)
        w = np.exp(-beta_table * a_ref_eff)
        a_chroma = w / w.sum()
        a_mag = float(rng.uniform(a_lo, a_hi))
        A = np.clip(a_chroma * a_mag, 0.0, 0.95)
        kappa_ratio = 0.0            # Sea3R Eq.(1)-(3): no extra ambient term

        # ---- beta strength: rand (Sea3R) + ladder ----
        betas, names = [], []
        base_mag = 1.0                         # beta = Jerlov table value * scale
        if args.beta_mode in ("rand", "both"):
            sc = float(rng.uniform(0.5, 2.0))
            betas.append(beta_table * base_mag * sc)
            names.append("rand")
        if args.beta_mode in ("ladder", "both"):
            for i, lv in enumerate(levels):
                lv_eff = min(lv, TYPE_CAP.get(jtype, 9.0))
                betas.append(beta_table * base_mag * lv_eff)
                names.append("L%d" % (i + 1))

        tag = scn if args.tv <= 0 else "%s_tv" % scn
        odir = os.path.join(args.out, tag)
        for sub in ["images_clean", "depth_cache", "coverage", "gt_mask"] + \
                   ["images_" + n for n in names]:
            os.makedirs(os.path.join(odir, sub), exist_ok=True)

        cams, times, n = {}, {}, 0
        for v in views:
            fdir = os.path.join(sdir, "frames_p0_v%d" % v)
            jp = os.path.join(sdir, "%s_p0_v%d.json" % (scn, v))
            cam = json.load(open(jp)) if os.path.exists(jp) else None
            for fi in frames:
                rp = os.path.join(fdir, "rgba_%05d.png" % fi)
                dp = os.path.join(fdir, "depth_%05d.tiff" % fi)
                if not (os.path.exists(rp) and os.path.exists(dp)):
                    continue
                J = np.asarray(Image.open(rp).convert("RGB"), np.float32) / 255.0
                d = np.asarray(Image.open(dp), np.float32)
                if d.ndim == 3:
                    d = d[..., 0]
                H, W = d.shape
                tau_t = (fi - frames[0]) / max(len(frames) - 1, 1)
                far = d >= (1.0 - args.far_margin) * dmax
                d_norm = np.clip(d * args.meters_per_unit / norm_ref_m * args.depth_hi,
                                 0.0, args.depth_hi)
                d_norm = np.where(far, args.depth_hi, d_norm).astype(np.float32)
                name = "v%02d_f%03d" % (v, fi)
                np.save(os.path.join(odir, "depth_cache", name + ".npy"), d_norm)
                np.save(os.path.join(odir, "coverage", name + ".npy"), (~far).astype(np.float32))
                Image.fromarray((J * 255).astype(np.uint8)).save(
                    os.path.join(odir, "images_clean", name + ".png"), compress_level=1)
                sp = os.path.join(fdir, "segmentation_%05d.png" % fi)
                if os.path.exists(sp):
                    Image.fromarray(np.asarray(Image.open(sp).convert("RGB"))).save(
                        os.path.join(odir, "gt_mask", name + ".png"), compress_level=1)

                lin = srgb_to_linear(J) if args.srgb else J
                for li, bp in enumerate(betas):
                    bp = bp * (1.0 + args.tv * tau_t)
                    bn = bp * norm_ref_m / args.depth_hi          # normalised units
                    Td = np.exp(-bn.reshape(1, 1, 3) * d_norm[..., None])
                    Ta = np.exp(-kappa_ratio * bn.reshape(1, 1, 3) * d_norm[..., None])
                    if args.beta_b_mode == 'flat':
                        bb = float(np.mean(bn)) * args.beta_b_scale
                        Tb = np.exp(-bb * d_norm[..., None])
                    else:
                        Tb = np.exp(-bn.reshape(1, 1, 3) * d_norm[..., None])
                    I = lin * Td * Ta + A.reshape(1, 1, 3) * (1.0 - Tb)
                    out = linear_to_srgb(I) if args.srgb else np.clip(I, 0, 1)
                    Image.fromarray((np.clip(out, 0, 1) * 255).astype(np.uint8)).save(
                        os.path.join(odir, "images_" + names[li], name + ".png"),
                        compress_level=1)
                times[name] = tau_t
                n += 1
            if cam is not None:
                fov = float(cam["camera"].get("field_of_view", 1.0))
                cams["v%02d" % v] = {
                    "c2w_first": np.asarray(cam["camera"]["R"], np.float32).tolist(),
                    "positions": np.asarray(cam["camera"].get("positions", []), np.float32).tolist(),
                    "fov": fov, "f_px": float(0.5 * W / np.tan(0.5 * fov))}

        json.dump(times, open(os.path.join(odir, "time.json"), "w"), indent=1)
        json.dump(cams, open(os.path.join(odir, "cams.json"), "w"), indent=1)
        json.dump({
            "source": "GCD-Kubric (%s)" % scn, "views": views,
            "frames": [frames[0], frames[-1]], "count": n,
            "resolution": [int(W), int(H)], "conditions": names,
            "formation_model": "I = J*exp(-beta*d) + A*(1-exp(-beta*d))",
            "water": {
                "jerlov_type": jtype,
                "kd_650_550_450_per_m": beta_table.tolist(),
                "beta_used_per_m": {nm: bp.tolist() for nm, bp in zip(names, betas)},
                "beta_source": "Jerlov 1976 / Austin-Petzold Kd table via `jerlov` pkg (jerlov1976)",
                "b_inf": A.tolist(),
                "a_chroma": a_chroma.tolist(),
                "a_ref_m": a_ref_eff,
                "a_mag": a_mag,
                "a_rule": "chroma ∝ exp(-beta*a_ref), a_ref = 1/mean(beta) clipped to [0.5,6] m",
                "kappa_ratio": kappa_ratio,
                "kappa_rule": "none: strict Sea3R Eq.(1)-(3)",
                "beta_b_mode": args.beta_b_mode,
                "beta_b_scale": args.beta_b_scale,
                "beta_mode": args.beta_mode, "levels": levels,
                "time_varying_amplitude": args.tv,
            },
            "depth": {"meters_per_unit": args.meters_per_unit,
                      "far_margin": args.far_margin, "norm_percentile": args.norm_pct,
                      "norm_ref_m": norm_ref_m, "median_depth_m": d_med,
                      "depth_hi": args.depth_hi, "max_depth_m": dmax * args.meters_per_unit},
        }, open(os.path.join(odir, "meta.json"), "w"), indent=1)
        print("%-12s type=%-4s beta=%s A=%s n=%d"
              % (tag, jtype, np.round(beta_table, 3).tolist(), np.round(A, 3).tolist(), n),
              flush=True)


if __name__ == "__main__":
    main()
