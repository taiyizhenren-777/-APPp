

---

## 9. 风格增强版（按你给的 33 种风格）

### 9.1 我选的风格（6 个）

| 风格 | 用在哪 | 为什么 |
|---|---|---|
| **19 产品展示** | 全片主风格 | 科技产品上线片的基础语言，干净、克制、像发布会 |
| **20 蒙太奇** | 30–35s 快剪 | 卡点、节奏、信息密度 |
| **23 徽标展示** | 35–40s 片尾 | 光球收拢、logo 定格、品牌收尾 |
| **14 科学概念** | 雷达/风场/数据镜头 | 把 144 帧 × 294 层、风切变、PPI 讲成“科学可视化” |
| **13 演示** | 助手/功能镜头 | 像真实产品演示，而不是纯氛围 |
| **5 微型世界** | 10–15s 英雄镜头 | 城市/港口微缩在雷达罩下，一眼记住 |

可选点缀：**6 像素化** 只做 0.3 秒转场，不要整段用。

### 9.2 没选的风格（以及原因）

- 动漫 / 美漫 / 涂鸦 / 毛绒 / 像素冒险 / 故事书 / 折纸 / 生日气球 / 派对邀请函 / 可食用城市：和“专业气象工具”气质冲突，会像儿童内容。
- 黑白电影 / 80 年代 MV：复古调性和现代雷达科技不一致，除非整片走复古路线。
- 360 度全景照：容易畸变，UI 和图表会歪。
- 人物解读 / 职业日 / 走进历史 / 月亮 / 周年纪念：叙事不对，你没有人物故事。
- 小清新独立风：太轻，压不住数据密度。
- 立体贺卡 / 变身表情包 / 搞怪 vlog：可以做彩蛋，不适合上线片。

### 9.3 风格使用规则

1. **每个镜头最多 2 个风格**，主风格固定为 19。
2. 风格名写在提示词最前面，模型更容易识别。
3. 5 微型世界、6 像素化、10 电子游戏这类强风格，只做 3–5 秒，不要连续。
4. 真实 UI 录屏不要加风格，最多做一次“19 产品展示”的轻微调色。
5. 如果工具只能单选风格，按 9.5 的“主风格”一列选。

### 9.4 风格增强版主提示词（中文，直接粘）

```text
一条 40 秒科技产品上线片，风格组合：以「19 产品展示」为主，
「20 蒙太奇」做节奏，「23 徽标展示」收尾，数据镜头用「14 科学概念」，
功能镜头用「13 演示」，中段一个英雄镜头用「5 微型世界」。
近黑背景（#04070A），磷光绿（#39FF88）与青色（#22D3EE）为唯一光源。
开场：黑暗中一圈细雷达环扩散，扫描扇区旋转，粒子聚成发光球体。
特写：深色玻璃面板上，风羽、等值线、极坐标扫描依次亮起，数据流沿表面流动。
中段：城市与港口像微缩模型一样罩在透明雷达罩下，绿色扫描线掠过。
夜晚港口，风线掠过，警报脉冲闪烁。
AI 光球把数据丝带送进图表，图表逐个亮起。
手机在城市虚化背景中亮起同一套界面。
快节奏卡点蒙太奇：节点连线、三维地图风场、组件网格。
结尾：光球收拢，雷达环锁定，光晕爆发后归于干净黑色片尾。
电影感、高对比、体积雾、变形宽银幕光晕、浅景深、24 帧、细腻颗粒、
高级科技广告质感。
不要可读文字、不要 logo、不要水印、不要人脸、不要卡通。
```

### 9.5 八段分镜（风格 + 提示词）

| # | 时间 | 主风格 | 可叠加 | 画面 |
|---|---|---|---|---|
| 1 | 0–5s | 14 科学概念 | 19 产品展示 | 雷达环 + 粒子光球 |
| 2 | 5–10s | 19 产品展示 | 14 科学概念 | 玻璃面板上的风羽/等值线 |
| 3 | 10–15s | 5 微型世界 | 14 科学概念 | 雷达罩下的微缩城市/港口 |
| 4 | 15–20s | 19 产品展示 | — | 夜晚港口 + 风线 + 警报 |
| 5 | 20–25s | 13 演示 | 14 科学概念 | AI 光球把数据送进图表 |
| 6 | 25–30s | 19 产品展示 | — | 手持手机，屏幕发绿光 |
| 7 | 30–35s | 20 蒙太奇 | 6 像素化（0.3s 转场） | 节点/地图/组件快切 |
| 8 | 35–40s | 23 徽标展示 | — | 光球收拢、logo 定格 |

**Shot 1（14 科学概念 + 19 产品展示）**
```
Style: 14 科学概念 + 19 产品展示.
Cinematic macro shot in near-black void. A thin phosphor-green radar ring
expands, a radar sweep rotates, fine particles converge into a glowing orb.
Volumetric haze, anamorphic flare, slow push-in, 24fps, film grain,
scientific visualization aesthetic, no text, no logo.
```

**Shot 2（19 产品展示 + 14 科学概念）**
```
Style: 19 产品展示 + 14 科学概念.
Extreme close-up of a dark glass panel. Wind barbs, contour lines and
streamlines ignite in phosphor green and cyan, data particles flowing across
the surface. Shallow depth of field, slow lateral dolly, premium product
showcase, no readable text.
```

**Shot 3（5 微型世界 + 14 科学概念）**
```
Style: 5 微型世界 + 14 科学概念.
A miniature coastal city and container port enclosed under a transparent glass
radar dome; a green scan line sweeps across the tiny buildings, wind streamlines
curve over the water, tiny alert lights pulse. Tilt-shift macro photography,
shallow depth of field, dark studio, cinematic, no text, no people.
```

**Shot 4（19 产品展示）**
```
Style: 19 产品展示.
Night harbor silhouette, container cranes and ships, wind streaks crossing the
frame, pulsing red alert glows on a dark map grid. High contrast, cyan rim
light, slow aerial drift, premium product film, no people, no text.
```

**Shot 5（13 演示 + 14 科学概念）**
```
Style: 13 演示 + 14 科学概念.
A glowing AI orb floats in darkness, ribbons of light flow from it into
floating charts; each chart lights up as data arrives. Camera orbits slowly,
particles, volumetric glow, product demo aesthetic, no readable text.
```

**Shot 6（19 产品展示）**
```
Style: 19 产品展示.
A hand holds a smartphone in a city at night, bokeh lights behind. The phone
screen glows phosphor green with an abstract dashboard; bottom navigation
dots shimmer. Shallow depth of field, slow handheld push-in, no readable text.
```

**Shot 7（20 蒙太奇 + 6 像素化 0.3s）**
```
Style: 20 蒙太奇.
Rapid beat-synced montage: glowing workflow nodes connecting, a 3D globe with
wind streams, a grid of component cards, radar scans. Hard cuts, flash frames,
speed ramps, green and cyan palette, no text.
```

**Shot 8（23 徽标展示）**
```
Style: 23 徽标展示.
The glowing orb contracts, radar rings lock around it, a soft light bloom,
then the frame settles into pure black. Slow pull-back, elegant logo reveal,
cinematic, no text, no logo graphic, leave space for the final title.
```

### 9.6 统一后缀（每段都加）

```
cinematic tech product film, near-black background, phosphor green and cyan
accents, volumetric haze, glass and metal, macro detail, shallow depth of
field, anamorphic lens flare, fine film grain, 24fps, high contrast,
premium commercial, no readable text, no watermark, no cartoon.
```
