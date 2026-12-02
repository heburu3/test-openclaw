#!/usr/bin/env python3
"""Кадры сторис в стиле dima.alp.kr: белые и тёмные плашки, скрины с тенью, стрелки, овалы.

    python3 stories.py spec.json            # кадры в папку out/ (или "out" из spec)
    python3 stories.py spec.json --only 03  # один кадр

spec.json:
{
  "out": "stories",
  "frames": [
    {
      "name": "01",
      "bg": "photo.jpg",              # фото, видео (.mp4/.mov) или null = тёмно-серый фон
      "focus": [0.5, 0.4],            # центр кропа фото до 9:16 (доли ширины/высоты)
      "from": 0.5, "dur": 5,          # для видео: откуда и сколько секунд
      "audio": true,                  # оставить звук (Дима говорит в камеру); по умолчанию видео без звука
      "loop": true,                   # короткий ролик (до 3 с) крутится по кругу, пока не наберётся dur
      "blocks": [                     # стопки плашек
        {"y": 0.17, "plates": [
          {"text": "два города из трёх —\\nпочти бесплатно", "size": 66},
          {"text": "до 30 ноября, объясню →", "dark": true, "size": 50}
        ]},
        {"x": 300, "y": 560, "rotate": -5, "plates": [{"text": "Пусан · 179", "size": 42}]}
      ],
      "shots":  [{"img": "screen.png", "x": 540, "y": 1000, "w": 600, "rotate": -2,
                  "crop": [0.18, 0.93], "cropx": [0, 0.6], "frame": true}],   # crop — по высоте, cropx — по ширине
      "arrows": [{"x": 540, "y": 1300, "w": 260}],
      "ovals":  [{"x": 700, "y": 900, "w": 200, "h": 90, "color": "red"}],
      "cards":  [{"y": 0.5, "text": "**Формат:** 10 серий\\n**Цена:** ~~6 000₽~~ 2 990₽", "size": 44}],
      "badges": [{"n": 1, "x": 540, "y": 330}],                       # цифра-«кейкап» над плашкой
      "icons":  [{"img": "logo.png", "x": 250, "y": 1000, "d": 130, "bg": "white"}],
      "brackets": [{"x": 540, "y": 640, "w": 760, "h": 300}],         # скобки ( ) от руки вокруг текста
      "curves": [{"x": 700, "y": 1300, "w": 200, "h": 220, "flip": true}],  # изогнутая стрелка
      "pits":   [{"x": 480, "y": 1330, "w": 560, "h": 330}]           # линия-«пропасть» U
    }
  ]
}

x, y — центр элемента. Число до 1 — доля кадра (y 0.17 = 17 % высоты), больше 1 — пиксели
кадра 1080×1920. Плашка: text (\\n — новая строка, длинные строки переносятся сами), dark,
size (px), underline (жёлтое подчёркивание всей строки).
Стили плашки: tone = "good" (зелёная ✅) | "bad" (красная ❌) | "yellow" (цена по акции);
plain (без заливки, белый текст; "ink": "black" для светлого фона; "align": "left" для списка);
muted (серый обычный шрифт без заливки — «кому знакомо?»); strike (зачёркнуто); opacity (0–1).
В карточке: **жирный** и ~~зачёркнутый~~ текст. Цвета линий: white, red, yellow, black, dark.
 Эмодзи шрифт не рисует: скрипт их
убирает и пишет, куда поставить их в редакторе Instagram.
"""
import json
import math
import os
import re
import shutil
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

W, H = 1080, 1920
BG = (42, 42, 42)            # #2a2a2a — фон графики
PLATE_DARK = (71, 71, 71)    # #474747 — тёмная плашка
YELLOW = (255, 214, 10)      # #ffd60a — единственный цвет в графике
COLORS = {"red": (255, 59, 48), "white": (255, 255, 255), "yellow": YELLOW, "black": (0, 0, 0), "dark": (45, 45, 45)}
# тона плашек: (заливка, текст)
TONES = {
    "good": ((222, 248, 214), (30, 160, 50)),
    "bad": ((253, 224, 224), (228, 36, 36)),
    "yellow": (YELLOW, (0, 0, 0)),
}
SAFE_TOP, SAFE_BOTTOM = 250, 1600
MAX_TEXT_W = 940

HERE = os.path.dirname(os.path.abspath(__file__))
FONT_BOLD = os.path.join(HERE, "..", "fonts", "Inter-ExtraBold.ttf")
FONT_REG = os.path.join(HERE, "..", "fonts", "Inter-Regular.ttf")

EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿⬀-⯿️‍\U0001F1E6-\U0001F1FF]+")
warnings = []
_fonts = {}


def font(size, bold=True):
    key = (size, bold)
    if key not in _fonts:
        _fonts[key] = ImageFont.truetype(FONT_BOLD if bold else FONT_REG, size)
    return _fonts[key]


def px(v, total):
    return v * total if v <= 1 else v


def clean(text, where):
    found = EMOJI.findall(text)
    if found:
        warnings.append(f"{where}: эмодзи {' '.join(found)} поставь в редакторе Instagram (в конце фразы «{EMOJI.sub('', text).strip()[:40]}»)")
    return re.sub(r"[ \t]+", " ", EMOJI.sub("", text)).strip()


def wrap(text, f, maxw):
    lines = []
    for para in text.split("\n"):
        words, cur = para.split(), ""
        for w in words:
            test = (cur + " " + w).strip()
            if f.getlength(test) <= maxw or not cur:
                cur = test
            else:
                lines.append(cur)
                cur = w
        lines.append(cur)
    return [l.strip() for l in lines if l.strip()]


# ---------- плашки ----------

def render_plate(p, where):
    """Плашка как в редакторе сторис: заливка по строкам, скруглённые края.
    Варианты: dark, tone (good/bad/yellow), plain (без заливки), muted (серый хвост)."""
    size = int(p.get("size", 58))
    dark = bool(p.get("dark"))
    muted = bool(p.get("muted"))
    plain = bool(p.get("plain")) or muted
    f = font(size, bold=not muted)
    padx, line_h = size * 0.28, size * 1.42
    rect_h, radius = size * 1.39, size * 0.26
    lines = wrap(clean(p["text"], where), f, MAX_TEXT_W - 2 * padx)
    widths = [f.getlength(l) for l in lines]
    if widths and max(widths) > MAX_TEXT_W - 2 * padx:
        warnings.append(f"{where}: слово «{lines[widths.index(max(widths))]}» не влезает по ширине, уменьши size")
    bw = int(min(W, max(widths, default=0) + 2 * padx + 4))
    bh = int(line_h * len(lines) + 2)
    layer = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    tone = p.get("tone")
    if tone and tone not in TONES:
        warnings.append(f"{where}: нет тона «{tone}», есть {', '.join(TONES)}")
        tone = None
    if tone:
        fill, ink = TONES[tone]
    elif plain:
        fill = None
        ink = (150, 150, 150) if muted else COLORS.get(p.get("ink", "white"), (255, 255, 255))
    else:
        fill = PLATE_DARK if dark else (255, 255, 255)
        ink = (255, 255, 255) if dark else (0, 0, 0)
    left = plain and p.get("align") == "left"
    for i, (line, w) in enumerate(zip(lines, widths)):
        cy = line_h * i + line_h / 2
        x0 = padx if left else (bw - w) / 2
        if fill:
            d.rounded_rectangle([x0 - padx, cy - rect_h / 2, x0 + w + padx, cy + rect_h / 2], radius=radius, fill=fill)
        d.text((x0, cy) if left else (bw / 2, cy), line, font=f, fill=ink, anchor="lm" if left else "mm")
        if p.get("underline"):
            uy = cy + size * 0.5
            d.line([(x0, uy), (x0 + w, uy)], fill=YELLOW, width=max(4, size // 8))
        if p.get("strike"):
            d.line([(x0 - padx * 0.3, cy + size * 0.05), (x0 + w + padx * 0.3, cy + size * 0.05)], fill=ink, width=max(4, size // 9))
    if p.get("opacity") is not None:
        layer.putalpha(layer.getchannel("A").point(lambda v: int(v * p["opacity"])))
    return layer


def rich_words(text):
    """**жирный** и ~~зачёркнутый~~ → список слов (слово, bold, strike); \\n → None."""
    out, bold, strike = [], False, False
    for part in re.split(r"(\*\*|~~)", text):
        if part == "**":
            bold = not bold
        elif part == "~~":
            strike = not strike
        elif part:
            for i, seg in enumerate(part.split("\n")):
                if i:
                    out.append(None)
                out += [(w, bold, strike) for w in seg.split()]
    return out


def render_card(c, where):
    """Белая карточка-абзац обычным текстом; **жирные** подписи и ~~зачёркнутая~~ цена."""
    size = int(c.get("size", 44))
    fr, fb = font(size, bold=False), font(size, bold=True)
    pad = size * 0.6
    maxw = MAX_TEXT_W - 2 * pad
    space = fr.getlength(" ")
    lines, cur, cw = [], [], 0
    for tok in rich_words(clean(c["text"], where)):
        if tok is None:
            lines.append(cur); cur, cw = [], 0
            continue
        w = (fb if tok[1] else fr).getlength(tok[0])
        if cur and cw + space + w > maxw:
            lines.append(cur); cur, cw = [], 0
        cw += (space if cur else 0) + w
        cur.append(tok)
    lines.append(cur)
    lines = [l for l in lines if l]

    def line_w(l):
        return sum((fb if t[1] else fr).getlength(t[0]) for t in l) + space * (len(l) - 1)

    lh = size * 1.35
    bw = int(max(line_w(l) for l in lines) + 2 * pad)
    bh = int(lh * len(lines) + 2 * pad)
    layer = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle([0, 0, bw - 1, bh - 1], radius=size * 0.5, fill=(255, 255, 255))
    ink = (30, 30, 30)
    for i, l in enumerate(lines):
        x, cy = pad, pad + lh * i + lh / 2
        for word, bold, strike in l:
            ff = fb if bold else fr
            d.text((x, cy), word, font=ff, fill=ink, anchor="lm")
            wl = ff.getlength(word)
            if strike:
                d.line([(x, cy + 2), (x + wl, cy + 2)], fill=ink, width=max(3, size // 12))
            x += wl + space
    return layer


def stack(layers, gap):
    w = max(l.width for l in layers)
    h = sum(l.height for l in layers) + gap * (len(layers) - 1)
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    y = 0
    for l in layers:
        out.alpha_composite(l, ((w - l.width) // 2, y))
        y += l.height + gap
    return out


# ---------- графика ----------

def shadow_of(layer, blur, offset, opacity):
    a = layer.getchannel("A").point(lambda v: int(v * opacity))
    sh = Image.new("RGBA", layer.size, (0, 0, 0, 0))
    sh.putalpha(a)
    pad = blur * 3
    big = Image.new("RGBA", (layer.width + 2 * pad, layer.height + 2 * pad), (0, 0, 0, 0))
    big.alpha_composite(sh, (pad, pad + offset))
    return big.filter(ImageFilter.GaussianBlur(blur)), pad


def render_shot(s, where):
    """Скрин в рамке телефона, повёрнут, с тенью."""
    img = ImageOps.exif_transpose(Image.open(s["img"])).convert("RGBA")
    c0, c1 = s.get("crop", [0, 1])
    x0, x1 = s.get("cropx", [0, 1])
    img = img.crop((int(img.width * x0), int(img.height * c0), int(img.width * x1), int(img.height * c1)))
    w = int(s.get("w", 600))
    framed = s.get("frame", True)
    border = int(w * 0.025) if framed else 0
    iw = w - 2 * border
    img = img.resize((iw, max(1, int(img.height * iw / img.width))), Image.LANCZOS)
    h = img.height + 2 * border
    full = c0 == 0 and c1 == 1 and x0 == 0 and x1 == 1
    radius = int(w * (0.11 if full and framed else 0.05))
    card = Image.new("RGBA", (w, h), (17, 17, 17, 255))
    card.alpha_composite(img, (border, border))
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, fill=255)
    card.putalpha(mask)
    if s.get("opacity") is not None:
        card.putalpha(card.getchannel("A").point(lambda v: int(v * s["opacity"])))
    card = card.rotate(-s.get("rotate", 0), resample=Image.BICUBIC, expand=True)
    return card, (40, 0.6, 22)


def hand_arrow(a):
    w = int(a.get("w", 260))
    k = w / 260
    color = COLORS.get(a.get("color", "white"), (255, 255, 255))
    layer = Image.new("RGBA", (w + 20, int(80 * k)), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    pts = []
    p0, p1, p2, p3 = (6, 44), (70, 30), (150, 26), (238, 34)
    for i in range(41):
        t = i / 40
        x = (1 - t) ** 3 * p0[0] + 3 * (1 - t) ** 2 * t * p1[0] + 3 * (1 - t) * t * t * p2[0] + t ** 3 * p3[0]
        y = (1 - t) ** 3 * p0[1] + 3 * (1 - t) ** 2 * t * p1[1] + 3 * (1 - t) * t * t * p2[1] + t ** 3 * p3[1]
        pts.append((x * k, y * k))
    sw = max(3, int(5 * k))
    d.line(pts, fill=color, width=sw, joint="curve")
    d.line([(212 * k, 12 * k), (242 * k, 34 * k), (210 * k, 56 * k)], fill=color, width=sw, joint="curve")
    if a.get("flip"):
        layer = layer.transpose(Image.FLIP_LEFT_RIGHT)
    return layer.rotate(-a.get("rotate", 0), resample=Image.BICUBIC, expand=True)


def hand_oval(o):
    """Овал от руки: виток чуть больше круга, конец заходит за начало."""
    w, h = int(o["w"]), int(o["h"])
    sw = int(o.get("stroke", 7))
    color = COLORS.get(o.get("color", "red"), COLORS["red"])
    pad = sw * 3
    layer = Image.new("RGBA", (w + 2 * pad, h + 2 * pad), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    pts = []
    n = 72
    for i in range(n + 5):
        t = -math.pi * 0.6 + 2 * math.pi * 1.06 * i / n
        r = 1 + 0.035 * math.sin(3 * t) + 0.02 * (i / n)
        pts.append((pad + w / 2 + (w / 2) * r * math.cos(t), pad + h / 2 + (h / 2) * r * math.sin(t)))
    d.line(pts, fill=color, width=sw, joint="curve")
    return layer.rotate(-o.get("rotate", -4), resample=Image.BICUBIC, expand=True)


def brush(d, pts, color, width, taper=True):
    """Линия от руки: круглое перо, к концам чуть тоньше. Точки подряд без пробелов."""
    dense = [pts[0]]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        steps = max(1, int(math.hypot(x1 - x0, y1 - y0) / max(1, width / 4)))
        dense += [(x0 + (x1 - x0) * k / steps, y0 + (y1 - y0) * k / steps) for k in range(1, steps + 1)]
    n = len(dense)
    for i, (x, y) in enumerate(dense):
        t = i / max(1, n - 1)
        r = width / 2 * ((0.45 + 0.55 * math.sin(math.pi * t) ** 0.5) if taper else 1)
        d.ellipse([x - r, y - r, x + r, y + r], fill=color)


def bezier(p0, p1, p2, p3, n=60):
    out = []
    for i in range(n + 1):
        t = i / n
        out.append(tuple((1 - t) ** 3 * a + 3 * (1 - t) ** 2 * t * b + 3 * (1 - t) * t * t * c + t ** 3 * e
                         for a, b, c, e in zip(p0, p1, p2, p3)))
    return out


def hand_brackets(b):
    """Скобки ( ) от руки вокруг текста («я уверен, что…»)."""
    w, h = int(b["w"]), int(b["h"])
    sw = int(b.get("stroke", 9))
    color = COLORS.get(b.get("color", "white"), (255, 255, 255))
    pad = sw * 3
    layer = Image.new("RGBA", (w + 2 * pad, h + 2 * pad), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    bow = w * 0.045
    left = bezier((pad + w * 0.07, pad), (pad + w * 0.07 - bow * 3, pad + h * 0.3), (pad + w * 0.07 - bow * 3, pad + h * 0.7), (pad + w * 0.07, pad + h))
    right = bezier((pad + w * 0.93, pad), (pad + w * 0.93 + bow * 3, pad + h * 0.3), (pad + w * 0.93 + bow * 3, pad + h * 0.7), (pad + w * 0.93, pad + h))
    brush(d, left, color, sw)
    brush(d, right, color, sw)
    return layer.rotate(-b.get("rotate", 0), resample=Image.BICUBIC, expand=True)


def hand_curve(a):
    """Изогнутая стрелка: от левого верха к правому низу (flip — зеркально)."""
    w, h = int(a.get("w", 200)), int(a.get("h", 220))
    sw = int(a.get("stroke", 8))
    color = COLORS.get(a.get("color", "white"), (255, 255, 255))
    pad = sw * 6
    layer = Image.new("RGBA", (w + 2 * pad, h + 2 * pad), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    pts = bezier((pad + w * 0.1, pad), (pad + w * 0.6, pad + h * 0.05), (pad + w * 0.95, pad + h * 0.45), (pad + w * 0.15, pad + h * 0.95))
    brush(d, pts, color, sw)
    ex, ey = pts[-1]
    hl = sw * 4.5
    d.line([(ex + hl * 1.1, ey - hl * 0.5), (ex, ey), (ex + hl * 0.2, ey - hl * 1.3)], fill=color, width=sw, joint="curve")
    if a.get("flip"):
        layer = layer.transpose(Image.FLIP_LEFT_RIGHT)
    return layer.rotate(-a.get("rotate", 0), resample=Image.BICUBIC, expand=True)


def hand_pit(a):
    """Линия-«пропасть»: влево вниз, дно, вверх вправо (U)."""
    w, h = int(a.get("w", 560)), int(a.get("h", 330))
    sw = int(a.get("stroke", 8))
    color = COLORS.get(a.get("color", "white"), (255, 255, 255))
    pad = sw * 3
    layer = Image.new("RGBA", (w + 2 * pad, h + 2 * pad), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    pts = bezier((pad, pad + h * 0.05), (pad + w * 0.28, pad + h * 0.02), (pad + w * 0.05, pad + h), (pad + w * 0.5, pad + h), 40)
    pts += bezier((pad + w * 0.5, pad + h), (pad + w * 0.95, pad + h), (pad + w * 0.72, pad + h * 0.02), (pad + w, pad + h * 0.05), 40)
    brush(d, pts, color, sw)
    return layer


def render_badge(b):
    """Цифра в голубом квадрате — как эмодзи 1️⃣ в сторис."""
    dsz = int(b.get("d", 110))
    layer = Image.new("RGBA", (dsz, dsz), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle([0, 0, dsz - 1, dsz - 1], radius=int(dsz * 0.24), fill=(176, 208, 236))
    inset = int(dsz * 0.07)
    d.rounded_rectangle([inset, inset, dsz - 1 - inset, dsz - 1 - inset], radius=int(dsz * 0.18), fill=(88, 140, 196))
    d.text((dsz / 2, dsz / 2 + dsz * 0.02), str(b["n"]), font=font(int(dsz * 0.66)), fill=(238, 245, 252), anchor="mm")
    return layer


def render_icon(ic, where):
    """Круглая иконка/логотип (файл присылает Дима): кроп по кругу, фон white|dark|none."""
    dsz = int(ic.get("d", 130))
    try:
        img = ImageOps.exif_transpose(Image.open(ic["img"])).convert("RGBA")
    except (OSError, KeyError) as e:
        warnings.append(f"{where}: не открыл иконку ({e})")
        return Image.new("RGBA", (dsz, dsz), (0, 0, 0, 0))
    bgc = {"white": (255, 255, 255, 255), "dark": PLATE_DARK + (255,)}.get(ic.get("bg", "white"))
    inner = int(dsz * (0.7 if bgc else 1))
    side = min(img.size)
    img = img.crop(((img.width - side) // 2, (img.height - side) // 2, (img.width + side) // 2, (img.height + side) // 2)).resize((inner, inner), Image.LANCZOS)
    layer = Image.new("RGBA", (dsz, dsz), (0, 0, 0, 0))
    if bgc:
        ImageDraw.Draw(layer).ellipse([0, 0, dsz - 1, dsz - 1], fill=bgc)
    layer.alpha_composite(img, ((dsz - inner) // 2, (dsz - inner) // 2))
    mask = Image.new("L", (dsz, dsz), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, dsz - 1, dsz - 1], fill=255)
    layer.putalpha(Image.composite(layer.getchannel("A"), Image.new("L", (dsz, dsz), 0), mask))
    return layer


# ---------- фон ----------

def cover(img, focus):
    fx, fy = focus
    scale = max(W / img.width, H / img.height)
    img = img.resize((math.ceil(img.width * scale), math.ceil(img.height * scale)), Image.LANCZOS)
    x = int(min(max(fx * img.width - W / 2, 0), img.width - W))
    y = int(min(max(fy * img.height - H / 2, 0), img.height - H))
    return img.crop((x, y, x + W, y + H))


def open_photo(path):
    if path.lower().endswith((".heic", ".heif")):
        try:
            import pillow_heif  # noqa: F401
            pillow_heif.register_heif_opener()
        except ImportError:
            sys.exit("HEIC не открыть: pip install pillow-heif, или пришли фото как JPEG")
    return ImageOps.exif_transpose(Image.open(path)).convert("RGB")


def find_ffmpeg():
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        return None


VIDEO_EXT = (".mp4", ".mov", ".m4v")


# ---------- кадр ----------

def place(canvas, layer, cx, cy, shadow=None, boxes=None, label=""):
    x, y = int(cx - layer.width / 2), int(cy - layer.height / 2)
    if shadow:
        blur, opacity, offset = shadow
        sh, pad = shadow_of(layer, blur, offset, opacity)
        _paste(canvas, sh, x - pad, y - pad)
    _paste(canvas, layer, x, y)
    if boxes is not None:
        boxes.append((label, x, y, x + layer.width, y + layer.height))


def _paste(canvas, layer, x, y):
    tmp = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    tmp.paste(layer, (x, y), layer)
    canvas.alpha_composite(tmp)


def build_overlay(fr, name, on_photo):
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    text_boxes, shot_boxes = [], []
    for i, s in enumerate(fr.get("shots", [])):
        layer, sh = render_shot(s, f"{name} скрин {i + 1}")
        place(canvas, layer, px(s.get("x", 0.5), W), px(s.get("y", 0.5), H), (sh[0], sh[1], sh[2]), shot_boxes, f"скрин {i + 1}")
    for o in fr.get("ovals", []):
        place(canvas, hand_oval(o), px(o["x"], W), px(o["y"], H))
    for a in fr.get("arrows", []):
        place(canvas, hand_arrow(a), px(a.get("x", 0.5), W), px(a["y"], H))
    for a in fr.get("curves", []):
        place(canvas, hand_curve(a), px(a.get("x", 0.5), W), px(a["y"], H))
    for a in fr.get("pits", []):
        place(canvas, hand_pit(a), px(a.get("x", 0.5), W), px(a["y"], H))
    for b in fr.get("brackets", []):
        place(canvas, hand_brackets(b), px(b.get("x", 0.5), W), px(b["y"], H))
    text_shadow = (18, 0.6, 6) if on_photo else None
    for i, c in enumerate(fr.get("cards", [])):
        layer = render_card(c, f"{name} карточка {i + 1}")
        place(canvas, layer, px(c.get("x", 0.5), W), px(c["y"], H), text_shadow, text_boxes, f"карточка {i + 1}")
    for i, ic in enumerate(fr.get("icons", [])):
        place(canvas, render_icon(ic, f"{name} иконка {i + 1}"), px(ic.get("x", 0.5), W), px(ic["y"], H), text_shadow)
    for b in fr.get("badges", []):
        place(canvas, render_badge(b), px(b.get("x", 0.5), W), px(b["y"], H), text_shadow)
    for i, b in enumerate(fr.get("blocks", [])):
        where = f"{name} блок {i + 1}"
        layers = [render_plate(p, where) for p in b["plates"]]
        block = stack(layers, int(b.get("gap", 14)))
        if b.get("rotate"):
            block = block.rotate(-b["rotate"], resample=Image.BICUBIC, expand=True)
        place(canvas, block, px(b.get("x", 0.5), W), px(b["y"], H), text_shadow, text_boxes, f"блок {i + 1}")
    # проверки: безопасная зона и текст на тексте
    for label, x0, y0, x1, y1 in text_boxes:
        if y0 < SAFE_TOP - 10 or y1 > SAFE_BOTTOM + 10:
            warnings.append(f"{name} {label}: выходит из зоны y {SAFE_TOP}–{SAFE_BOTTOM} (сейчас {y0}–{y1}), его закроют ник или поле ответа")
    for i, a in enumerate(text_boxes):
        for b in text_boxes[i + 1:]:
            if a[1] < b[3] and b[1] < a[3] and a[2] < b[4] and b[2] < a[4]:
                warnings.append(f"{name}: {a[0]} и {b[0]} налезают друг на друга")
    return canvas


def render_frame(fr, out):
    name = str(fr["name"])
    bg = fr.get("bg")
    is_video = bool(bg) and bg.lower().endswith(VIDEO_EXT)
    overlay = build_overlay(fr, name, on_photo=bool(bg))
    if not bg:
        img = Image.new("RGBA", (W, H), BG + (255,))
        img.alpha_composite(overlay)
        path = os.path.join(out, f"{name}.png")
        img.convert("RGB").save(path, optimize=True)
        return path
    if not is_video:
        img = cover(open_photo(bg), fr.get("focus", [0.5, 0.5])).convert("RGBA")
        img.alpha_composite(overlay)
        path = os.path.join(out, f"{name}.jpg")
        img.convert("RGB").save(path, quality=95)
        return path
    ov_path = os.path.join(out, f"{name}_текст.png")
    overlay.save(ov_path)
    ff = find_ffmpeg()
    if not ff:
        warnings.append(f"{name}: нет ffmpeg (pip install imageio-ffmpeg) — отдан только слой текста {ov_path}, подписи ставь в редакторе")
        return ov_path
    path = os.path.join(out, f"{name}.mp4")
    cmd = [ff, "-y", "-loglevel", "error"]
    if fr.get("loop"):
        if not fr.get("dur"):
            warnings.append(f"{name}: для loop нужен dur (сколько секунд выдать)")
        else:
            cmd += ["-stream_loop", "-1"]
    if fr.get("from"):
        cmd += ["-ss", str(fr["from"])]
    if fr.get("dur"):
        cmd += ["-t", str(fr["dur"])]
    cmd += ["-i", bg, "-i", ov_path, "-filter_complex",
            f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1[v];[v][1:v]overlay=0:0,format=yuv420p",
            *(["-c:a", "aac", "-b:a", "128k"] if fr.get("audio") else ["-an"]),
            "-c:v", "libx264", "-crf", "17", "-preset", "medium", "-movflags", "+faststart", path]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        warnings.append(f"{name}: ffmpeg не собрал видео ({r.stderr.strip()[-200:]}); отдан слой текста {ov_path}")
        return ov_path
    if fr.get("dur") and float(fr["dur"]) > 15:
        warnings.append(f"{name}: видео длиннее 15 с, Instagram разрежет его на несколько сторис")
    return path


def contact_sheet(paths, out):
    thumbs = []
    for p in paths:
        if p.endswith((".png", ".jpg")) and not p.endswith("_текст.png"):
            im = Image.open(p).convert("RGB")
        elif p.endswith(".mp4"):
            ff = find_ffmpeg()
            tmp = p[:-4] + "_кадр.jpg"
            subprocess.run([ff, "-y", "-loglevel", "error", "-ss", "0.5", "-i", p, "-frames:v", "1", tmp])
            if not os.path.exists(tmp):
                continue
            im = Image.open(tmp).convert("RGB")
            os.remove(tmp)
        else:
            continue
        thumbs.append(im.resize((270, 480)))
    if not thumbs:
        return None
    cols = min(len(thumbs), 6)
    rows = math.ceil(len(thumbs) / cols)
    sheet = Image.new("RGB", (cols * 280 + 10, rows * 490 + 10), (20, 20, 20))
    for i, t in enumerate(thumbs):
        sheet.paste(t, (10 + (i % cols) * 280, 10 + (i // cols) * 490))
    path = os.path.join(out, "_все_кадры.jpg")
    sheet.save(path, quality=88)
    return path


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    spec_path = sys.argv[1]
    only = sys.argv[sys.argv.index("--only") + 1] if "--only" in sys.argv else None
    with open(spec_path, encoding="utf-8") as f:
        spec = json.load(f)
    base = os.path.dirname(os.path.abspath(spec_path))
    os.chdir(base)
    out = spec.get("out", "out")
    os.makedirs(out, exist_ok=True)
    paths = []
    for fr in spec["frames"]:
        if only and str(fr["name"]) != only:
            continue
        p = render_frame(fr, out)
        paths.append(p)
        print("готово:", p)
    sheet = contact_sheet(paths, out)
    if sheet:
        print("лист всех кадров:", sheet)
    for w in dict.fromkeys(warnings):
        print("ВНИМАНИЕ:", w)


if __name__ == "__main__":
    main()
