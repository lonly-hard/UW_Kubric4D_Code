# UW_KUBRIC4D —— Kubric 水下数据集合成代码

把**干净的 4D 渲染数据**（Kubric / GCD）合成为**水下 4D 数据**，水体参数全部来自物理查表（Jerlov 1976 / Austin–Petzold 的 `Kd` 表），每一张图都能由 `meta.json` 逐像素复算。

```
uw_kubric_synthesis/
├── README.md                 本文档
├── synth_underwater.py       主生成器：Kubric → UW_KUBRIC4D
├── batch_20scenes.sh         批量示例：20 个场景 × 5 种水体
└── verify_formula.py         按公式复算已存图像（验证 1/255）
```

---

## 一、环境

```bash
python >= 3.8
numpy, Pillow          # 生成器只需这两个，纯 NumPy，不需要 GPU
```

---

## 二、源数据格式

生成器读取 Kubric-GCD 的目录结构：

```
gcd_kubric4d_tiny/
└── scn02700/
    ├── frames_p0_v0/
    │   ├── rgba_00000.png          # 干净辐射 J（sRGB，8 bit）
    │   ├── depth_00000.tiff        # 米制深度，float32
    │   ├── segmentation_00000.png  # 实例分割（可选）
    │   ├── normal_*.png            # 不使用
    │   └── forward_flow_*.png      # 不使用
    ├── frames_p0_v1/ ...
    └── scn02700_p0_v0.json         # camera.R（c2w）、field_of_view
```

**必需的四样东西**：RGB、深度、相机位姿、时间戳。

---

## 三、成像模型

对像素 `u`、视角/帧 `i`、通道 `c ∈ {R,G,B}`：

$$
I_{i,c}(u) = J_{i,c}(u)\,\exp\!\big(-\beta^{D}_{c} d^{\mathrm{eff}}_i(u)\big)
\;+\; A_{c}\Big[1-\exp\!\big(-\beta^{B} d^{\mathrm{eff}}_i(u)\big)\Big]
$$

| 符号 | 含义 | 来源 |
|---|---|---|
| `J` | 干净辐射（线性） | `rgba_*.png` → sRGB→线性 |
| `d^eff` | 归一化光程 | 米制深度 × `meters_per_unit`，再缩放到 `[0, 10]` |
| `β^D_c` | 直达衰减（1/m，逐通道） | Jerlov `Kd`(650/550/450 nm) × 档位 |
| `β^B` | 后向散射（1/m，**谱平坦**） | `beta_b_scale × mean(β^D)` |
| `A_c` | 背景散射光 | 色度 `∝ exp(−β^D·a_ref)` 归一化；幅度 `U(0.30, 0.55)` |
| `ℓ` | 浊度档位 | `0.15 / 0.35 / 0.6 / 0.9 / 1.2` |

### 为什么要两个系数

Akkaynak & Treibitz（CVPR 2018, Eq.20）指出 `β^D ≠ β^B`：直达衰减与物体反射率有关，后向散射无关。
Sea3R 的 Eq.(1)–(3) 只用一个 `β`；我们**保留它的形式与评测协议**，但把散射项拆出来。

### 为什么 `β^B` 取谱平坦

- 真实散射系数的谱变化只有 20–40%，而吸收主导的衰减有 2–4 倍；
- 若 `β^B` 逐通道，三通道饱和速度不同（红先饱和），中远距离会出现**紫灰偏色**；
- 取平坦后，远端颜色对任意距离都严格等于 `A`，残差折算到 8 bit 约 **2–4%**。

### 深度归一化

```
d_eff = clip(d_m / norm_ref_m * 10, 0, 10)        norm_ref_m = 该场景有效深度最大值
far   = d_m >= (1 - far_margin) * d_max          远端 → d_eff = 10，coverage = 0
```

`β` 同步缩放（`β_norm = β_phys · norm_ref_m / 10`），保证 `β_norm · d_eff = β_phys · d_m`，光学厚度不变。

---

## 四、水体类型与参数

`Kd`（m⁻¹），波长 650 / 550 / 450 nm —— Jerlov 1976（Austin–Petzold），经 `jerlov` 包查询（`source="jerlov1976"`）：

| 类型 | R (650) | G (550) | B (450) |
|---|---|---|---|
| I   | 0.360 | 0.063 | 0.019 |
| IA  | 0.370 | 0.067 | 0.026 |
| IB  | 0.375 | 0.072 | 0.036 |
| II  | 0.400 | 0.089 | 0.068 |
| III | 0.445 | 0.120 | 0.135 |
| 1C  | 0.450 | 0.120 | 0.250 |
| 3C  | 0.460 | 0.190 | 0.390 |
| 5C  | 0.540 | 0.300 | 0.560 |
| 7C  | 0.630 | 0.460 | 0.890 |
| 9C  | 0.760 | 0.630 | 1.600 |

不同水体的距离尺度（`--meters_per_unit`），使远平面落在相近的光学厚度上：

| 类型 | m / Kubric 单位 | 实测 `norm_ref_m` |
|---|---|---|
| I / II / 1C | 0.60 | ≈ 32 m |
| 5C | 0.40 | ≈ 21 m |
| 9C | 0.19 | ≈ 10 m |

---

## 五、用法

单场景：

```bash
python synth_underwater.py \
  --root /path/to/gcd_kubric4d_tiny \
  --out  /path/to/UW_KUBRIC4D \
  --scenes scn02700 \
  --types 1C \
  --views 0,2,4,6,8,10,12,14 \
  --frames 0-23 \
  --levels 0.15,0.35,0.6,0.9,1.2 \
  --beta_mode both \
  --beta_b_mode flat --beta_b_scale 0.5 \
  --meters_per_unit 0.6 \
  --a_ref 0 \
  --seed 2026
```

主要参数：

| 参数 | 含义 |
|---|---|
| `--scenes` | 场景名，逗号分隔 |
| `--types` | 每个场景对应的 Jerlov 类型 |
| `--views` / `--frames` | 使用哪些视角 / 帧（`0-23` 表示范围） |
| `--levels` | 浊度档位（乘在 `Kd` 上） |
| `--beta_mode` | `rand`（β×U(0.5,2)）、`ladder`、`both` |
| `--beta_b_mode` | `single`（β^B=β^D，Sea3R 逐字）或 `flat`（本方案） |
| `--beta_b_scale` | `β^B = scale × mean(β^D)`，默认 0.5 |
| `--a_ref` | veiling 参考距离；`0` 表示自适应 `1/mean(β^D)` 截断到 `[0.5, 6]` m |
| `--a_mag` | veiling 幅度范围（RGB 之和），取自真实水下图像实测 |
| `--meters_per_unit` | 源深度的米制比例 |
| `--tv` | β 随时间的线性漂移（0 = 介质恒定） |

批量（20 场景 × 5 种水体 × 8 视角 × 24 帧）：

```bash
bash batch_20scenes.sh
```

---

## 六、输出结构

```
UW_KUBRIC4D/
├── README.md, index.json
└── scn02700/
    ├── images_clean/     192 png   （J）
    ├── images_rand/      192 png   （β × U(0.5,2)）
    ├── images_L1..L5/    192 png   （档位 0.15/0.35/0.6/0.9/1.2）
    ├── depth_cache/      192 npy   （d_eff ∈ [0,10]，float32）
    ├── coverage/         192 npy   （1 = 有几何，0 = 远平面）
    ├── gt_mask/          192 png   （实例分割）
    ├── cams.json                   （逐视角：c2w_first、positions、fov、f_px）
    ├── time.json                   （帧名 → 时间戳 [0,1]）
    └── meta.json                   （复算所需全部参数）
```

`meta.json` 关键字段：

```json
{
  "water": {
    "jerlov_type": "1C",
    "kd_650_550_450_per_m": [0.45, 0.12, 0.25],
    "levels": [0.15, 0.35, 0.6, 0.9, 1.2],
    "beta_used_per_m": {"L1": [], "L5": []},
    "beta_b_mode": "flat", "beta_b_scale": 0.5,
    "b_inf": [0.12, 0.28, 0.31], "a_ref_m": 2.44
  },
  "depth": {"meters_per_unit": 0.6, "norm_ref_m": 32.3, "depth_hi": 10.0}
}
```

命名：`v{视角:02d}_f{帧:03d}`，例如 `v04_f017.png`。

---

## 七、复算验证

```bash
python verify_formula.py --dataset /path/to/UW_KUBRIC4D --levels L1,L3,L5
```

已发布数据集实测：**最大绝对误差 0.0039 = 1/255**，即 8 bit 量化下限，说明没有任何未记录的后处理。

---

## 八、已知局限

1. `β^B` 谱平坦是对 `b_b(λ)` 的一阶近似；
2. 只建模单次散射：无前向散射、焦散、悬浮颗粒；
3. `β^B` 与 `β^D` 通过一个标量绑定，真实水体可独立变化；
4. `A` 为空间均匀假设；
5. **介质在时间上恒定**（`--tv` 只实现了线性漂移）；
6. Kubric 场景为桌面/街道/室内渲染，非真实海床纹理。

---

## 九、参考文献

- Akkaynak & Treibitz, *Color reproduction in underwater scenes*, CVPR 2018.
- Jerlov, *Marine Optics*, 1976；Austin & Petzold, 1986（Kd 表）.
- Sea3R（水下三维重建）——成像模型与评测协议.
- 真实视频（MultiCamVideo）的适配器见 `../uw_mcv_synthesis/`。
