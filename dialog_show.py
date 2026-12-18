# dialog_show.py — формат «Нура и Тимур»: два робота-ведущих за студийным столом
# обсуждают одну новость ИИ.
#
# Зачем. Ролик, где один голос читает новость поверх карточки, смотрится как
# слайд-шоу. Разговор держит внимание иначе: Нура рассказывает новость, Тимур
# переспрашивает то, что спросил бы зритель, и оба отвечают друг другу.
# Людей в кадре нет — правило канала, — поэтому ведущие нарисованные роботы.
#
# Как устроено:
#   • каждая реплика озвучивается своим голосом ElevenLabs отдельно (Нура — голос
#     канала, Тимур — второй), поэтому длительность реплики известна точно;
#   • картинка статичная: оба сидят за одним столом; у говорящего двигается рот,
#     горит табличка с именем, а субтитры проявляются по мере речи;
#   • сзади «экран» студии: карточка новости, окно с записью экрана кейса
#     или вопрос зрителю — смотря о чём сейчас разговор.
import os
import subprocess

import requests
from PIL import Image, ImageDraw

from shorts_frames import (W, H, GOLD, BLUE, WHITE, OFF_WHITE, MUTED, CARD_BG,
                           BRAND_AVATAR, font, _bg, _chrome, _pill, _wrap,
                           _card, _fit_lines)
from voice_gen import clean_for_tts
from studio_art import robot as draw_robot, desk as draw_desk

OUTPUT_DIR = "output"

# Ключи bit/bait остались с первой версии формата: bit — первый голос (голос
# канала, женский) — это Нура, bait — второй голос (мужской) — Тимур.
HOSTS = {
    "bit":  {"name": "Нура",  "color": (255, 120, 190), "eye": (255, 120, 200),
             "female": True, "visor": (226, 62, 146)},
    "bait": {"name": "Тимур", "color": (46, 200, 255), "eye": (34, 211, 238),
             "female": False, "visor": True},
}

# окно под запись экрана кейса: x, y, ширина, высота (видео вклеивает video_maker)
DIALOG_SLOT = (76, 206, 568, 300)

GAP = 0.18      # пауза между репликами, сек
# стандартные голоса ElevenLabs (Adam, Antoni, Josh, Sarah) — запасной голос для Тимура
FALLBACK_VOICES = ["pNInz6obpgDQGcFmaJgB", "ErXwobaYiN019PkySvjV",
                   "TxGEqnHWrfWFTfGW9XjX", "EXAVITQu4vr4xnSDxMaL"]
MOUTH_STEP = 0.16  # как часто говорящий робот открывает и закрывает рот, сек


# ── студия ───────────────────────────────────────────────────────────────────

ROBOT_W = 300
ROBOT_TOP = 774
DESK_TOP = 1030
_ROBOTS = {}
_DESK = None


def _robot(who, talking):
    key = (who, talking)
    if key not in _ROBOTS:
        h = HOSTS[who]
        _ROBOTS[key] = draw_robot(h["color"], h["eye"], female=h["female"],
                                  talking=talking, size=ROBOT_W,
                                  visor=h.get("visor", False))
    return _ROBOTS[key]


def _studio(img, who, mouth_open):
    """Оба ведущих за столом. Картинка не двигается: у говорящего только рот."""
    global _DESK
    for host, x in (("bit", 40), ("bait", W - 40 - ROBOT_W)):
        talking = host == who and mouth_open
        img.alpha_composite(_robot(host, talking), (x, ROBOT_TOP))
    if _DESK is None:
        _DESK = draw_desk(W, H - DESK_TOP, HOSTS["bit"]["color"], HOSTS["bait"]["color"])
    img.alpha_composite(_DESK, (0, DESK_TOP))
    # таблички с именами на столе: у говорящего горит
    f = font(26)
    d = ImageDraw.Draw(img)
    for host, cx in (("bit", 40 + ROBOT_W // 2), ("bait", W - 40 - ROBOT_W // 2)):
        name = HOSTS[host]["name"].upper()
        tw = d.textlength(name, font=f)
        col = HOSTS[host]["color"]
        if host == who:
            _pill(img, name, int(cx - tw / 2 - 20), DESK_TOP + 56, f,
                  fill=(*col, 240), color=(12, 16, 30), pad=(20, 9))
        else:
            _pill(img, name, int(cx - tw / 2 - 20), DESK_TOP + 56, f,
                  fill=(255, 255, 255, 18), outline=(*col, 120), color=MUTED, pad=(20, 9))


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


# ── субтитры ─────────────────────────────────────────────────────────────────

def _subtitle(img, who, text, progress):
    """Плашка с репликой между экраном и столом. Слова появляются по мере речи:
    позиции считаются по полному тексту, поэтому строки не прыгают."""
    x0, y0, x1, y1 = 40, 552, W - 40, 752
    col = HOSTS[who]["color"]
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    ld.rounded_rectangle((x0, y0, x1, y1), radius=28, fill=(245, 247, 252, 242),
                         outline=(*col, 255), width=4)
    img.alpha_composite(layer)
    d = ImageDraw.Draw(img)
    f, lines, lh = _fit_lines(d, text, x1 - x0 - 64, y1 - y0 - 40,
                              (44, 40, 36, 33, 30, 27))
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

def render_frame(line, rubric, episode, out_path, progress=1.0, mouth_open=False,
                 transparent=False):
    img = _bg(transparent).convert("RGBA")
    _board(img, line.get("board"))
    who = line.get("who", "bit")
    _subtitle(img, who, line.get("say", ""), progress)
    _studio(img, who, mouth_open)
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
            n = max(2, int(speak / MOUTH_STEP))
            step = speak / n
            for i in range(n):
                prog = min(1.0, (i + 1) / (n * 0.8))
                p = os.path.join(OUTPUT_DIR, f"{slug}_f{j:03d}.png")
                render_frame(line, rubric, episode, p, prog, mouth_open=(i % 2 == 0),
                             transparent=layered)
                out.append((p, step))
                j += 1
            p = os.path.join(OUTPUT_DIR, f"{slug}_f{j:03d}.png")
            render_frame(line, rubric, episode, p, 1.0, mouth_open=False, transparent=layered)
            out.append((p, dur - speak))
            j += 1
        return out
    return _render


# ── голоса ───────────────────────────────────────────────────────────────────

def _second_voice(api_key, first):
    """Голос Тимура: ELEVENLABS_VOICE_ID_2, а если не задан — первый подходящий
    из библиотеки аккаунта, отличный от голоса Нуры."""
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
        print(f"[DIALOG] Голос Тимура: {cand[0].get('name')}")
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
        # по очереди на первой реплике Тимура, берём первый, что ответил.
        probe = next((l.get("say") for l in lines if l.get("who") == "bait"), "Привет")
        for cand in FALLBACK_VOICES:
            if cand == v1:
                continue
            try:
                _tts(probe, cand, api_key, os.path.join(OUTPUT_DIR, f"{slug}_probe.mp3"))
                v2 = cand
                print(f"[DIALOG] Голос Тимура: стандартный {cand}")
                break
            except Exception as e:
                print(f"[DIALOG] Стандартный голос {cand} не подошёл: {e}")
    if not v2:
        print("[DIALOG] Второго голоса нет — оба робота говорят одним голосом")
        v2 = v1
    parts, spans, t = [], [], 0.0
    gap = os.path.join(OUTPUT_DIR, f"{slug}_gap.wav")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                    "anullsrc=r=44100:cl=mono", "-t", f"{GAP}", "-c:a", "pcm_s16le", gap],
                   check=True)
    for i, ln in enumerate(lines):
        voice = v1 if ln.get("who") == "bit" else v2
        mp3 = os.path.join(OUTPUT_DIR, f"{slug}_l{i:02d}.mp3")
        try:
            _tts(ln.get("say", ""), voice, api_key, mp3)
        except Exception as e:
            print(f"[DIALOG] Реплика {i} не озвучилась: {e}")
            return None, None
        # склеиваем несжатый звук: склейка mp3 подряд даёт щелчки и обрывы на стыках
        p = mp3[:-4] + ".wav"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", mp3,
                        "-ar", "44100", "-ac", "1", "-c:a", "pcm_s16le", p], check=True)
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
                             clip_slot=DIALOG_SLOT, stock_bg=False)
