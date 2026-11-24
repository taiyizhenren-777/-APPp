#!/usr/bin/env python3
"""生成 PWA 图标（雷达风格）。"""

import math
import os

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), "app", "web", "icons")


def make(size: int, path: str) -> None:
    scale = 4
    canvas = size * scale
    image = Image.new("RGBA", (canvas, canvas), (4, 8, 10, 255))
    draw = ImageDraw.Draw(image, "RGBA")
    center = canvas / 2
    # 背景光晕
    for radius in range(int(canvas * 0.62), 0, -max(1, canvas // 120)):
        alpha = int(18 * (1 - radius / (canvas * 0.62)))
        draw.ellipse(
            [center - radius, center - radius, center + radius, center + radius],
            fill=(20, 90, 55, alpha),
        )
    # 同心圆
    for ring in range(1, 5):
        r = canvas * 0.08 * ring
        draw.ellipse(
            [center - r, center - r, center + r, center + r],
            outline=(57, 255, 136, 90 if ring < 4 else 130),
            width=max(1, int(canvas * 0.004)),
        )
    # 扫描扇区
    sweep = 52
    for step in range(sweep):
        angle = -90 + step
        alpha = int(90 * (step / sweep) ** 2)
        radius = canvas * 0.36
        points = [
            (center, center),
            (
                center + radius * math.cos(math.radians(angle - 1.2)),
                center + radius * math.sin(math.radians(angle - 1.2)),
            ),
            (
                center + radius * math.cos(math.radians(angle + 1.2)),
                center + radius * math.sin(math.radians(angle + 1.2)),
            ),
        ]
        draw.polygon(points, fill=(57, 255, 136, alpha))
    # 中心与刻度
    draw.ellipse(
        [center - canvas * 0.035, center - canvas * 0.035,
         center + canvas * 0.035, center + canvas * 0.035],
        fill=(180, 255, 214, 255),
    )
    draw.line(
        [(center, center), (center, center - canvas * 0.36)],
        fill=(180, 255, 214, 200),
        width=max(1, int(canvas * 0.005)),
    )
    image = image.resize((size, size), Image.LANCZOS)
    image.save(path)
    print("wrote", path)


def main() -> int:
    os.makedirs(OUT, exist_ok=True)
    make(192, os.path.join(OUT, "icon-192.png"))
    make(512, os.path.join(OUT, "icon-512.png"))
    make(180, os.path.join(OUT, "apple-touch-icon.png"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())