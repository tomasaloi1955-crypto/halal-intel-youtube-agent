# facts.py — шортсы Tamra «А ты знал?»: интересный факт из физики или математики с 2D-мультиком.
#
# Факты НЕ придумывает нейросеть: каждый ролик — готовая запись из банка (facts_bank.py),
# написанная и проверенная заранее; арифметику ещё раз пересчитывает код (check).
# Мультик рисуется кодом (Pillow): пальмы, финики, верблюд, палатка, машинки, Финик-ведущий.
# Голос — Gemini TTS Sulafat ОДНИМ запросом на ролик (бесплатный ключ даёт мало запросов в
# минуту), фразы потом делятся по паузам.
#
# Стили (style в записи банка):
#   oasis — день в пустыне: небо, дюны, пальмы, верблюд, палатка
#   finik — Финик-ведущий на тёмной доске Tamra (цвета сайта школы)
#   road  — дорога и машинки (скорость, инерция, звук и свет)
#
# Проверка без ключа:  TAMRA_LESSON_FAKE_TTS=1 python -m tamra.facts --id moon --out output/facts
import argparse
import datetime
import array
import json
import math
import os
import random
import re
import subprocess
import wave

from PIL import Image, ImageDraw, ImageFilter

from tamra import lessons
from tamra.lessons import W, H, FPS, SR, font, fit, calc

SS = 2  # спрайты рисуются вдвое крупнее и уменьшаются — так края гладкие

# палитры
SKY_TOP, SKY_BOT = (110, 190, 240), (255, 226, 170)
SAND, SAND_DARK, SAND_LIGHT = (240, 196, 120), (214, 160, 90), (250, 214, 150)
TRUNK, TRUNK_DARK = (150, 100, 60), (115, 75, 45)
LEAF, LEAF_DARK = (60, 160, 90), (40, 120, 70)
DATE, DATE_HI = (130, 55, 30), (190, 100, 60)
CAMEL, CAMEL_DARK = (205, 150, 85), (170, 115, 60)
TENT_A, TENT_B = (230, 90, 70), (250, 240, 225)
NIGHT = (17, 19, 42)            # тёмная тема сайта Tamra
BOARD_LINE = (45, 49, 96)
INK = (238, 237, 251)
DARK_INK = (40, 30, 25)
GREEN = (92, 200, 160)
GOLD = (242, 199, 110)
RED = (236, 110, 110)
WHITE = (255, 255, 255)

SCHOOL_BOT = lessons.SCHOOL_BOT
RUBRIC = {"physics": "Физика", "math": "Математика", "nature": "Природа"}


# ── спрайты ────────────────────────────────────────────────────────────────

def _canvas(w, h):
    return Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))


def _done(im):
    return im.resize((im.width // SS, im.height // SS), Image.LANCZOS)


def _s(*v):
    return [x * SS for x in v]


_sprites = {}


def sprite(name, *args):
    k = (name,) + args
    if k not in _sprites:
        _sprites[k] = globals()["_sp_" + name](*args)
    return _sprites[k]


def _sp_date(size=40):
    im = _canvas(size, int(size * 1.4))
    d = ImageDraw.Draw(im)
    d.ellipse(_s(2, 4, size - 2, size * 1.4 - 2), fill=DATE)
    d.ellipse(_s(size * .25, size * .25, size * .5, size * .6), fill=DATE_HI)
    d.rectangle(_s(size * .45, 0, size * .55, 8), fill=TRUNK_DARK)
    return _done(im)


def _sp_palm(h=700, dates=True, lean=1):
    w = int(h * .9)
    im = _canvas(w, h)
    d = ImageDraw.Draw(im)
    top = (w / 2 + lean * h * .06, h * .22)
    # ствол — сегменты по дуге
    n = 14
    for i in range(n):
        t0, t1 = i / n, (i + 1) / n
        def pt(t):
            return (w / 2 + lean * h * .06 * t ** 2, h - t * (h - top[1]))
        x0, y0 = pt(t0)
        x1, y1 = pt(t1)
        r = h * .045 * (1 - t0 * .35)
        d.polygon(_s(x0 - r, y0, x0 + r, y0, x1 + r * .9, y1, x1 - r * .9, y1),
                  fill=TRUNK if i % 2 else TRUNK_DARK)
    # листья — изогнутые лопасти
    for ang in (-160, -125, -90, -55, -20, 200, 15):
        a = math.radians(ang)
        L = h * (.42 if ang in (-90,) else .48)
        pts_up, pts_dn = [], []
        for j in range(13):
            t = j / 12
            droop = t * t * L * .45
            cx = top[0] + math.cos(a) * L * t
            cy = top[1] + math.sin(a) * L * t * .55 + droop
            wd = math.sin(math.pi * t) * h * .045
            nx, ny = -math.sin(a), math.cos(a)
            pts_up.append((cx + nx * wd, cy + ny * wd))
            pts_dn.append((cx - nx * wd, cy - ny * wd))
        poly = pts_up + pts_dn[::-1]
        d.polygon([c * SS for p in poly for c in p], fill=LEAF if ang % 2 else LEAF_DARK)
    if dates:
        for k in range(14):
            dx = (k % 5 - 2) * h * .028 + (k // 5) * h * .01
            dy = (k // 5) * h * .032 + h * .03
            x, y = top[0] + dx, top[1] + dy
            d.ellipse(_s(x - h * .018, y - h * .025, x + h * .018, y + h * .025), fill=DATE)
    return _done(im)


def _sp_camel(w=420, step=0):
    h = int(w * .95)
    im = _canvas(w, h)
    d = ImageDraw.Draw(im)
    body_y = h * .42
    # ноги (две фазы шага)
    sw = [(.25, .32, .62, .70), (.30, .25, .70, .62)][step % 2]
    for i, xf in enumerate(sw):
        x = w * xf
        d.rounded_rectangle(_s(x - w * .03, body_y + h * .1, x + w * .03, h - 4), radius=8 * SS,
                            fill=CAMEL_DARK if i % 2 else CAMEL)
    # туловище и горб
    d.ellipse(_s(w * .14, body_y - h * .06, w * .80, body_y + h * .2), fill=CAMEL)
    d.ellipse(_s(w * .30, body_y - h * .26, w * .62, body_y + h * .06), fill=CAMEL)
    # хвост
    d.line(_s(w * .15, body_y, w * .08, body_y + h * .14), fill=CAMEL_DARK, width=8 * SS)
    # шея и голова
    d.polygon(_s(w * .70, body_y + h * .02, w * .80, body_y - h * .04,
                 w * .88, body_y - h * .30, w * .80, body_y - h * .32), fill=CAMEL)
    d.ellipse(_s(w * .76, body_y - h * .40, w * .99, body_y - h * .27), fill=CAMEL)
    d.ellipse(_s(w * .86, body_y - h * .37, w * .895, body_y - h * .335), fill=DARK_INK)
    d.ellipse(_s(w * .79, body_y - h * .43, w * .83, body_y - h * .37), fill=CAMEL_DARK)  # ухо
    # попона — цвет школы
    d.rounded_rectangle(_s(w * .32, body_y - h * .05, w * .62, body_y + h * .08), radius=10 * SS,
                        fill=(15, 110, 86))
    d.rectangle(_s(w * .32, body_y + h * .05, w * .62, body_y + h * .08), fill=GOLD)
    return _done(im)


def _sp_tent(w=380):
    h = int(w * .7)
    im = _canvas(w, h)
    d = ImageDraw.Draw(im)
    d.polygon(_s(w * .5, 0, w, h, 0, h), fill=TENT_B)
    for i in range(4):
        x0 = w * (.08 + i * .22)
        d.polygon(_s(w * .5, 0, x0 + w * .11, h, x0, h), fill=TENT_A)
    d.polygon(_s(w * .5, h * .35, w * .62, h, w * .38, h), fill=(90, 40, 30))
    d.line(_s(w * .5, 0, w * .5, -h * .1 + 2), fill=TRUNK_DARK, width=6 * SS)
    return _done(im)


def _sp_sun(r=110):
    im = _canvas(r * 3, r * 3)
    d = ImageDraw.Draw(im)
    c = r * 1.5
    for k in range(12):
        a = math.radians(k * 30)
        d.line(_s(c + math.cos(a) * r * 1.1, c + math.sin(a) * r * 1.1,
                  c + math.cos(a) * r * 1.4, c + math.sin(a) * r * 1.4), fill=(255, 210, 90), width=10 * SS)
    d.ellipse(_s(c - r, c - r, c + r, c + r), fill=(255, 205, 80))
    return _done(im)


def _sp_finik(w=300, blink=0, mouth=0):
    """Финик-ведущий: глазки, улыбка, листочек, шапочка выпускника не нужна — просто финик."""
    h = int(w * 1.35)
    im = _canvas(w, h)
    d = ImageDraw.Draw(im)
    d.ellipse(_s(w * .05, h * .12, w * .95, h * .98), fill=(150, 70, 35))
    d.ellipse(_s(w * .18, h * .2, w * .42, h * .5), fill=(185, 105, 60))
    # листик
    d.polygon(_s(w * .5, h * .14, w * .78, 0, w * .62, h * .16), fill=LEAF)
    d.line(_s(w * .5, h * .14, w * .5, h * .04), fill=TRUNK_DARK, width=6 * SS)
    # глаза
    for ex in (.36, .64):
        cx, cy = w * ex, h * .45
        if blink:
            d.line(_s(cx - w * .08, cy, cx + w * .08, cy), fill=WHITE, width=7 * SS)
        else:
            d.ellipse(_s(cx - w * .1, cy - w * .1, cx + w * .1, cy + w * .1), fill=WHITE)
            d.ellipse(_s(cx - w * .04, cy - w * .02, cx + w * .05, cy + w * .07), fill=DARK_INK)
    # рот
    if mouth:
        d.ellipse(_s(w * .38, h * .6, w * .62, h * .75), fill=(70, 20, 15))
    else:
        d.arc(_s(w * .34, h * .5, w * .66, h * .7), 20, 160, fill=(70, 20, 15), width=8 * SS)
    # щёчки
    for ex in (.22, .78):
        d.ellipse(_s(w * ex - w * .06, h * .58, w * ex + w * .06, h * .64), fill=(210, 110, 90))
    return _done(im)


def _sp_box(w=150):
    h = int(w * .6)
    im = _canvas(w, h)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle(_s(0, 0, w, h), radius=12 * SS, fill=(200, 150, 90), outline=(150, 100, 55),
                        width=5 * SS)
    d.line(_s(0, h * .35, w, h * .35), fill=(150, 100, 55), width=4 * SS)
    return _done(im)


def _sp_car(w=360, color=(70, 140, 230)):
    h = int(w * .5)
    im = _canvas(w, h)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle(_s(0, h * .35, w, h * .8), radius=25 * SS, fill=color)
    d.rounded_rectangle(_s(w * .2, h * .05, w * .72, h * .45), radius=30 * SS, fill=color)
    d.rounded_rectangle(_s(w * .27, h * .12, w * .45, h * .38), radius=10 * SS, fill=(210, 235, 250))
    d.rounded_rectangle(_s(w * .49, h * .12, w * .66, h * .38), radius=10 * SS, fill=(210, 235, 250))
    for x in (.24, .76):
        d.ellipse(_s(w * x - h * .2, h * .6, w * x + h * .2, h), fill=(35, 35, 40))
        d.ellipse(_s(w * x - h * .08, h * .72, w * x + h * .08, h * .88), fill=(180, 180, 190))
    d.ellipse(_s(w * .9, h * .45, w * .98, h * .58), fill=(255, 230, 120))
    return _done(im)


def _sp_scale(w=520, moon=False):
    """Весы-платформа: сверху площадка, на передней стенке табло."""
    h = int(w * .42)
    im = _canvas(w, h)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle(_s(0, 0, w, h * .22), radius=14 * SS, fill=(150, 155, 175))
    d.rounded_rectangle(_s(w * .04, h * .18, w * .96, h), radius=24 * SS,
                        fill=(90, 95, 120) if moon else (60, 70, 90))
    d.rounded_rectangle(_s(w * .22, h * .34, w * .78, h * .88), radius=18 * SS, fill=(20, 24, 40),
                        outline=GOLD, width=5 * SS)
    return _done(im)


# ── фон ────────────────────────────────────────────────────────────────────

def _gradient(top, bot, h=H):
    g = Image.new("RGB", (1, h))
    for y in range(h):
        t = y / (h - 1)
        g.putpixel((0, y), tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3)))
    return g.resize((W, h))


_bg = {}


def background(style):
    if style in _bg:
        return _bg[style]
    if style == "oasis":
        im = _gradient(SKY_TOP, SKY_BOT).convert("RGBA")
        im.alpha_composite(sprite("sun"), (770, 640))
        d = ImageDraw.Draw(im)
        d.ellipse((-300, 1250, 700, 1700), fill=SAND_LIGHT)
        d.ellipse((400, 1280, 1500, 1720), fill=SAND)
        d.rectangle((0, 1480, W, H), fill=SAND)
        d.ellipse((-200, 1560, 1300, 2300), fill=SAND_DARK)
        im.alpha_composite(sprite("palm", 620, True, -1), (-120, 820))
        im.alpha_composite(sprite("palm", 520, False, 1), (690, 960))
        im.alpha_composite(sprite("tent", 300), (640, 1290))
    elif style == "road":
        im = _gradient((120, 200, 245), (230, 240, 250)).convert("RGBA")
        d = ImageDraw.Draw(im)
        d.ellipse((-300, 1150, 800, 1500), fill=SAND_LIGHT)
        d.rectangle((0, 1330, W, 1620), fill=(70, 74, 82))
        for x in range(0, W, 160):
            d.rectangle((x + 20, 1468, x + 110, 1484), fill=(250, 250, 250))
        d.rectangle((0, 1620, W, H), fill=SAND)
        im.alpha_composite(sprite("palm", 460, False, 1), (800, 900))
    else:  # finik — доска Tamra
        im = Image.new("RGBA", (W, H), NIGHT + (255,))
        d = ImageDraw.Draw(im)
        for y in range(380, 1500, 90):
            d.line((60, y, W - 60, y), fill=(24, 27, 56), width=2)
        d.rounded_rectangle((50, 340, W - 50, 1520), radius=40, outline=BOARD_LINE, width=4)
    _bg[style] = im
    return im


# ── текст ──────────────────────────────────────────────────────────────────

def text_card(text, size=80, max_lines=3, color=DARK_INK, fill=(255, 255, 255, 235), width=W - 140):
    f, lines = fit(text, width - 80, max_lines, size, min_size=44)
    d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    lh = int(f.size * 1.18)
    card = Image.new("RGBA", (width, lh * len(lines) + 60), (0, 0, 0, 0))
    cd = ImageDraw.Draw(card)
    cd.rounded_rectangle((0, 0, width - 1, card.height - 1), radius=34, fill=fill)
    for i, ln in enumerate(lines):
        cd.text((width / 2, 30 + i * lh + lh / 2), ln, font=f, fill=color, anchor="mm")
    return card


def header(style, rubric):
    dark = style == "finik"
    im = Image.new("RGBA", (W, 300), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    pill = (255, 255, 255, 235) if not dark else (26, 29, 59, 255)
    d.rounded_rectangle((70, 70, W - 70, 230), radius=80, fill=pill)
    d.text((W / 2, 128), "А ТЫ ЗНАЛ?", font=font(84), fill=(15, 110, 86) if not dark else GOLD, anchor="mm")
    d.text((W / 2, 196), f"{RUBRIC.get(rubric, rubric)} · Tamra", font=font(40, "Bold"),
           fill=(110, 100, 90) if not dark else (166, 169, 204), anchor="mm")
    return im


def subtitle(text):
    f, lines = fit(text, W - 200, 3, 50, min_size=36, weight="Bold")
    lh = int(f.size * 1.2)
    card = Image.new("RGBA", (W - 100, lh * len(lines) + 44), (0, 0, 0, 0))
    d = ImageDraw.Draw(card)
    d.rounded_rectangle((0, 0, card.width - 1, card.height - 1), radius=28, fill=(10, 12, 30, 215))
    for i, ln in enumerate(lines):
        d.text((card.width / 2, 22 + i * lh + lh / 2), ln, font=f, fill=WHITE, anchor="mm")
    return card


def ease(x):
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def pop(x):
    """0→1 с небольшим «отскоком»."""
    x = max(0.0, min(1.0, x))
    return 1 + 2.2 * (x - 1) ** 3 + 1.2 * (x - 1) ** 2 if x < 1 else 1.0


def paste_c(base, im, cx, cy, scale=1.0):
    if scale <= 0.02:
        return
    if abs(scale - 1) > 0.01:
        im = im.resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))), Image.BILINEAR)
    base.alpha_composite(im, (int(cx - im.width / 2), int(cy - im.height / 2)))


# ── анимации (рисуют в среднюю часть кадра, t — секунды от начала сцены) ────

def an_camel_walk(im, t, dur, a):
    step = int(t * 4) % 2
    x = -250 + (W + 500) * min(1, t / max(dur, 2.5))
    paste_c(im, sprite("camel", 420, step), x, 1380 + (6 if step else 0))


def an_camel_stand(im, t, dur, a):
    paste_c(im, sprite("camel", 420, 0), a.get("x", 330), 1380)


def an_drop(im, t, dur, a):
    """Финик падает с пальмы: всё быстрее и быстрее (g), стрелка «притяжение»."""
    an_camel_stand(im, t, dur, {"x": 820})
    x0, y0, y1 = 250, 1000, 1500
    tt = max(0, t - .4)
    g = 1600
    y = y0 + .5 * g * tt * tt
    if y >= y1:  # отскок и лежит
        y = y1
    paste_c(im, sprite("date", 46), x0 + 20, y)
    if tt > 0.05:
        d = ImageDraw.Draw(im)
        ax = x0 + 120
        d.line((ax, 1020, ax, 1320), fill=RED, width=14)
        d.polygon((ax - 34, 1300, ax + 34, 1300, ax, 1370), fill=RED)


def an_planets(im, t, dur, a):
    d = ImageDraw.Draw(im)
    p = ease(t / .8)
    # Земля
    r = 230 * p
    cx, cy = 340, 900
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(70, 140, 230))
    if r > 40:
        d.ellipse((cx - r * .6, cy - r * .5, cx - r * .05, cy + r * .1), fill=(90, 180, 110))
        d.ellipse((cx + r * .1, cy + r * .1, cx + r * .6, cy + r * .6), fill=(90, 180, 110))
    # Луна
    r2 = 95 * ease((t - .4) / .8)
    mx, my = 800, 900
    d.ellipse((mx - r2, my - r2, mx + r2, my + r2), fill=(200, 200, 210))
    if r2 > 20:
        for ox, oy, rr in ((-.3, -.2, .22), (.3, .2, .18), (.1, -.4, .12)):
            d.ellipse((mx + ox * r2 - rr * r2, my + oy * r2 - rr * r2, mx + ox * r2 + rr * r2,
                       my + oy * r2 + rr * r2), fill=(170, 170, 185))
    f = font(54)
    if t > .9:
        d.text((cx, cy + 290), "Земля", font=f, fill=DARK_INK, anchor="mm")
        d.text((mx, my + 160), "Луна", font=f, fill=DARK_INK, anchor="mm")


def an_scale(im, t, dur, a):
    moon = a.get("moon", False)
    if moon:  # лунный грунт поверх песка
        d = ImageDraw.Draw(im)
        d.rectangle((0, 1150, W, H), fill=(120, 120, 135))
        for (x, y, r) in ((150, 1300, 60), (700, 1250, 40), (900, 1450, 80), (400, 1500, 50)):
            d.ellipse((x - r, y - r * .5, x + r, y + r * .5), fill=(95, 95, 110))
    sc = sprite("scale", 520, moon)
    cx, base_y = W / 2, 1300
    paste_c(im, sc, cx, base_y)
    top = base_y - sc.height / 2
    paste_c(im, sprite("bag", 230), cx, top - 105)
    val = a["value"]
    shown = int(round(val * ease(t / 1.2)))
    d = ImageDraw.Draw(im)
    d.text((cx, top + sc.height * .61), f"{shown} кг", font=font(78), fill=GOLD, anchor="mm")
    lab_col = WHITE if moon else DARK_INK
    d.text((cx, base_y + sc.height / 2 + 70), a.get("label", ""), font=font(64), fill=lab_col, anchor="mm")


def _sp_bag(w=200):
    h = int(w * 1.05)
    im = _canvas(w, h)
    d = ImageDraw.Draw(im)
    d.ellipse(_s(0, h * .2, w, h), fill=(225, 200, 150))
    d.polygon(_s(w * .3, h * .28, w * .7, h * .28, w * .62, h * .05, w * .38, h * .05), fill=(225, 200, 150))
    d.rectangle(_s(w * .34, h * .2, w * .66, h * .26), fill=(150, 100, 55))
    d.text((w * SS / 2, h * SS * .63), "ФИНИКИ", font=font(int(w * .14 * SS)), fill=(120, 70, 40), anchor="mm")
    return _done(im)


def an_astronaut_jump(im, t, dur, a):
    """На Луне прыжок высокий и медленный."""
    d = ImageDraw.Draw(im)
    d.rectangle((0, 1150, W, H), fill=(120, 120, 135))
    d.rectangle((0, 0, W, 1150), fill=(12, 14, 30))
    rnd = random.Random(3)
    for _ in range(60):
        x, y = rnd.randrange(W), rnd.randrange(330, 1140)
        d.ellipse((x - 3, y - 3, x + 3, y + 3), fill=(230, 230, 255))
    ph = (t % 2.4) / 2.4
    y = 1200 - math.sin(math.pi * ph) * 520
    paste_c(im, sprite("astro", 200), W / 2, y)


def _sp_astro(w=200):
    h = int(w * 1.6)
    im = _canvas(w, h)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle(_s(w * .2, h * .35, w * .8, h * .8), radius=30 * SS, fill=(245, 245, 250))
    d.ellipse(_s(w * .15, 0, w * .85, h * .42), fill=(245, 245, 250))
    d.ellipse(_s(w * .27, h * .08, w * .73, h * .34), fill=(60, 90, 140))
    d.rounded_rectangle(_s(w * .22, h * .78, w * .45, h), radius=12 * SS, fill=(220, 220, 230))
    d.rounded_rectangle(_s(w * .55, h * .78, w * .78, h), radius=12 * SS, fill=(220, 220, 230))
    d.rectangle(_s(w * .35, h * .5, w * .65, h * .58), fill=(15, 110, 86))
    return _done(im)


def an_finik(im, t, dur, a):
    """Финик-ведущий подпрыгивает и моргает; mouth — говорит."""
    blink = 1 if (t % 3.1) < .12 else 0
    mouth = 1 if (int(t * 6) % 2 and a.get("talk", True)) else 0
    y = a.get("y", 1330) - abs(math.sin(t * 3)) * 18
    x = a.get("x", 230)
    paste_c(im, sprite("finik", a.get("w", 260), blink, mouth), x, y, pop(t / .5) if a.get("pop") else 1)


def an_number(im, t, dur, a):
    """Большое число, последняя цифра подсвечивается."""
    an_finik(im, t, dur, {"x": 200, "y": 1360, "w": 230})
    s = str(a["n"])
    f = font(260)
    d = ImageDraw.Draw(im)
    widths = [d.textlength(ch, font=f) for ch in s]
    x = W / 2 - sum(widths) / 2
    hl = t > a.get("hl_at", .6)
    for i, ch in enumerate(s):
        last = i == len(s) - 1
        col = (GOLD if a.get("ok", True) else RED) if (last and hl) else INK
        if last and hl:
            r = 160 + 10 * math.sin(t * 6)
            cx = x + widths[i] / 2
            d.ellipse((cx - r * .7, 800 - r, cx + r * .7, 800 + r), outline=col, width=12)
        d.text((x, 800), ch, font=f, fill=col, anchor="lm")
        x += widths[i]
    if a.get("note") and t > .9:
        d.text((W / 2, 1060), a["note"], font=font(70), fill=GREEN if a.get("ok", True) else RED,
               anchor="mm")


def an_boxes(im, t, dur, a):
    """Финики раскладываются в коробки по n штук."""
    total, per = a["total"], a["per"]
    boxes = total // per
    show_boxes = min(boxes, a.get("draw", 6))
    d = ImageDraw.Draw(im)
    cols = 3
    for b in range(show_boxes):
        bx = 210 + (b % cols) * 330
        by = 640 + (b // cols) * 330
        appear = ease((t - b * .25) / .3)
        if appear <= 0:
            continue
        paste_c(im, sprite("box", 260), bx, by + 70, appear)
        for k in range(per):
            dt = t - b * .25 - .15 - k * .06
            if dt <= 0:
                continue
            fy = by - 160 + 200 * ease(dt / .35)
            fx = bx - 90 + k * 45
            paste_c(im, sprite("date", 38), fx, min(fy, by + 20))
    if t > 1.8:
        light = a.get("_style", "finik") != "finik"
        d.text((W / 2, 1290), a.get("box_caption") or a.get("caption", f"{total} = {boxes} × {per}"), font=font(96),
               fill=(15, 110, 86) if light else GOLD, anchor="mm", stroke_width=8 if light else 0, stroke_fill=WHITE)
    an_finik(im, t, dur, {"x": 900, "y": 1420, "w": 170})


def an_cars(im, t, dur, a):
    p = (t * 380) % (W + 600) - 300
    paste_c(im, sprite("car", 360, (70, 140, 230)), p, 1410)
    paste_c(im, sprite("car", 300, (240, 120, 80)), (p * .7 + 300) % (W + 400) - 200, 1550)


def an_lightning(im, t, dur, a):
    d = ImageDraw.Draw(im)
    d.rectangle((0, 300, W, 1330), fill=(60, 70, 100))
    for cx in (250, 560, 830):
        d.ellipse((cx - 200, 420, cx + 200, 640), fill=(90, 100, 130))
    if (t % 2.0) < .25:
        d.polygon((600, 620, 520, 900, 600, 900, 500, 1250, 700, 850, 620, 850, 700, 620), fill=(255, 240, 120))
    k = int(t % 2.0 / 0.5)
    if 2 <= k <= 3:
        d.text((W / 2, 1100), "БА-БАХ!", font=font(110), fill=WHITE, anchor="mm")
    an_cars(im, t, dur, a)


def an_text(im, t, dur, a):
    pass



# ── общие сцены для любых стилей ──────────────────────────────────────────

def _decor(im, t, dur, a):
    """Маленький «житель» стиля внизу кадра: верблюд, машинка или Финик."""
    st = a.get("_style", "oasis")
    if a.get("decor") == "none":
        return
    if st == "road":
        an_cars(im, t, dur, a)
    elif st == "finik":
        an_finik(im, t, dur, {"x": 900, "y": 1420, "w": 190})
    else:
        paste_c(im, sprite("camel", 300, int(t * 3) % 2 if a.get("walk") else 0), 860, 1420)


def _panel(im, box, dark=False):
    d = ImageDraw.Draw(im)
    d.rounded_rectangle(box, radius=40, fill=(26, 29, 59, 245) if dark else (255, 255, 255, 238))
    return d


def an_formula(im, t, dur, a):
    """Строки появляются по очереди (пример, решение, правило)."""
    _decor(im, t, dur, a)
    lines = a["lines"]
    dark = a.get("_style") == "finik"
    n = len(lines)
    size = a.get("size", 92 if n <= 3 else 76)
    f = font(size)
    lh = int(size * 1.45)
    top = a.get("top", 640)
    d = _panel(im, (70, top - 40, W - 70, top + lh * n + 10), dark)
    step = max(.35, min(1.1, (dur - .6) / max(1, n)))
    for i, ln in enumerate(lines):
        p = ease((t - i * step) / .3)
        if p <= 0:
            continue
        col = (GOLD if dark else (15, 110, 86)) if i == n - 1 and a.get("last_hl", True) else (INK if dark else DARK_INK)
        lf = f
        while d.textlength(ln, font=lf) > W - 200 and lf.size > 40:
            lf = font(lf.size - 6)
        d.text((W / 2, top + i * lh + lh / 2 - 10 + (1 - p) * 30), ln, font=lf, fill=col, anchor="mm")


def an_big(im, t, dur, a):
    _decor(im, t, dur, a)
    s = pop(t / .5)
    txt = a["text"]
    f, lines = fit(txt, W - 280, 2, a.get("size", 200), min_size=80)
    layer = Image.new("RGBA", (W, 600), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    col = GOLD if a.get("_style") == "finik" else (15, 110, 86)
    lh = int(f.size * 1.1)
    for i, ln in enumerate(lines):
        d.text((W / 2, 300 - (len(lines) - 1) * lh / 2 + i * lh), ln, font=f, fill=col, anchor="mm",
               stroke_width=10, stroke_fill=WHITE if a.get("_style") != "finik" else NIGHT)
    paste_c(im, layer, W / 2, a.get("y", 900), s)


def an_sun_beam(im, t, dur, a):
    d = ImageDraw.Draw(im)
    d.rectangle((0, 300, W, 1550), fill=(10, 12, 30))
    rnd = random.Random(5)
    for _ in range(50):
        x, y = rnd.randrange(W), rnd.randrange(330, 1540)
        d.ellipse((x - 2, y - 2, x + 2, y + 2), fill=(220, 220, 255))
    d.ellipse((-260, 700, 160, 1120), fill=(255, 200, 60))
    ex, ey, r = 900, 910, 70
    d.ellipse((ex - r, ey - r, ex + r, ey + r), fill=(70, 140, 230))
    d.ellipse((ex - 40, ey - 30, ex, ey + 10), fill=(90, 180, 110))
    p = min(1, t / max(1.5, dur * .8))
    x = 170 + (ex - r - 170) * p
    d.line((170, 910, x, 910), fill=(255, 240, 150), width=10)
    d.ellipse((x - 18, 892, x + 18, 928), fill=(255, 250, 200))
    mins = min(8, int(p * 8.3))
    d.text((W / 2, 1250), f"{mins} мин", font=font(120), fill=GOLD, anchor="mm")


def an_ice(im, t, dur, a):
    _decor(im, t, dur, {**a, "decor": a.get("decor")})
    d = ImageDraw.Draw(im)
    gx0, gx1, gy0, gy1 = 300, 780, 650, 1300
    d.rounded_rectangle((gx0, gy0, gx1, gy1), radius=30, outline=(200, 230, 250), width=10)
    level = 820
    d.rounded_rectangle((gx0 + 8, level, gx1 - 8, gy1 - 8), radius=24, fill=(120, 190, 240))
    bob = math.sin(t * 2.5) * 8
    drop = ease(t / .8)
    y = 400 + (level - 60 - 400) * drop + bob
    d.rounded_rectangle((470, y, 610, y + 120), radius=18, fill=(225, 245, 255), outline=(160, 210, 240), width=6)
    d.text((W / 2, 1400), a.get("label", "лёд легче воды"), font=font(64), fill=DARK_INK, anchor="mm")


def an_feet(im, t, dur, a):
    """Верблюжья ступня почти не вязнет, палка — проваливается."""
    d = ImageDraw.Draw(im)
    d.rectangle((0, 1150, W, 1600), fill=SAND)
    p = ease(t / 1.5)
    # палка
    d.rectangle((230, 700 + p * 380, 280, 1150 + p * 380), fill=TRUNK_DARK)
    d.text((255, 640), "палка", font=font(56), fill=DARK_INK, anchor="mm")
    # ступня
    y = 1030 + p * 60
    d.ellipse((560, y, 900, y + 140), fill=CAMEL_DARK)
    d.rectangle((680, 650, 780, y + 40), fill=CAMEL)
    d.text((730, 600), "ступня верблюда", font=font(56), fill=DARK_INK, anchor="mm")
    d.rectangle((0, 1150, W, 1170), fill=SAND_DARK)


def an_brake(im, t, dur, a):
    """Машина резко тормозит — коробка на сиденье едет вперёд (инерция)."""
    stop_t = 1.2
    if t < stop_t:
        x = 100 + 500 * t / stop_t
        box_dx = 0
    else:
        x = 600
        box_dx = min(90, (t - stop_t) * 260)
    paste_c(im, sprite("car", 520, (70, 140, 230)), x, 1360)
    d = ImageDraw.Draw(im)
    bx = x - 40 + box_dx
    d.rounded_rectangle((bx - 40, 1240, bx + 40, 1300), radius=8, fill=(200, 150, 90))
    if t >= stop_t:
        d.text((W / 2, 1050), "СТОП!", font=font(130), fill=RED, anchor="mm")
        if a.get("belt", True):
            d.text((W / 2, 1180), "пристегнись", font=font(70), fill=DARK_INK, anchor="mm")


def an_thermo(im, t, dur, a):
    """Тёмная и светлая машины на солнце: у тёмной столбик растёт выше (без чисел)."""
    paste_c(im, sprite("car", 380, (35, 35, 40)), 290, 1300)
    paste_c(im, sprite("car", 380, (245, 245, 245)), 790, 1300)
    d = ImageDraw.Draw(im)
    for x, hot, lab in ((290, 1.0, "тёмная"), (790, .5, "светлая")):
        lvl = .15 + (hot - .15) * ease(t / 2)
        d.rounded_rectangle((x - 30, 650, x + 30, 1050), radius=30, fill=WHITE, outline=(150, 150, 160), width=6)
        h = lvl * 360
        d.rounded_rectangle((x - 16, 1040 - h, x + 16, 1040), radius=16, fill=RED)
        d.text((x, 590), lab, font=font(64), fill=DARK_INK, anchor="mm")


def an_feather(im, t, dur, a):
    an_astronaut_jump(im, 0, dur, a)  # лунный пейзаж
    d = ImageDraw.Draw(im)
    tt = max(0, t - .5)
    y = 650 + min(1, tt / 2.2) ** 2 * 520
    # молоток
    d.rectangle((300, y - 60, 320, y + 50), fill=(150, 100, 60))
    d.rectangle((270, y - 80, 350, y - 50), fill=(120, 120, 130))
    # перо
    d.ellipse((720, y - 70, 770, y + 50), fill=WHITE)
    d.line((745, y - 80, 745, y + 60), fill=(200, 200, 210), width=5)
    if y >= 1170:
        d.text((W / 2, 1450), "одновременно!", font=font(90), fill=GOLD, anchor="mm")


def an_shadow(im, t, dur, a):
    """Солнце поднимается — тень пальмы укорачивается, потом опускается — удлиняется."""
    d = ImageDraw.Draw(im)
    p = min(1, t / max(2, dur * .9))
    ang = math.pi * p
    sx, sy = W / 2 - math.cos(ang) * 420, 1150 - math.sin(ang) * 600
    d.ellipse((sx - 70, sy - 70, sx + 70, sy + 70), fill=(255, 205, 80))
    base = (W / 2, 1450)
    paste_c(im, sprite("palm", 420, True, 1), base[0], base[1] - 200)
    h = max(.15, math.sin(ang))
    L = 380 * math.cos(ang) / h * .35
    L = max(-480, min(480, L))
    d.polygon((base[0] - 20, base[1], base[0] + 20, base[1], base[0] + L + 30, base[1] + 40, base[0] + L - 30,
               base[1] + 40), fill=(120, 80, 40, 120))
    hh = 6 + int(12 * p)
    d.text((W / 2, 1150), f"{hh}:00", font=font(80), fill=DARK_INK, anchor="mm", stroke_width=6, stroke_fill=WHITE)


def an_sky(im, t, dur, a):
    """День → закат: небо краснеет."""
    p = ease(t / max(2, dur * .8))
    top = tuple(int(SKY_TOP[i] + ((60, 40, 110)[i] - SKY_TOP[i]) * p) for i in range(3))
    bot = tuple(int(SKY_BOT[i] + ((250, 110, 60)[i] - SKY_BOT[i]) * p) for i in range(3))
    sky = _gradient(top, bot, 1250).convert("RGBA")
    im.alpha_composite(sky.crop((0, 300, W, 1250)), (0, 300))
    sy = 700 + 500 * p
    d = ImageDraw.Draw(im)
    d.ellipse((W / 2 - 90, sy - 90, W / 2 + 90, sy + 90), fill=(255, 200 - int(90 * p), 80))
    d.rectangle((0, 1250, W, 1700), fill=SAND)
    paste_c(im, sprite("palm", 460, True, -1), 160, 1150)
    paste_c(im, sprite("camel", 300, 0), 820, 1350)


def an_rainbow(im, t, dur, a):
    d = ImageDraw.Draw(im)
    cols = [(230, 60, 60), (245, 150, 50), (245, 220, 60), (80, 190, 90), (70, 150, 230), (70, 80, 180),
            (140, 70, 180)]
    p = ease(t / 1.6)
    for i, c in enumerate(cols):
        r = 520 - i * 38
        d.arc((W / 2 - r, 1250 - r, W / 2 + r, 1250 + r), 180, 180 + 180 * p, fill=c, width=40)
    for x in range(80, W, 90):
        y = 420 + ((x * 37 + int(t * 600)) % 500)
        d.line((x, y, x - 10, y + 40), fill=(150, 190, 230), width=6)
    _decor(im, t, dur, a)


def an_day_night(im, t, dur, a):
    p = (math.sin(t * 1.3) + 1) / 2  # 0 ночь .. 1 день
    top = tuple(int(15 + (SKY_TOP[i] - 15) * p) for i in range(3))
    sky = _gradient(top, tuple(int(30 + (SKY_BOT[i] - 30) * p) for i in range(3)), 1250).convert("RGBA")
    im.alpha_composite(sky.crop((0, 300, W, 1250)), (0, 300))
    d = ImageDraw.Draw(im)
    if p > .5:
        d.ellipse((760, 520, 920, 680), fill=(255, 205, 80))
    else:
        d.ellipse((760, 520, 900, 660), fill=(235, 235, 245))
        d.ellipse((800, 500, 930, 640), fill=top)
    d.rectangle((0, 1250, W, 1700), fill=SAND if p > .5 else (150, 120, 90))
    d.text((300, 750), "жарко" if p > .5 else "холодно", font=font(110), fill=WHITE, anchor="mm",
           stroke_width=8, stroke_fill=(40, 40, 60))
    paste_c(im, sprite("tent", 300), 760, 1220)


def an_waves(im, t, dur, a):
    """Волны звука от источника; в воде — рыба."""
    d = ImageDraw.Draw(im)
    water = a.get("water")
    if water:
        d.rectangle((0, 700, W, 1600), fill=(60, 140, 210))
    cx, cy = a.get("cx", 220), a.get("cy", 1000)
    for k in range(6):
        r = ((t * 260 * (2 if water else 1)) + k * 120) % 760
        d.arc((cx - r, cy - r, cx + r, cy + r), -60, 60, fill=WHITE if water else (15, 110, 86), width=8)
    if water:
        for fx, fy, c in ((820, 950, (250, 160, 60)), (700, 1250, (240, 120, 120))):
            d.ellipse((fx - 70, fy - 35, fx + 70, fy + 35), fill=c)
            d.polygon((fx + 60, fy, fx + 120, fy - 40, fx + 120, fy + 40), fill=c)
            d.ellipse((fx - 45, fy - 12, fx - 25, fy + 8), fill=WHITE)
    if a.get("label"):
        d.text((W / 2, 1450), a["label"], font=font(70), fill=WHITE if water else DARK_INK, anchor="mm")


def an_lever(im, t, dur, a):
    d = ImageDraw.Draw(im)
    p = ease((t - .6) / 1.2)
    ang = math.radians(-12 + 24 * p)
    fx, fy = 420, 1250
    L1, L2 = 220, 560
    x1, y1 = fx - math.cos(ang) * L1, fy + math.sin(ang) * L1
    x2, y2 = fx + math.cos(ang) * L2, fy - math.sin(ang) * L2
    d.polygon((fx - 50, fy + 90, fx + 50, fy + 90, fx, fy + 10), fill=(110, 110, 120))
    d.line((x1, y1, x2, y2), fill=TRUNK_DARK, width=26)
    d.ellipse((x1 - 110, y1 - 200, x1 + 70, y1 - 10), fill=(140, 140, 150))  # камень
    d.text((x1 - 20, y1 - 105), "100 кг", font=font(44), fill=WHITE, anchor="mm")
    d.ellipse((x2 - 40, y2 - 120, x2 + 40, y2 - 40), fill=(15, 110, 86))  # рука-«нажим»
    d.text((x2, y2 - 170), "нажми", font=font(56), fill=DARK_INK, anchor="mm")


def an_compass(im, t, dur, a):
    _decor(im, t, dur, {**a, "walk": True})
    d = ImageDraw.Draw(im)
    cx, cy, r = W / 2, 900, 260
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=WHITE, outline=GOLD, width=14)
    for k, lab in enumerate("СВЮЗ"):
        a_ = math.radians(-90 + k * 90)
        d.text((cx + math.cos(a_) * (r - 60), cy + math.sin(a_) * (r - 60)), lab, font=font(60),
               fill=DARK_INK, anchor="mm")
    wob = math.sin(t * 4) * 30 * max(0, 1 - t / 2)
    a_ = math.radians(-90 + wob)
    nx, ny = math.cos(a_), math.sin(a_)
    px, py = -ny, nx
    d.polygon((cx + nx * 190, cy + ny * 190, cx + px * 26, cy + py * 26, cx - px * 26, cy - py * 26), fill=RED)
    d.polygon((cx - nx * 190, cy - ny * 190, cx + px * 26, cy + py * 26, cx - px * 26, cy - py * 26),
              fill=(70, 80, 100))


def an_hump(im, t, dur, a):
    an_camel_stand(im, t, dur, {"x": 540})
    d = ImageDraw.Draw(im)
    if t > .8:
        d.rounded_rectangle((330, 760, 750, 900), radius=30, fill=WHITE)
        d.text((540, 830), a.get("text", "жир, не вода"), font=font(64), fill=DARK_INK, anchor="mm")
        d.line((540, 900, 520, 1130), fill=WHITE, width=8)


def an_drink(im, t, dur, a):
    an_camel_stand(im, t, dur, {"x": 380})
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((640, 1080, 900, 1450), radius=20, fill=(120, 120, 140))
    p = 1 - ease(t / max(2, dur * .8))
    d.rectangle((655, 1440 - 340 * p, 885, 1440), fill=(90, 170, 230))
    litres = int(round(a.get("litres", 100) * (1 - p)))
    d.text((770, 990), f"{litres} л", font=font(90), fill=DARK_INK, anchor="mm")


def an_honeycomb(im, t, dur, a):
    _decor(im, t, dur, a)
    d = ImageDraw.Draw(im)
    r = 85
    k = 0
    for row in range(6):
        for col in range(6):
            cx = 160 + col * r * 1.5
            cy = 560 + row * r * 1.732 + (col % 2) * r * .866
            if cx > W - 100 or cy > 1350:
                continue
            p = ease((t - k * .05) / .25)
            k += 1
            if p <= 0:
                continue
            pts = [(cx + math.cos(math.radians(60 * i)) * r * p, cy + math.sin(math.radians(60 * i)) * r * p)
                   for i in range(6)]
            d.polygon(pts, fill=(250, 200, 70), outline=(200, 140, 30))


def an_triangle(im, t, dur, a):
    """Углы палатки-треугольника складываются в прямую линию: 180°."""
    d = ImageDraw.Draw(im)
    A, B, C = (200, 1060), (880, 1060), (540, 500)
    d.polygon((A, B, C), fill=TENT_A)
    d.polygon((C, (490, 1060), (590, 1060)), fill=(90, 40, 30))
    cols = [(15, 110, 86), (70, 140, 230), GOLD]
    for (x, y), c, st in ((A, cols[0], -62), (B, cols[1], 180), (C, cols[2], 62)):
        pass
    d.pieslice((A[0] - 90, A[1] - 90, A[0] + 90, A[1] + 90), -62, 0, fill=cols[0])
    d.pieslice((B[0] - 90, B[1] - 90, B[0] + 90, B[1] + 90), 180, 180 + 62, fill=cols[1])
    d.pieslice((C[0] - 90, C[1] - 90, C[0] + 90, C[1] + 90), 62, 118, fill=cols[2])
    if t > 1.2:
        p = ease((t - 1.2) / .8)
        cx, cy = W / 2, 1330
        _panel(im, (cx - 260, cy - 150, cx + 260, cy + 120))
        d.pieslice((cx - 110, cy - 110, cx + 110, cy + 110), 180, 180 + 62 * p, fill=cols[0])
        d.pieslice((cx - 110, cy - 110, cx + 110, cy + 110), 242, 242 + 56 * p, fill=cols[2])
        d.pieslice((cx - 110, cy - 110, cx + 110, cy + 110), 298, 298 + 62 * p, fill=cols[1])
        d.line((cx - 200, cy, cx + 200, cy), fill=DARK_INK, width=6)
        if p >= 1:
            d.text((cx, cy + 60), "180°", font=font(80), fill=DARK_INK, anchor="mm")


def an_wheel(im, t, dur, a):
    """Колесо катится один оборот: путь ≈ 3,14 диаметра."""
    d = ImageDraw.Draw(im)
    r = 110
    circ = 2 * math.pi * r
    p = min(1, t / max(2, dur * .7))
    x0 = 120 + r
    x = x0 + circ * p
    y = 950
    d.line((x0, y + r, x0 + circ, y + r), fill=(200, 200, 210), width=6)
    d.line((x0, y + r, x, y + r), fill=GOLD, width=14)
    ang = p * 2 * math.pi
    d.ellipse((x - r, y - r, x + r, y + r), fill=(35, 35, 40))
    d.ellipse((x - r * .45, y - r * .45, x + r * .45, y + r * .45), fill=(180, 180, 190))
    mx, my = x + math.sin(ang) * r * .8, y + math.cos(ang) * r * .8
    d.ellipse((mx - 16, my - 16, mx + 16, my + 16), fill=RED)
    # диаметры: 3 штуки и чуть-чуть
    for k in range(3):
        d.line((x0 + k * 2 * r + 6, 1140, x0 + (k + 1) * 2 * r - 6, 1140), fill=(15, 110, 86), width=14)
    d.line((x0 + 6 * r + 6, 1140, x0 + circ, 1140), fill=RED, width=14)
    d.text((W / 2, 1220), "3 диаметра и ещё чуть-чуть", font=font(56), fill=DARK_INK, anchor="mm",
           stroke_width=6, stroke_fill=WHITE)


def an_squares(im, t, dur, a):
    """Финики складываются в квадраты: 1, 4, 9, 16."""
    _decor(im, t, dur, a)
    d = ImageDraw.Draw(im)
    n = min(4, 1 + int(t / max(.8, dur / 4.5)))
    s = 70
    ox, oy = 280, 640
    for i in range(n):
        for j in range(n):
            ring = max(i, j)
            c = [DATE, (200, 120, 50), (150, 90, 40), (110, 50, 30)][ring]
            paste_c(im, sprite("date", 50), ox + j * s, oy + i * s)
    odd = " + ".join(str(2 * k + 1) for k in range(n))
    d.text((W / 2, 1120), f"{odd} = {n * n}", font=font(84), fill=GOLD if a.get("_style") == "finik"
           else DARK_INK, anchor="mm")


def an_clock(im, t, dur, a):
    _decor(im, t, dur, a)
    d = ImageDraw.Draw(im)
    cx, cy, r = W / 2, 900, 290
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=WHITE, outline=(15, 110, 86), width=16)
    for k in range(12):
        a_ = math.radians(k * 30 - 60)
        d.text((cx + math.cos(a_) * (r - 55), cy + math.sin(a_) * (r - 55)), str(k + 1), font=font(50),
               fill=DARK_INK, anchor="mm")
    hh = a.get("hour", 3)
    p = ease(t / 1.2)
    ha = math.radians(-90 + 30 * hh * p)
    d.line((cx, cy, cx + math.cos(ha) * 160, cy + math.sin(ha) * 160), fill=DARK_INK, width=18)
    d.line((cx, cy, cx, cy - 240), fill=(70, 140, 230), width=10)
    if p >= 1 and a.get("angle"):
        d.pieslice((cx - 90, cy - 90, cx + 90, cy + 90), -90, -90 + 30 * hh, fill=(242, 199, 110))
        d.text((cx + 130, cy - 130), a["angle"], font=font(64), fill=RED, anchor="mm")


def an_pairs(im, t, dur, a):
    _decor(im, t, dur, a)
    d = _panel(im, (150, 560, W - 150, 1330))
    rows = [("1 + 100", "101"), ("2 + 99", "101"), ("3 + 98", "101"), ("…", ""), ("50 + 51", "101")]
    for i, (l, r) in enumerate(rows):
        p = ease((t - i * .45) / .3)
        if p <= 0:
            continue
        y = 640 + i * 110
        d.text((300, y), l, font=font(80), fill=DARK_INK, anchor="lm")
        if r:
            d.text((720, y), f"= {r}", font=font(80), fill=(15, 110, 86), anchor="lm")
    if t > 2.6:
        d.text((W / 2, 1250), "50 × 101 = 5050", font=font(96), fill=RED, anchor="mm")


def an_astronaut(im, t, dur, a):
    an_astronaut_jump(im, 0.6, dur, a)
    if a.get("label"):
        ImageDraw.Draw(im).text((W / 2, 1450), a["label"], font=font(80), fill=WHITE, anchor="mm")


def an_pot(im, t, dur, a):
    """Кастрюля на огне: внизу кипит при 100°, в горах раньше."""
    d = ImageDraw.Draw(im)
    if a.get("mountain"):
        d.polygon((0, 1300, 380, 600, 760, 1300), fill=(130, 120, 140))
        d.polygon((300, 750, 380, 600, 460, 750), fill=WHITE)
    px = 760 if a.get("mountain") else W / 2
    d.rounded_rectangle((px - 170, 1050, px + 170, 1300), radius=20, fill=(90, 90, 100))
    for k in range(5):
        bx = px - 120 + k * 60
        by = 1040 - ((t * 120 + k * 37) % 180)
        d.ellipse((bx - 14, by - 14, bx + 14, by + 14), outline=WHITE, width=5)
    for k in range(4):
        fx = px - 120 + k * 80
        d.polygon((fx, 1390, fx + 40, 1310 - 20 * math.sin(t * 8 + k), fx + 80, 1390), fill=(250, 140, 40))
    d.text((px, 960), a.get("temp", "100°"), font=font(100), fill=RED, anchor="mm")


def an_calendar(im, t, dur, a):
    _decor(im, t, dur, a)
    d = _panel(im, (180, 600, 900, 1200))
    d.rectangle((180, 600, 900, 700), fill=(15, 110, 86))
    d.text((540, 650), a.get("month", "ФЕВРАЛЬ"), font=font(56), fill=WHITE, anchor="mm")
    days = a.get("days", 29)
    for i in range(days):
        x = 230 + (i % 7) * 95
        y = 750 + (i // 7) * 95
        last = i == days - 1
        if last and t < 1.2:
            continue
        d.text((x + 20, y + 20), str(i + 1), font=font(46 if not last else 56),
               fill=RED if last else DARK_INK, anchor="mm")


ANIMS = {k[3:]: v for k, v in globals().items() if k.startswith("an_")}


# ── сборка ─────────────────────────────────────────────────────────────────

def _split_by_pauses(wav_path, n, weights, weights_words=None):
    """Делит общую озвучку на n фраз: ищет n-1 самых длинных пауз; не вышло — по длине текста."""
    with wave.open(wav_path) as w:
        pcm = array.array("h", w.readframes(w.getnframes()))
    total = len(pcm)
    out = subprocess.run(["ffmpeg", "-i", wav_path, "-af", "silencedetect=noise=-38dB:d=0.22", "-f", "null",
                          "-"], capture_output=True, text=True).stderr
    starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", out)]
    ends = re.findall(r"silence_end: ([\d.]+) \| silence_duration: ([\d.]+)", out)
    gaps = [(float(d_), (starts[i] + float(e)) / 2) for i, (e, d_) in enumerate(ends) if i < len(starts)]
    secs = total / SR
    gaps = [g for g in gaps if 0.3 < g[1] < secs - 0.3]
    exp, acc = [], 0
    for w_ in weights[:-1]:
        acc += w_
        exp.append(acc / sum(weights) * secs)
    ww = _whisper_bounds(wav_path, weights_words)
    if ww and len(ww) == len(exp):
        exp = ww
        print("[FACTS] границы фраз по Whisper")
    cuts = _align(gaps, exp)
    if cuts is None:
        cuts = exp
        print("[FACTS] пауз меньше, чем фраз — делю по длине текста")
    bounds = [0] + [int(c * SR) for c in cuts] + [total]
    return [pcm[bounds[i]:bounds[i + 1]] for i in range(n)]


def _whisper_bounds(wav_path, word_counts):
    """Где по времени кончается каждая фраза (кроме последней) — по таймингам слов Whisper (Groq)."""
    if not word_counts:
        return None
    try:
        from tamra.writer import groq_words
        words = groq_words(wav_path)
    except Exception as e:
        print(f"[FACTS] Whisper: {e}")
        return None
    if not words or len(words) < len(word_counts):
        return None
    k = len(words) / sum(word_counts)  # числа Whisper может писать цифрами — подстраиваем
    out, acc = [], 0
    for c in word_counts[:-1]:
        acc += c
        i = min(len(words) - 2, max(0, round(acc * k) - 1))
        out.append((words[i]["end"] + words[i + 1]["start"]) / 2)
    return out


def _align(gaps, exp):
    """Выбирает для каждой границы фраз свою паузу: по порядку, ближе к ожидаемому месту,
    длинные паузы предпочтительнее (динамика по кандидатам)."""
    k, n = len(exp), len(gaps)
    if n < k:
        return None
    INF = float("inf")
    def cost(i, j):
        dur, pos = gaps[j]
        return (pos - exp[i]) ** 2 - 2.0 * min(dur, 1.0)
    best = [[INF] * n for _ in range(k)]
    prev = [[-1] * n for _ in range(k)]
    for j in range(n):
        best[0][j] = cost(0, j)
    for i in range(1, k):
        run, arg = INF, -1
        for j in range(n):
            if j - 1 >= 0 and best[i - 1][j - 1] < run:
                run, arg = best[i - 1][j - 1], j - 1
            if run < INF:
                best[i][j] = run + cost(i, j)
                prev[i][j] = arg
    j = min(range(n), key=lambda x: best[k - 1][x])
    if best[k - 1][j] == INF:
        return None
    out = []
    for i in range(k - 1, -1, -1):
        out.append(gaps[j][1])
        j = prev[i][j]
    return out[::-1]


def voice_all(fact, workdir):
    """Один запрос голоса на весь ролик → список кусков PCM по фразам."""
    says = [s["say"] for s in fact["scenes"]]
    path = os.path.join(workdir, "voice.wav")
    pre = fact.get("voice_wav")
    if pre and os.path.exists(pre):
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", pre, "-ac", "1", "-ar", str(SR), path],
                       check=True)
    elif os.getenv("TAMRA_LESSON_FAKE_TTS"):
        return [array.array("h", b"\x00\x00" * int(SR * max(1.4, len(s.split()) * .36))) for s in says]
    else:
        text = "\n\n".join(lessons._speakable(s) for s in says)
        # До TAMRA_FACT_BEST_VOICE_FROM — сразу запасная модель голоса (lite): дневной лимит основной
        # модели нужен урокам и буквам. С этой даты — сначала основная, как в уроках.
        best_from = os.getenv("TAMRA_FACT_BEST_VOICE_FROM", "")
        saved = list(lessons.TTS_MODELS)
        if best_from and datetime.date.today().isoformat() < best_from and len(saved) > 1:
            lessons.TTS_MODELS[:] = saved[1:]
        try:
            lessons._pcm(lessons.tts(text, style=FACT_STYLE), path)
        finally:
            lessons.TTS_MODELS[:] = saved
    keep = fact.get("keep_voice")
    if keep:
        subprocess.run(["cp", path, keep], check=True)
    return _split_by_pauses(path, len(says), [max(1, len(s)) for s in says],
                            [max(1, len(s.split())) for s in says])


FACT_STYLE = (lessons.TTS_STYLE + " This is a fun 'did you know' fact for kids: sound amazed and "
              "playful, make a clear short pause between paragraphs.")

GAP = 0.25  # пауза между фразами, с


def check_fact(fact):
    for c in fact.get("check", []):
        v = calc(c["expr"])
        if v != calc(str(c["value"])):
            raise ValueError(f"факт {fact['id']}: {c['expr']} = {v}, а не {c['value']}")


def build(fact, workdir, out_path):
    check_fact(fact)
    os.makedirs(workdir, exist_ok=True)
    style = fact["style"]
    parts = voice_all(fact, workdir)
    durs = [len(p) / SR + GAP for p in parts]
    durs[-1] += 0.8
    audio = array.array("h")
    for p in parts:
        audio.extend(p)
        audio.extend(array.array("h", b"\x00\x00" * int(GAP * SR)))
    audio.extend(array.array("h", b"\x00\x00" * int(.8 * SR)))
    wav_path = os.path.join(workdir, "full.wav")
    with wave.open(wav_path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes(audio.tobytes())
    total = sum(durs)
    hdr = header(style, fact["rubric"])
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", wav_path,
                           "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
                           "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart", out_path],
                          stdin=subprocess.PIPE)
    cache = {}
    start = 0.0
    for si, (sc, dur) in enumerate(zip(fact["scenes"], durs)):
        nfr = int(round(dur * FPS))
        anim = ANIMS[sc.get("anim", "text")]
        args = {**sc.get("args", {}), "_style": style}
        cap = sc.get("caption")
        cap_img = text_card(cap, size=sc.get("cap_size", 78), color=DARK_INK if style != "finik" else INK,
                            fill=(255, 255, 255, 235) if style != "finik" else (26, 29, 59, 240)) if cap else None
        sub = subtitle(sc["say"])
        for fi in range(nfr):
            t = fi / FPS
            im = background(style).copy()
            anim(im, t, dur, args)
            im.alpha_composite(hdr, (0, 0))
            if cap_img:
                a = ease(t / .35)
                y = 310 + int((1 - a) * 40)
                c = cap_img if a >= 1 else cap_img.copy()
                if a < 1:
                    c.putalpha(c.getchannel("A").point(lambda v: int(v * a)))
                im.alpha_composite(c, ((W - c.width) // 2, y))
            if sc.get("countdown"):
                n = 3 - int(t)
                if 1 <= n <= 3:
                    ImageDraw.Draw(im).text((W / 2, 900), str(n), font=font(300), fill=GOLD, anchor="mm")
            im.alpha_composite(sub, ((W - sub.width) // 2, H - sub.height - 120))
            ff.stdin.write(im.convert("RGB").tobytes())
        start += dur
    ff.stdin.close()
    ff.wait()
    return out_path, round(total, 1)


def texts_for(fact):
    """Название и подпись для соцсетей."""
    title = fact.get("title") or f"А ты знал? {fact['scenes'][0]['say']}"
    desc = (f"{fact.get('desc', '')}\n\nКаждый день интересные факты и уроки от школы Tamra.\n"
            f"Неделя бесплатно: https://t.me/{SCHOOL_BOT}\n\n#аТыЗнал #{fact['rubric']} #Tamra #shorts").strip()
    return {"title": title[:95], "description": desc}


if __name__ == "__main__":
    from tamra import facts_bank
    ap = argparse.ArgumentParser()
    ap.add_argument("--id", action="append", required=True)
    ap.add_argument("--out", default="output/facts")
    ap.add_argument("--voice-dir", default="")
    ap.add_argument("--voice-only", action="store_true", help="только озвучить (wav) и выйти")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    for fid in args.id:
        fact = dict(facts_bank.BY_ID[fid])
        if args.voice_only:
            says = [lessons._speakable(s["say"]) for s in fact["scenes"]]
            lessons._pcm(lessons.tts("\n\n".join(says), style=FACT_STYLE), os.path.join(args.out, f"{fid}.wav"))
            print(fid, "голос:", lessons.last_tts_key)
            continue
        if args.voice_dir:
            fact["voice_wav"] = os.path.join(args.voice_dir, f"{fid}.wav")
        out = os.path.join(args.out, f"{fid}.mp4")
        fact["keep_voice"] = os.path.join(args.out, f"{fid}.wav")
        print(build(fact, os.path.join(args.out, fid), out), "голос:", lessons.last_tts_key or "из файла")
