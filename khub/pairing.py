# -*- coding: utf-8 -*-
"""知枢三端零配置一键配对 URI 与纯 Python 零依赖 ISO/IEC 18004 二维码 SVG 编码器。

支持：
- 生成/解析 `zhishu://pair?data=<base64url>` 一键配对码（iPhone PWA / Android App 一粘贴或扫码即自动填入 Relay URL + Token）
- 纯标准库实现真实可扫 QR Code（Byte 模式、容错级别 L、自动适配 Version 1–10，完整 GF(256) 里德-所罗门纠错与最优掩码评估）
"""
from __future__ import annotations

import base64
import json
import urllib.parse

# =====================================================================
# 1. Pairing URI Codec
# =====================================================================


def build_pairing_uri(
    worker_url: str,
    bearer_token: str,
    *,
    mode: str = "cloudflare",
    e2ee_key: str = "",
    label: str = "知枢工作台",
) -> str:
    url = str(worker_url or "").strip().rstrip("/")
    tok = str(bearer_token or "").strip()
    if not (url.startswith("https://") or url.startswith("http://")):
        raise ValueError("Relay URL 必须以 https:// 或 http:// 开头")
    if not tok:
        raise ValueError("Bearer Token 不能为空")
    payload: dict = {"v": 2, "u": url, "t": tok, "m": str(mode or "cloudflare").strip().lower()}
    if e2ee_key and str(e2ee_key).strip():
        payload["k"] = str(e2ee_key).strip()
    if label and str(label).strip():
        payload["l"] = str(label).strip()
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    return f"zhishu://pair?data={b64}"


def parse_pairing_uri(uri: str) -> dict:
    text = str(uri or "").strip()
    if not text:
        raise ValueError("配对码为空")
    b64 = text
    if text.lower().startswith(("zhishu://", "https://", "http://")):
        parsed = urllib.parse.urlparse(text)
        qs = urllib.parse.parse_qs(parsed.query)
        b64 = (qs.get("data") or qs.get("pair") or [""])[0].strip()
    if not b64:
        raise ValueError("配对码中缺少 data 参数")
    pad = "=" * ((4 - len(b64) % 4) % 4)
    try:
        obj = json.loads(base64.urlsafe_b64decode((b64 + pad).encode("ascii")).decode("utf-8"))
    except Exception as exc:
        raise ValueError(f"配对码解码失败：{exc}") from exc

    wurl = str(obj.get("u") or obj.get("worker_url") or "").strip().rstrip("/")
    tok = str(obj.get("t") or obj.get("bearer_token") or "").strip()
    if not (wurl.startswith("https://") or wurl.startswith("http://")):
        raise ValueError("配对码中的中继地址必须为 http(s)://")
    if not tok:
        raise ValueError("配对码缺少有效 Token")
    return {
        "version": int(obj.get("v") or 2),
        "worker_url": wurl,
        "bearer_token": tok,
        "mode": str(obj.get("m") or obj.get("mode") or "cloudflare").strip().lower(),
        "e2ee_key": str(obj.get("k") or obj.get("e2ee_key") or "").strip(),
        "label": str(obj.get("l") or obj.get("label") or "知枢工作台").strip(),
    }


# =====================================================================
# 2. Pure-Python ISO/IEC 18004 QR Code Encoder (Byte mode, ECC Level L, v1..v10)
# =====================================================================

# Version -> (total_data_codewords, ec_codewords_per_block, blocks_group1, data_cw_g1, blocks_group2, data_cw_g2)
_QR_VER_L: dict[int, tuple[int, int, int, int, int, int]] = {
    1: (19, 7, 1, 19, 0, 0),
    2: (34, 10, 1, 34, 0, 0),
    3: (55, 15, 1, 55, 0, 0),
    4: (80, 20, 1, 80, 0, 0),
    5: (108, 26, 1, 108, 0, 0),
    6: (136, 18, 2, 68, 0, 0),
    7: (156, 20, 2, 78, 0, 0),
    8: (194, 24, 2, 97, 0, 0),
    9: (232, 30, 2, 116, 0, 0),
    10: (274, 18, 2, 68, 2, 69),
}

_ALIGN_POS: dict[int, list[int]] = {
    1: [],
    2: [6, 18],
    3: [6, 22],
    4: [6, 26],
    5: [6, 30],
    6: [6, 34],
    7: [6, 22, 38],
    8: [6, 24, 42],
    9: [6, 26, 46],
    10: [6, 28, 50],
}

# GF(256) with primitive polynomial x^8 + x^4 + x^3 + x^2 + 1 (0x11D)
_GF_EXP = [0] * 512
_GF_LOG = [0] * 256
_x = 1
for _i in range(255):
    _GF_EXP[_i] = _x
    _GF_LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    _GF_EXP[_i] = _GF_EXP[_i - 255]


def _gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _GF_EXP[_GF_LOG[a] + _GF_LOG[b]]


def _rs_generator(degree: int) -> list[int]:
    poly = [1]
    for i in range(degree):
        nxt = [0] * (len(poly) + 1)
        factor = _GF_EXP[i]
        for j, coef in enumerate(poly):
            nxt[j] ^= coef
            nxt[j + 1] ^= _gf_mul(coef, factor)
        poly = nxt
    return poly


def _rs_remainder(data: list[int], ec_len: int) -> list[int]:
    gen = _rs_generator(ec_len)
    rem = [0] * ec_len
    for byte in data:
        factor = byte ^ rem[0]
        rem = rem[1:] + [0]
        if factor:
            for j in range(ec_len):
                rem[j] ^= _gf_mul(gen[j + 1], factor)
    return rem


def _select_version(byte_len: int) -> int:
    for ver in range(1, 11):
        total_cw = _QR_VER_L[ver][0]
        count_bits = 8 if ver <= 9 else 16
        # 4 mode bits + count_bits + 8 * byte_len <= total_cw * 8
        if 4 + count_bits + 8 * byte_len <= total_cw * 8:
            return ver
    raise ValueError(f"二维码内容过长（{byte_len} 字节，超出 Version 10-L 容量 271 字节）")


def _encode_codewords(payload: bytes, ver: int) -> list[int]:
    total_cw, ec_per_blk, b1, d1, b2, d2 = _QR_VER_L[ver]
    bits: list[int] = []

    def push_bits(val: int, width: int):
        for shift in range(width - 1, -1, -1):
            bits.append((val >> shift) & 1)

    push_bits(0b0100, 4)  # Byte mode
    push_bits(len(payload), 8 if ver <= 9 else 16)
    for b in payload:
        push_bits(b, 8)

    cap_bits = total_cw * 8
    term = min(4, cap_bits - len(bits))
    push_bits(0, term)
    while len(bits) % 8 != 0:
        bits.append(0)

    data_cw = []
    for i in range(0, len(bits), 8):
        v = 0
        for bit in bits[i : i + 8]:
            v = (v << 1) | bit
        data_cw.append(v)

    pad_bytes = (0xEC, 0x11)
    idx = 0
    while len(data_cw) < total_cw:
        data_cw.append(pad_bytes[idx & 1])
        idx += 1

    # Split into blocks and compute RS error correction
    blocks_data: list[list[int]] = []
    blocks_ec: list[list[int]] = []
    pos = 0
    for _ in range(b1):
        blk = data_cw[pos : pos + d1]
        pos += d1
        blocks_data.append(blk)
        blocks_ec.append(_rs_remainder(blk, ec_per_blk))
    for _ in range(b2):
        blk = data_cw[pos : pos + d2]
        pos += d2
        blocks_data.append(blk)
        blocks_ec.append(_rs_remainder(blk, ec_per_blk))

    interleaved: list[int] = []
    max_d = max(len(b) for b in blocks_data)
    for i in range(max_d):
        for blk in blocks_data:
            if i < len(blk):
                interleaved.append(blk[i])
    for i in range(ec_per_blk):
        for ec in blocks_ec:
            interleaved.append(ec[i])
    return interleaved


def _format_bits_l(mask: int) -> int:
    # ECC Level L = 01
    data = (0b01 << 3) | (mask & 0b111)
    rem = data << 10
    for shift in range(14, 9, -1):
        if rem & (1 << shift):
            rem ^= 0b10100110111 << (shift - 10)
    return ((data << 10) | rem) ^ 0b101010000010010


def _version_bits(ver: int) -> int:
    rem = ver << 12
    for shift in range(17, 11, -1):
        if rem & (1 << shift):
            rem ^= 0b1111100100101 << (shift - 12)
    return (ver << 12) | rem


def _mask_cond(mask: int, r: int, c: int) -> bool:
    if mask == 0:
        return (r + c) % 2 == 0
    if mask == 1:
        return r % 2 == 0
    if mask == 2:
        return c % 3 == 0
    if mask == 3:
        return (r + c) % 3 == 0
    if mask == 4:
        return ((r // 2) + (c // 3)) % 2 == 0
    if mask == 5:
        return ((r * c) % 2 + (r * c) % 3) == 0
    if mask == 6:
        return (((r * c) % 2 + (r * c) % 3) % 2) == 0
    return (((r + c) % 2 + (r * c) % 3) % 2) == 0


def _penalty(mat: list[list[bool]]) -> int:
    n = len(mat)
    score = 0
    # Rule 1: adjacent same-color runs >= 5
    for r in range(n):
        run = 1
        for c in range(1, n):
            if mat[r][c] == mat[r][c - 1]:
                run += 1
            else:
                if run >= 5:
                    score += 3 + (run - 5)
                run = 1
        if run >= 5:
            score += 3 + (run - 5)
    for c in range(n):
        run = 1
        for r in range(1, n):
            if mat[r][c] == mat[r - 1][c]:
                run += 1
            else:
                if run >= 5:
                    score += 3 + (run - 5)
                run = 1
        if run >= 5:
            score += 3 + (run - 5)
    # Rule 2: 2x2 blocks
    for r in range(n - 1):
        for c in range(n - 1):
            v = mat[r][c]
            if v == mat[r][c + 1] == mat[r + 1][c] == mat[r + 1][c + 1]:
                score += 3
    # Rule 4: dark/light balance
    dark = sum(1 for row in mat for cell in row if cell)
    pct = (dark * 100) // (n * n)
    score += (abs(pct - 50) // 5) * 10
    return score


def encode_qr_matrix(data: str) -> list[list[bool]]:
    """编码 UTF-8 字符串为标准 ISO/IEC 18004 二维码布尔矩阵（不含 quiet zone）。"""
    payload = str(data or "").encode("utf-8")
    ver = _select_version(len(payload))
    n = 21 + 4 * (ver - 1)
    codewords = _encode_codewords(payload, ver)

    mat = [[False] * n for _ in range(n)]
    is_func = [[False] * n for _ in range(n)]

    def set_func(r: int, c: int, val: bool):
        if 0 <= r < n and 0 <= c < n:
            mat[r][c] = val
            is_func[r][c] = True

    def place_finder(top: int, left: int):
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                r, c = top + dr, left + dc
                if 0 <= r < n and 0 <= c < n:
                    inside = 0 <= dr <= 6 and 0 <= dc <= 6
                    ring = max(abs(dr - 3), abs(dc - 3))
                    val = inside and (ring in (0, 1, 3))
                    set_func(r, c, val)

    place_finder(0, 0)
    place_finder(0, n - 7)
    place_finder(n - 7, 0)

    # Alignment patterns
    centers = _ALIGN_POS[ver]
    for cy in centers:
        for cx in centers:
            if is_func[cy][cx]:
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    ring = max(abs(dr), abs(dc))
                    set_func(cy + dr, cx + dc, ring in (0, 2))

    # Timing patterns
    for i in range(8, n - 8):
        if not is_func[6][i]:
            set_func(6, i, i % 2 == 0)
        if not is_func[i][6]:
            set_func(i, 6, i % 2 == 0)

    # Reserve format info + dark module
    for i in range(9):
        if i != 6:
            set_func(8, i, False)
            set_func(i, 8, False)
    for i in range(8):
        set_func(8, n - 1 - i, False)
        set_func(n - 1 - i, 8, False)
    set_func(n - 8, 8, True)  # Dark module

    # Version info for v >= 7
    if ver >= 7:
        vb = _version_bits(ver)
        for i in range(18):
            bit = bool((vb >> i) & 1)
            r = i // 3
            c = n - 11 + (i % 3)
            set_func(r, c, bit)
            set_func(c, r, bit)

    # Place data bits in zigzag columns
    bit_stream = [(cw >> shift) & 1 for cw in codewords for shift in range(7, -1, -1)]
    bi = 0
    upward = True
    col = n - 1
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(n - 1, -1, -1) if upward else range(n)
        for r in rows:
            for dc in (0, -1):
                c = col + dc
                if not is_func[r][c]:
                    mat[r][c] = bool(bit_stream[bi]) if bi < len(bit_stream) else False
                    bi += 1
        upward = not upward
        col -= 2

    # Evaluate all 8 masks and pick lowest penalty
    best_mat = None
    best_score = 10**9
    for mask in range(8):
        cand = [row[:] for row in mat]
        for r in range(n):
            for c in range(n):
                if not is_func[r][c] and _mask_cond(mask, r, c):
                    cand[r][c] = not cand[r][c]
        # Write format info
        fb = _format_bits_l(mask)
        for i in range(6):
            cand[8][i] = bool((fb >> (14 - i)) & 1)
        cand[8][7] = bool((fb >> 8) & 1)
        cand[8][8] = bool((fb >> 7) & 1)
        cand[7][8] = bool((fb >> 6) & 1)
        for i in range(6):
            cand[5 - i][8] = bool((fb >> (5 - i)) & 1)
        for i in range(8):
            cand[8][n - 1 - i] = bool((fb >> i) & 1)
        for i in range(7):
            cand[n - 7 + i][8] = bool((fb >> (14 - i)) & 1)
        cand[n - 8][8] = True
        sc = _penalty(cand)
        if sc < best_score:
            best_score = sc
            best_mat = cand

    return best_mat or mat


def render_qr_svg(
    data: str,
    *,
    size: int = 220,
    dark: str = "#0F172A",
    light: str = "#FFFFFF",
    quiet: int = 4,
) -> str:
    """输出零外部依赖的紧凑 SVG 二维码（合并为单条 <path> 以减小体积并保持绝对清晰）。"""
    mat = encode_qr_matrix(data)
    n = len(mat)
    vb = n + quiet * 2
    parts: list[str] = []
    for r, row in enumerate(mat):
        y = r + quiet
        for c, cell in enumerate(row):
            if cell:
                parts.append(f"M{c + quiet} {y}h1v1h-1z")
    d_attr = "".join(parts)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {vb} {vb}" '
        f'width="{int(size)}" height="{int(size)}" shape-rendering="crispEdges" '
        f'role="img" aria-label="知枢三端配对二维码">'
        f'<rect width="{vb}" height="{vb}" fill="{light}"/>'
        f'<path d="{d_attr}" fill="{dark}"/>'
        f"</svg>"
    )
