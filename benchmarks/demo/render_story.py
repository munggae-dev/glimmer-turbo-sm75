"""Render long-form, real-time chat replays from captured visible server events."""

import argparse
import bisect
import json
import re
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
WIDTH, HEIGHT = 1200, 704
PANE, PAD = WIDTH // 2, 32
TOP, BOTTOM = 171, 619
STEP_MS, HOLD_MS = 20, 1600
INK, PANEL, RULE = "#0d1522", "#131f30", "#2c3a4f"
TEXT, SECONDARY = "#e7eef9", "#aabbd2"
BLUE, MINT = "#a7beff", "#4ceed2"


@lru_cache(None)
def font(lang, size, bold=False):
    if lang == "ko":
        return ImageFont.truetype("NotoSansCJK-" + ("Bold" if bold else "Regular") + ".ttc", size, index=1)
    return ImageFont.truetype("Lato-" + ("Heavy" if bold else "Regular") + ".ttf", size)


def label(draw, x, y, text, size, lang="en", color=TEXT, *, bold=True, right=False):
    draw.text((x, y), text, anchor="rm" if right else "lm", font=font(lang, size, bold), fill=color)


def beacon(image):
    """A small lighthouse in the title strip."""
    canvas = Image.new("RGB", (352, 256), PANEL)
    d = ImageDraw.Draw(canvas)

    def pos(*coords):
        return tuple(round((v - (24 if i % 2 == 0 else 10)) * 4) for i, v in enumerate(coords))

    d.ellipse(pos(33, 16, 77, 60), fill="#d7e4ff")
    d.ellipse(pos(44, 9, 84, 51), fill=PANEL)
    d.polygon(pos(67, 38, 105, 25, 105, 47), fill="#285662")
    d.polygon(pos(40, 69, 55, 62, 73, 60, 91, 69), fill="#7394ab")
    d.polygon(pos(59, 42, 70, 42, 74, 64, 55, 64), fill="#e6eeff")
    d.polygon(pos(56, 54, 72, 49, 73, 55, 55, 60), fill="#367c88")
    d.rectangle(pos(59, 33, 70, 42), fill=MINT)
    d.rectangle(pos(55, 41, 74, 44), fill="#7bb1c5")
    d.polygon(pos(55, 32, 64, 24, 74, 32), fill=MINT)
    for x, y in ((90, 17), (32, 59), (94, 59), (84, 52), (50, 19)):
        d.ellipse(pos(x - 1, y - 1, x + 1, y + 1), fill="#acd9ef")
    image.paste(canvas.resize((88, 64), Image.Resampling.LANCZOS), (24, 10))


def lines(text, face, height):
    """Wrap at word boundaries and keep offsets in the unmodified answer."""
    start = None
    end = y = 0
    for word in re.finditer(r"\S+", text):
        gap = text[end : word.start()]
        if start is not None and (
            "\n" in gap or face.getlength(text[start : word.end()]) > PANE - 2 * PAD - 6
        ):
            yield start, end, y
            y += height + (14 if gap.count("\n") >= 2 else 0)
            start = None
        if start is None:
            start = word.start()
        end = word.end()
        if face.getlength(text[start:end]) > PANE - 2 * PAD - 6:
            raise ValueError(f"Word too wide for the replay: {text[start:end]}")
    if start is not None:
        yield start, end, y


class Reply:
    def __init__(self, lang, engine):
        self.lang = lang
        self.ko = lang == "ko"
        self.x = 0 if engine == "stock" else PANE
        self.accent = MINT if self.x else BLUE
        self.name = "Turbo SM75  v0.5.0" if self.x else ("기본 Glimmer" if self.ko else "Stock Glimmer")
        self.raw = json.loads((HERE / f"{engine}-story-{lang}.json").read_text())
        self.end = self.raw["finish_us"]
        self.times = []
        self.lengths = [0]
        for t, piece in self.raw["chunks"]:
            self.times.append(t)
            self.lengths.append(self.lengths[-1] + len(piece))
        self.first = self.times[0]
        self.text = "".join(s for _, s in self.raw["chunks"])
        self.face = font(lang, 25 if self.ko else 27)
        self.height = 40 if self.ko else 37
        self.rows = list(lines(self.text, self.face, self.height))
        self.starts = [r[0] for r in self.rows]
        self.origins = []
        origin = 0
        final_origin = next(
            y for _, _, y in self.rows if self.rows[-1][2] + self.height - y <= BOTTOM - TOP
        )
        for i, (_, _, y) in enumerate(self.rows):
            if y + self.height - origin > BOTTOM - TOP:
                # Keep context when the next line would run below the pane.
                origin = min(self.rows[i - 4][2], final_origin)
            self.origins.append(origin)
        self.full = Image.new("RGB", (PANE, self.rows[-1][2] + self.height), INK)
        d = ImageDraw.Draw(self.full)
        for a, b, y in self.rows:
            self.line(d, 0, y, self.text[a:b])

    def line(self, draw, x, y, text):
        draw.text((x + PAD, y + self.height // 2), text, anchor="lm", font=self.face, fill=TEXT)

    def heading(self, d):
        x = self.x
        d.ellipse((x + 33, 113, x + 47, 127), fill=self.accent)
        label(d, x + 60, 119, self.name, 28 if self.ko else 30, self.lang)
        for left, ko, en, value in (
            (32, "첫 글자", "First text", self.first),
            (314, "전체 시간", "Total time", self.end),
        ):
            label(d, x + left, 669, ko if self.ko else en, 20 if self.ko else 22, self.lang, SECONDARY)
            label(d, x + left + 120, 668, f"{value / 1e6:.2f} s", 25, color=self.accent)

    def state(self, us):
        k = bisect.bisect_right(self.times, us)
        return self.lengths[k], us >= self.end, k > 0 or us % 800_000 < 460_000

    def paint(self, image, state):
        n, done, caret = state
        x = self.x
        d = ImageDraw.Draw(image)
        status = 2 if done else 1 if n else 0
        words = ("응답 대기", "작성 중", "완료") if self.ko else ("Waiting", "Writing", "Done")
        label(
            d,
            x + PANE - PAD,
            120,
            words[status],
            21,
            self.lang,
            self.accent if n else SECONDARY,
            right=True,
        )
        if done:
            d.line(
                [(x + 490, 120), (x + 496, 126), (x + 507, 113)], fill=self.accent, width=3, joint="curve"
            )
        line = max(0, bisect.bisect_left(self.starts, n) - 1)
        a, b, y = self.rows[line]
        origin = self.origins[line]
        if y > origin:
            image.paste(self.full.crop((2, origin, PANE - 2, y)), (x + 2, TOP))
        visible = self.text[a : min(n, b)]
        self.line(d, x, TOP + y - origin, visible)
        if caret and not done:
            cx = x + PAD + round(self.face.getlength(visible)) + 2
            cy = TOP + y - origin + self.height // 2
            d.rectangle((cx, cy - 12, cx + 2, cy + 12), fill=self.accent)


def background(replies):
    lang = replies[0].lang
    ko = lang == "ko"
    image = Image.new("RGB", (WIDTH, HEIGHT), INK)
    d = ImageDraw.Draw(image)
    d.rectangle((0, 0, WIDTH, 83), fill=PANEL)
    d.rectangle((0, 635, WIDTH, HEIGHT), fill=PANEL)
    for y in (83, 155, 635):
        d.line((0, y, WIDTH, y), fill=RULE, width=1)
    d.line((PANE - 1, 83, PANE - 1, HEIGHT), fill=RULE, width=2)
    beacon(image)
    title = replies[0].raw["request"]["messages"][0]["content"].split(". ")[0] + "."
    label(d, 127, 41, title, 29 if ko else 26, lang)
    label(
        d, WIDTH - PAD, 42, "1× 원속도" if ko else "1× playback", 22 if ko else 23, lang, MINT, right=True
    )
    for r in replies:
        r.heading(d)
    return image


def schedule(replies):
    """Emit changes on a common request clock, never earlier than arrival."""
    end = max(r.end for r in replies)
    step_us = STEP_MS * 1000
    stop = (end + step_us - 1) // step_us * STEP_MS
    since = 0
    last = tuple(r.state(0) for r in replies)
    for ms in range(STEP_MS, stop + STEP_MS, STEP_MS):
        state = tuple(r.state(ms * 1000) for r in replies)
        if state != last:
            yield since, ms - since, last
            since, last = ms, state
    yield since, HOLD_MS, last


def frame(bg, replies, states):
    image = bg.copy()
    for reply, state in zip(replies, states):
        reply.paint(image, state)
    return image


def render(lang):
    replies = [Reply(lang, k) for k in ("stock", "turbo")]
    assert replies[0].raw["input_sha256"] == replies[1].raw["input_sha256"]
    bg = background(replies)
    events = list(schedule(replies))
    palette = frame(bg, replies, events[-1][2]).quantize(colors=128)
    frames, durations = [], []
    for ms, delay, state in events:
        image = frame(bg, replies, state)
        frames.append(image.quantize(palette=palette, dither=Image.Dither.NONE))
        durations.append(delay)
    path = HERE / f"story-{lang}.gif"
    frames[0].save(
        path, save_all=True, append_images=frames[1:], duration=durations, loop=0, disposal=1, optimize=True
    )
    print(
        path.name,
        len(frames),
        "frames,",
        sum(durations) - HOLD_MS,
        "ms before hold,",
        path.stat().st_size,
        "bytes",
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--lang", choices=["ko", "en"])
    args = ap.parse_args()
    for lang in [args.lang] if args.lang else ["ko", "en"]:
        render(lang)
