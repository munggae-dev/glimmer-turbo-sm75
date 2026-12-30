"""Replay actual chat content deltas. Requires Pillow, Lato, and Ubuntu Mono."""

import bisect
import io
import json
import keyword
import tokenize
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageColor, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
WIDTH, HEIGHT, SCALE = 1200, 692, 2
BG, HEADER, RULE = "#0c1421", "#121e2f", "#263448"
TEXT, DIM, NUMBER = "#ecf2fc", "#a7b8d1", "#697f9d"
BLUE, MINT = "#a6bcff", "#51eac7"
ROW_Y, ROW_H, CELL = 178, 38, 18


def pt(*values):
    return tuple(SCALE * n for n in values)


@lru_cache(None)
def font(name, size):
    return ImageFont.truetype(name + ".ttf", size * SCALE)


def label(draw, x, y, text, size, color=TEXT, face="Lato-Bold", align="l"):
    draw.text(pt(x, y), text, font=font(face, size), fill=color, anchor=align + "m")


@lru_cache(None)
def highlight(color, strength):
    base = ImageColor.getrgb(color)
    return tuple(round(c + (255 - c) * strength * 0.12) for c in base)


def syntax(source):
    """Decorate the code without rewriting the recorded text."""
    colors = {}
    for t in tokenize.generate_tokens(io.StringIO(source).readline):
        if t.type == tokenize.NAME and keyword.iskeyword(t.string):
            color = "#d4acff"
        elif t.string in ("search", "len"):
            color = "#79d6ff"
        elif t.type == tokenize.NUMBER:
            color = "#ffca87"
        else:
            continue
        line, col = t.start
        for c in range(col, t.end[1]):
            colors[line - 1, c] = color
    return colors


class Reply:
    def __init__(self, key, name, color, x):
        self.data = json.loads((HERE / (key + "-chat.json")).read_text())
        self.name, self.color, self.x = name, color, x
        self.chunks = self.data["chunks"]
        self.times = [t for t, _ in self.chunks]
        self.first, self.end = self.times[0], self.data["finish_us"]
        self.answer = "".join(s for _, s in self.chunks)
        assert len(self.answer.splitlines()) <= 12
        assert max(map(len, self.answer.splitlines())) <= 26
        self.colors = syntax(self.answer)

    def paint_static(self, draw):
        x = self.x
        draw.ellipse(pt(x + 32, 109, x + 46, 123), fill=self.color)
        label(draw, x + 61, 115, self.name, 31, TEXT, "Lato-Heavy")
        label(draw, x + 33, 659, "First text", 21, DIM)
        label(draw, x + 130, 659, f"{self.first / 1e6:.2f} s", 24, self.color, "Lato-Heavy")
        label(draw, x + 349, 659, "Total time", 21, DIM)
        label(draw, x + 566, 659, f"{self.end / 1e6:.2f} s", 24, self.color, "Lato-Heavy", "r")

    def paint(self, draw, source_us, display_ms, aligned):
        x = self.x
        done = source_us >= self.end
        k = bisect.bisect_right(self.times, source_us)
        visible = "".join(text for _, text in self.chunks[:k])
        lines = visible.split("\n")
        if done:
            label(draw, x + 566, 116, "Done", 21, self.color, "Lato-Heavy", "r")
            draw.line(pt(x + 489, 116, x + 495, 122, x + 506, 110), fill=self.color, width=3 * SCALE)
        else:
            label(draw, x + 566, 116, "Streaming" if k else "Waiting", 21, self.color, "Lato-Bold", "r")
            y = ROW_Y + (len(lines) - 1) * ROW_H
            draw.rectangle(pt(x + 2, y - 18, x + 598, y + 18), fill="#17253a" if x == 0 else "#102d32")
            if k or display_ms % 800 < 500:
                cx = x + 81 + len(lines[-1]) * CELL
                draw.rectangle(pt(cx, y - 14, cx + 3, y + 14), fill=self.color)
        # A short highlight follows new text, without changing when it appears.
        recent = bisect.bisect_left(self.times, source_us - 16_000) if aligned else k
        marked = sum(len(text) for _, text in self.chunks[:recent])
        strength = max(0, 4 - (source_us - self.times[k - 1]) // 4000) if k else 0
        pos = 0
        for row, line in enumerate(lines):
            y = ROW_Y + row * ROW_H
            label(draw, x + 56, y, str(row + 1), 23, NUMBER, "UbuntuMono-R", "r")
            for col, ch in enumerate(line):
                if ch != " ":
                    color = self.colors.get((row, col), TEXT)
                    if pos + col >= marked and not done:
                        color = highlight(color, strength)
                    label(draw, x + 80 + col * CELL, y, ch, 36, color, "UbuntuMono-R")
            pos += len(line) + 1


REPLIES = (Reply("stock", "Stock Glimmer", BLUE, 0), Reply("turbo", "Turbo SM75  v0.5.0", MINT, WIDTH // 2))


def background(aligned):
    canvas = Image.new("RGB", pt(WIDTH, HEIGHT), BG)
    d = ImageDraw.Draw(canvas)
    d.rectangle(pt(0, 0, WIDTH, 79), fill=HEADER)
    d.rectangle(pt(0, 627, WIDTH, HEIGHT), fill=HEADER)
    for start in (32, 49):
        d.polygon(
            pt(start, 25, start + 10, 25, start + 20, 40, start + 10, 55, start, 55, start + 10, 40),
            fill=MINT,
        )
    label(d, 85, 39, "Binary search in Python", 34, TEXT, "Lato-Heavy")
    caption = "First text aligned    /    0.1× playback" if aligned else "Same start    /    1× playback"
    label(d, 1167, 40, caption, 24, DIM, "Lato-Bold", "r")
    for y in (79, 150, 627):
        d.line(pt(0, y, WIDTH, y), fill=RULE, width=SCALE)
    d.line(pt(600, 79, 600, HEIGHT), fill=RULE, width=2 * SCALE)
    for r in REPLIES:
        r.paint_static(d)
    return canvas


def frame(bg, aligned, ms):
    canvas = bg.copy()
    d = ImageDraw.Draw(canvas)
    for r in REPLIES:
        # One clock per captured stream. Never subdivide, synthesize or reorder deltas.
        source_us = r.first + ms * 100 if aligned else ms * 1000
        r.paint(d, source_us, ms, aligned)
    return canvas.resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)


def render(aligned, name):
    bg = background(aligned)
    end_us = max(r.end - (r.first if aligned else 0) for r in REPLIES)
    duration_ms = end_us / (100 if aligned else 1000)
    # Snap to the first display frame after a delta. GIF delays use centiseconds.
    step = 40 if aligned else 20
    stop = int((duration_ms + step - 1) // step) * step
    poster = frame(bg, aligned, stop)
    palette = poster.quantize(colors=224)
    frames, delays = [], []
    # Start and end on the completed code so a still preview is also legible.
    previous = None
    for t, delay in [(stop, 200), *((t, step) for t in range(0, stop, step)), (stop, 1150)]:
        img = poster if t == stop else frame(bg, aligned, t)
        paletted = img.quantize(palette=palette, dither=Image.Dither.NONE)
        current = paletted.tobytes()
        if current == previous:
            delays[-1] += delay
            continue
        previous = current
        frames.append(paletted)
        delays.append(delay)
    frames[0].save(
        HERE / name,
        save_all=True,
        append_images=frames[1:],
        duration=delays,
        loop=0,
        disposal=1,
        optimize=True,
    )


if __name__ == "__main__":
    render(True, "stream.gif")
    render(False, "speed.gif")
