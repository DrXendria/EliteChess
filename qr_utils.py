"""
Zero-dependency pure-Python ISO/IEC 18004 QR Code generator (Byte mode, ECC Level M, Versions 1-10).
Outputs SVG string, base64 SVG data URI (for PDF/HTML), or PyQt6 QPixmap (for GUI).
"""
import base64

# GF(256) with primitive polynomial 0x11D
_EXP = [0] * 512
_LOG = [0] * 256
_x = 1
for _i in range(255):
    _EXP[_i] = _x
    _LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    _EXP[_i] = _EXP[_i - 255]


def _gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _EXP[_LOG[a] + _LOG[b]]


def _rs_gen_poly(degree: int) -> list[int]:
    poly = [1]
    for i in range(degree):
        nxt = [0] * (len(poly) + 1)
        root = _EXP[i]
        for j, coeff in enumerate(poly):
            nxt[j] ^= coeff
            nxt[j + 1] ^= _gf_mul(coeff, root)
        poly = nxt
    return poly


def _rs_encode(data: list[int], ec_len: int) -> list[int]:
    gen = _rs_gen_poly(ec_len)
    rem = list(data) + [0] * ec_len
    for i in range(len(data)):
        coef = rem[i]
        if coef != 0:
            for j in range(1, len(gen)):
                rem[i + j] ^= _gf_mul(gen[j], coef)
    return rem[len(data):]


# Version specs for ECC Level M:
# version: (total_codewords, ec_per_block, blocks_g1, data_g1, blocks_g2, data_g2, alignment_centers)
_VERSION_M_SPECS = {
    1:  (26,  10, 1, 16, 0, 0,  []),
    2:  (44,  16, 1, 28, 0, 0,  [6, 18]),
    3:  (70,  26, 1, 44, 0, 0,  [6, 22]),
    4:  (100, 18, 2, 32, 0, 0,  [6, 26]),
    5:  (134, 24, 2, 43, 0, 0,  [6, 30]),
    6:  (172, 16, 4, 27, 0, 0,  [6, 34]),
    7:  (196, 18, 4, 31, 0, 0,  [6, 22, 38]),
    8:  (242, 22, 2, 38, 2, 39, [6, 24, 42]),
    9:  (292, 22, 3, 36, 2, 37, [6, 26, 46]),
    10: (346, 26, 4, 43, 1, 44, [6, 28, 50]),
}

# Precomputed 15-bit format info strings for ECC Level M (00) and masks 0..7
_FORMAT_BITS_M = [
    0x5412, 0x5125, 0x5E7C, 0x5B4B,
    0x45F9, 0x40CE, 0x4F97, 0x4AA0,
]

# Precomputed 18-bit version info strings for Versions 7..10
_VERSION_BITS = {
    7: 0x07C94,
    8: 0x085BC,
    9: 0x09A99,
    10: 0x0A4D3,
}


def encode_qr_matrix(text: str) -> list[list[bool]]:
    """Encode UTF-8 text into a 2D boolean QR module matrix (True = dark)."""
    payload = text.encode("utf-8")
    n_bytes = len(payload)

    version = None
    for v in range(1, 11):
        _, _, b1, d1, b2, d2, _ = _VERSION_M_SPECS[v]
        total_data = b1 * d1 + b2 * d2
        cc_bits = 8 if v <= 9 else 16
        # 4 mode bits + cc_bits + 8*n_bytes <= total_data*8
        if 4 + cc_bits + 8 * n_bytes <= total_data * 8:
            version = v
            break
    if version is None:
        raise ValueError("URL/text too long for QR Version 1-10 (max 213 bytes).")

    _, ec_len, b1, d1, b2, d2, align_pos = _VERSION_M_SPECS[version]
    total_data = b1 * d1 + b2 * d2

    # 1. Build bit stream (Byte mode = 0100)
    bits: list[int] = []
    def push_bits(val: int, length: int):
        for k in range(length - 1, -1, -1):
            bits.append((val >> k) & 1)

    push_bits(0b0100, 4)
    push_bits(n_bytes, 8 if version <= 9 else 16)
    for byte in payload:
        push_bits(byte, 8)

    # Terminator (up to 4 zero bits)
    max_bits = total_data * 8
    term = min(4, max_bits - len(bits))
    bits.extend([0] * term)
    while len(bits) % 8 != 0:
        bits.append(0)

    data_cw = []
    for i in range(0, len(bits), 8):
        b_val = 0
        for j in range(8):
            b_val = (b_val << 1) | bits[i + j]
        data_cw.append(b_val)

    pad_bytes = [0xEC, 0x11]
    pad_idx = 0
    while len(data_cw) < total_data:
        data_cw.append(pad_bytes[pad_idx % 2])
        pad_idx += 1

    # 2. Split into blocks and compute RS ECC
    data_blocks = []
    ec_blocks = []
    offset = 0
    for _ in range(b1):
        blk = data_cw[offset:offset + d1]
        offset += d1
        data_blocks.append(blk)
        ec_blocks.append(_rs_encode(blk, ec_len))
    for _ in range(b2):
        blk = data_cw[offset:offset + d2]
        offset += d2
        data_blocks.append(blk)
        ec_blocks.append(_rs_encode(blk, ec_len))

    # Interleave codewords
    codewords = []
    max_d = max(len(b) for b in data_blocks)
    for i in range(max_d):
        for blk in data_blocks:
            if i < len(blk):
                codewords.append(blk[i])
    for i in range(ec_len):
        for blk in ec_blocks:
            codewords.append(blk[i])

    # 3. Construct matrix & function patterns
    size = 17 + 4 * version
    modules = [[False] * size for _ in range(size)]
    is_func = [[False] * size for _ in range(size)]

    def set_func(r: int, c: int, dark: bool):
        modules[r][c] = dark
        is_func[r][c] = True

    # Finder patterns + separators
    def draw_finder(top: int, left: int):
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                rr, cc = top + dr, left + dc
                if 0 <= rr < size and 0 <= cc < size:
                    in_outer = (0 <= dr <= 6 and 0 <= dc <= 6)
                    if not in_outer:
                        set_func(rr, cc, False)
                    else:
                        dist = max(abs(dr - 3), abs(dc - 3))
                        set_func(rr, cc, dist != 2)

    draw_finder(0, 0)
    draw_finder(0, size - 7)
    draw_finder(size - 7, 0)

    # Timing patterns
    for i in range(8, size - 8):
        set_func(6, i, i % 2 == 0)
        set_func(i, 6, i % 2 == 0)

    # Alignment patterns
    for r0 in align_pos:
        for c0 in align_pos:
            if is_func[r0][c0]:
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    dist = max(abs(dr), abs(dc))
                    set_func(r0 + dr, c0 + dc, dist != 1)

    # Reserve format info areas + dark module
    for i in range(9):
        if i != 6:
            is_func[8][i] = True
            is_func[i][8] = True
    for i in range(8):
        is_func[8][size - 1 - i] = True
        is_func[size - 1 - i][8] = True
    set_func(size - 8, 8, True)

    # Version info (v >= 7)
    if version >= 7:
        vbits = _VERSION_BITS[version]
        for i in range(18):
            bit = bool((vbits >> i) & 1)
            a = size - 11 + (i % 3)
            b = i // 3
            set_func(a, b, bit)
            set_func(b, a, bit)

    # 4. Place data bits
    bit_stream = []
    for cw in codewords:
        for k in range(7, -1, -1):
            bit_stream.append(bool((cw >> k) & 1))

    bit_idx = 0
    upward = True
    col = size - 1
    while col > 0:
        if col == 6:
            col -= 1
        row_range = range(size - 1, -1, -1) if upward else range(size)
        for row in row_range:
            for dc in (0, -1):
                c = col + dc
                if not is_func[row][c]:
                    if bit_idx < len(bit_stream):
                        modules[row][c] = bit_stream[bit_idx]
                        bit_idx += 1
                    else:
                        modules[row][c] = False
        upward = not upward
        col -= 2

    # 5. Evaluate all 8 masks and pick minimum penalty
    best_mask = 0
    best_matrix = None
    best_penalty = float("inf")

    for mask in range(8):
        cand = [row[:] for row in modules]
        for r in range(size):
            for c in range(size):
                if is_func[r][c]:
                    continue
                if _mask_cond(mask, r, c):
                    cand[r][c] = not cand[r][c]
        _draw_format_bits(cand, size, _FORMAT_BITS_M[mask])
        pen = _calc_penalty(cand, size)
        if pen < best_penalty:
            best_penalty = pen
            best_mask = mask
            best_matrix = cand

    return best_matrix


def _mask_cond(mask: int, r: int, c: int) -> bool:
    if mask == 0: return (r + c) % 2 == 0
    if mask == 1: return r % 2 == 0
    if mask == 2: return c % 3 == 0
    if mask == 3: return (r + c) % 3 == 0
    if mask == 4: return ((r // 2) + (c // 3)) % 2 == 0
    if mask == 5: return ((r * c) % 2) + ((r * c) % 3) == 0
    if mask == 6: return (((r * c) % 2) + ((r * c) % 3)) % 2 == 0
    return (((r + c) % 2) + ((r * c) % 3)) % 2 == 0


def _draw_format_bits(mat: list[list[bool]], size: int, fbits: int):
    # Bits 0..14 (LSB first)
    for i in range(6):
        mat[8][i] = bool((fbits >> (14 - i)) & 1)
    mat[8][7] = bool((fbits >> 8) & 1)
    mat[8][8] = bool((fbits >> 7) & 1)
    mat[7][8] = bool((fbits >> 6) & 1)
    for i in range(6):
        mat[5 - i][8] = bool((fbits >> (5 - i)) & 1)

    for i in range(8):
        mat[8][size - 1 - i] = bool((fbits >> i) & 1)
    for i in range(7):
        mat[size - 7 + i][8] = bool((fbits >> (14 - i)) & 1)


def _calc_penalty(mat: list[list[bool]], size: int) -> int:
    penalty = 0
    # Rule 1: runs of 5+ same color
    for r in range(size):
        run = 1
        for c in range(1, size):
            if mat[r][c] == mat[r][c - 1]:
                run += 1
                if run == 5:
                    penalty += 3
                elif run > 5:
                    penalty += 1
            else:
                run = 1
    for c in range(size):
        run = 1
        for r in range(1, size):
            if mat[r][c] == mat[r - 1][c]:
                run += 1
                if run == 5:
                    penalty += 3
                elif run > 5:
                    penalty += 1
            else:
                run = 1
    # Rule 2: 2x2 blocks
    for r in range(size - 1):
        for c in range(size - 1):
            v = mat[r][c]
            if v == mat[r][c + 1] == mat[r + 1][c] == mat[r + 1][c + 1]:
                penalty += 3
    # Rule 4: dark ratio balance
    dark = sum(1 for row in mat for cell in row if cell)
    pct = (dark * 100) // (size * size)
    penalty += (abs(pct - 50) // 5) * 10
    return penalty


def generate_qr_svg(text: str, box_size: int = 6, border: int = 4) -> str:
    """Return a clean standalone SVG string for `text`."""
    mat = encode_qr_matrix(text)
    size = len(mat)
    dim = (size + 2 * border) * box_size
    rects = []
    for r, row in enumerate(mat):
        for c, dark in enumerate(row):
            if dark:
                x = (c + border) * box_size
                y = (r + border) * box_size
                rects.append(f'<rect x="{x}" y="{y}" width="{box_size}" height="{box_size}"/>')
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{dim}" height="{dim}" '
        f'viewBox="0 0 {dim} {dim}" shape-rendering="crispEdges">'
        f'<rect width="100%" height="100%" fill="#ffffff"/>'
        f'<g fill="#000000">{"".join(rects)}</g></svg>'
    )


def generate_qr_data_uri(text: str, box_size: int = 6, border: int = 4) -> str:
    """Return an HTML-embeddable base64 SVG data URI."""
    svg = generate_qr_svg(text, box_size=box_size, border=border).encode("utf-8")
    return "data:image/svg+xml;base64," + base64.b64encode(svg).decode("ascii")


def generate_qr_pixmap(text: str, pixel_size: int = 200):
    """Return a PyQt6 QPixmap rendering of the QR code (for desktop GUI)."""
    from PyQt6.QtGui import QImage, QPixmap, QColor
    from PyQt6.QtCore import Qt

    mat = encode_qr_matrix(text)
    size = len(mat)
    border = 4
    full = size + 2 * border
    img = QImage(full, full, QImage.Format.Format_RGB32)
    white = QColor(255, 255, 255).rgb()
    black = QColor(0, 0, 0).rgb()
    img.fill(white)
    for r, row in enumerate(mat):
        for c, dark in enumerate(row):
            if dark:
                img.setPixel(c + border, r + border, black)
    return QPixmap.fromImage(img).scaled(
        pixel_size, pixel_size,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.FastTransformation,
    )
