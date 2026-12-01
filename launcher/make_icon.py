# -*- coding: utf-8 -*-
"""生成高清多尺寸桌面软件图标 assets/app.ico。"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent.parent / "assets" / "app.ico"
OUT.parent.mkdir(parents=True, exist_ok=True)


def build_icon():
    size = 256
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # 渐变圆角底板（深邃靛蓝 → 青绿智慧光感）
    for y in range(16, size - 16):
        t = (y - 16) / (size - 32)
        r = int(79 * (1 - t) + 15 * t)
        g = int(70 * (1 - t) + 148 * t)
        b = int(229 * (1 - t) + 136 * t)
        draw.line([(16, y), (size - 16, y)], fill=(r, g, b, 255))

    # 圆角蒙版裁切
    mask = Image.new("L", (size, size), 0)
    mdraw = ImageDraw.Draw(mask)
    mdraw.rounded_rectangle((16, 16, size - 16, size - 16), radius=56, fill=255)
    base = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    base.paste(img, (0, 0), mask)

    d = ImageDraw.Draw(base)
    # 绘制代表“漏斗脱水 → 认知核心枢纽”的几何图形
    # 上方宽漏斗入口
    d.polygon([(62, 68), (194, 68), (146, 126), (110, 126)], fill=(255, 255, 255, 235))
    # 中央高密结晶圆核
    d.ellipse((102, 134, 154, 186), fill=(254, 240, 138, 255))
    # 下方落地箭头底座
    d.rounded_rectangle((84, 196, 172, 210), radius=7, fill=(255, 255, 255, 220))

    base.save(
        str(OUT),
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print(f"Icon generated: {OUT}")


if __name__ == "__main__":
    build_icon()
