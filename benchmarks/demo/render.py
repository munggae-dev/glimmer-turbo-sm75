"""Render a timing replay from the recorded token arrival times. Requires Pillow and Lato."""

import bisect
import json
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageColor, ImageDraw, ImageFont

DIR = Path(__file__).resolve().parent
WIDTH, HEIGHT = 1200, 466
SCALE = 2
FRAME_MS = 50
SPEED = 3
LIGHT, MUTED = "#f2f6ff", "#a8b8d0"
BG, RULE = "#0d1421", "#283449"
SLOW, FAST = "#a2baff", "#49eac5"
TRACK = "#27354a"


def load(tag):
    rows = [json.loads(x) for x in (DIR / (tag + ".jsonl")).read_text().splitlines()]
    assert [r["prompt_index"] for r in rows] == [0, 100, 200]
    offsets, elapsed = [], 0
    for r in rows:
        events = r["arrival_us"]
        assert r["input_tokens"] == len(events) == r["output_tokens"] == 512
        assert r["draft_tokens"] > 0 and r["cached_tokens"] == 0
        assert events == sorted(events) and 0 < events[0] <= events[-1] <= r["finish_us"]
        offsets.extend(elapsed + t for t in events)
        elapsed += r["finish_us"]
    return elapsed, offsets, [r["input_sha256"] for r in rows]


STOCK, TURBO = load("stock"), load("turbo")
assert STOCK[2] == TURBO[2] and STOCK[0] > TURBO[0]


@lru_cache(None)
def font(size, face):
    return ImageFont.truetype("Lato-" + face + ".ttf", size * SCALE)


def pts(*values):
    return tuple(round(x * SCALE) for x in values)


def label(draw, x, y, words, size, fill=LIGHT, face="Bold", align="l"):
    draw.text(pts(x, y), words, font=font(size, face), fill=fill, anchor=align + "m")


def mix(left, right, fraction):
    return tuple(
        round(a + (b - a) * fraction) for a, b in zip(ImageColor.getrgb(left), ImageColor.getrgb(right))
    )


def background():
    img = Image.new("RGB", pts(WIDTH, HEIGHT), BG)
    d = ImageDraw.Draw(img)
    for i in range(HEIGHT * SCALE):
        d.line((0, i, WIDTH * SCALE, i), fill=mix("#111d2d", "#0b111c", i / (HEIGHT * SCALE)))
    d.rounded_rectangle(pts(0, 0, WIDTH - 1, HEIGHT - 1), radius=pts(17)[0], outline=RULE, width=2)
    for start in [39, 59]:
        d.polygon(
            pts(start, 42, start + 12, 42, start + 24, 60, start + 12, 78, start, 78, start + 12, 60), FAST
        )
    label(d, 102, 57, "Glimmer 1.5 30B", 40, LIGHT, "Black")
    label(d, 40, 105, "TITAN RTX    /    INT4    /    DFlash2    /    Single slot", 23, MUTED)
    ratio = STOCK[0] / TURBO[0]
    label(d, 1160, 54, f"{ratio:.2f}×", 58, FAST, "Black", "r")
    label(d, 1160, 105, "end-to-end throughput", 23, LIGHT, "Bold", "r")
    for y in (138, 394):
        d.line(pts(40, y, 1160, y), fill=RULE, width=SCALE)
    for j in range(3):
        label(d, 382 + j * 228, 169, "REQUEST  " + str(j + 1), 16, MUTED, "Heavy", "m")
    label(d, 40, 169, "ENGINE", 16, MUTED, "Heavy")
    label(d, 1160, 169, "ELAPSED", 16, MUTED, "Heavy", "r")
    for record, name, y, accent in (
        (STOCK, "Stock Glimmer", 235, SLOW),
        (TURBO, "Turbo v0.5.0", 331, FAST),
    ):
        label(d, 40, y - 14, name, 29, LIGHT, "Heavy")
        label(d, 40, y + 19, f"{len(record[1]) * 1e6 / record[0]:.1f} tok/s", 24, accent, "Heavy")
    label(d, 40, 430, "512 tokens in + 512 out per request    ·    Prompt cache off", 22, MUTED)
    d.polygon(pts(985, 420, 985, 440, 1001, 430), FAST)
    label(d, 1160, 430, "3× playback", 23, LIGHT, "Heavy", "r")
    return img


def lane(d, y, accent, record, at):
    duration, arrivals, _ = record
    count = bisect.bisect_right(arrivals, at)
    for j in range(3):
        x = 274 + j * 228
        done = max(0, min(512, count - j * 512))
        rect = pts(x, y - 19, x + 216, y + 19)
        d.rounded_rectangle(rect, radius=6 * SCALE, fill=TRACK)
        if done:
            end = x + done * 216 / 512
            d.rounded_rectangle(
                pts(x, y - 19, end, y + 19),
                radius=min(6 * SCALE, round((end - x) * SCALE / 2)),
                fill=accent,
            )
            if done < 512:
                d.rounded_rectangle(pts(max(x, end - 3), y - 16, end, y + 16), radius=2, fill=LIGHT)
        for i in range(1, 8):
            xx = x + i * 27
            d.line(pts(xx, y + 10, xx, y + 19), fill=BG, width=2 * SCALE)
        if done == 512:
            d.line(
                pts(x + 98, y - 2, x + 105, y + 5, x + 118, y - 8), fill=BG, width=4 * SCALE, joint="curve"
            )
    label(
        d,
        1160,
        y - 13,
        f"{min(at, duration) / 1e6:.2f} s",
        33,
        accent if at >= duration else LIGHT,
        "Heavy",
        "r",
    )
    label(d, 1160, y + 20, f"{count:,} tokens", 20, MUTED, "Bold", "r")


def frame(bg, at):
    canvas = bg.copy()
    d = ImageDraw.Draw(canvas)
    lane(d, 235, SLOW, STOCK, at)
    lane(d, 331, FAST, TURBO, at)
    return canvas.resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)


def main():
    bg = background()
    limit = STOCK[0]
    times = [limit, *range(0, limit, FRAME_MS * 1000 * SPEED), limit]
    palette = frame(bg, limit).quantize(colors=192)
    frames = [frame(bg, t).quantize(palette=palette, dither=Image.Dither.NONE) for t in times]
    durations = [600] + [FRAME_MS] * (len(times) - 2) + [1500]
    durations[-2] = max(20, round((limit - times[-2]) / (10000 * SPEED)) * 10)
    frames[0].save(
        DIR / "speed.gif",
        save_all=True,
        append_images=frames[1:],
        duration=durations,
        loop=0,
        disposal=1,
        optimize=True,
    )


if __name__ == "__main__":
    main()
