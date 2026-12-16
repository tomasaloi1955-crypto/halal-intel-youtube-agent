# dialog_show.py — формат «Бит и Байт»: два робота-ведущих обсуждают новости ИИ.
#
# Зачем. Ролик, где один голос читает новость поверх карточки, смотрится как
# слайд-шоу. Диалог держит внимание иначе: один робот задаёт вопрос, который
# возник бы у зрителя, второй отвечает, и между ними есть характер и шутка.
# Людей в кадре нет — правило канала, — поэтому ведущие нарисованные роботы.
#
# Как устроено:
#   • каждая реплика озвучивается своим голосом ElevenLabs отдельно, поэтому
#     длительность каждой реплики известна точно и кадры не нужно угадывать;
#   • кадр реплики анимирован: говорящий робот покачивается, слова в облачке
#     появляются по мере речи, слушающий робот притушен;
#   • сверху висит «доска»: карточка новости, окно с записью экрана кейса
#     или вопрос зрителю — смотря о чём сейчас разговор.
import os
import subprocess

import requests
from PIL import Image, ImageDraw

from shorts_frames import (W, H, GOLD, BLUE, WHITE, OFF_WHITE, MUTED, CARD_BG,
                           BRAND_AVATAR, font, _bg, _chrome, _pill, _wrap,
                           _card, _fit_lines)
from voice_gen import clean_for_tts

OUTPUT_DIR = "output"

HOSTS = {
    "bit":  {"name": "Бит",  "color": (46, 200, 255)},
    "bait": {"name": "Байт", "color": (255, 120, 190)},
}

# окно под запись экрана кейса: x, y, ширина, высота (видео вклеивает video_maker)
DIALOG_SLOT = (76, 206, 568, 300)

GAP = 0.18      # пауза между репликами, сек
# стандартные голоса ElevenLabs (Adam, Antoni, Josh, Sarah) — запасной голос для Байта
FALLBACK_VOICES = ["pNInz6obpgDQGcFmaJgB", "ErXwobaYiN019PkySvjV",
                   "TxGEqnHWrfWFTfGW9XjX", "EXAVITQu4vr4xnSDxMaL"]
BOB_STEP = 0.16  # как часто говорящий робот «кивает», сек


# ── персонажи ────────────────────────────────────────────────────────────────

_ROBOTS = {}


def _robot(who):
    """Бит — фирменный робот канала. Байт — он же, перекрашенный и зеркальный:
    узнаваемо одна «семья», но с первого взгляда два разных персонажа."""
    if who in _ROBOTS:
        return _ROBOTS[who]
    if not os.path.exists(BRAND_AVATAR):
        _ROBOTS[who] = None
        return None
    im = Image.open(BRAND_AVATAR).convert("RGBA")
    if who == "bait":
        alpha = im.getchannel("A")
        h, s, v = im.convert("RGB").convert("HSV").split()
        h = h.point(lambda x: (x + 150) % 256)  # голубое → розово-сиреневое
        im = Image.merge("HSV", (h, s, v)).convert("RGB").convert("RGBA")
        im.putalpha(alpha)
        im = im.transpose(Image.FLIP_LEFT_RIGHT)
    _ROBOTS[who] = im
    return im


def _paste_robot(img, who, speaking, bob):
    av = _robot(who)
    if av is None:
        return
    size = 270 if speaking else 236
    a = av.resize((size, size), Image.LANCZOS)
    if not speaking:
        r, g, b, al = a.split()
        al = al.point(lambda x: int(x * 0.5))
        a = Image.merge("RGBA", (r, g, b, al))
    bottom = 1158 - (12 if (speaking and bob) else 0)
    x = 46 if who == "bit" else W - 46 - size
    img.paste(a, (x, bottom - size), a)
    # имя под говорящим
    if speaking:
        f = font(24)
        name = HOSTS[who]["name"].upper()
        d = ImageDraw.Draw(img)
        tw = d.textlength(name, font=f)
        _pill(img, name, int(x + (size - tw) / 2 - 18), bottom - size - 44, f,
              fill=(*HOSTS[who]["color"], 235), color=(12, 16, 30), pad=(18, 8))


# ── доска сверху ─────────────────────────────────────────────────────────────

def _board_news(img, board):
    _card(img, 48, 160, W - 48, 520)
    d = ImageDraw.Draw(img)
    src = (board.get("source") or "").strip()
    label = board.get("label") or "НОВОСТЬ"
    f_l = font(22)
    lw, _ = _pill(img, label.upper(), 78, 186, f_l, fill=(*GOLD, 40),
                  outline=(*GOLD, 160), color=GOLD, pad=(16, 8))
    if src:
        _pill(img, src, 78 + lw + 12, 186, font(22, bold=False),
              fill=(*BLUE, 60), outline=(*BLUE, 200), color=WHITE, pad=(16, 8))
    f, lines, lh = _fit_lines(d, board.get("text", ""), W - 48 * 2 - 70, 250,
                              (50, 46, 42, 38, 34, 30))
    y = 250 + (250 - len(lines) * lh) // 2
    for ln in lines:
        d.text((86, y), ln, font=f, fill=WHITE)
        y += lh


def _board_big(img, board, color=GOLD):
    """Крупная надпись без карточки — для начала ролика и вопроса в конце."""
    d = ImageDraw.Draw(img)
    f, lines, lh = _fit_lines(d, board.get("text", ""), W - 120, 300,
                              (68, 60, 54, 48, 42, 36))
    y = 170 + (330 - len(lines) * lh) // 2
    for ln in lines:
        lw = d.textlength(ln, font=f)
        d.text(((W - lw) / 2 + 2, y + 3), ln, font=f, fill=(0, 0, 0))
        d.text(((W - lw) / 2, y), ln, font=f, fill=color)
        y += lh


def _board_promo(img, board):
    x, y, w, h = DIALOG_SLOT
    bar = 40
    win = Image.new("RGBA", (w + 16, h + bar + 16), (0, 0, 0, 0))
    wd = ImageDraw.Draw(win)
    wd.rounded_rectangle((0, 0, w + 15, h + bar + 15), radius=18,
                         fill=(*CARD_BG, 245), outline=(*GOLD, 170), width=2)
    for i, c in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        wd.ellipse((18 + i * 24, 14, 32 + i * 24, 28), fill=c)
    wd.text((100, 8), board.get("name") or "Мой агент", font=font(22), fill=MUTED)
    img.paste(win, (x - 8, y - bar - 8), win)
    if not board.get("has_clip"):
        d = ImageDraw.Draw(img)
        f, lines, lh = _fit_lines(d, board.get("text", ""), w - 60, h - 40,
                                  (52, 46, 40, 36, 32))
        ty = y + (h - len(lines) * lh) // 2
        for ln in lines:
            lw = d.textlength(ln, font=f)
            d.text((x + (w - lw) / 2, ty), ln, font=f, fill=GOLD)
            ty += lh


def _board(img, board):
    kind = (board or {}).get("kind")
    if kind == "news":
        _board_news(img, board)
    elif kind == "promo":
        _board_promo(img, board)
    elif kind == "cta":
        _board_big(img, board, color=WHITE)
    elif board:
        _board_big(img, board)


# ── облачко реплики ──────────────────────────────────────────────────────────

def _bubble(img, who, text, progress):
    """Облачко с репликой. Слова появляются по мере речи: позиции считаются по
    полному тексту, поэтому строки не прыгают, просто «проявляются»."""
    x0, y0, x1, y1 = 48, 560, W - 48, 850
    col = HOSTS[who]["color"]
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    ld.rounded_rectangle((x0, y0, x1, y1), radius=34, fill=(245, 247, 252, 245),
                         outline=(*col, 255), width=4)
    tx = 180 if who == "bit" else W - 180
    ld.polygon([(tx - 26, y1 - 2), (tx + 26, y1 - 2), (tx + (-34 if who == "bit" else 34), y1 + 46)],
               fill=(245, 247, 252, 245))
    img.alpha_composite(layer)

    d = ImageDraw.Draw(img)
    f, lines, lh = _fit_lines(d, text, x1 - x0 - 70, y1 - y0 - 60,
                              (46, 42, 38, 34, 31, 28))
    total = sum(len(ln.split()) for ln in lines)
    show = max(1, round(total * progress))
    y = y0 + (y1 - y0 - len(lines) * lh) // 2
    shown = 0
    for ln in lines:
        words = ln.split()
        if shown >= show:
            break
        part = " ".join(words[:max(0, show - shown)])
        shown += len(words)
        lw = d.textlength(ln, font=f)
        d.text(((W - lw) / 2, y), part, font=f, fill=(20, 24, 40))
        y += lh


# ── кадры ────────────────────────────────────────────────────────────────────

def render_frame(line, rubric, episode, out_path, progress=1.0, bob=False,
                 transparent=False):
    img = _bg(transparent).convert("RGBA")
    _board(img, line.get("board"))
    who = line.get("who", "bit")
    _bubble(img, who, line.get("say", ""), progress)
    other = "bait" if who == "bit" else "bit"
    _paste_robot(img, other, False, False)
    _paste_robot(img, who, True, bob)
    _chrome(img, rubric, episode)
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    img.convert("RGB" if not transparent else "RGBA").save(out_path, "PNG")
    return out_path


def frames_renderer(rubric, episode, slug):
    """Функция для video_maker.make_brand_shorts(render_frames=...)."""
    def _render(lines, spans, layered):
        out, j = [], 0
        for line, (_, dur) in zip(lines, spans):
            speak = max(0.4, dur - GAP)
            n = max(2, int(speak / BOB_STEP))
            step = speak / n
            for i in range(n):
                prog = min(1.0, (i + 1) / (n * 0.8))
                p = os.path.join(OUTPUT_DIR, f"{slug}_f{j:03d}.png")
                render_frame(line, rubric, episode, p, prog, bob=(i % 2 == 1),
                             transparent=layered)
                out.append((p, step))
                j += 1
            p = os.path.join(OUTPUT_DIR, f"{slug}_f{j:03d}.png")
            render_frame(line, rubric, episode, p, 1.0, bob=False, transparent=layered)
            out.append((p, dur - speak))
            j += 1
        return out
    return _render


# ── голоса ───────────────────────────────────────────────────────────────────

def _second_voice(api_key, first):
    """Голос Байта: ELEVENLABS_VOICE_ID_2, а если не задан — первый подходящий
    из библиотеки аккаунта, отличный от голоса Бита."""
    v2 = os.getenv("ELEVENLABS_VOICE_ID_2", "").strip()
    if v2:
        return v2
    try:
        r = requests.get("https://api.elevenlabs.io/v1/voices",
                         headers={"xi-api-key": api_key}, timeout=30)
        r.raise_for_status()
        voices = r.json().get("voices", [])
    except Exception as e:
        print(f"[DIALOG] Список голосов не получен: {e}")
        return None
    g1 = next((v.get("labels", {}).get("gender") for v in voices
               if v.get("voice_id") == first), None)
    cand = [v for v in voices if v.get("voice_id") != first]
    cand.sort(key=lambda v: (v.get("labels", {}).get("gender") == g1,
                             v.get("category") != "premade"))
    if cand:
        print(f"[DIALOG] Голос Байта: {cand[0].get('name')}")
        return cand[0]["voice_id"]
    return None


def _tts(text, voice_id, api_key, out_path):
    r = requests.post(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}",
        headers={"xi-api-key": api_key, "Content-Type": "application/json"},
        json={"text": clean_for_tts(text), "model_id": "eleven_multilingual_v2",
              "voice_settings": {"stability": 0.45, "similarity_boost": 0.75,
                                 "style": 0.35, "use_speaker_boost": True}},
        timeout=120)
    r.raise_for_status()
    with open(out_path, "wb") as f:
        f.write(r.content)
    return out_path


def _duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "default=nw=1:nk=1", path],
                         capture_output=True, text=True, timeout=30).stdout.strip()
    return float(out or 0)


def voice_dialog(lines, slug):
    """Озвучивает реплики двумя голосами и склеивает в один файл с паузами.
    Возвращает (путь_к_mp3, [(начало, длительность)]) или (None, None)."""
    api_key = os.getenv("ELEVENLABS_API_KEY", "")
    v1 = os.getenv("ELEVENLABS_VOICE_ID", "21m00Tcm4TlvDq8ikWAM")
    if not api_key:
        print("[DIALOG] Нет ELEVENLABS_API_KEY")
        return None, None
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    v2 = _second_voice(api_key, v1)
    if not v2:
        # Ключ без права читать список голосов: пробуем стандартные голоса ElevenLabs
        # по очереди на первой реплике Байта, берём первый, что ответил.
        probe = next((l.get("say") for l in lines if l.get("who") == "bait"), "Привет")
        for cand in FALLBACK_VOICES:
            if cand == v1:
                continue
            try:
                _tts(probe, cand, api_key, os.path.join(OUTPUT_DIR, f"{slug}_probe.mp3"))
                v2 = cand
                print(f"[DIALOG] Голос Байта: стандартный {cand}")
                break
            except Exception as e:
                print(f"[DIALOG] Стандартный голос {cand} не подошёл: {e}")
    if not v2:
        print("[DIALOG] Второго голоса нет — оба робота говорят одним голосом")
        v2 = v1
    parts, spans, t = [], [], 0.0
    gap = os.path.join(OUTPUT_DIR, f"{slug}_gap.wav")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                    "anullsrc=r=44100:cl=mono", "-t", f"{GAP}", gap], check=True)
    for i, ln in enumerate(lines):
        voice = v1 if ln.get("who") == "bit" else v2
        p = os.path.join(OUTPUT_DIR, f"{slug}_l{i:02d}.mp3")
        try:
            _tts(ln.get("say", ""), voice, api_key, p)
        except Exception as e:
            print(f"[DIALOG] Реплика {i} не озвучилась: {e}")
            return None, None
        d = _duration(p) + GAP
        spans.append((round(t, 3), round(d, 3)))
        t += d
        parts += [p, gap]
    out = os.path.join(OUTPUT_DIR, f"{slug}_shorts.mp3")
    lst = os.path.join(OUTPUT_DIR, f"{slug}_voice.txt")
    with open(lst, "w", encoding="utf-8") as f:
        for p in parts:
            f.write(f"file '{os.path.abspath(p)}'\n")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
                    "-i", lst, "-ar", "44100", "-ac", "1", "-b:a", "192k", out], check=True)
    # последняя пауза чуть длиннее — ролик не обрывается на полуслове
    s, d = spans[-1]
    spans[-1] = (s, d + 0.6)
    return out, spans


def make_dialog_shorts(content, episode, slug, voice=None):
    """Собирает ролик-диалог. voice=(путь, spans) — готовая озвучка (для теста)."""
    from video_maker import make_brand_shorts
    lines = content.get("lines") or []
    if not lines:
        return None
    audio, spans = voice if voice else voice_dialog(lines, slug)
    if not audio:
        return None
    # для вклейки записи экрана video_maker ищет kind="promo" и clip
    for ln in lines:
        b = ln.get("board") or {}
        if b.get("kind") == "promo" and b.get("clip"):
            ln["kind"], ln["clip"] = "promo", b["clip"]
    out = os.path.join(OUTPUT_DIR, f"{slug}_s_shorts.mp4")
    return make_brand_shorts(lines, content.get("rubric", ""), episode, audio, out,
                             slug=f"{slug}_s", bg_queries=content.get("bg_queries"),
                             spans=spans,
                             render_frames=frames_renderer(content.get("rubric", ""),
                                                           episode, f"{slug}_s"),
                             clip_slot=DIALOG_SLOT)
