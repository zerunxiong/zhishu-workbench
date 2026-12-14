# -*- coding: utf-8 -*-
"""生成与 Android 端完全一致的高清多尺寸桌面图标 assets/app.ico。

严格复刻 android/app/src/main/res/drawable/ic_launcher_background.xml 与
ic_launcher_foreground.xml（108dp 视口，裁切标准自适应 72dp 可视区 18..90）。
"""
from pathlib import Path
from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent.parent / "assets" / "app.ico"
OUT.parent.mkdir(parents=True, exist_ok=True)


def _lerp(a: int, b: int, t: float) -> int:
    return int(round(a + (b - a) * t))


def render_android_icon(canvas_size: int = 1024) -> Image.Image:
    pad = int(round(canvas_size * (8.0 / 256.0)))
    box = canvas_size - pad * 2
    # Android adaptive icon visible safe frame: 18..90 inside 0..108
    vp_min, vp_span = 18.0, 72.0

    def pt(v: float) -> float:
        return pad + (v - vp_min) / vp_span * box

    def sz(v: float) -> float:
        return v / vp_span * box

    # 1. 背景层：#2563EB -> #7C3AED 对角线性渐变（严格对应 0..108 视口）
    bg = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    px = bg.load()
    c0 = (0x25, 0x63, 0xEB)
    c1 = (0x7C, 0x3A, 0xED)
    for y in range(pad, pad + box):
        vy = vp_min + (y - pad) / box * vp_span
        for x in range(pad, pad + box):
            vx = vp_min + (x - pad) / box * vp_span
            t = max(0.0, min(1.0, (vx + vy) / 216.0))
            px[x, y] = (_lerp(c0[0], c1[0], t), _lerp(c0[1], c1[1], t), _lerp(c0[2], c1[2], t), 255)

    # 2. 前景层：2×2 Bento 矩阵徽标（完全对应 ic_launcher_foreground.xml 坐标）
    d = ImageDraw.Draw(bg)
    r_tile = sz(8.0)

    # 左上：实心钴蓝 #2563EB (21,21)-(52,52)
    d.rounded_rectangle((pt(21), pt(21), pt(52), pt(52)), radius=r_tile, fill=(0x25, 0x63, 0xEB, 255))
    # 右上：实心智识紫 #7C3AED (56,21)-(87,52)
    d.rounded_rectangle((pt(56), pt(21), pt(87), pt(52)), radius=r_tile, fill=(0x7C, 0x3A, 0xED, 255))
    # 左下：浅钴蓝容器 #DBEAFE (21,56)-(52,87)
    d.rounded_rectangle((pt(21), pt(56), pt(52), pt(87)), radius=r_tile, fill=(0xDB, 0xEA, 0xFE, 255))
    # 右下：浅智识紫容器 #EDE9FE (56,56)-(87,87)
    d.rounded_rectangle((pt(56), pt(56), pt(87), pt(87)), radius=r_tile, fill=(0xED, 0xE9, 0xFE, 255))

    # 左下容器内钴蓝圆点：圆心 (36.5, 71.5)，半径 5
    d.ellipse((pt(31.5), pt(66.5), pt(41.5), pt(76.5)), fill=(0x25, 0x63, 0xEB, 255))
    # 右下容器内智识紫圆点：圆心 (71.5, 71.5)，半径 5
    d.ellipse((pt(66.5), pt(66.5), pt(76.5), pt(76.5)), fill=(0x7C, 0x3A, 0xED, 255))

    # 3. 圆角矩形裁切（与 Android / HyperOS 桌面自适应图标一致）
    mask = Image.new("L", (canvas_size, canvas_size), 0)
    md = ImageDraw.Draw(mask)
    md.rounded_rectangle((pad, pad, pad + box, pad + box), radius=int(round(box * 0.225)), fill=255)

    out = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    out.paste(bg, (0, 0), mask)
    return out


def build_icon():
    hi = render_android_icon(1024)
    base = hi.resize((256, 256), Image.Resampling.LANCZOS)
    base.save(
        str(OUT),
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print(f"Icon generated: {OUT} ({OUT.stat().st_size} bytes)")


if __name__ == "__main__":
    build_icon()
