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
└── types.png                   demo image
└── ladder.png                  demo image
```

---

## Demo

Five water types (top: clean render, bottom: turbidity level L5):

![water types](/types.png)

Turbidity ladder of one scene: `clean → rand → L1 … L5`:

![ladder](/ladder.png)

---

## Model

$$
I_{i,c}(u)=J_{i,c}(u)\,e^{-\beta^{D}_{c}d^{\mathrm{eff}}_i(u)}+A_{c}\Big[1-e^{-\beta^{B}d^{\mathrm{eff}}_i(u)}\Big]
$$

* `β^D_c` — per-channel attenuation from the Jerlov `Kd` table (650/550/450 nm) × level;
* `β^B` — spectrally flat backscatter, `0.5 × mean(β^D)` (keeps the far field equal to `A`);
* `A_c` — veiling light, chroma `∝ exp(−β^D·a_ref)`, magnitude `U(0.30, 0.55)`;
* levels `0.15 / 0.35 / 0.6 / 0.9 / 1.2`.

`β^D ≠ β^B` from Akkaynak & Treibitz (CVPR 2018).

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
