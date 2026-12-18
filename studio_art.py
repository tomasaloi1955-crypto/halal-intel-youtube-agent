# studio_art.py — рисует ведущих рубрики «Нура и Тимур» и студийный стол.
#
# Роботы рисуются кодом (Pillow), а не берутся картинкой: так у каждого свой цвет,
# у Нуры — бантик и ресницы, и рот можно открыть, когда персонаж говорит.
# Геометрия повторяет фирменного робота канала (brand/robot.svg).
from PIL import Image, ImageDraw, ImageFilter

S = 2  # рисуем в 2 раза крупнее и уменьшаем — так края гладкие

METAL = ((255, 255, 255), (223, 230, 238), (154, 168, 184))
METAL_DARK = ((196, 205, 216), (125, 138, 154))
SCREEN = ((29, 42, 58), (11, 17, 26))
EDGE = (107, 120, 136)


def _vgrad(size, stops):
    """Вертикальный градиент по списку цветов."""
    w, h = size
    g = Image.new("RGB", (1, h))
    n = len(stops) - 1
    for y in range(h):
        t = y / max(1, h - 1) * n
        i = min(int(t), n - 1)
        f = t - i
        c = tuple(int(stops[i][k] + (stops[i + 1][k] - stops[i][k]) * f) for k in range(3))
        g.putpixel((0, y), c)
    return g.resize((w, h))


def _fill(canvas, shape_fn, stops, box, outline=None, width=0):
    """Заливает фигуру градиентом: shape_fn рисует маску на ImageDraw."""
    mask = Image.new("L", canvas.size, 0)
    shape_fn(ImageDraw.Draw(mask), 255)
    x0, y0, x1, y1 = box
    grad = Image.new("RGB", canvas.size)
    grad.paste(_vgrad((x1 - x0, y1 - y0), stops), (x0, y0))
    canvas.paste(grad, (0, 0), mask)
    if outline:
        shape_fn(ImageDraw.Draw(canvas), None, outline, width)


def _glow(canvas, cx, cy, r, color):
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(*color, 200))
    layer = layer.filter(ImageFilter.GaussianBlur(r * 0.35))
    canvas.alpha_composite(layer)


def robot(accent, eye, female=False, talking=False, size=300, visor=False):
    """Верх робота (голова, плечи, руки к столу) на прозрачном фоне.
    accent — цвет деталей, eye — цвет глаз (и рта). visor — вместо глаз
    сплошной экран-визор, как у классических роботов: True — чёрный,
    кортеж RGB — визор этого цвета.
    Возвращает RGBA шириной size."""
    k = S
    c = Image.new("RGBA", (520 * k, 600 * k), (0, 0, 0, 0))
    d = ImageDraw.Draw(c)

    def R(*v):
        return [int(x * k) for x in v]

    # корпус (низ уйдёт под стол)
    body = R(110, 404, 410, 600)
    _fill(c, lambda dd, f, o=None, w=0: dd.rounded_rectangle(body, radius=70 * k, fill=f, outline=o, width=w),
          METAL, body, EDGE, 4 * k)
    # панель на груди с огоньками
    d.rounded_rectangle(R(190, 456, 330, 540), radius=22 * k, fill=SCREEN[1])
    for i, col in enumerate([accent, (250, 204, 21), (52, 211, 153)]):
        cx = (226 + 34 * i) * k
        d.ellipse((cx - 13 * k, 485 * k, cx + 13 * k, 511 * k), fill=col)
    # руки вниз, к столу
    for x in (78, 402):
        arm = R(x, 430, x + 44, 600)
        _fill(c, lambda dd, f, o=None, w=0, a=arm: dd.rounded_rectangle(a, radius=22 * k, fill=f, outline=o, width=w),
              METAL_DARK, arm, EDGE, 3 * k)
    # шея
    d.rounded_rectangle(R(220, 372, 300, 412), radius=10 * k, fill=METAL_DARK[1])
    # антенна
    d.rounded_rectangle(R(252, 40, 268, 110), radius=8 * k, fill=METAL_DARK[1])
    _glow(c, 260 * k, 36 * k, 30 * k, accent)
    d.ellipse(R(247, 23, 273, 49), fill=tuple(min(255, v + 90) for v in accent))
    # уши
    for x in (68, 408):
        ear = R(x, 190, x + 44, 300)
        _fill(c, lambda dd, f, o=None, w=0, a=ear: dd.rounded_rectangle(a, radius=20 * k, fill=f, outline=o, width=w),
              METAL_DARK, ear, EDGE, 3 * k)
        d.rounded_rectangle(R(x + 14, 215, x + 30, 275), radius=8 * k, fill=accent)
    # голова
    head = R(96, 100, 424, 380)
    _fill(c, lambda dd, f, o=None, w=0: dd.rounded_rectangle(head, radius=90 * k, fill=f, outline=o, width=w),
          METAL, head, EDGE, 4 * k)
    # экран-лицо
    face = R(136, 150, 384, 330)
    _fill(c, lambda dd, f, o=None, w=0: dd.rounded_rectangle(face, radius=62 * k, fill=f),
          SCREEN, face)
    d = ImageDraw.Draw(c)
    if visor:
        # визор: сплошная полоса поперёк лица (чёрная или цветная), чуть шире экрана
        vb = R(116, 180, 404, 268)
        vcol = (4, 5, 8) if visor is True else tuple(visor)
        rim = accent if visor is True else tuple(min(255, v + 50) for v in vcol)
        d.rounded_rectangle(vb, radius=44 * k, fill=vcol, outline=rim, width=4 * k)
        # глянцевый блик: косая светлая полоса по верхней части визора
        shine = Image.new("RGBA", c.size, (0, 0, 0, 0))
        sd = ImageDraw.Draw(shine)
        sd.polygon([tuple(R(176, 186)), tuple(R(236, 186)), tuple(R(196, 236)), tuple(R(150, 236))],
                   fill=(255, 255, 255, 46))
        sd.polygon([tuple(R(250, 186)), tuple(R(270, 186)), tuple(R(232, 232)), tuple(R(214, 232))],
                   fill=(255, 255, 255, 30))
        mask = Image.new("L", c.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle(vb, radius=44 * k, fill=255)
        c.paste(Image.alpha_composite(c, shine), (0, 0), mask)
        d = ImageDraw.Draw(c)
    else:
        # глаза
        for ex in (206, 314):
            _glow(c, ex * k, 228 * k, 44 * k, eye)
            d.ellipse(R(ex - 22, 202, ex + 22, 254), fill=tuple(min(255, v + (60 if female else 120)) for v in eye))
    if female and not visor:
        # ресницы — по три штриха над внешним краем глаз
        for ex, sgn in ((206, -1), (314, 1)):
            for i, (dx, dy) in enumerate(((10, -30), (22, -22), (30, -10))):
                x0, y0 = ex + sgn * (dx - 4), 228 + dy + 2
                x1, y1 = ex + sgn * (dx + 8), 228 + dy - 10
                d.line(R(x0, y0, x1, y1), fill=(235, 240, 255), width=5 * k)
    if female:
        # румянец
        for cx in (170, 350):
            blush = Image.new("RGBA", c.size, (0, 0, 0, 0))
            ImageDraw.Draw(blush).ellipse(R(cx - 22, 272, cx + 22, 292), fill=(255, 130, 170, 140))
            c.alpha_composite(blush.filter(ImageFilter.GaussianBlur(4 * k)))
        # бантик на голове
        bx, by = 370, 118
        d.polygon([tuple(R(bx, by)), tuple(R(bx - 46, by - 30)), tuple(R(bx - 44, by + 26))], fill=accent)
        d.polygon([tuple(R(bx, by)), tuple(R(bx + 46, by - 30)), tuple(R(bx + 44, by + 26))], fill=accent)
        d.ellipse(R(bx - 14, by - 14, bx + 14, by + 14), fill=tuple(min(255, v + 40) for v in accent))
    # рот
    if talking:
        d.rounded_rectangle(R(232, 276, 288, 306), radius=14 * k, fill=eye)
    else:
        d.arc(R(214, 256, 306, 316), start=20, end=160, fill=eye, width=10 * k)
    # блик
    d.arc(R(130, 105, 270, 230), start=200, end=262, fill=(255, 255, 255), width=10 * k)

    w = size
    return c.resize((w, int(w * 600 / 520)), Image.LANCZOS)


def desk(width, height, accent_left, accent_right):
    """Студийный стол: столешница и передняя панель с подсветкой."""
    k = S
    w, h = width * k, height * k
    c = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(c)
    top = 34 * k
    # столешница
    d.polygon([(30 * k, top), (w - 30 * k, top), (w, top + 34 * k), (0, top + 34 * k)], fill=(58, 70, 96))
    d.line([(30 * k, top), (w - 30 * k, top)], fill=(140, 160, 200), width=3 * k)
    # передняя панель
    panel = (0, top + 34 * k, w, h)
    c.paste(_vgrad((w, h - panel[1]), [(30, 38, 60), (14, 18, 32)]), (0, panel[1]))
    # световые полосы в цветах ведущих
    d.rectangle((0, panel[1], w // 2, panel[1] + 6 * k), fill=accent_left)
    d.rectangle((w // 2, panel[1], w, panel[1] + 6 * k), fill=accent_right)
    return c.resize((width, height), Image.LANCZOS)
