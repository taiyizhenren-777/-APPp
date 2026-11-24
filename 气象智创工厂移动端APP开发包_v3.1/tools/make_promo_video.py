#!/usr/bin/env python3
"""气象工作台 40 秒上线片：程序化渲染 + 合成配乐。

输出：
  promo/气象工作台上线片_40s.mp4
  promo/soundtrack.wav
"""

from __future__ import annotations

import math
import os
import random
import subprocess
import sys
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1920, 1080
FPS = 30
DURATION = 40.0
FRAMES = int(FPS * DURATION)

BG = (4, 7, 10)
GREEN = (57, 255, 136)
CYAN = (34, 211, 238)
AMBER = (255, 176, 32)
RED = (255, 92, 92)
WHITE = (228, 244, 236)
MUTED = (111, 138, 146)

FONT_BOLD = r"C:\Windows\Fonts\msyhbd.ttc"
FONT_REG = r"C:\Windows\Fonts\msyh.ttc"
FONT_MONO = r"C:\Windows\Fonts\consola.ttf"

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(os.path.dirname(HERE), "promo")

TITLES = [
    (0.0, 4.0, "气象工作台", "METEOROLOGICAL WORKSTATION"),
    (5.0, 9.0, "把天气，变成工作台", "TURN WEATHER INTO A WORKSPACE"),
    (10.0, 14.0, "144 帧 · 294 层 · 一块屏", "144 FRAMES · 294 LAYERS · ONE SCREEN"),
    (15.0, 19.0, "低空与港口，一屏值守", "LOW-ALTITUDE & PORT, ONE DASHBOARD"),
    (20.0, 24.0, "一句话，把数据拉进来", "PULL LIVE DATA WITH ONE SENTENCE"),
    (25.0, 29.0, "装进口袋", "IN YOUR POCKET"),
    (30.0, 34.0, "组件 · 工作流 · 生成", "COMPONENTS · WORKFLOW · GENERATE"),
]


# ---------------------------------------------------------------------------
# 基础画面
# ---------------------------------------------------------------------------

def build_background() -> Image.Image:
    y = np.linspace(0, 1, H, dtype=np.float32)[:, None]
    x = np.linspace(0, 1, W, dtype=np.float32)[None, :]

    # 中央上方微光
    glow = np.exp(-(((x - 0.5) / 0.42) ** 2 + ((y - 0.22) / 0.34) ** 2) * 2.2)
    green_glow = np.exp(-(((x - 0.78) / 0.30) ** 2 + ((y - 0.85) / 0.30) ** 2) * 2.6)

    base = np.zeros((H, W, 3), dtype=np.float32)
    base[:, :, 0] = BG[0] + glow * 12 + green_glow * 3
    base[:, :, 1] = BG[1] + glow * 52 + green_glow * 22
    base[:, :, 2] = BG[2] + glow * 38 + green_glow * 20

    # 地平线辉光
    horizon = np.exp(-((y - 0.62) / 0.16) ** 2) * (0.4 + 0.6 * np.exp(-((x - 0.5) / 0.7) ** 2))
    base[:, :, 1] += horizon * 14
    base[:, :, 2] += horizon * 12

    # 细网格
    grid = np.zeros((H, W), dtype=np.float32)
    grid[:, ::60] = 1
    grid[::60, :] = 1
    base += grid[:, :, None] * np.array([4, 16, 13], dtype=np.float32)

    # 暗角
    cx, cy = 0.5, 0.5
    vignette = 1 - 0.75 * (((x - cx) ** 2 + (y - cy) ** 2) ** 0.5 / 0.72) ** 1.7
    vignette = np.clip(vignette, 0.15, 1.0)
    base *= vignette[:, :, None]

    return Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), "RGB")


BACKGROUND = build_background()

# 预生成几张噪点层，循环叠加，制造胶片颗粒
NOISE_LAYERS = []
for _ in range(6):
    arr = np.random.normal(0, 1, (H // 3, W // 3)).astype(np.float32)
    img = Image.fromarray(np.clip(128 + arr * 22, 0, 255).astype(np.uint8), "L")
    NOISE_LAYERS.append(img.resize((W, H), Image.BILINEAR))


FONT_CACHE: dict = {}


def font(path: str, size: int) -> ImageFont.FreeTypeFont:
    key = (path, size)
    if key not in FONT_CACHE:
        FONT_CACHE[key] = ImageFont.truetype(path, size, index=0)
    return FONT_CACHE[key]


def ease(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def ease_io(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def lerp(a, b, t):
    return a + (b - a) * t


def mix(c1, c2, t):
    t = max(0.0, min(1.0, t))
    return tuple(int(round(lerp(c1[i], c2[i], t))) for i in range(3))


def with_alpha(color, alpha):
    a = int(max(0, min(255, alpha * 255)))
    return (color[0], color[1], color[2], a)


# ---------------------------------------------------------------------------
# 镜头
# ---------------------------------------------------------------------------

def shot_radar(d: ImageDraw.ImageDraw, t: float, overlay: Image.Image) -> None:
    """0-5s：雷达环 + 扫描 + 粒子聚成光球。"""
    cx, cy = W / 2, H / 2 - 20
    p = ease(t / 5.0)

    for i in range(5):
        ring_t = (t * 0.55 + i * 0.2) % 1.0
        r = 90 + ring_t * 620
        alpha = (1 - ring_t) ** 2 * 0.55
        d.ellipse([cx - r, cy - r, cx + r, cy + r],
                  outline=with_alpha(GREEN, alpha), width=2)

    # 扫描扇区
    sweep = t * 1.55
    for k in range(46):
        a0 = sweep - k * 0.012
        alpha = (1 - k / 46) ** 2 * 0.5
        r2 = 660
        d.line(
            [(cx, cy),
             (cx + math.cos(a0) * r2, cy + math.sin(a0) * r2)],
            fill=with_alpha(GREEN, alpha), width=3 if k < 4 else 1,
        )

    # 同心刻度
    for r in (150, 280, 410, 540):
        d.ellipse([cx - r, cy - r, cx + r, cy + r],
                  outline=with_alpha(GREEN, 0.12), width=1)

    # 粒子汇聚
    rng = random.Random(7)
    for i in range(260):
        seed = rng.random()
        angle = seed * math.tau
        start_r = 760 + (i % 17) * 22
        orbit = seed * 3.1
        rr = start_r * (1 - p * 0.86) + math.sin(t * 2 + orbit) * 18
        px = cx + math.cos(angle + orbit + t * 0.5) * rr
        py = cy + math.sin(angle + orbit + t * 0.5) * rr * 0.92
        alpha = 0.18 + 0.55 * p
        size = 1 + (i % 3)
        d.ellipse([px - size, py - size, px + size, py + size],
                  fill=with_alpha(mix(CYAN, GREEN, seed), alpha))

    # 核心光球
    core_r = 26 + 16 * p
    for k in range(9, 0, -1):
        rr = core_r * k * 0.55
        d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr],
                  fill=with_alpha(GREEN, 0.05 * (1 - k / 10)))

    d.ellipse([cx - core_r, cy - core_r, cx + core_r, cy + core_r],
              fill=with_alpha((214, 255, 232), 0.95))
    d.line([(cx, cy), (cx, cy - 620)], fill=with_alpha(GREEN, 0.28), width=1)


def shot_panel(d: ImageDraw.ImageDraw, t: float, overlay: Image.Image) -> None:
    """5-10s：深色玻璃面板，风羽与等值线亮起。"""
    p = ease_io(t / 2.2)
    px0, py0, px1, py1 = 250, 210, W - 250, H - 230

    d.rounded_rectangle([px0, py0, px1, py1], radius=14,
                        fill=(8, 17, 22, 235), outline=with_alpha(GREEN, 0.35), width=2)
    d.rounded_rectangle([px0, py0, px1, py0 + 46], radius=14,
                        fill=(11, 23, 32, 255), outline=with_alpha(GREEN, 0.18), width=1)
    for i, c in enumerate(((255, 96, 96), (255, 190, 70), (57, 255, 136))):
        d.ellipse([px0 + 20 + i * 20, py0 + 17, px0 + 32 + i * 20, py0 + 29],
                  fill=with_alpha(c, 0.75))

    # 等值线
    rng = random.Random(3)
    for i in range(13):
        base_y = py0 + 90 + i * 46
        amp = 26 + rng.random() * 30
        phase = rng.random() * math.tau
        alpha = 0.10 + 0.16 * p
        points = []
        for x in range(px0 + 26, px1 - 20, 8):
            k = (x - px0) / (px1 - px0)
            y = base_y + math.sin(k * 6.2 + phase + t * 0.9) * amp * (0.4 + 0.6 * p)
            points.append((x, y))
        if len(points) > 1:
            d.line(points, fill=with_alpha(mix(CYAN, GREEN, i / 13), alpha), width=2)

    # 风羽
    for gx in range(px0 + 70, px1 - 40, 74):
        for gy in range(py0 + 100, py1 - 40, 62):
            k = (gx - px0) / (px1 - px0)
            speed = 4 + 9 * (0.5 + 0.5 * math.sin(gx * 0.008 + gy * 0.011 + t * 1.4))
            angle = math.radians(250 + 40 * math.sin(gy * 0.01 + t * 0.7))
            ux, uy = math.cos(angle), math.sin(angle)
            if k > p + 0.05:
                continue
            x1, y1 = gx - ux * 18, gy - uy * 18
            x2, y2 = gx + ux * 18, gy + uy * 18
            d.line([(x1, y1), (x2, y2)], fill=with_alpha(WHITE, 0.42), width=1)
            feathers = int(2 + speed // 3)
            for f in range(feathers):
                bx = x2 - ux * f * 4.5
                by = y2 - uy * f * 4.5
                d.line([(bx, by), (bx - uy * 7 - ux * 3, by + ux * 7 - uy * 3)],
                       fill=with_alpha(mix(GREEN, CYAN, f / 5), 0.55), width=1)

    # 底部数据流
    for i in range(64):
        phase = (t * 0.55 + i / 64) % 1.0
        x = px0 + phase * (px1 - px0)
        y = py1 - 26 - (i % 4) * 6
        d.ellipse([x - 2, y - 2, x + 2, y + 2],
                  fill=with_alpha(GREEN, 0.5 * math.sin(phase * math.pi)))


def shot_miniature(d: ImageDraw.ImageDraw, t: float, overlay: Image.Image) -> None:
    """10-15s：雷达罩下的微缩城市与港口。"""
    horizon = H * 0.66
    cx = W / 2

    # 雷达罩
    dome_r = 560
    for k in range(3):
        r = dome_r - k * 90
        d.arc([cx - r, horizon - r, cx + r, horizon + r], 180, 360,
              fill=with_alpha(GREEN, 0.16 - k * 0.04), width=2)
    for a in range(180, 361, 15):
        rad = math.radians(a)
        x2 = cx + math.cos(rad) * dome_r
        y2 = horizon + math.sin(rad) * dome_r
        d.line([(cx, horizon), (x2, y2)], fill=with_alpha(GREEN, 0.05), width=1)

    # 扫描线
    sweep = (t * 0.5) % 1.0
    sx = cx - dome_r + sweep * dome_r * 2
    d.line([(sx, horizon - 30), (sx, horizon - 330)],
           fill=with_alpha(GREEN, 0.35), width=2)

    # 城市剪影
    rng = random.Random(11)
    x = 180
    while x < W - 180:
        bw = rng.randint(26, 62)
        bh = rng.randint(50, 190)
        d.rectangle([x, horizon - bh, x + bw, horizon],
                    fill=(6, 12, 16), outline=with_alpha(GREEN, 0.18), width=1)
        for wy in range(int(horizon - bh + 12), int(horizon - 8), 16):
            for wx in range(x + 7, x + bw - 6, 14):
                if rng.random() < 0.35:
                    a = 0.12 + 0.5 * sweep
                    d.rectangle([wx, wy, wx + 4, wy + 6],
                                fill=with_alpha((255, 226, 170), a))
        x += bw + rng.randint(6, 16)

    # 港口岸桥
    for i, bx in enumerate((W * 0.16, W * 0.30, W * 0.84)):
        top = horizon - 210 - i * 14
        d.line([(bx, horizon), (bx, top)], fill=with_alpha(CYAN, 0.45), width=3)
        d.line([(bx + 120, horizon), (bx + 120, top)], fill=with_alpha(CYAN, 0.45), width=3)
        d.line([(bx - 20, top), (bx + 150, top)], fill=with_alpha(CYAN, 0.5), width=3)
        d.line([(bx + 60, top), (bx + 60, top + 34)], fill=with_alpha(CYAN, 0.35), width=2)
        if int(t * 1.6 + i) % 3 == 0:
            d.ellipse([bx + 112, top - 16, bx + 128, top],
                      fill=with_alpha(RED, 0.55))

    # 地面网格
    for i in range(14):
        y = horizon + 8 + i * i * 2.4
        if y > H:
            break
        d.line([(0, y), (W, y)], fill=with_alpha(GREEN, 0.07), width=1)
    for i in range(21):
        x2 = cx + (i - 10) * 120
        d.line([(x2, horizon), (cx + (i - 10) * 460, H)],
               fill=with_alpha(GREEN, 0.06), width=1)

    # 风线
    for i in range(16):
        yy = horizon - 260 + (i * 37 + int(t * 90)) % 300
        x0 = (i * 251 + int(t * 320)) % (W + 400) - 200
        d.line([(x0, yy), (x0 + 90, yy - 8)],
               fill=with_alpha(mix(GREEN, CYAN, i / 16), 0.35), width=2)


def shot_harbor(d: ImageDraw.ImageDraw, t: float, overlay: Image.Image) -> None:
    """15-20s：夜晚港口、风线、红色警报脉冲。"""
    horizon = H * 0.72

    for i in range(22):
        y = 60 + i * 24
        d.line([(0, y), (W, y)], fill=with_alpha(CYAN, 0.03), width=1)

    # 远处水面
    d.rectangle([0, horizon, W, H], fill=(5, 11, 14, 255))
    for i in range(40):
        wy = horizon + 10 + i * 9
        off = math.sin(t * 1.2 + i * 0.6) * 40
        d.line([(0 + off, wy), (W + off, wy)], fill=with_alpha(GREEN, 0.05), width=1)

    # 货轮与集装箱堆场
    rng = random.Random(23)
    d.rectangle([W * 0.40, horizon - 70, W * 0.78, horizon], fill=(7, 13, 18, 255),
                outline=with_alpha(CYAN, 0.2), width=1)
    for i in range(16):
        bx = W * 0.41 + i * 44
        bh = rng.randint(16, 30)
        d.rectangle([bx, horizon - 70 - bh, bx + 38, horizon - 70],
                    fill=(9, 16, 21), outline=with_alpha(GREEN, 0.12), width=1)

    # 岸桥
    for i, bx in enumerate((W * 0.12, W * 0.26, W * 0.83, W * 0.93)):
        top = horizon - 300 + i * 10
        for dx in (0, 150):
            d.line([(bx + dx, horizon), (bx + dx, top)],
                   fill=with_alpha(CYAN, 0.5), width=4)
        d.line([(bx - 26, top), (bx + 180, top)], fill=with_alpha(CYAN, 0.55), width=4)
        d.line([(bx + 70, top), (bx + 70, top + 60)], fill=with_alpha(CYAN, 0.3), width=2)
        pulse = 0.5 + 0.5 * math.sin(t * 5 + i)
        if pulse > 0.55:
            for k in range(3):
                r = 10 + k * 12
                d.ellipse([bx + 150 - r, top - r, bx + 150 + r, top + r],
                          fill=with_alpha(RED, 0.22 * (1 - k / 3) * pulse))

    # 风线
    for i in range(26):
        yy = 80 + (i * 53 + int(t * 260)) % (horizon - 120)
        x0 = (i * 179 + int(t * 620)) % (W + 500) - 300
        length = 120 + (i % 5) * 40
        d.line([(x0, yy), (x0 + length, yy - 10)],
               fill=with_alpha(mix(CYAN, GREEN, i / 26), 0.3), width=2)

    # 警报栅格
    grid_x0, grid_y0, grid_x1, grid_y1 = W * 0.60, 110, W * 0.90, 330
    d.rounded_rectangle([grid_x0, grid_y0, grid_x1, grid_y1], radius=8,
                        fill=(8, 15, 20, 210), outline=with_alpha(RED, 0.3), width=1)
    for i in range(6):
        for j in range(4):
            x = grid_x0 + 18 + i * 82
            y = grid_y0 + 18 + j * 52
            hot = (i + j + int(t * 3)) % 5 == 0
            d.rectangle([x, y, x + 52, y + 28],
                        fill=with_alpha(RED if hot else GREEN, 0.35 if hot else 0.1),
                        outline=with_alpha(RED, 0.35) if hot else None, width=1)


def shot_ai(d: ImageDraw.ImageDraw, t: float, overlay: Image.Image) -> None:
    """20-25s：AI 光球把数据送进图表。"""
    cx, cy = W * 0.30, H * 0.52

    for k in range(10, 0, -1):
        r = 30 + k * 13 + math.sin(t * 3 + k) * 4
        d.ellipse([cx - r, cy - r, cx + r, cy + r],
                  fill=with_alpha(GREEN, 0.035))

    d.ellipse([cx - 30, cy - 30, cx + 30, cy + 30], fill=with_alpha((220, 255, 236), 0.95))
    for k in range(3):
        a = t * 2 + k * math.tau / 3
        d.ellipse([cx + math.cos(a) * 54 - 5, cy + math.sin(a) * 54 - 5,
                   cx + math.cos(a) * 54 + 5, cy + math.sin(a) * 54 + 5],
                  fill=with_alpha(CYAN, 0.6))

    charts = [
        (W * 0.58, H * 0.20, 560, 220, 0.4),
        (W * 0.58, H * 0.47, 560, 200, 1.2),
        (W * 0.58, H * 0.72, 560, 190, 2.0),
    ]
    for idx, (bx, by, bw, bh, delay) in enumerate(charts):
        lit = max(0.0, min(1.0, (t - delay) / 0.8))
        d.rounded_rectangle([bx, by, bx + bw, by + bh], radius=8,
                            fill=(8, 17, 22, 210),
                            outline=with_alpha(GREEN, 0.12 + 0.4 * lit), width=1)
        if lit > 0.05:
            steps = 46
            pts = []
            for s in range(steps):
                if s / steps > lit:
                    break
                px = bx + 16 + (s / steps) * (bw - 32)
                py = by + bh - 22 - (math.sin(s * 0.42 + idx) * 0.5 + 0.5) * (bh - 60)
                pts.append((px, py))
            if len(pts) > 1:
                d.line(pts, fill=with_alpha(GREEN, 0.9), width=3)
            for k in range(3):
                gy = by + 20 + k * (bh - 40) / 3
                d.line([(bx + 12, gy), (bx + bw - 12, gy)],
                       fill=with_alpha(GREEN, 0.07 * lit), width=1)

        # 光带
        prog = max(0.0, min(1.0, (t - delay + 0.7) / 0.9))
        if 0.02 < prog < 1.0:
            steps = 26
            pts = []
            for s in range(steps):
                k = s / (steps - 1) * prog
                px = lerp(cx, bx + 10, k)
                py = lerp(cy, by + bh / 2, k) + math.sin(k * math.pi * 2 + t * 3) * 40 * (1 - k)
                pts.append((px, py))
            if len(pts) > 1:
                d.line(pts, fill=with_alpha(mix(GREEN, CYAN, idx / 3), 0.75), width=3)


def shot_phone(d: ImageDraw.ImageDraw, t: float, overlay: Image.Image) -> None:
    """25-30s：手持手机，屏幕发绿光，城市虚化。"""
    rng = random.Random(31)
    for i in range(46):
        bx = rng.randint(0, W)
        by = rng.randint(120, H - 80)
        br = rng.randint(6, 26)
        c = mix(AMBER, CYAN, rng.random()) if i % 3 else GREEN
        d.ellipse([bx - br, by - br, bx + br, by + br], fill=with_alpha(c, 0.10))

    px, py, pw, ph = W * 0.5 - 175, 150, 350, 720
    d.rounded_rectangle([px - 22, py - 22, px + pw + 22, py + ph + 22], radius=52,
                        fill=(9, 15, 19, 255), outline=with_alpha(GREEN, 0.25), width=2)
    d.rounded_rectangle([px, py, px + pw, py + ph], radius=38, fill=(6, 14, 18, 255))

    # 屏幕内容
    d.rounded_rectangle([px + 18, py + 44, px + pw - 18, py + 132], radius=10,
                        fill=(9, 22, 27, 255), outline=with_alpha(GREEN, 0.35), width=1)
    for k in range(3):
        v = 0.4 + 0.6 * abs(math.sin(t * 1.6 + k * 1.2))
        d.rounded_rectangle([px + 34 + k * 100, py + 74 - 26 * v,
                             px + 66 + k * 100, py + 112],
                            radius=4, fill=with_alpha(GREEN, 0.45 * v))
    for i in range(7):
        gy = py + 170 + i * 62
        d.line([(px + 24, gy), (px + pw - 24, gy)], fill=with_alpha(GREEN, 0.1), width=1)
        pts = [(px + 24 + s * 12,
                gy - 10 - (math.sin(s * 0.5 + i + t * 1.2) * 0.5 + 0.5) * 26)
               for s in range(int((pw - 48) / 12))]
        if len(pts) > 1:
            d.line(pts, fill=with_alpha(mix(GREEN, CYAN, i / 7), 0.7), width=2)

    for i in range(5):
        bx = px + 34 + i * ((pw - 68) / 5)
        on = i == int(t * 1.4) % 5
        d.ellipse([bx, py + ph - 54, bx + 14, py + ph - 40],
                  fill=with_alpha(GREEN if on else MUTED, 0.9 if on else 0.35))

    # 屏幕辉光
    glow = Image.new("RGBA", (int(pw + 240), int(ph + 240)), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.rounded_rectangle([60, 60, 60 + pw + 120, 60 + ph + 120], radius=60,
                         fill=with_alpha(GREEN, 0.10))
    glow = glow.filter(ImageFilter.GaussianBlur(46))
    overlay.alpha_composite(glow, (int(px - 120), int(py - 120)))


def shot_montage(d: ImageDraw.ImageDraw, t: float, overlay: Image.Image, cut: int, ct: float,
                 flash: float) -> None:
    """30-35s：快剪。"""
    if cut == 0:
        cx, cy = W / 2, H / 2
        nodes = [(cx - 380, cy - 60), (cx - 120, cy - 170), (cx - 120, cy + 70),
                 (cx + 150, cy - 60), (cx + 150, cy + 150), (cx + 420, cy + 30)]
        edges = [(0, 1), (0, 2), (1, 3), (2, 4), (3, 5), (4, 5), (2, 3)]
        reveal = ease(ct / 0.9)
        for i, j in edges:
            if reveal < (i + j) / 9:
                continue
            d.line([nodes[i], nodes[j]], fill=with_alpha(GREEN, 0.55), width=3)
        for k, (nx, ny) in enumerate(nodes):
            if reveal < k / 7:
                continue
            r = 20 + 4 * math.sin(t * 6 + k)
            d.ellipse([nx - r, ny - r, nx + r, ny + r],
                      fill=with_alpha(GREEN, 0.12), outline=with_alpha(GREEN, 0.9), width=2)
            d.ellipse([nx - 6, ny - 6, nx + 6, ny + 6], fill=with_alpha(WHITE, 0.9))
    elif cut == 1:
        cx, cy = W / 2, H / 2
        r = 300
        d.ellipse([cx - r, cy - r, cx + r, cy + r],
                  outline=with_alpha(CYAN, 0.3), width=2)
        for i in range(18):
            lat = -1 + 2 * (i / 17)
            ry = r * math.sqrt(max(0.0, 1 - lat * lat))
            d.arc([cx - r, cy - ry * 0.55, cx + r, cy + ry * 0.55],
                  0, 360, fill=with_alpha(CYAN, 0.14), width=1)
        for i in range(60):
            a = i / 60 * math.tau + t * 0.5
            rr = 120 + 170 * (0.5 + 0.5 * math.sin(i * 1.7))
            x0 = cx + math.cos(a) * rr * 0.4
            y0 = cy + math.sin(i * 0.9) * rr * 0.35
            x1 = x0 + 90 + 40 * math.sin(i)
            d.line([(x0, y0), (x1, y0 + 16 * math.cos(a))],
                   fill=with_alpha(mix(GREEN, CYAN, i / 60), 0.45), width=2)
    else:
        cards = 12
        for i in range(cards):
            col = i % 4
            row = i // 4
            bx = W * 0.18 + col * 200
            by = H * 0.22 + row * 200
            appear = ease((ct - i * 0.045) / 0.35)
            if appear <= 0:
                continue
            bw = 168 * appear
            d.rounded_rectangle([bx, by, bx + bw, by + 150 * appear], radius=8,
                                fill=(9, 18, 23, 220),
                                outline=with_alpha(GREEN if i % 3 else CYAN, 0.5), width=1)
            if appear > 0.5:
                for k in range(4):
                    yy = by + 26 + k * 28
                    d.line([(bx + 16, yy), (bx + 16 + 120 * (0.3 + 0.7 * ((i + k) % 5) / 5), yy)],
                           fill=with_alpha(GREEN, 0.3), width=3)

    if flash > 0.01:
        d.rectangle([0, 0, W, H], fill=with_alpha(WHITE, flash * 0.35))


def shot_endcard(d: ImageDraw.ImageDraw, t: float, overlay: Image.Image) -> None:
    """35-40s：光球收拢，雷达环锁定，片尾。"""
    cx, cy = W / 2, H / 2 - 60

    contract = ease(min(1.0, t / 1.2))
    r_core = lerp(420, 54, contract)

    for k in range(3):
        rr = r_core * (1.6 + k * 0.55)
        d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr],
                  outline=with_alpha(GREEN, 0.35 * (1 - k / 3) * contract), width=2)

    if t > 1.1:
        lock = ease((t - 1.1) / 0.5)
        for k in range(3):
            rr = 120 + k * 34
            d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr],
                      outline=with_alpha(GREEN, 0.5 * lock), width=2)
        d.line([(cx - 150, cy), (cx - 120, cy)], fill=with_alpha(WHITE, 0.8 * lock), width=2)
        d.line([(cx + 120, cy), (cx + 150, cy)], fill=with_alpha(WHITE, 0.8 * lock), width=2)

    bloom = max(0.0, math.sin(min(1.0, t / 2.0) * math.pi)) * 0.8
    for k in range(8, 0, -1):
        rr = 40 + k * 26
        d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr],
                  fill=with_alpha(GREEN, 0.05 * (1 - k / 9) * (0.4 + bloom)))

    d.ellipse([cx - 40, cy - 40, cx + 40, cy + 40], fill=with_alpha((220, 255, 236), 0.95))
    d.ellipse([cx - 18, cy - 18, cx + 18, cy + 18], fill=with_alpha(GREEN, 0.9))


# ---------------------------------------------------------------------------
# 标题
# ---------------------------------------------------------------------------

def draw_title(base: Image.Image, text: str, sub: str, progress: float, end_card: bool = False) -> None:
    if progress <= 0:
        return
    d = ImageDraw.Draw(base, "RGBA")
    if end_card:
        y = H / 2 + 90
        size, subsize = 88, 26
    else:
        y = H - 210
        size, subsize = 62, 20

    alpha = int(255 * min(1.0, progress * 1.8))
    rise = int((1 - ease(min(1.0, progress * 1.6))) * 26)

    bf = font(FONT_BOLD, size)
    sf = font(FONT_MONO, subsize)

    tw = d.textlength(text, font=bf)
    x = (W - tw) / 2
    d.text((x, y + rise), text, font=bf,
           fill=(232, 247, 240, alpha))

    # 关键词绿色下划线
    d.line([(x, y + size + 18 + rise), (x + tw, y + size + 18 + rise)],
           fill=with_alpha(GREEN, min(255, alpha) / 255 * 0.85), width=3)

    sw = d.textlength(sub, font=sf)
    d.text(((W - sw) / 2, y + size + 40 + rise), sub, font=sf,
           fill=(111, 138, 146, int(alpha * 0.9)))


# ---------------------------------------------------------------------------
# 音频
# ---------------------------------------------------------------------------

def synth_audio(path: str) -> None:
    sr = 44100
    n = int(sr * DURATION)
    t = np.arange(n) / sr
    mixdown = np.zeros(n, dtype=np.float32)

    def add(sig, start, gain=1.0):
        i0 = int(start * sr)
        i1 = min(n, i0 + len(sig))
        if i1 > i0:
            mixdown[i0:i1] += sig[: i1 - i0] * gain

    def env(length, attack=0.01, decay=0.3, curve=3.0):
        e = np.linspace(0, 1, length, dtype=np.float32)
        a = max(1, int(attack * sr))
        d = max(1, int(decay * sr))
        e[:a] = np.linspace(0, 1, a)
        if d < length:
            tail = np.linspace(1, 0, length - d) ** curve
            e[d:] = tail
        else:
            e = e ** curve
        return e.astype(np.float32)

    def tone(freq, dur, kind="sine", detune=0.0):
        k = np.arange(int(dur * sr)) / sr
        ph = 2 * np.pi * freq * k
        if kind == "sine":
            return np.sin(ph).astype(np.float32)
        if kind == "tri":
            return (2 / np.pi * np.arcsin(np.sin(ph))).astype(np.float32)
        if kind == "saw":
            return (2 * ((freq * k) % 1.0) - 1).astype(np.float32)
        if kind == "noise":
            return np.random.normal(0, 0.3, len(k)).astype(np.float32)
        return np.sin(ph).astype(np.float32)

    # 低频 drone
    drone = (tone(55, DURATION, "sine") * 0.5 + tone(82.5, DURATION, "sine") * 0.25
             + tone(110, DURATION, "tri") * 0.12)
    d_env = np.ones(n, dtype=np.float32)
    fade = int(2.5 * sr)
    d_env[:fade] = np.linspace(0, 1, fade) ** 2
    d_env[-int(1.5 * sr):] = np.linspace(1, 0, int(1.5 * sr)) ** 2
    add(drone * d_env, 0, 0.16)

    # 雷达 ping
    ping = tone(1400, 0.5) * env(int(0.5 * sr), 0.005, 0.45, 2.5)
    add(ping, 0.35, 0.18)
    add(ping, 38.6, 0.12)

    # 琶音
    bpm = 110
    beat = 60.0 / bpm
    scale = [110.0, 130.81, 164.81, 196.0, 220.0]
    k = 0
    start = 4.6
    while start < 30.0:
        freq = scale[k % len(scale)]
        note = (tone(freq, 0.45, "tri") * 0.6 + tone(freq * 2, 0.45, "sine") * 0.3)
        note *= env(int(0.45 * sr), 0.005, 0.35, 3.0)
        add(note, start, 0.055)
        start += beat / 2
        k += 1

    # kick
    start = 15.0
    while start < 35.5:
        kk = np.arange(int(0.28 * sr)) / sr
        sweep = np.sin(2 * np.pi * (55 + 90 * np.exp(-kk * 32)) * kk)
        sig = (sweep * np.exp(-kk * 14)).astype(np.float32)
        add(sig, start, 0.32)
        start += beat

    # hats
    start = 30.0
    while start < 35.6:
        hh = tone(0, 0.06, "noise")
        hh *= env(int(0.06 * sr), 0.002, 0.05, 4.0)
        add(hh, start, 0.10)
        start += beat / 2

    # riser
    rl = int(3.6 * sr)
    rt = np.arange(rl) / sr
    riser = np.random.normal(0, 0.25, rl).astype(np.float32)
    riser *= np.linspace(0, 1, rl) ** 2
    riser += np.sin(2 * np.pi * (180 + 900 * (rt / 3.6) ** 2) * rt).astype(np.float32) * 0.2
    add(riser, 34.4, 0.22)

    # impact
    il = int(1.6 * sr)
    it = np.arange(il) / sr
    imp = (np.sin(2 * np.pi * (42 * np.exp(-it * 1.2) + 28) * it)
           * np.exp(-it * 2.6)).astype(np.float32)
    imp += np.random.normal(0, 0.2, il).astype(np.float32) * np.exp(-it * 8)
    add(imp, 38.0, 0.55)

    # 收尾 pad
    tail = (tone(164.81, 1.8, "sine") + tone(246.94, 1.8, "sine") * 0.5) * 0.1
    tail *= env(int(1.8 * sr), 0.05, 1.7, 2.0)
    add(tail, 38.2, 0.5)

    # 母带处理
    peak = float(np.max(np.abs(mixdown)))
    if peak > 0:
        mixdown = mixdown / peak * 0.85
    mixdown = np.tanh(mixdown * 1.25) * 0.92

    data = (np.clip(mixdown, -1, 1) * 32767).astype("<i2")
    with wave.open(path, "wb") as fh:
        fh.setnchannels(1)
        fh.setsampwidth(2)
        fh.setframerate(sr)
        fh.writeframes(data.tobytes())


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------

def render_frames(ffmpeg: str, out_video: str) -> None:
    cmd = [
        ffmpeg, "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{W}x{H}", "-r", str(FPS),
        "-i", "-",
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        out_video,
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    noise_cache = NOISE_LAYERS
    for frame in range(FRAMES):
        t = frame / FPS

        overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(overlay, "RGBA")

        if t < 5:
            shot_radar(d, t, overlay)
        elif t < 10:
            shot_panel(d, t - 5, overlay)
        elif t < 15:
            shot_miniature(d, t - 10, overlay)
        elif t < 20:
            shot_harbor(d, t - 15, overlay)
        elif t < 25:
            shot_ai(d, t - 20, overlay)
        elif t < 30:
            shot_phone(d, t - 25, overlay)
        elif t < 35:
            local = t - 30
            cut = min(2, int(local / (5 / 3)))
            ct = local - cut * (5 / 3)
            flash = max(0.0, 1 - ct / 0.14) if ct < 0.14 else 0.0
            shot_montage(d, t, overlay, cut, ct, flash)
        else:
            shot_endcard(d, t - 35, overlay)

        frame_img = Image.alpha_composite(BACKGROUND.convert("RGBA"), overlay).convert("RGB")

        # 辉光（低分辨率模糊后叠加，兼顾速度与电影感）
        flat = Image.alpha_composite(Image.new("RGBA", (W, H), (0, 0, 0, 255)), overlay)
        small = flat.resize((W // 4, H // 4), Image.BILINEAR).filter(ImageFilter.GaussianBlur(9))
        bloom = np.asarray(small.resize((W, H), Image.BILINEAR), dtype=np.float32)[:, :, :3]
        arr0 = np.asarray(frame_img, dtype=np.float32)
        arr0 = 255.0 - (255.0 - arr0) * (255.0 - bloom * 1.05) / 255.0
        frame_img = Image.fromarray(np.clip(arr0, 0, 255).astype(np.uint8), "RGB")

        # 字幕
        for start, end, text, sub in TITLES:
            if start <= t < end:
                local = t - start
                prog = min(local / 0.5, (end - t) / 0.45, 1.0)
                draw_title(frame_img, text, sub, prog)

        # 片尾卡
        if t >= 35.4:
            local = t - 35.4
            prog = min(local / 0.7, (40 - t) / 0.5, 1.0)
            draw_title(frame_img, "气象工作台 2.0", "METEOROLOGICAL WORKSTATION · LIVE NOW", prog,
                       end_card=True)

        # 提亮曲线（抬阴影，保留高光）
        arr = np.asarray(frame_img, dtype=np.float32) / 255.0
        lum = arr.mean(axis=2, keepdims=True)
        arr = arr * (0.55 + 0.45 * (lum ** 0.75)) + (lum ** 0.70) * 0.10
        arr = np.clip(arr ** 0.86 * 1.26, 0, 1) * 255.0

        # 颗粒
        noise = noise_cache[frame % len(noise_cache)]
        nz = np.asarray(noise, dtype=np.float32)[:, :, None] - 128.0
        arr = np.clip(arr + nz * 0.30, 0, 255).astype(np.uint8)

        # 淡入淡出
        fade = 1.0
        if t < 0.6:
            fade = t / 0.6
        elif t > 39.2:
            fade = max(0.0, (40 - t) / 0.8)
        if fade < 1.0:
            arr = (arr.astype(np.float32) * fade).astype(np.uint8)

        proc.stdin.write(arr.tobytes())

        if frame % 120 == 0:
            print(f"  frame {frame}/{FRAMES}", flush=True)

    proc.stdin.close()
    proc.wait()


def main() -> int:
    os.makedirs(OUT_DIR, exist_ok=True)
    video = os.path.join(OUT_DIR, "_video.mp4")
    audio = os.path.join(OUT_DIR, "soundtrack.wav")
    final = os.path.join(OUT_DIR, "气象工作台上线片_40s.mp4")

    try:
        import imageio_ffmpeg
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        ffmpeg = "ffmpeg"

    print("合成配乐…", flush=True)
    synth_audio(audio)

    print("渲染画面…", flush=True)
    render_frames(ffmpeg, video)

    print("合并音轨…", flush=True)
    subprocess.run([
        ffmpeg, "-y", "-i", video, "-i", audio,
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
        "-shortest", "-movflags", "+faststart", final,
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    os.remove(video)
    size = os.path.getsize(final)
    print(f"完成：{final}  ({size / 1024 / 1024:.1f} MB)", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())