# UW_KUBRIC4D — Kubric synthesis code

Turns a clean dynamic rendering dataset (**Kubric-4D**, from GCD, ECCV 2024) into
an **underwater 4D dataset**. Water parameters come from physical tables
(Jerlov 1976 / Austin–Petzold `Kd`), and every stored image can be recomputed
pixel by pixel from `meta.json`.

```
uw_kubric_synthesis/
├── README.md               this document
├── synth_underwater.py     main generator: Kubric -> UW_KUBRIC4D
├── batch_20scenes.sh       batch example: 20 scenes x 5 water types
├── verify_formula.py       recompute stored images (checks 1/255)
└── figs/                   demo images
```

---

## Demo

Five water types (top: clean render, bottom: turbidity level L5):

![water types](figs/types.png)

Turbidity ladder of one scene: `clean → rand → L1 … L5`:

![ladder](figs/ladder.png)

---

## Model

$$
I_{i,c}(u)=J_{i,c}(u)\,e^{-\beta^{D}_{c}d^{\mathrm{eff}}_i(u)}+A_{c}\Big[1-e^{-\beta^{B}d^{\mathrm{eff}}_i(u)}\Big]
$$

* `β^D_c` — per-channel attenuation from the Jerlov `Kd` table (650/550/450 nm) × level;
* `β^B` — spectrally flat backscatter, `0.5 × mean(β^D)` (keeps the far field equal to `A`);
* `A_c` — veiling light, chroma `∝ exp(−β^D·a_ref)`, magnitude `U(0.30, 0.55)`;
* levels `0.15 / 0.35 / 0.6 / 0.9 / 1.2`.

This keeps the form and evaluation protocol of Sea3R while satisfying
`β^D ≠ β^B` from Akkaynak & Treibitz (CVPR 2018).

---

## Quick start

```bash
python synth_underwater.py \
  --root /path/to/gcd_kubric4d_tiny \
  --out  /path/to/UW_KUBRIC4D \
  --scenes scn02700 --types 1C \
  --views 0,2,4,6,8,10,12,14 --frames 0-23 \
  --levels 0.15,0.35,0.6,0.9,1.2 \
  --beta_mode both --beta_b_mode flat --beta_b_scale 0.5 \
  --meters_per_unit 0.6 --a_ref 0
```

Batch (20 scenes, water types round-robin, metric scale per type):

```bash
bash batch_20scenes.sh
```

Input per frame: RGB, metric depth, camera pose. Output per scene:
`images_{clean,rand,L1..L5}`, `depth_cache`, `coverage`, `gt_mask`,
`cams.json`, `time.json`, `meta.json`.

---

## Verification

```bash
python verify_formula.py --dataset /path/to/UW_KUBRIC4D --levels L1,L3,L5
```

Maximum absolute error on the released dataset: **0.0039 = 1/255** (8-bit quantisation floor).

---

## Source dataset

The clean input is **Kubric-4D**, released with:

> **Generative Camera Dolly: Extreme Monocular Dynamic Novel View Synthesis**
> Basile Van Hoorick, Rundi Wu, Ege Ozguroglu, Kyle Sargent, Ruoshi Liu,
> Pavel Tokmakov, Achal Dave, Changxi Zheng, Carl Vondrick.
> ECCV 2024 (Oral). arXiv:2405.14868

* Project page: <https://gcd.cs.columbia.edu>
* Code / dataset generation: <https://github.com/basilevh/gcd>
* Paper: <https://arxiv.org/abs/2405.14868>

```bibtex
@inproceedings{vanhoorick2024gcd,
  title     = {Generative Camera Dolly: Extreme Monocular Dynamic Novel View Synthesis},
  author    = {Van Hoorick, Basile and Wu, Rundi and Ozguroglu, Ege and Sargent, Kyle
               and Liu, Ruoshi and Tokmakov, Pavel and Dave, Achal and Zheng, Changxi
               and Vondrick, Carl},
  booktitle = {European Conference on Computer Vision (ECCV)},
  year      = {2024}
}
```

---

## Notes

* `β^B` being spectrally flat is a first-order approximation of `b_b(λ)`; the
  residual error is bounded at ≈2–4 % of the 8-bit range.
* Single scattering only; medium is constant in time (`--tv` implements linear drift).
* The adapter for real video (MultiCamVideo) lives in `../uw_mcv_synthesis/`.
