"""Sundial Bay. Original procedural fixtures for FrameGate, Apache-2.0."""
from hashlib import sha256
from math import cos, sin, tau, hypot
from pathlib import Path
import argparse
import random
import subprocess
import tempfile

W, H = 640, 360
WATER, N = 236, 120
FILES = ("loop.mp4", "still.mp4", "cut.mp4")


def mix(a, b, t):
    return bytes(round(u + (v - u) * t) for u, v in zip(a, b))


def ramp(stops):
    rows = []
    for (y0, a), (y1, b) in zip(stops, stops[1:]):
        rows.extend(mix(a, b, (y-y0) / (y1-y0)) for y in range(y0, y1))
    return rows


def span(row, x, size, color):
    a, b = max(0, x), min(W, x + size)
    if b > a:
        row[3*a:3*b] = bytes(color) * (b-a)


def scenery():
    # Draw the static plate once. The mask keeps the sun behind the ridgelines.
    rng = random.Random(3672000)
    sky = ramp([(0, (9, 18, 53)), (67, (43, 49, 106)), (144, (155, 86, 147)),
                (197, (251, 141, 117)), (WATER, (255, 189, 116))])
    bay = ramp([(WATER, (233, 139, 130)), (251, (147, 99, 150)),
                (296, (53, 65, 132)), (H, (12, 31, 72))])
    rows = [bytearray(rgb * W) for rgb in sky + bay]
    for _ in range(260):
        x, y = rng.randrange(W), rng.randrange(130)
        light = (1 - y / 150) * rng.uniform(0.14, 0.95)
        col = mix(sky[y], (248, 232, 215), light)
        span(rows[y], x, 1, col)
        if light > 0.82:
            col = mix(sky[y], col, 0.35)
            for dx, dy in [(-1,0), (1,0), (0,1), (0,-1)]:
                if y + dy >= 0:
                    span(rows[y+dy], x+dx, 1, col)
    # Thin cirrus strokes.
    for cx, cy, width in [(60, 98, 124), (151, 138, 120), (560, 115, 135), (502, 150, 40)]:
        for _ in range(10):
            y = cy + rng.randrange(-6, 7)
            length = rng.randint(16, width)
            start = cx - length//2 + rng.randint(-27, 27)
            span(rows[y], start, length, mix(sky[y], (254, 193, 146), rng.uniform(.06, .30)))
    for _ in range(640):
        y = rng.randint(WATER, H-1)
        span(rows[y], rng.randint(0, W-1), rng.randint(2, 45),
             mix(bay[y-WATER], (151, 190, 238), rng.uniform(.03, .18)))

    ridge = [WATER] * W
    def mountains(points, high, low, bottom):
        colors = ramp([(0, high), (bottom-110, high), (bottom, low)])
        for (xa, ya), (xb, yb) in zip(points, points[1:]):
            for x in range(xa, xb):
                y = round(ya + (yb-ya) * (x-xa) / (xb-xa)
                          + 1.4*sin(x*.31) + 1.1*sin(x*.71) + 0.7*sin(x*1.4))
                ridge[x] = min(ridge[x], y)
                for line in range(y, bottom):
                    span(rows[line], x, 1, colors[line])

    mountains([(0,142),(55,165),(108,127),(145,156),(163,146),(210,184),(232,176),
               (282,204),(328,191),(365,206),(435,182),(451,185),(535,132),
               (600,166),(640,154)], (89,61,119), (213,111,130), WATER)
    mountains([(0,156),(33,133),(96,178),(125,172),(208,211),(258,202),
               (340,229),(413,215),(476,190),(514,200),(570,156),(640,176)],
              (42,46,95), (128,76,134), WATER)
    mountains([(0,176),(47,194),(98,180),(192,220),(227,213),(288,236),
               (355,246),(436,228),(517,215),(560,194),(606,188),(640,164)],
              (20,37,78), (57,56,112), WATER)
    # Dark headlands and tapered evergreen silhouettes.
    for side, depth, length, level, color in [
        (1, 99, 220, 257, (12,30,68)), (-1, 87, 173, 266, (14,31,65)),
        (1, 80, 201, H, (5,17,39)), (-1, 61, 144, H, (5,17,39)),
    ]:
        for i in range(length):
            x = i if side == 1 else W-1-i
            t = (length-i) / length
            top = round(level-depth*t**1.1 + 3*sin(i*.091) + 4*sin(i*.052))
            ridge[x] = min(ridge[x], top)
            for y in range(top, level):
                span(rows[y], x, 1, color)
            if i % 4 == 0:
                height = int((4 + 51*t) * rng.uniform(.12, .85))
                for j in range(height):
                    y = top-height+j+3
                    if y >= level:
                        continue
                    radius = int(j*.19*(.49 + (j%6)/10))
                    span(rows[y], x-radius, 1+2*radius, color)
    coast = {(12,30,68), (14,31,65), (5,17,39)}
    water = {}
    for y in range(WATER, H):
        # The central channel is open. Keep glints off the dark headlands.
        coast_x = [x for x in range(W) if tuple(rows[y][3*x:3*x+3]) in coast]
        water[y] = (max((x+1 for x in coast_x if x < W//2), default=0),
                    min((x for x in coast_x if x >= W//2), default=W))
    return rows, ridge, water


def solar_disc():
    # Coverage and bloom table. Blend outside the disc, keep its interior opaque.
    table = []
    for y in range(-103, 104):
        row = []
        for x in range(-103, 104):
            distance = hypot(x, y)
            if distance < 72.5:
                t = (72+y)/144
                color = mix((255,250,189), (255,157,76), t*t)
                alpha = min(1, 72.5 - distance)
            else:
                color = (255,154,83)
                alpha = 0.33 * (max(0, 1-(distance-72.5)/30.5)**2)
            if alpha > 0:
                row.append((x, color, alpha))
        table.append((y, row))
    return table


def render():
    plate, ridge, water = scenery()
    disc = solar_disc()
    for frame in range(N):
        phase = tau * (frame % (N-1)) / (N-1)
        cx, cy = round(320 + 95*cos(phase)), round(121 + 24*sin(phase))
        rows = [bytearray(line) for line in plate]
        for dy, row in disc:
            y = cy + dy
            if y < 0:
                continue
            for dx, color, opacity in row:
                x = cx + dx
                if y >= ridge[x]:
                    continue
                p = 3*x
                if opacity < 1:
                    color = mix(rows[y][p:p+3], color, opacity)
                rows[y][p:p+3] = color
        # Reflection breaks into increasingly narrow strips towards the viewer.
        for i in range(48):
            y = WATER + 1 + int(i * 2.38)
            offset = round(8*sin(i*1.85+phase*2) + 15*cos(i*5.8+phase))
            width = round((126-i*2) * (.68+.28*sin(i*3.2 + phase*2)))
            left = cx + offset - width//2
            tone = mix((255,231,149), (249,121,102), i/48)
            for j in range(2 if i < 16 else 1):
                a, b = water[y+j]
                start, stop = max(left+j*3, a), min(left+width-j*3, b)
                span(rows[y+j], start, stop-start, tone if j == 0 else (255,165,92))
        yield b"".join(rows)


FF = ["ffmpeg", "-hide_banner", "-v", "error", "-n"]
COLOR = ["-color_range", "tv", "-colorspace", "bt709", "-color_trc", "bt709", "-color_primaries", "bt709"]
SCALE = "scale=out_color_matrix=bt709:out_range=tv:flags=bilinear+accurate_rnd+bitexact,format=yuv420p"


def source(yuv):
    return [*FF, *(COLOR if yuv else []), "-f", "rawvideo", "-pix_fmt", "yuv420p" if yuv else "rgb24",
            "-framerate", "30", "-s", f"{W}x{H}", "-i", "pipe:0", "-map", "0:v", "-an", "-map_metadata", "-1"]


def encode(path, frames, indices, still=False):
    params = "keyint=119:min-keyint=119:scenecut=0:ipratio=1:pbratio=1:aq-mode=0:deblock=-3,-3"
    if still:
        params += ":bframes=0:weightp=0:ref=1"
    cmd = [
        *source(still), "-vf", "setsar=1/1" if still else SCALE + ",setsar=1/1", *COLOR,
        "-c:v", "libx264", "-threads:v", "1", "-preset", "slow", "-qp", "24",
        "-x264-params", params,
        "-fflags", "+bitexact", "-flags:v", "+bitexact", "-movflags", "+faststart", str(path),
    ]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
        for index in indices:
            proc.stdin.write(frames[index])
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError("FFmpeg could not encode " + path.name)


def static_image(path, rgb):
    # Predict from the actual quantized first frame. Repeated raw RGB alone
    # lets inter-frame coding introduce small temporal fluctuations.
    first = subprocess.check_output([*source(False), "-vf", SCALE, "-f", "rawvideo", "pipe:1"], input=rgb)
    with tempfile.TemporaryDirectory(dir=path.parent) as folder:
        temp = Path(folder) / "seed.mp4"
        encode(temp, [first], [0], still=True)
        seed = subprocess.check_output([*FF, "-i", temp, "-pix_fmt", "yuv420p", "-f", "rawvideo", "pipe:1"])
    encode(path, [first, seed], [0] + [1]*(N-2) + [0], still=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Use a new directory")
    out = parser.parse_args().output
    if out.exists():
        parser.error("Output already exists")
    out.mkdir(parents=True)
    frames = list(render())
    assert frames[0] == frames[-1]
    encode(out / FILES[0], frames, range(N))
    static_image(out / FILES[1], frames[0])
    encode(out / FILES[2], frames, [i if i < 84 else i-60 for i in range(N)])
    manifest = []
    for name in FILES:
        path = out / name
        digest = sha256(path.read_bytes()).hexdigest()
        print(name, path.stat().st_size, digest, flush=True)
        manifest.append(f"{digest}  {name}\n")
    (out / "SHA256SUMS").write_bytes("".join(manifest).encode("ascii"))


if __name__ == "__main__":
    main()
