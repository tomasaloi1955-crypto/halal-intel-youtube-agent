# essay.py — рубрика «Минусы обычной школы»: раз в неделю ролик-история о том, чем плоха
# обычная школа, и короткий призыв в Tamra.
#
# Формат взят с образца, который прислала основательница (декабрь 2026): плоская 2D-картинка,
# смена сцены каждые 5–8 секунд, крупное число сверху, субтитры по 2–3 слова с подсветкой
# текущего слова. Своё: голос учительницы Sulafat (как в уроках), без музыки, персонажи без лиц,
# в конце призыв в Tamra.
#
# Тексты — tamra/essay_bank.py (написаны заранее, нейросеть их не пишет).
# Голос — tamra.lessons.tts (Gemini TTS, Sulafat), по одной фразе.
#
# Проверка без ключа:  TAMRA_LESSON_FAKE_TTS=1 python -m tamra.essay --n 0 --out output/essay0.mp4
import argparse
import array
import hashlib
import math
import os
import random
import re
import subprocess
import wave

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from tamra import essay_bank
from tamra.lessons import SR, _pcm, _speakable, tts

W, H, FPS = 1080, 1920, 30
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

EMERALD = (15, 110, 86)
EMERALD_DK = (7, 52, 41)
GOLD = (239, 159, 39)
CREAM = (255, 250, 240)
INK = (20, 24, 30)
WHITE = (255, 255, 255)
SKIN = (226, 183, 146)
RED = (214, 72, 64)

UNIFORMS = [(52, 64, 98), (60, 72, 110), (48, 58, 88)]
HIJABS = [(222, 214, 200), (120, 96, 140), (70, 110, 130), (180, 120, 110)]

RUBRIC = "Минусы обычной школы"
CUR = {}  # текущий шаг сценария (для сцен, которым нужны mark/girl)


def _ff(names):
    for n in names:
        p = n if os.path.isabs(n) else os.path.join(_ROOT, n)
        if os.path.exists(p):
            return p
    return None


F_HEAVY = _ff(["brand/fonts/Montserrat-ExtraBold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"])
F_BOLD = _ff(["brand/fonts/Montserrat-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"])
_fc = {}


def font(size, heavy=True):
    k = (size, heavy)
    if k not in _fc:
        _fc[k] = ImageFont.truetype(F_HEAVY if heavy else F_BOLD, size)
    return _fc[k]


def ease(x):
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def lerp(a, b, k):
    return tuple(int(a[i] + (b[i] - a[i]) * k) for i in range(len(a)))


def vgrad(top, bot):
    im = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(im)
    for y in range(0, H, 4):
        d.rectangle((0, y, W, y + 4), fill=lerp(top, bot, y / H))
    return im


_bg_cache = {}


def bg(top, bot):
    k = (top, bot)
    if k not in _bg_cache:
        _bg_cache[k] = vgrad(top, bot)
    return _bg_cache[k].copy()


# ── персонажи (без лиц) ────────────────────────────────────────────────────

def kid(d, x, y, s=1.0, shirt=UNIFORMS[0], girl=False, hijab=HIJABS[0], bag=False, sit=False):
    """y — линия ног (или сиденья, если sit)."""
    S = s
    if not sit:
        d.rounded_rectangle((x - 20 * S, y - 62 * S, x - 4 * S, y), 6 * S, fill=(70, 74, 84))
        d.rounded_rectangle((x + 4 * S, y - 62 * S, x + 20 * S, y), 6 * S, fill=(70, 74, 84))
        top = y - 62 * S
    else:
        top = y
    if girl:
        d.polygon([(x - 30 * S, top - 80 * S), (x + 30 * S, top - 80 * S), (x + 40 * S, top + (0 if sit else 30) * S),
                   (x - 40 * S, top + (0 if sit else 30) * S)], fill=shirt)
    else:
        d.rounded_rectangle((x - 30 * S, top - 82 * S, x + 30 * S, top + 4 * S), 14 * S, fill=shirt)
    if bag:
        d.rounded_rectangle((x + 22 * S, top - 74 * S, x + 50 * S, top - 24 * S), 8 * S, fill=GOLD)
    hy = top - 112 * S
    if girl:
        d.ellipse((x - 34 * S, hy - 36 * S, x + 34 * S, hy + 40 * S), fill=hijab)
        d.ellipse((x - 21 * S, hy - 22 * S, x + 21 * S, hy + 22 * S), fill=SKIN)
    else:
        d.ellipse((x - 26 * S, hy - 28 * S, x + 26 * S, hy + 26 * S), fill=SKIN)
        d.chord((x - 27 * S, hy - 30 * S, x + 27 * S, hy + 14 * S), 180, 360, fill=(60, 44, 34))


def adult(d, x, y, s=1.0, dress=(120, 50, 60), hijab=(230, 222, 210), man=False):
    S = s
    if man:
        d.rounded_rectangle((x - 22 * S, y - 110 * S, x - 4 * S, y), 6 * S, fill=(50, 54, 64))
        d.rounded_rectangle((x + 4 * S, y - 110 * S, x + 22 * S, y), 6 * S, fill=(50, 54, 64))
        d.rounded_rectangle((x - 38 * S, y - 230 * S, x + 38 * S, y - 100 * S), 16 * S, fill=dress)
        d.ellipse((x - 30 * S, y - 300 * S, x + 30 * S, y - 238 * S), fill=SKIN)
        d.chord((x - 31 * S, y - 302 * S, x + 31 * S, y - 262 * S), 180, 360, fill=(40, 34, 30))
    else:
        d.polygon([(x - 34 * S, y - 230 * S), (x + 34 * S, y - 230 * S), (x + 60 * S, y), (x - 60 * S, y)], fill=dress)
        d.ellipse((x - 40 * S, y - 312 * S, x + 40 * S, y - 214 * S), fill=hijab)
        d.ellipse((x - 25 * S, y - 296 * S, x + 25 * S, y - 246 * S), fill=SKIN)


def desk(d, x, y, w=150, col=(150, 104, 66)):
    d.rectangle((x - w / 2, y - 14, x + w / 2, y), fill=col)
    d.rectangle((x - w / 2 + 8, y, x - w / 2 + 18, y + 60), fill=(110, 76, 48))
    d.rectangle((x + w / 2 - 18, y, x + w / 2 - 8, y + 60), fill=(110, 76, 48))


def clock(d, cx, cy, r, ang_min, ang_hr=0.0, face=(245, 245, 240)):
    d.ellipse((cx - r - 8, cy - r - 8, cx + r + 8, cy + r + 8), fill=(60, 60, 66))
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=face)
    for i in range(12):
        a = math.radians(i * 30)
        d.line((cx + math.sin(a) * r * 0.82, cy - math.cos(a) * r * 0.82,
                cx + math.sin(a) * r * 0.95, cy - math.cos(a) * r * 0.95), fill=(60, 60, 66), width=max(3, r // 25))
    for ang, ln, wd in ((ang_hr, 0.5, max(6, r // 12)), (ang_min, 0.78, max(4, r // 18))):
        a = math.radians(ang)
        d.line((cx, cy, cx + math.sin(a) * r * ln, cy - math.cos(a) * r * ln), fill=(40, 40, 46), width=wd)
    d.ellipse((cx - r * 0.06, cy - r * 0.06, cx + r * 0.06, cy + r * 0.06), fill=RED)


def text_c(d, xy, text, size, fill, heavy=True, stroke=0, sfill=INK):
    d.text(xy, text, font=font(size, heavy), fill=fill, anchor="mm", stroke_width=stroke, stroke_fill=sfill)


def window(d, x0, y0, x1, y1, sky=(180, 200, 215), frame=(235, 230, 220)):
    d.rectangle((x0, y0, x1, y1), fill=frame)
    d.rectangle((x0 + 14, y0 + 14, x1 - 14, y1 - 14), fill=sky)
    d.line(((x0 + x1) / 2, y0, (x0 + x1) / 2, y1), fill=frame, width=12)
    d.line((x0, (y0 + y1) / 2, x1, (y0 + y1) / 2), fill=frame, width=12)


def palm(d, x, y, s=1.0):
    d.polygon([(x - 8 * s, y), (x + 8 * s, y), (x + 4 * s, y - 220 * s), (x - 4 * s, y - 220 * s)], fill=(130, 90, 50))
    for a in (-70, -35, 0, 35, 70, 110, -110):
        r = math.radians(a - 90)
        ex, ey = x + math.cos(r) * 120 * s, y - 220 * s + math.sin(r) * 70 * s + 30 * s
        d.line((x, y - 220 * s, ex, ey), fill=(46, 150, 90), width=int(26 * s))
    for i in range(5):
        d.ellipse((x - 26 * s + i * 11 * s, y - 210 * s, x - 10 * s + i * 11 * s, y - 188 * s), fill=(150, 80, 30))


# ── сцены: (im, t сек от начала сцены, p 0…1 доля сцены) ───────────────────

def sc_future(t, p):
    im = bg((10, 14, 38), (18, 52, 60))
    d = ImageDraw.Draw(im)
    rnd = random.Random(7)
    for _ in range(90):
        x, y = rnd.randrange(W), rnd.randrange(H)
        tw = 0.5 + 0.5 * math.sin(t * 3 + x)
        c = int(120 + 120 * tw)
        d.ellipse((x - 3, y - 3, x + 3, y + 3), fill=(c, c, min(255, c + 30)))
    for i in range(4):
        r = 240 + i * 90 + (t * 60) % 90
        d.ellipse((W / 2 - r, 900 - r, W / 2 + r, 900 + r), outline=(40, 160, 140), width=3)
    adult(d, W / 2, 1220, 1.5, dress=EMERALD, hijab=(240, 236, 226))
    d.rounded_rectangle((150, 560, 430, 760), 24, outline=(90, 220, 200), width=5)
    for k in range(3):
        d.line((180, 610 + k * 45, 180 + 200 * min(1, ease(p * 2 - k * 0.2)), 610 + k * 45), fill=(90, 220, 200), width=10)
    return im


def sc_building(t, p):
    im = bg((120, 128, 140), (168, 172, 178))
    d = ImageDraw.Draw(im)
    for i, (cx, cy) in enumerate(((200, 380), (760, 300), (980, 450))):
        x = (cx + t * 18 * (1 + i * 0.3)) % (W + 300) - 150
        for dx, dy, r in ((0, 0, 60), (55, 10, 48), (-50, 15, 44)):
            d.ellipse((x + dx - r, cy + dy - r, x + dx + r, cy + dy + r), fill=(96, 100, 110))
    d.rectangle((150, 560, 930, 1260), fill=(132, 136, 142))
    d.rectangle((150, 540, 930, 580), fill=(110, 114, 120))
    for r in range(7):
        for c in range(7):
            x, y = 200 + c * 102, 620 + r * 78
            d.rectangle((x, y, x + 64, y + 48), fill=(70, 80, 96))
    d.rectangle((470, 1110, 610, 1260), fill=(80, 62, 50))
    d.rectangle((0, 1260, W, H), fill=(120, 122, 126))
    for i in range(6):
        prog = (t * 0.16 + i * 0.17) % 1.0
        x = -60 + prog * 600
        if x < 540:
            kid(d, x, 1400 - i % 2 * 30, 1.3, UNIFORMS[i % 3], girl=i % 2 == 0, hijab=HIJABS[i % 4], bag=True)
    return im


def sc_bell(t, p):
    im = bg((70, 20, 24), (120, 34, 36))
    d = ImageDraw.Draw(im)
    for i in range(4):
        r = 220 + ((t * 260 + i * 120) % 480)
        a = max(0, 255 - int(r / 2.8))
        d.ellipse((W / 2 - r, 850 - r, W / 2 + r, 850 + r), outline=(230, 120, 110, a), width=6)
    sh = math.sin(t * 40) * 18
    cx = W / 2 + sh
    d.rectangle((cx - 40, 1010, cx + 40, 1070), fill=(190, 190, 196))
    d.pieslice((cx - 230, 620, cx + 230, 1080), 180, 360, fill=(200, 40, 40))
    d.rectangle((cx - 230, 846, cx + 230, 1010), fill=(200, 40, 40))
    d.ellipse((cx - 150, 690, cx - 60, 760), fill=(240, 130, 120))
    d.ellipse((cx - 22, 820, cx + 22, 864), fill=(60, 10, 10))
    kid(d, 230, 1420, 1.7, UNIFORMS[1], bag=True)
    d.rectangle((760, 1050, 940, 1400), fill=(110, 120, 130))
    d.rounded_rectangle((812, 1090, 888, 1130), 8, fill=(60, 110, 200))
    text_c(d, (850, 1110), "WC", 30, WHITE)
    return im


def sc_clock(t, p):
    im = bg((24, 58, 66), (16, 34, 40))
    d = ImageDraw.Draw(im)
    clock(d, W / 2, 760, 260, (t * 120) % 360, 300 + t * 10)
    kid(d, W / 2, 1290, 1.8, UNIFORMS[0], sit=True)
    desk(d, W / 2, 1300, 380)
    for i in range(3):
        y = 1050 - ((t * 40 + i * 50) % 150)
        text_c(d, (W / 2 + 140 + i * 30, y), "z", 50 + i * 10, (180, 200, 210))
    return im


def _class(d, t, n_rows=5, n_cols=5, y0=640):
    for r in range(n_rows):
        for c in range(n_cols):
            s = 0.55 + r * 0.12
            x = W / 2 + (c - (n_cols - 1) / 2) * (150 + r * 30)
            y = y0 + r * 150
            bob = math.sin(t * 2 + r + c) * 2
            kid(d, x, y + bob, s, UNIFORMS[(r + c) % 3], girl=(r * 7 + c) % 2 == 0, hijab=HIJABS[(r + c) % 4], sit=True)
            desk(d, x, y + 8, 110 + r * 26)


def sc_rows(t, p):
    im = bg((112, 80, 58), (78, 54, 40))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, W, 520), fill=(64, 80, 84))
    clock(d, 150, 320, 70, (t * 60) % 360, 120)
    _class(d, t)
    return im


def sc_factory(t, p):
    im = bg((90, 60, 110), (220, 150, 110))
    d = ImageDraw.Draw(im)
    d.ellipse((760, 380, 920, 540), fill=(250, 210, 140))
    for i, x in enumerate((260, 420, 700)):
        d.rectangle((x - 30, 440, x + 30, 880), fill=(120, 60, 46))
        for k in range(4):
            q = (t * 0.35 + k * 0.25 + i * 0.1) % 1.0
            r = 30 + q * 60
            d.ellipse((x - r + q * 80, 420 - q * 340 - r, x + r + q * 80, 420 - q * 340 + r), fill=(96, 86, 96))
    d.rectangle((120, 860, 960, 1220), fill=(150, 76, 56))
    for k in range(6):
        d.polygon([(120 + k * 140, 860), (260 + k * 140, 860), (260 + k * 140, 780)], fill=(132, 66, 48))
    for r in range(2):
        for c in range(7):
            d.rounded_rectangle((160 + c * 115, 920 + r * 120, 220 + c * 115, 1000 + r * 120), 20, fill=(250, 200, 110))
    d.rectangle((0, 1220, W, H), fill=(70, 52, 50))
    for i in range(7):
        x = (i * 140 + t * 60) % (W + 140) - 70
        kid(d, x, 1420, 0.9, (80, 70, 64), bag=False)
    return im


def sc_homework(t, p):
    im = bg((90, 64, 44), (60, 42, 30))
    d = ImageDraw.Draw(im)
    window(d, 140, 380, 520, 760, sky=(30, 36, 70), frame=(150, 110, 80))
    d.ellipse((410, 420, 480, 490), fill=(240, 230, 190))
    d.polygon([(760, 380), (800, 380), (880, 560), (680, 560)], fill=(240, 190, 90))
    d.polygon([(680, 560), (880, 560), (1000, 1100), (560, 1100)], fill=(120, 96, 60))
    adult(d, 790, 1420, 1.55, dress=(90, 110, 130), hijab=(200, 190, 175))
    kid(d, 360, 1150, 1.7, UNIFORMS[2], sit=True, girl=CUR.get("girl", False), hijab=HIJABS[1])
    d.rectangle((120, 1100, 1000, 1130), fill=(150, 104, 66))
    d.rectangle((150, 1130, 170, 1400), fill=(110, 76, 48))
    d.rectangle((950, 1130, 970, 1400), fill=(110, 76, 48))
    d.polygon([(260, 1090), (470, 1060), (500, 1096), (290, 1110)], fill=(245, 245, 240))
    clock(d, 900, 260, 70, 0, 330)
    return im


def sc_tamra_home(t, p):
    im = bg((255, 246, 226), (214, 236, 222))
    d = ImageDraw.Draw(im)
    window(d, 600, 330, 960, 760, sky=(170, 215, 240))
    d.ellipse((800, 380, 900, 480), fill=(255, 210, 90))
    palm(d, 200, 1180, 1.6)
    d.rectangle((0, 1180, W, H), fill=(200, 172, 130))
    d.rounded_rectangle((300, 1110, 800, 1140), 10, fill=(160, 110, 70))
    d.rounded_rectangle((360, 830, 740, 1080), 18, fill=(40, 44, 54))
    d.rounded_rectangle((378, 848, 722, 1062), 10, fill=EMERALD)
    text_c(d, (550, 890), "Tamra", 44, CREAM)
    for k in range(3):
        if p * 3.2 > k:
            y = 950 + k * 40
            d.line((420, y, 600, y), fill=(160, 220, 190), width=10)
            d.line((640, y - 2, 655, y + 12), fill=GOLD, width=8)
            d.line((655, y + 12, 685, y - 16), fill=GOLD, width=8)
    d.polygon([(330, 1080), (770, 1080), (800, 1110), (300, 1110)], fill=(70, 74, 84))
    kid(d, 880, 1330, 1.8, (46, 140, 110), girl=True, hijab=(250, 244, 232), sit=True)
    d.rectangle((330, 1140, 350, 1300), fill=(130, 90, 56))
    d.rectangle((750, 1140, 770, 1300), fill=(130, 90, 56))
    return im


def _logo():
    p = os.path.join(_ROOT, "tamra", "assets", "logo.png")
    return Image.open(p).convert("RGBA") if os.path.exists(p) else None


def sc_cta(t, p):
    im = bg(EMERALD, EMERALD_DK)
    d = ImageDraw.Draw(im)
    lg = _logo()
    if lg:
        s = int(220 + 10 * math.sin(t * 3))
        l = lg.resize((s, s), Image.LANCZOS)
        im.paste(l, (W // 2 - s // 2, 560 - s // 2), l)
    text_c(d, (W / 2, 760), "TAMRA SCHOOL", 84, CREAM)
    text_c(d, (W / 2, 840), "онлайн-школа с ИИ-учителями", 38, (190, 230, 210), heavy=False)
    for i, name in enumerate(("Хадижа", "Марьям", "и другие")):
        k = ease(p * 3 - i * 0.4)
        x = 230 + i * 310
        y = 1060 + (1 - k) * 80
        d.rounded_rectangle((x - 130, y - 110, x + 130, y + 110), 30, fill=(20, 80, 64), outline=GOLD, width=4)
        if i < 2:
            adult(d, x, y + 30, 0.5, dress=GOLD, hijab=CREAM)
        else:
            text_c(d, (x, y - 30), "+", 90, GOLD)
        text_c(d, (x, y + 70), name, 36, CREAM)
    return im


def sc_cta_bot(t, p):
    im = bg(EMERALD, EMERALD_DK)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((300, 380, 780, 1260), 60, fill=(24, 26, 32))
    d.rounded_rectangle((322, 410, 758, 1230), 44, fill=(236, 240, 236))
    d.rounded_rectangle((322, 410, 758, 520), 44, fill=(46, 140, 110))
    text_c(d, (540, 466), "Tamra", 44, WHITE)
    k = ease(p * 2.5)
    d.rounded_rectangle((350, 600 + (1 - k) * 40, 730, 760 + (1 - k) * 40), 26, fill=WHITE)
    text_c(d, (540, 650 + (1 - k) * 40), "Бесплатный", 40, INK)
    text_c(d, (540, 710 + (1 - k) * 40), "тест уровня", 40, INK)
    pulse = 1 + 0.04 * math.sin(t * 6)
    bw, bh = 190 * pulse, 50 * pulse
    d.rounded_rectangle((540 - bw, 1000 - bh, 540 + bw, 1000 + bh), 40, fill=GOLD)
    text_c(d, (540, 1000), "Начать", 44, INK)
    text_c(d, (W / 2, 330), essay_bank.BOT, 58, GOLD, stroke=6, sfill=EMERALD_DK)
    return im


def sc_split(t, p):
    im = bg((112, 80, 58), (78, 54, 40))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, W, 560), fill=(64, 80, 84))
    d.rectangle((180, 200, 900, 480), fill=(34, 60, 50))
    desk(d, 290, 1210, 240)
    kid(d, 290, 1220, 1.3, UNIFORMS[0], sit=True)
    desk(d, 790, 1210, 240)
    kid(d, 790, 1220, 1.3, UNIFORMS[1], girl=True, hijab=HIJABS[2], sit=True)
    for i in range(3):
        y = 950 - ((t * 50 + i * 60) % 180)
        text_c(d, (330 + i * 30, y), "z", 54 + i * 10, (200, 214, 220))
    for i in range(3):
        a = t * 2 + i * 2.1
        text_c(d, (790 + math.cos(a) * 120, 860 + math.sin(a) * 50), "?", 90, GOLD, stroke=5)
    text_c(d, (290, 1380), "скучно", 48, CREAM, stroke=5)
    text_c(d, (790, 1380), "непонятно", 48, CREAM, stroke=5)
    return im


def sc_board(t, p):
    im = bg((30, 50, 56), (20, 34, 38))
    d = ImageDraw.Draw(im)
    d.rectangle((90, 360, 990, 900), fill=(120, 84, 50))
    d.rectangle((110, 380, 970, 880), fill=(34, 70, 56))
    n = int(p * 7) + 1
    for k in range(min(n, 6)):
        y = 440 + k * 70
        d.line((150, y, 150 + 600 * (0.6 + 0.4 * ((k * 37) % 10) / 10), y), fill=(220, 230, 220), width=8)
    ax = 160 + (t * 140) % 600
    d.line((140, 960, ax + 120, 960), fill=GOLD, width=14)
    d.polygon([(ax + 120, 935), (ax + 170, 960), (ax + 120, 985)], fill=GOLD)
    text_c(d, (W / 2, 1020), "по плану", 50, GOLD)
    adult(d, 820, 1420, 1.5, dress=(120, 50, 60))
    d.line((760, 1120, 600, 840), fill=(150, 110, 70), width=10)
    for i in range(3):
        kid(d, 180 + i * 150, 1420, 0.9, UNIFORMS[i], girl=i == 1, hijab=HIJABS[1], sit=True)
    return im


def sc_gap(t, p):
    im = bg((40, 44, 70), (26, 28, 44))
    d = ImageDraw.Draw(im)
    labels = ["дроби", "проценты", "уравнения", "функции"]
    for i, lab in enumerate(labels):
        x0, y0 = 140 + i * 200, 1300 - i * 170
        if i == 0:
            d.rectangle((x0, y0, x0 + 200, 1400), outline=(200, 80, 80), width=6)
            for k in range(5):
                d.line((x0 + 20 + k * 36, y0 + 30, x0 + 40 + k * 36, y0 + 80), fill=(200, 80, 80), width=5)
        else:
            col = (110, 120, 150)
            d.rectangle((x0, y0, x0 + 200, 1400), fill=col)
            d.rectangle((x0, y0, x0 + 200, y0 + 16), fill=(140, 150, 180))
        text_c(d, (x0 + 100, y0 - 40), lab, 38, CREAM if i else (240, 110, 100))
    wob = math.sin(t * 5) * 6
    kid(d, 840 + wob, 790, 1.0, UNIFORMS[0])
    text_c(d, (890, 570), "!", 90, GOLD, stroke=5)
    return im


def sc_map(t, p):
    im = bg((230, 244, 236), (200, 228, 214))
    d = ImageDraw.Draw(im)
    subj = ["Матем.", "Русский", "English", "Арабский"]
    gaps = {(0, 2), (1, 3), (3, 1)}
    for r, s in enumerate(subj):
        y = 480 + r * 200
        text_c(d, (190, y + 60), s, 38, EMERALD_DK)
        for c in range(5):
            x = 320 + c * 140
            k = ease(p * 2.4 - (r * 5 + c) * 0.04)
            col = lerp((210, 220, 214), GOLD if (r, c) in gaps else (46, 160, 110), k)
            d.rounded_rectangle((x, y, x + 118, y + 118), 22, fill=col)
    gx, gy = 320 + 2 * 140 + 59, 480 + 59
    r = 100 + 6 * math.sin(t * 4)
    d.ellipse((gx - r, gy - r, gx + r, gy + r), outline=EMERALD_DK, width=14)
    d.line((gx + r * 0.7, gy + r * 0.7, gx + r * 1.6, gy + r * 1.6), fill=EMERALD_DK, width=24)
    d.rounded_rectangle((330, 1300, 750, 1370), 30, fill=GOLD)
    text_c(d, (540, 1335), "пробел найден", 38, INK)
    return im


def sc_night(t, p):
    im = bg((16, 20, 46), (30, 30, 60))
    d = ImageDraw.Draw(im)
    window(d, 620, 300, 980, 700, sky=(10, 14, 40), frame=(70, 70, 100))
    d.ellipse((760, 380, 860, 480), fill=(240, 236, 200))
    d.ellipse((790, 370, 880, 460), fill=(10, 14, 40))
    d.polygon([(330, 600), (360, 600), (520, 1080), (100, 1080)], fill=(70, 66, 40))
    for k in range(7):
        d.rectangle((640, 1080 - (k + 1) * 34, 860 - (k % 3) * 20, 1080 - k * 34), fill=[(170, 60, 60), (60, 110, 160), (200, 160, 60)][k % 3])
    kid(d, 330, 1130, 1.7, UNIFORMS[1], sit=True, girl=CUR.get("girl", False), hijab=HIJABS[1])
    d.rectangle((60, 1080, 1020, 1110), fill=(120, 84, 54))
    d.rectangle((90, 1110, 110, 1400), fill=(90, 64, 40))
    d.rectangle((970, 1110, 990, 1400), fill=(90, 64, 40))
    clock(d, 160, 300, 80, 0, 0, face=(220, 220, 214))
    return im


def sc_paper(t, p):
    im = bg((120, 86, 58), (86, 60, 40))
    d = ImageDraw.Draw(im)
    d.polygon([(200, 500), (880, 470), (930, 1350), (170, 1370)], fill=(248, 248, 244))
    lines = int(p * 9)
    for k in range(min(8, lines)):
        y = 600 + k * 85
        wl = 560 if k % 3 else 420
        for s in range(0, wl, 40):
            d.arc((250 + s, y - 14, 290 + s, y + 14), 0, 180, fill=(60, 70, 120), width=5)
    if p > 0.55:
        k = ease((p - 0.55) * 4)
        d.ellipse((640, 1080, 640 + 230 * k, 1080 + 230 * k), outline=RED, width=12)
        if k > 0.6:
            text_c(d, (755, 1195), CUR.get("mark", "3"), 150, RED)
    return im


def sc_curve(t, p):
    im = bg((24, 34, 52), (16, 22, 34))
    d = ImageDraw.Draw(im)
    x0, y0, x1, y1 = 160, 460, 940, 1220
    d.line((x0, y0, x0, y1), fill=(200, 210, 220), width=6)
    d.line((x0, y1, x1, y1), fill=(200, 210, 220), width=6)
    text_c(d, (x0 + 60, y0 - 40), "помню", 36, (200, 210, 220))
    for lab, fx in (("день 1", 0.08), ("неделя", 0.85)):
        text_c(d, (x0 + (x1 - x0) * fx, y1 + 50), lab, 34, (200, 210, 220))
    pts = []
    n = int(60 * ease(p * 1.6))
    for i in range(n + 1):
        u = i / 60
        v = 0.2 + 0.8 * math.exp(-u * 4.5)
        pts.append((x0 + u * (x1 - x0), y1 - v * (y1 - y0)))
    if len(pts) > 1:
        d.line(pts, fill=GOLD, width=14, joint="curve")
        d.ellipse((pts[-1][0] - 16, pts[-1][1] - 16, pts[-1][0] + 16, pts[-1][1] + 16), fill=GOLD)
    return im


def sc_mastery(t, p):
    im = bg((230, 244, 236), (200, 228, 214))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((140, 440, 940, 1000), 40, fill=WHITE, outline=EMERALD, width=6)
    text_c(d, (540, 510), "Тема: дроби", 48, EMERALD_DK)
    marks = ["ok", "ok", "x", "ok", "ok"]
    for i, m in enumerate(marks):
        if p * 6 > i:
            x = 230 + i * 155
            col = (46, 160, 110) if m == "ok" else RED
            d.ellipse((x - 55, 640, x + 55, 750), fill=col)
            if m == "ok":
                d.line((x - 26, 698, x - 6, 722), fill=WHITE, width=12)
                d.line((x - 6, 722, x + 30, 672), fill=WHITE, width=12)
            else:
                d.line((x - 24, 672, x + 24, 720), fill=WHITE, width=12)
                d.line((x + 24, 672, x - 24, 720), fill=WHITE, width=12)
    if p > 0.6:
        k = ease((p - 0.6) * 3)
        d.rounded_rectangle((300, 820 + (1 - k) * 60, 780, 940 + (1 - k) * 60), 30, fill=GOLD)
        text_c(d, (540, 880 + (1 - k) * 60), "Тема понята", 46, INK)
    kid(d, 540, 1420, 1.8, (46, 140, 110), girl=True, hijab=(250, 244, 232))
    return im


def sc_report(t, p):
    im = bg((255, 246, 226), (236, 226, 206))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((280, 360, 800, 1340), 60, fill=(24, 26, 32))
    d.rounded_rectangle((302, 390, 778, 1310), 44, fill=(236, 240, 236))
    text_c(d, (540, 470), "21:00", 80, (60, 64, 70))
    k = ease(p * 2.2)
    y = 620 + (1 - k) * -120
    d.rounded_rectangle((322, y, 758, y + 300), 30, fill=WHITE, outline=EMERALD, width=4)
    text_c(d, (540, y + 50), "Отчёт Tamra", 40, EMERALD_DK)
    for i, s in enumerate(("Занимался", "Освоено: дроби", "Цель дня")):
        yy = y + 105 + i * 60
        d.text((356, yy), s, font=font(32, False), fill=INK)
        d.line((700, yy + 22, 712, yy + 34), fill=(46, 160, 110), width=7)
        d.line((712, yy + 34, 734, yy + 6), fill=(46, 160, 110), width=7)
    return im


def sc_grade(t, p):
    im = bg((210, 200, 180), (180, 168, 146))
    d = ImageDraw.Draw(im)
    d.rectangle((140, 440, 940, 1360), fill=(250, 248, 238))
    for k in range(10):
        y = 520 + k * 80
        d.line((170, y, 910, y), fill=(170, 190, 220), width=3)
    d.line((700, 460, 700, 1340), fill=(230, 130, 130), width=4)
    d.text((190, 545), "Математика", font=font(42), fill=(60, 70, 120))
    k = ease(p * 2)
    s = int(260 * (0.6 + 0.4 * k))
    text_c(d, (810, 640), CUR.get("mark", "3"), s, RED)
    return im


def sc_questions(t, p):
    im = bg((44, 40, 70), (28, 26, 46))
    d = ImageDraw.Draw(im)
    kid(d, 540, 1400, 1.6, UNIFORMS[0], bag=True)
    items = ["дроби?", "таблица ×?", "скорость?"]
    for i, s in enumerate(items):
        if p * 4 > i + 0.3:
            a = -2.4 + i * 1.2 + math.sin(t * 2 + i) * 0.08
            x, y = 540 + math.cos(a) * 330, 820 + math.sin(a) * 260
            d.rounded_rectangle((x - 170, y - 55, x + 170, y + 55), 40, fill=(250, 246, 236))
            text_c(d, (x, y), s, 44, INK)
    return im


def sc_garden(t, p):
    im = bg((180, 222, 240), (236, 226, 190))
    d = ImageDraw.Draw(im)
    d.ellipse((780, 300, 920, 440), fill=(255, 214, 100))
    d.rectangle((0, 1260, W, H), fill=(214, 186, 130))
    for i, x in enumerate((200, 470, 740, 960)):
        s = 1.3 * ease(p * 2.2 - i * 0.25)
        if s > 0.05:
            palm(d, x, 1270, s)
    kid(d, 380, 1420, 1.6, (46, 140, 110), bag=True)
    for i in range(5):
        y = 900 + ((t * 120 + i * 90) % 300)
        d.ellipse((600 + i * 40, y, 630 + i * 40, y + 42), fill=(150, 80, 30))
    return im


def sc_sleep_desk(t, p):
    im = bg((86, 64, 48), (60, 44, 34))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, W, 600), fill=(60, 74, 78))
    d.rectangle((140, 180, 940, 520), fill=(34, 64, 52))
    for k in range(4):
        d.line((190, 250 + k * 65, 190 + 520 - k * 60, 250 + k * 65), fill=(210, 220, 210), width=7)
    text_c(d, (760, 300), "1812", 56, (230, 236, 226))
    clock(d, 980, 120, 60, (t * 40) % 360, 200)
    # ученик лёг на парту: туловище наклонено, голова на руках
    x, y = 540, 1150
    d.rounded_rectangle((x - 70, y - 150, x + 70, y - 20), 30, fill=UNIFORMS[0])
    d.ellipse((x - 120, y - 120, x - 20, y - 30), fill=SKIN)
    d.chord((x - 122, y - 124, x - 18, y - 60), 180, 360, fill=(60, 44, 34))
    d.rounded_rectangle((x - 190, y - 60, x + 40, y - 20), 20, fill=UNIFORMS[0])
    desk(d, x, y, 520)
    for i in range(3):
        yy = 950 - ((t * 45 + i * 60) % 180)
        text_c(d, (x - 120 + i * 40, yy), "z", 60 + i * 14, (220, 226, 230), stroke=4)
    return im


def sc_stat(t, p):
    im = bg((26, 34, 54), (16, 22, 36))
    d = ImageDraw.Draw(im)
    src = CUR.get("src")
    if src:
        text_c(d, (W / 2, 470), "источник: " + src, 34, (170, 184, 200), heavy=False)
    # условная картинка «из многих»: ряд человечков, часть подсвечена
    n, lit = 12, 4
    for i in range(n):
        r, c = divmod(i, 4)
        x, y = 270 + c * 180, 760 + r * 250
        on = i < lit and p * 3 > i * 0.25
        col = GOLD if on else (90, 100, 120)
        d.ellipse((x - 38, y - 150, x + 38, y - 74), fill=col)
        d.rounded_rectangle((x - 50, y - 70, x + 50, y + 40), 30, fill=col)
    return im


def sc_morning(t, p):
    im = bg((20, 26, 56), (40, 44, 80))
    d = ImageDraw.Draw(im)
    window(d, 620, 300, 960, 700, sky=(14, 18, 46), frame=(80, 80, 110))
    for i in range(6):
        d.ellipse((660 + i * 47, 340 + (i * 53) % 200, 666 + i * 47, 346 + (i * 53) % 200), fill=(220, 220, 240))
    d.rectangle((0, 1250, W, H), fill=(56, 54, 80))
    # будильник трясётся
    sh = math.sin(t * 50) * 8 if (t % 1.2) < 0.7 else 0
    clock(d, 230 + sh, 520, 110, 180, 195)
    d.ellipse((140 + sh, 380, 200 + sh, 430), fill=(200, 60, 60))
    d.ellipse((260 + sh, 380, 320 + sh, 430), fill=(200, 60, 60))
    girl = CUR.get("girl", False)
    kid(d, 470, 1400, 1.9, UNIFORMS[0], girl=girl, hijab=HIJABS[1], bag=True)
    d.ellipse((440, 1040, 520, 1090), outline=(240, 120, 110), width=6)  # «болит»
    d.rectangle((760, 900, 1000, 1400), fill=(110, 90, 70))
    d.ellipse((960, 1140, 980, 1160), fill=GOLD)
    return im


def sc_bully(t, p):
    im = bg((70, 80, 96), (46, 52, 64))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 1300, W, H), fill=(90, 96, 104))
    kid(d, 540, 1360, 1.8, UNIFORMS[2], girl=True, hijab=HIJABS[0], bag=True)
    for i, (x, y) in enumerate(((190, 1300), (320, 1420), (780, 1420), (900, 1300))):
        lean = math.sin(t * 6 + i) * 6
        kid(d, x + lean, y, 1.3, UNIFORMS[i % 3])
        if (t * 2 + i) % 2 < 1.4:
            d.rounded_rectangle((x - 80, y - 330, x + 80, y - 250), 30, fill=(250, 246, 236))
            text_c(d, (x, y - 290), "ха-ха", 38, INK)
    d.line((310, 1220, 470, 1180), fill=SKIN, width=18)  # тянут за платок
    return im


def sc_chat(t, p):
    im = bg((30, 34, 50), (20, 22, 34))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((250, 330, 830, 1390), 60, fill=(24, 26, 32))
    d.rounded_rectangle((272, 360, 808, 1360), 44, fill=(220, 228, 236))
    d.rounded_rectangle((272, 360, 808, 460), 44, fill=(70, 120, 180))
    text_c(d, (540, 410), "Чат 5 «Б»", 40, WHITE)
    d.rounded_rectangle((300, 500, 640, 800), 24, fill=(160, 168, 180))
    d.ellipse((420, 560, 520, 660), fill=HIJABS[0])
    d.ellipse((440, 580, 500, 640), fill=SKIN)
    d.rounded_rectangle((330, 700, 610, 760), 16, fill=(240, 120, 110))
    for i in range(6):
        if p * 7 > i:
            x = 320 + (i % 3) * 160
            y = 840 + (i // 3) * 110
            d.rounded_rectangle((x, y, x + 140, y + 80), 30, fill=WHITE if i % 2 else (210, 240, 210))
            text_c(d, (x + 70, y + 40), "ха-ха" if i % 2 == 0 else "лол", 32, INK)
    return im


def sc_teacher_shrug(t, p):
    im = bg((44, 60, 64), (28, 38, 42))
    d = ImageDraw.Draw(im)
    d.rectangle((90, 300, 990, 760), fill=(34, 70, 56))
    adult(d, 650, 1420, 1.7, dress=(120, 50, 60))
    up = 10 * math.sin(t * 3)
    d.line((560, 1010, 470, 950 + up), fill=(120, 50, 60), width=34)
    d.line((740, 1010, 830, 950 + up), fill=(120, 50, 60), width=34)
    d.rounded_rectangle((150, 820, 600, 960), 40, fill=(250, 246, 236))
    text_c(d, (375, 865), "не обращай", 40, INK)
    text_c(d, (375, 915), "внимания", 40, INK)
    kid(d, 230, 1420, 1.3, UNIFORMS[2], girl=True, hijab=HIJABS[0])
    return im


def sc_alone(t, p):
    im = bg((60, 66, 84), (38, 42, 56))
    d = ImageDraw.Draw(im)
    window(d, 140, 330, 940, 900, sky=(150, 170, 190), frame=(110, 116, 130))
    for i in range(5):
        x = 260 + ((t * 60 + i * 140) % 600)
        kid(d, x, 820, 0.6, (90, 100, 120))
    d.rectangle((0, 1300, W, H), fill=(70, 74, 88))
    d.rectangle((300, 1220, 780, 1250), fill=(120, 90, 60))
    kid(d, 540, 1220, 1.7, UNIFORMS[1], girl=CUR.get("girl", True), hijab=HIJABS[0], sit=True)
    return im


def sc_raise_hand(t, p):
    im = bg((112, 80, 58), (78, 54, 40))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, W, 520), fill=(64, 80, 84))
    _class(d, t, n_rows=3, n_cols=5, y0=600)
    kid(d, 540, 1320, 2.0, UNIFORMS[0], sit=True)
    h = 60 + 40 * (0.5 + 0.5 * math.sin(t * 2.5))
    d.line((600, 1150, 640, 1150 - h), fill=UNIFORMS[0], width=26)
    d.ellipse((622, 1130 - h - 22, 662, 1130 - h + 18), fill=SKIN)
    desk(d, 540, 1330, 420)
    text_c(d, (760, 920), "?", 110, GOLD, stroke=6)
    return im


def sc_yell(t, p):
    im = bg((90, 30, 34), (50, 18, 22))
    d = ImageDraw.Draw(im)
    d.rectangle((90, 300, 990, 720), fill=(34, 70, 56))
    adult(d, 760, 1420, 1.9, dress=(120, 50, 60))
    sh = math.sin(t * 30) * 8
    pts = []
    cx, cy = 420 + sh, 820
    for i in range(24):
        a = i / 24 * 2 * math.pi
        r = 230 if i % 2 == 0 else 170
        pts.append((cx + math.cos(a) * r * 1.2, cy + math.sin(a) * r * 0.7))
    d.polygon(pts, fill=(250, 240, 220))
    text_c(d, (cx, cy), "!!!", 120, RED)
    k = 1.0 - 0.25 * ease(p * 1.5)
    kid(d, 280, 1420, 1.5 * k, UNIFORMS[0], bag=True)
    return im


def sc_books(t, p):
    im = bg((240, 232, 214), (214, 200, 176))
    d = ImageDraw.Draw(im)
    for k in range(6):
        w = 520 - k * 18
        y = 1180 - k * 70
        d.rectangle((540 - w / 2, y - 62, 540 + w / 2, y), fill=[(120, 60, 50), (60, 90, 130), (150, 120, 60), (80, 110, 80)][k % 4])
        d.rectangle((540 - w / 2 + 20, y - 46, 540 + w / 2 - 20, y - 40), fill=(230, 220, 190))
    d.rectangle((240, 500, 840, 760), fill=(250, 248, 238))
    for k in range(7):
        d.line((270, 530 + k * 32, 810 - (k * 37) % 120, 530 + k * 32), fill=(110, 110, 120), width=5)
    for i in range(3):
        a = t * 1.8 + i * 2.1
        text_c(d, (540 + math.cos(a) * 330, 640 + math.sin(a) * 150), "?", 90, RED, stroke=5)
    kid(d, 540, 1500, 1.4, UNIFORMS[2], girl=CUR.get("girl", False), hijab=HIJABS[1])
    return im


def sc_crush(t, p):
    im = bg((112, 80, 58), (78, 54, 40))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, W, 560), fill=(64, 80, 84))
    d.rectangle((140, 160, 940, 500), fill=(34, 64, 52))
    text_c(d, (540, 330), "a² + b² = c²", 70, (230, 236, 226))
    kid(d, 280, 1220, 1.7, UNIFORMS[0], sit=True)
    desk(d, 280, 1230, 330)
    kid(d, 800, 1220, 1.7, UNIFORMS[2], girl=True, hijab=HIJABS[2], sit=True)
    desk(d, 800, 1230, 330)
    for i in range(8):
        q = (i / 8 + t * 0.3) % 1.0
        x = 330 + q * 400
        y = 1000 - math.sin(q * math.pi) * 120
        d.ellipse((x - 9, y - 9, x + 9, y + 9), fill=GOLD)
    q = (t * 0.4) % 1.0
    nx = 330 + q * 420
    d.rectangle((nx - 30, 1100 - 20, nx + 30, 1100 + 20), fill=(250, 248, 238))
    return im


def sc_phone(t, p):
    im = bg((214, 236, 222), (255, 246, 226))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((330, 330, 750, 1130), 50, fill=(24, 26, 32))
    d.rounded_rectangle((350, 360, 730, 1100), 36, fill=(236, 240, 236))
    for i, w in enumerate((300, 250, 280)):
        if p * 4 > i:
            y = 430 + i * 150
            d.rounded_rectangle((380, y, 380 + w, y + 110), 30, fill=(46, 160, 110) if i % 2 == 0 else WHITE)
    for k in range(4):
        r = 60 + ((t * 80 + k * 30) % 120)
        d.ellipse((480 - r * 0.6, 1180 - r * 0.2, 600 + r * 0.6, 1180 + r * 0.2), outline=(220, 250, 230), width=3)
    kid(d, 820, 1500, 1.5, (46, 140, 110))
    return im


def sc_peers(t, p):
    im = bg((70, 76, 90), (46, 50, 60))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 1300, W, H), fill=(84, 86, 94))
    for i, x in enumerate((220, 420, 640)):
        kid(d, x, 1380, 1.4, (80, 70, 64))
        if (t * 1.5 + i) % 2 < 1.3:
            d.rounded_rectangle((x - 80, 860, x + 80, 940), 30, fill=(250, 246, 236))
            text_c(d, (x, 900), "#@!", 40, RED)
    kid(d, 880, 1420, 1.1, UNIFORMS[0], bag=True)
    text_c(d, (880, 1060), "?", 80, GOLD, stroke=5)
    return im


def sc_peers_phone(t, p):
    im = bg((40, 40, 56), (24, 24, 34))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 1300, W, H), fill=(54, 54, 66))
    kid(d, 380, 1380, 1.6, (80, 70, 64))
    kid(d, 560, 1380, 1.6, (90, 76, 70))
    glow = 0.5 + 0.5 * math.sin(t * 4)
    d.rounded_rectangle((430, 1000, 510, 1120), 14, fill=lerp((80, 120, 200), (170, 200, 255), glow))
    kid(d, 820, 1420, 1.1, UNIFORMS[0], bag=True)
    return im


def sc_question(t, p):
    im = bg((30, 30, 46), (18, 18, 28))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((90, 620, 470, 1200), 40, fill=(214, 236, 222))
    adult(d, 230, 1180, 1.1, dress=EMERALD)
    kid(d, 360, 1180, 0.9, (46, 140, 110))
    d.rounded_rectangle((610, 620, 990, 1200), 40, fill=(90, 92, 104))
    for i, x in enumerate((690, 800, 910)):
        kid(d, x, 1180, 0.9, (80, 70, 64))
    text_c(d, (280, 1260), "семья", 46, CREAM)
    text_c(d, (800, 1260), "коридор", 46, CREAM)
    k = math.sin(t * 2)
    kid(d, 540 + k * 40, 1500, 1.1, UNIFORMS[0], bag=True)
    return im


SCENES = {k[3:]: v for k, v in globals().items() if k.startswith("sc_")}


# ── субтитры, надписи, шапка ──────────────────────────────────────────────

def _words_timed(text, start, end):
    words = text.split()
    wts = [len(re.sub(r"\W", "", w)) + 2 + (3 if re.search(r"[.,!?—:]$", w) else 0) for w in words]
    tot = sum(wts) or 1
    out, t = [], start
    for w, k in zip(words, wts):
        dur = (end - start) * k / tot
        out.append((w, t, t + dur))
        t += dur
    return out


def _chunks(timed):
    out, cur = [], []
    for item in timed:
        cur.append(item)
        txt = " ".join(w for w, _, _ in cur)
        if len(cur) >= 3 or len(txt) >= 16 or re.search(r"[.!?:]$", item[0]):
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return out


_cap_cache = {}


def caption_img(words, active):
    key = (tuple(words), active)
    if key in _cap_cache:
        return _cap_cache[key]
    f = font(76)
    up = [w.upper() for w in words]
    d0 = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    space = d0.textlength(" ", font=f)
    widths = [d0.textlength(w, font=f) for w in up]
    lines, cur, cw = [], [], 0
    for i, w in enumerate(widths):
        if cur and cw + space + w > W - 140:
            lines.append(cur)
            cur, cw = [], 0
        cw += (space if cur else 0) + w
        cur.append(i)
    lines.append(cur)
    lh = 96
    im = Image.new("RGBA", (W, lh * len(lines) + 60), (0, 0, 0, 0))
    glow = Image.new("RGBA", im.size, (0, 0, 0, 0))
    dg, dt = ImageDraw.Draw(glow), ImageDraw.Draw(im)
    for li, idxs in enumerate(lines):
        tw = sum(widths[i] for i in idxs) + space * (len(idxs) - 1)
        x = (W - tw) / 2
        y = 30 + li * lh
        for i in idxs:
            dg.text((x, y), up[i], font=f, fill=(20, 160, 120, 255), stroke_width=16, stroke_fill=(20, 160, 120, 255))
            x += widths[i] + space
    glow = glow.filter(ImageFilter.GaussianBlur(14))
    for li, idxs in enumerate(lines):
        tw = sum(widths[i] for i in idxs) + space * (len(idxs) - 1)
        x = (W - tw) / 2
        y = 30 + li * lh
        for i in idxs:
            dt.text((x, y), up[i], font=f, fill=GOLD if i == active else WHITE, stroke_width=7,
                    stroke_fill=(10, 22, 20))
            x += widths[i] + space
    out = Image.alpha_composite(glow, im)
    _cap_cache[key] = out
    return out


_big_cache = {}


def big_img(text):
    if text not in _big_cache:
        f = font(150 if len(text) <= 8 else 96)
        d0 = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        tw = d0.textlength(text, font=f)
        im = Image.new("RGBA", (int(tw) + 80, 220), (0, 0, 0, 0))
        ImageDraw.Draw(im).text((40, 110), text, font=f, fill=GOLD, anchor="lm", stroke_width=10,
                                stroke_fill=(16, 20, 26))
        _big_cache[text] = im
    return _big_cache[text]


_head = None


def header():
    global _head
    if _head is None:
        im = Image.new("RGBA", (W, 160), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        f = font(30, False)
        lab = RUBRIC
        tw = d.textlength(lab, font=f)
        lg = _logo()
        x0 = (W - (tw + 130)) / 2
        d.rounded_rectangle((x0, 60, x0 + tw + 130, 124), 32, fill=(10, 40, 32, 215))
        if lg:
            l = lg.resize((46, 46), Image.LANCZOS)
            im.paste(l, (int(x0 + 18), 69), l)
        d.text((x0 + 80, 92), lab, font=f, fill=CREAM, anchor="lm")
        _head = im
    return _head


# ── сборка ────────────────────────────────────────────────────────────────

def build(ep, workdir, out_path):
    os.makedirs(workdir, exist_ok=True)
    beats = ep["beats"]
    segs, tl, t = [], [], 0.3
    for i, b in enumerate(beats):
        path = os.path.join(workdir, f"e{i:02d}_{hashlib.md5(b['say'].encode()).hexdigest()[:8]}.wav")
        if os.path.exists(path):
            with wave.open(path) as w:
                pcm = array.array("h", w.readframes(w.getnframes()))
        else:
            pcm = _pcm(tts(_speakable(b["say"])), path)
        dur = len(pcm) / SR
        segs.append((pcm, t))
        tl.append({"b": b, "start": t, "end": t + dur, "chunks": _chunks(_words_timed(b["say"], t, t + dur))})
        t += dur + 0.35
    total = t + 0.8
    buf = array.array("h", bytes(int(total * SR) * 2))
    for pcm, st in segs:
        o = int(st * SR)
        buf[o:o + len(pcm)] = pcm[:len(buf) - o]
    voice = os.path.join(workdir, "voice.wav")
    with wave.open(voice, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(buf.tobytes())

    proc = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
         "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", voice,
         "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "160k", "-af", "loudnorm=I=-16:TP=-1.5",
         "-movflags", "+faststart", "-shortest", out_path], stdin=subprocess.PIPE)
    for fr in range(int(total * FPS)):
        now = fr / FPS
        idx = 0
        for i, s in enumerate(tl):
            if now >= s["start"] - 0.2:
                idx = i
        seg = tl[idx]
        nxt = tl[idx + 1]["start"] - 0.2 if idx + 1 < len(tl) else total
        st = seg["start"] - 0.2
        tt = now - st
        p = max(0.0, min(1.0, tt / max(0.5, nxt - st)))
        scene = SCENES.get(seg["b"]["scene"], sc_rows)
        CUR.clear()
        CUR.update(seg["b"])
        im = scene(tt, p)
        z = 1.0 + 0.05 * p
        if z > 1.001:
            cw, ch = int(W / z), int(H / z)
            im = im.crop(((W - cw) // 2, (H - ch) // 2, (W - cw) // 2 + cw, (H - ch) // 2 + ch)).resize((W, H))
        im = im.convert("RGBA")
        if tt < 0.18:  # короткая вспышка-переход между сценами
            im = Image.blend(im, Image.new("RGBA", (W, H), (255, 255, 255, 255)), 0.35 * (1 - tt / 0.18))
        im.alpha_composite(header(), (0, 0))
        if seg["b"].get("big"):
            bi = big_img(seg["b"]["big"])
            k = ease(tt / 0.3)
            if k < 1:
                bi = bi.resize((max(1, int(bi.width * (0.7 + 0.3 * k))), max(1, int(bi.height * (0.7 + 0.3 * k)))))
            im.alpha_composite(bi, ((W - bi.width) // 2, 230 + (220 - bi.height) // 2))
        if seg["start"] - 0.05 <= now <= seg["end"] + 0.25:
            for ch in seg["chunks"]:
                if ch[0][1] - 0.05 <= now <= ch[-1][2] + 0.2 or (ch is seg["chunks"][-1] and now > ch[-1][2]):
                    if now > ch[-1][2] + 0.2 and ch is not seg["chunks"][-1]:
                        continue
                    act = max([i for i, (_, a, _) in enumerate(ch) if a <= now] or [0])
                    ci = caption_img([w for w, _, _ in ch], act)
                    im.alpha_composite(ci, (0, 1440))
                    break
        proc.stdin.write(im.convert("RGB").tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError("ffmpeg не собрал ролик")
    return out_path, round(total, 1)


def texts_for(ep):
    srcs = sorted({b["src"] for b in ep["beats"] if b.get("src")})
    caption = (f"{ep['title']}. Рубрика «{RUBRIC}».\n\n"
               "Tamra — онлайн-школа с ИИ-учителями: ребёнок учится дома, в своём темпе. "
               f"Бесплатный тест уровня — в боте {essay_bank.BOT}.")
    if srcs:
        caption += "\n\nИсточники: " + "; ".join(srcs) + "."
    return {"hook": ep["title"], "title": f"{ep['title']} | {RUBRIC}"[:90], "caption": caption,
            "hashtags": ["#tamraschool", "#семейноеобучение", "#онлайншкола", "#минусышколы",
                         "#мусульманскаясемья"], "subtitles": []}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=0)
    ap.add_argument("--out", default="output/essay.mp4")
    a = ap.parse_args()
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    ep = essay_bank.episode(a.n)
    print(build(ep, os.path.join(os.path.dirname(a.out) or ".", f"essay_work_{a.n}"), a.out))
