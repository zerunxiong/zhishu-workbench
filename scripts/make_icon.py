# -*- coding: utf-8 -*-
"""生成知枢「抽象 2 · 极简叠翼（Origami Fold Pivot）」高清多尺寸桌面图标 assets/app.ico。"""
from pathlib import Path
from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent.parent / "assets" / "app.ico"
OUT.parent.mkdir(parents=True, exist_ok=True)


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def _cubic(p0, p1, p2, p3, steps: int = 36):
    pts = []
    for i in range(1, steps + 1):
        t = i / steps
        u = 1.0 - t
        x = (u**3) * p0[0] + 3 * (u**2) * t * p1[0] + 3 * u * (t**2) * p2[0] + (t**3) * p3[0]
        y = (u**3) * p0[1] + 3 * (u**2) * t * p1[1] + 3 * u * (t**2) * p2[1] + (t**3) * p3[1]
        pts.append((x, y))
    return pts


def _scale_pts(pts, s: float):
    return [(x * s, y * s) for (x, y) in pts]


def _linear_grad_layer(size: int, c_stops: list[tuple[float, tuple[int, int, int, int]]]) -> Image.Image:
    """Create diagonal (0,0)->(size,size) linear RGBA gradient."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    px = img.load()
    denom = float(max(1, (size - 1) * 2))
    for y in range(size):
        for x in range(size):
            t = (x + y) / denom
            col = c_stops[-1][1]
            for i in range(len(c_stops) - 1):
                t0, c0 = c_stops[i]
                t1, c1 = c_stops[i + 1]
                if t0 <= t <= t1:
                    lt = 0.0 if t1 == t0 else (t - t0) / (t1 - t0)
                    col = tuple(int(round(_lerp(c0[k], c1[k], lt))) for k in range(4))
                    break
            px[x, y] = col
    return img


def render_abstract2_icon(canvas_size: int = 1024) -> Image.Image:
    s = canvas_size / 256.0

    # 1. 钴蓝深邃渐变圆角底板 (#3B82F6 -> #2563EB -> #1D4ED8)
    bg_grad = _linear_grad_layer(
        canvas_size,
        [
            (0.0, (0x3B, 0x82, 0xF6, 255)),
            (0.55, (0x25, 0x63, 0xEB, 255)),
            (1.0, (0x1D, 0x4E, 0xD8, 255)),
        ],
    )
    mask = Image.new("L", (canvas_size, canvas_size), 0)
    ImageDraw.Draw(mask).rounded_rectangle((8 * s, 8 * s, 248 * s, 248 * s), radius=56 * s, fill=255)
    base = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    base.paste(bg_grad, (0, 0), mask)

    # 顶部极细苹果级微光内描边
    rim = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    ImageDraw.Draw(rim).rounded_rectangle(
        (9.5 * s, 9.5 * s, 246.5 * s, 246.5 * s),
        radius=54.5 * s,
        outline=(255, 255, 255, 56),
        width=max(1, int(round(2 * s))),
    )
    base = Image.alpha_composite(base, rim)

    # 2. 底层半透明斜翼: M 62 152 L 138 62 C 144 55 155 56 159 64 L 194 128 C 198 135 194 144 186 146 L 76 170 C 65 172 56 160 62 152 Z
    w2_pts = [(62, 152), (138, 62)]
    w2_pts += _cubic((138, 62), (144, 55), (155, 56), (159, 64))
    w2_pts.append((194, 128))
    w2_pts += _cubic((194, 128), (198, 135), (194, 144), (186, 146))
    w2_pts.append((76, 170))
    w2_pts += _cubic((76, 170), (65, 172), (56, 160), (62, 152))

    w2_mask = Image.new("L", (canvas_size, canvas_size), 0)
    ImageDraw.Draw(w2_mask).polygon(_scale_pts(w2_pts, s), fill=255)
    w2_grad = _linear_grad_layer(
        canvas_size,
        [
            (0.0, (255, 255, 255, 162)),
            (1.0, (0x93, 0xC5, 0xFD, 118)),
        ],
    )
    w2_layer = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    w2_layer.paste(w2_grad, (0, 0), w2_mask)
    base = Image.alpha_composite(base, w2_layer)

    # 3. 顶层白玉主翼: M 66 96 L 178 78 C 188 76 196 86 191 95 L 136 192 C 131 200 119 200 114 192 L 60 110 C 55 103 59 97 66 96 Z
    w1_pts = [(66, 96), (178, 78)]
    w1_pts += _cubic((178, 78), (188, 76), (196, 86), (191, 95))
    w1_pts.append((136, 192))
    w1_pts += _cubic((136, 192), (131, 200), (119, 200), (114, 192))
    w1_pts.append((60, 110))
    w1_pts += _cubic((60, 110), (55, 103), (59, 97), (66, 96))

    w1_mask = Image.new("L", (canvas_size, canvas_size), 0)
    ImageDraw.Draw(w1_mask).polygon(_scale_pts(w1_pts, s), fill=255)
    w1_grad = _linear_grad_layer(
        canvas_size,
        [
            (0.0, (255, 255, 255, 250)),
            (1.0, (0xDB, 0xEA, 0xFE, 236)),
        ],
    )
    w1_layer = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    w1_layer.paste(w1_grad, (0, 0), w1_mask)
    base = Image.alpha_composite(base, w1_layer)

    # 4. 中心钴蓝枢点
    dot_layer = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    cx, cy, r = 128 * s, 132 * s, 14.5 * s
    ImageDraw.Draw(dot_layer).ellipse((cx - r, cy - r, cx + r, cy + r), fill=(0x25, 0x63, 0xEB, 255))
    base = Image.alpha_composite(base, dot_layer)

    return base


def build_icon():
    hi = render_abstract2_icon(1024)
    base = hi.resize((256, 256), Image.Resampling.LANCZOS)
    base.save(
        str(OUT),
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print(f"Icon generated: {OUT} ({OUT.stat().st_size} bytes)")


if __name__ == "__main__":
    build_icon()
