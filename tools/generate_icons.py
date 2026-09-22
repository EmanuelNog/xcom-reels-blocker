#!/usr/bin/env python3
"""Generate xcom-reels-blocker icons (deterministic, no dependencies).

Concept: a blocked play button — dark rounded tile, white play circle with a
slash in X blue. Reads clean at 48px. Drawn at 8x supersampling, box-downsampled.
"""
import struct, zlib, os, math

S = 12
BIG = 128 * S

def new_buf(size):
    return bytearray(size * size * 4)

def put(buf, size, x, y, color):
    i = (y * size + x) * 4
    buf[i:i+4] = bytes(color)

def fill_rounded_rect(buf, size, x0, y0, x1, y1, radius, color):
    r = radius
    for y in range(max(0, int(y0)), min(size, int(y1))):
        for x in range(max(0, int(x0)), min(size, int(x1))):
            cx = cy = None
            if x < x0 + r: cx = x0 + r
            elif x >= x1 - r: cx = x1 - r
            if y < y0 + r: cy = y0 + r
            elif y >= y1 - r: cy = y1 - r
            if cx is not None and cy is not None:
                if (x - cx) ** 2 + (y - cy) ** 2 > r * r:
                    continue
            put(buf, size, x, y, color)

def fill_circle(buf, size, cx, cy, radius, color):
    r2 = radius * radius
    for y in range(max(0, int(cy - radius)), min(size, int(cy + radius) + 1)):
        for x in range(max(0, int(cx - radius)), min(size, int(cx + radius) + 1)):
            if (x - cx) ** 2 + (y - cy) ** 2 <= r2:
                put(buf, size, x, y, color)

def fill_triangle(buf, size, p1, p2, p3, color):
    xs = [p1[0], p2[0], p3[0]]
    ys = [p1[1], p2[1], p3[1]]
    x0, x1 = max(0, int(min(xs))), min(size, int(max(xs)) + 1)
    y0, y1 = max(0, int(min(ys))), min(size, int(max(ys)) + 1)
    def sign(a, b, c):
        return (a[0] - c[0]) * (b[1] - c[1]) - (b[0] - c[0]) * (a[1] - c[1])
    for y in range(y0, y1):
        for x in range(x0, x1):
            d1 = sign((x, y), p1, p2)
            d2 = sign((x, y), p2, p3)
            d3 = sign((x, y), p3, p1)
            has_neg = d1 < 0 or d2 < 0 or d3 < 0
            has_pos = d1 > 0 or d2 > 0 or d3 > 0
            if not (has_neg and has_pos):
                put(buf, size, x, y, color)

def fill_bar(buf, size, p1, p2, width, color):
    """Thick line segment (p1-p2), round caps."""
    x0, x1 = max(0, int(min(p1[0], p2[0]) - width)), min(size, int(max(p1[0], p2[0]) + width) + 1)
    y0, y1 = max(0, int(min(p1[1], p2[1]) - width)), min(size, int(max(p1[1], p2[1]) + width) + 1)
    vx, vy = p2[0] - p1[0], p2[1] - p1[1]
    vv = vx * vx + vy * vy
    for y in range(y0, y1):
        for x in range(x0, x1):
            wx, wy = x - p1[0], y - p1[1]
            t = max(0.0, min(1.0, (wx * vx + wy * vy) / vv))
            dx, dy = wx - t * vx, wy - t * vy
            if dx * dx + dy * dy <= width * width:
                put(buf, size, x, y, color)

def downsample(buf, big, factor):
    n = big // factor
    out = bytearray(n * n * 4)
    area = factor * factor
    for y in range(n):
        for x in range(n):
            rt = gt = bt = at = 0
            for dy in range(factor):
                for dx in range(factor):
                    i = ((y * factor + dy) * big + (x * factor + dx)) * 4
                    a = buf[i + 3]
                    rt += buf[i] * a; gt += buf[i+1] * a; bt += buf[i+2] * a; at += a
            o = (y * n + x) * 4
            if at == 0:
                out[o:o+4] = b"\x00\x00\x00\x00"
            else:
                out[o] = rt // at; out[o+1] = gt // at; out[o+2] = bt // at; out[o+3] = at // area
    return out, n

def write_png(path, buf, n):
    raw = bytearray()
    for y in range(n):
        raw.append(0); raw += buf[y * n * 4:(y + 1) * n * 4]
    def chunk(tag, data):
        c = tag + data
        return struct.pack(">I", len(data)) + c + struct.pack(">I", zlib.crc32(c) & 0xFFFFFFFF)
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", n, n, 8, 6, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    open(path, "wb").write(png)
    print(f"{path}: {n}x{n}, {len(png)} bytes")

def k(v):
    return int(round(v * S))

def draw():
    size = BIG
    buf = new_buf(size)
    tile = (15, 20, 25, 255)        # #0F1419 X dark
    tile_ring = (47, 51, 54, 255)   # #2F3336 subtle border
    white = (255, 255, 255, 255)
    blue = (29, 155, 240, 255)      # #1D9BF0 X blue

    fill_rounded_rect(buf, size, k(2), k(2), k(126), k(126), k(28), tile_ring)
    fill_rounded_rect(buf, size, k(4), k(4), k(124), k(124), k(26), tile)

    # play circle
    fill_circle(buf, size, k(64), k(64), k(44), white)
    # play triangle (cut into the circle, dark)
    fill_triangle(buf, size, (k(53), k(43)), (k(53), k(85)), (k(89), k(64)), tile)
    # block slash across the circle (standard prohibition direction)
    fill_bar(buf, size, (k(36), k(32)), (k(94), k(94)), k(7), blue)

    return buf

if __name__ == "__main__":
    root = os.path.join(os.path.dirname(__file__), "..", "icons")
    os.makedirs(root, exist_ok=True)
    big = draw()
    for px in (128, 96, 48):
        out, n = downsample(big, BIG, BIG // px)
        write_png(os.path.join(root, f"icon-{px}.png"), out, n)
