# sisterfit/art.py — 2D-сестра SisterFit (по образцу владелицы: сиреневый химар, никаб с полосой
# для глаз, тёмная туника с каймой, широкие брюки, розовые туфли) и движения упражнений.
# Рисуем кодом в 2× размере и уменьшаем — так края гладкие. Без музыки и без людей с фото.
import math
import os
from PIL import Image, ImageDraw, ImageFont

W, H, S = 720, 1280, 2
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_BOLD = [os.path.join(ROOT, "brand/fonts/Montserrat-Bold.ttf"),
         "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
_REG = ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", _BOLD[0]]

PLUM = (91, 42, 78)
ROSE = (232, 121, 143)
CREAM = (250, 242, 236)
WHITE = (255, 255, 255)
KHIMAR = (76, 49, 80)
NIQAB = (54, 30, 54)
TUNIC = (55, 30, 52)
TRIM = (124, 49, 88)
SHOE = (160, 67, 111)
BAND = (227, 162, 134)
HAND = (229, 145, 109)
FLOOR = (240, 190, 203)

_fonts = {}


def font(size, bold=True):
    k = (size, bold)
    if k not in _fonts:
        for path in (_BOLD if bold else _REG):
            if os.path.exists(path):
                _fonts[k] = ImageFont.truetype(path, size * S)
                break
        else:
            _fonts[k] = ImageFont.load_default()
    return _fonts[k]


def P(x, y):
    return (x * S, y * S)


def background(floor=True):
    im = Image.new("RGB", (W * S, H * S))
    d = ImageDraw.Draw(im)
    top, bot = (253, 226, 231), (248, 206, 216)
    for y in range(H * S):
        t = y / (H * S)
        d.line([(0, y), (W * S, y)], fill=tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3)))
    if floor:
        d.ellipse([W * S * 0.18, 1035 * S, W * S * 0.82, 1085 * S], fill=FLOOR)
    return im


def ease(x):
    return 0.5 - 0.5 * math.cos(math.pi * max(0.0, min(1.0, x)))


def ik(a, target, l1, l2, side):
    ax, ay = a
    tx, ty = target
    dx, dy = tx - ax, ty - ay
    dist = max(1e-3, min(math.hypot(dx, dy), l1 + l2 - 0.01))
    ang = math.atan2(dy, dx)
    c = max(-1.0, min(1.0, (l1 * l1 + dist * dist - l2 * l2) / (2 * l1 * dist)))
    off = math.acos(c) * side
    return (ax + l1 * math.cos(ang + off), ay + l1 * math.sin(ang + off))


def limb(d, pts, w, col):
    for i in range(len(pts) - 1):
        d.line([P(*pts[i]), P(*pts[i + 1])], fill=col, width=int(w * S))
    for p in pts:
        r = w / 2
        d.ellipse([P(p[0] - r, p[1] - r), P(p[0] + r, p[1] + r)], fill=col)


def sister(d, pose, cx=360, scale=1.0, floor=1060):
    """pose: drop (вниз, px), stance (полуширина стоп), lift [u0,u1] — колено вверх,
    side [u0,u1] — нога в сторону, rise — на носки, hands [(dx,dy)x2] от плеча,
    front [bool,bool] — рука рисуется поверх накидки. Возвращает точку правой кисти."""
    k = scale
    def Q(x, y): return P(cx + x * k, y)
    drop = pose.get("drop", 0) - pose.get("rise", 0)
    hip_y = floor - 255 * k + drop * k
    sh_y = hip_y - 215 * k
    st = pose.get("_st") or [pose.get("stance", 42)] * 2
    lift = pose.get("lift", [0, 0])
    side = pose.get("side", [0, 0])
    sides = (-1, 1)
    knees = []
    for i, sg in enumerate(sides):
        hp = (cx + sg * 40 * k, hip_y)
        if lift[i] > 0:
            th = math.radians(78 * lift[i])
            kn = (hp[0] + sg * 6 * k, hip_y + 120 * k * math.cos(th))
            an = (kn[0], kn[1] + 112 * k)
        elif side[i] > 0:
            ang = math.radians(32 * side[i])
            an = (hp[0] + sg * 236 * k * math.sin(ang), hip_y + 236 * k * math.cos(ang))
            kn = ((hp[0] + an[0]) / 2, (hip_y + an[1]) / 2)
        else:
            an = (cx + sg * st[i] * k, floor - 20 * k)
            kn = ik(hp, an, 120 * k, 120 * k, -sg)
        knees.append(kn)
        limb(d, [hp, kn, an], 74 * k, TUNIC)
        heel = pose.get("rise", 0) * k
        d.ellipse([P(an[0] - 34 * k, an[1] + 14 * k - heel * 0.2), P(an[0] + 34 * k, an[1] + 42 * k)], fill=SHOE)
    spread = max(abs(knees[0][0] - cx), abs(knees[1][0] - cx))
    hem_y = min(hip_y + 85 * k, floor - 70 * k) if pose.get("drop", 0) > 40 else hip_y + 85 * k
    hw = max(100 * k, min(spread + 52 * k, 190 * k))
    d.polygon([Q(-78, sh_y), Q(78, sh_y), P(cx + hw, hem_y), P(cx - hw, hem_y)], fill=TUNIC)
    d.rectangle([P(cx - hw, hem_y - 13 * k), P(cx + hw, hem_y)], fill=TRIM)
    hd = pose.get("hands", [(-14, 176), (14, 176)])
    front = pose.get("front", [False, False])

    def arm(i, sg, after):
        sp = (cx + sg * (100 if after else 104) * k, sh_y + (30 if after else 14) * k)
        hand = (sp[0] + hd[i][0] * k, sp[1] + hd[i][1] * k)
        el = ik(sp, hand, 94 * k, 90 * k, sg)
        wx = el[0] + (hand[0] - el[0]) * 0.78
        wy = el[1] + (hand[1] - el[1]) * 0.78
        limb(d, [sp, el, (wx, wy)], 32 * k, TUNIC)
        limb(d, [(el[0] + (hand[0] - el[0]) * 0.66, el[1] + (hand[1] - el[1]) * 0.66), (wx, wy)], 33 * k, TRIM)
        r = 15 * k
        d.ellipse([P(hand[0] - r, hand[1] - r * 1.3), P(hand[0] + r, hand[1] + r * 1.3)], fill=HAND)
        return hand

    hands = [None, None]
    for i, sg in enumerate(sides):
        if not front[i]:
            hands[i] = arm(i, sg, False)
    hb = sh_y - 254 * k
    d.ellipse([Q(-56, hb), Q(56, hb + 190 * k)], fill=KHIMAR)
    d.polygon([Q(-56, hb + 95 * k), Q(56, hb + 95 * k), Q(112, sh_y - 10 * k), Q(-112, sh_y - 10 * k)], fill=KHIMAR)
    d.ellipse([Q(-114, sh_y - 70 * k), Q(114, sh_y + 36 * k)], fill=KHIMAR)
    d.rounded_rectangle([Q(-36, sh_y - 231 * k), Q(36, sh_y - 64 * k)], radius=int(36 * k * S), fill=NIQAB)
    d.rectangle([Q(-36, sh_y - 200 * k), Q(36, sh_y - 178 * k)], fill=BAND)
    d.rounded_rectangle([Q(-36, sh_y - 231 * k), Q(36, sh_y - 200 * k)], radius=int(14 * k * S), fill=NIQAB)
    for i, sg in enumerate(sides):
        if front[i]:
            hands[i] = arm(i, sg, True)
    return hands[1]


# ── движения: функция фазы 0..1 (один повтор) → поза ─────────────────────

def _updown(ph):
    return ease(ph * 2) if ph < 0.5 else ease(2 - ph * 2)


def idle(t):
    return {"drop": math.sin(t * 2.2) * 3}


def m_squat(ph):
    a = _updown(ph)
    return {"drop": 120 * a, "stance": 62,
            "hands": [(-14 + 74 * a, 176 - 150 * a), (14 - 74 * a, 176 - 150 * a)],
            "front": [a > 0.25, a > 0.25]}


def m_plie(ph):
    a = _updown(ph)
    return {"drop": 85 * a, "stance": 100,
            "hands": [(30, 120), (-30, 120)], "front": [True, True]}


def m_march(ph):
    s = math.sin(ph * 2 * math.pi)
    u0, u1 = max(0, s), max(0, -s)
    return {"drop": -4 * abs(s), "lift": [u0, u1],
            "hands": [(-14 + 40 * u1, 176 - 90 * u1), (14 - 40 * u0, 176 - 90 * u0)],
            "front": [u1 > 0.3, u0 > 0.3]}


def m_knee_cross(ph):
    s = math.sin(ph * 2 * math.pi)
    u0, u1 = max(0, s), max(0, -s)
    # колено к противоположной руке
    return {"lift": [u0, u1],
            "hands": [(60 + 60 * u1, 150 - 20 * u1), (-60 - 60 * u0, 150 - 20 * u0)],
            "front": [True, True]}


def m_side_leg(ph):
    # чередуем ноги: первая половина — левая, вторая — правая
    a = _updown((ph * 2) % 1)
    left = ph < 0.5
    return {"side": [a if left else 0, 0 if left else a],
            "hands": [(30, 120), (-30, 120)], "front": [True, True]}


def m_calf(ph):
    a = _updown(ph)
    return {"rise": 26 * a, "hands": [(30, 120), (-30, 120)], "front": [True, True]}


def m_arm_circles(ph):
    ang = ph * 2 * math.pi
    return {"hands": [(-175 + 22 * math.cos(ang), 10 + 22 * math.sin(ang)),
                      (175 - 22 * math.cos(ang), 10 + 22 * math.sin(ang))],
            "front": [True, True]}


def m_overhead(ph):
    a = _updown(ph)
    return {"hands": [(-60 + 50 * a, 30 - 220 * a), (60 - 50 * a, 30 - 220 * a)], "front": [True, True]}


def m_step_jack(ph):
    a = _updown((ph * 2) % 1)
    left = ph < 0.5
    st = [42 + 70 * a if left else 42, 42 if left else 42 + 70 * a]
    pose = {"hands": [(-60 - 40 * a, 30 - 190 * a), (60 + 40 * a, 30 - 190 * a)], "front": [a > 0.2, a > 0.2]}
    pose["_st"] = st
    return pose


MOVES = {"squat": (m_squat, 2.4), "plie": (m_plie, 2.6), "march": (m_march, 1.1),
         "knee_cross": (m_knee_cross, 1.6), "side_leg": (m_side_leg, 3.2), "calf": (m_calf, 1.6),
         "arm_circles": (m_arm_circles, 1.0), "overhead": (m_overhead, 2.2), "step_jack": (m_step_jack, 2.4)}


# ── текст и элементы кадра ───────────────────────────────────────────────

def wrap(d, s, size, maxw, bold=True):
    f = font(size, bold)
    lines, cur = [], ""
    for w_ in s.split():
        t = (cur + " " + w_).strip()
        if d.textlength(t, font=f) / S <= maxw or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w_
    lines.append(cur)
    return lines


def text_c(d, y, s, size, col=PLUM, bold=True, maxw=640, cx=360):
    f = font(size, bold)
    for ln in wrap(d, s, size, maxw, bold):
        tw = d.textlength(ln, font=f) / S
        d.text(P(cx - tw / 2, y), ln, font=f, fill=col)
        y += size * 1.25
    return y


def pill(d, y, s, size=30, fg=WHITE, bgc=PLUM):
    f = font(size)
    tw = d.textlength(s, font=f) / S
    d.rounded_rectangle([P(360 - tw / 2 - 24, y), P(360 + tw / 2 + 24, y + size * 1.7)], radius=int(size * S), fill=bgc)
    d.text(P(360 - tw / 2, y + size * 0.3), s, font=f, fill=fg)


def card_h(d, s, size, maxw=540):
    return len(wrap(d, s, size, maxw)) * size * 1.25 + 40


def card(d, y, s, size=32):
    h = card_h(d, s, size)
    d.rounded_rectangle([P(60, y), P(660, y + h)], radius=28 * S, fill=WHITE, outline=ROSE, width=4 * S)
    text_c(d, y + 20, s, size, PLUM, True, 540)
    return y + h


def ring(d, cx, cy, r, frac, label):
    d.ellipse([P(cx - r, cy - r), P(cx + r, cy + r)], outline=(240, 215, 215), width=18 * S)
    if frac > 0:
        d.arc([P(cx - r, cy - r), P(cx + r, cy + r)], -90, -90 + 360 * min(1, frac), fill=ROSE, width=18 * S)
    s = str(label)
    size = 64 if len(s) < 3 else (50 if len(s) == 3 else 34)
    f = font(size)
    tw = d.textlength(s, font=f) / S
    d.text(P(cx - tw / 2, cy - size * 0.68), s, font=f, fill=PLUM)


def header(d):
    pill(d, 46, "SisterFit · для сестёр", 26, WHITE, ROSE)


def ai_mark(d):
    d.text(P(24, H - 40), "Видео создано с помощью ИИ", font=font(16, False), fill=(150, 110, 130))


def glass(d, x, y, lvl):
    w, h = 150, 230
    d.polygon([P(x - w / 2, y), P(x + w / 2, y), P(x + w / 2 - 18, y + h), P(x - w / 2 + 18, y + h)],
              fill=WHITE, outline=PLUM, width=6 * S)
    if lvl > 0:
        top = y + h - (h - 16) * min(1, lvl)
        inset = 18 * (top - y) / h
        d.polygon([P(x - w / 2 + inset + 6, top), P(x + w / 2 - inset - 6, top),
                   P(x + w / 2 - 22, y + h - 6), P(x - w / 2 + 22, y + h - 6)], fill=(140, 196, 230))


def cta(d, t, bot="@Sisters_training_bot"):
    d.rectangle([0, 0, W * S, H * S], fill=PLUM)
    pill(d, 120, "SisterFit", 44, PLUM, CREAM)
    y = text_c(d, 260, "Живые эфиры — в нашем клубе", 52, CREAM)
    y = text_c(d, y + 20, "Полные тренировки для сестёр в закрытом канале", 38, CREAM)
    text_c(d, y + 30, "Дома, без инвентаря, 25–30 минут. Можно заниматься при детях.", 32, (240, 210, 220), False)
    yy = 860 + 8 * math.sin(t * 5)
    d.rounded_rectangle([P(90, yy), P(630, yy + 110)], radius=55 * S, fill=ROSE)
    text_c(d, yy + 30, "Ссылка в шапке профиля", 34, WHITE)
    text_c(d, 1030, f"бот {bot}", 32, CREAM, False)
    ai_mark(d)
