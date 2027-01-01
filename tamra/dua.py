# dua.py — серия шортсов Tamra «Учим дуа»: ребёнок слушает дуа по частям и повторяет.
#
# Дуа и переводы записаны вручную (нейросеть их не сочиняет), текст сверен с Кораном/сборниками.
# Порядок ролика: приветствие → «Послушай» часть 1 → «Теперь повтори» (пауза, полоска заполняется)
# → «Ещё раз» → пауза … по всем частям → «А теперь целиком» ×2 → смысл → призыв в школу.
# Картинка — оазис Tamra и Финик (рисунки из tamra/facts.py), голос — Gemini TTS Sulafat
# (lessons.tts). Голосу уходит арабский текст в чтении с остановкой (поле speak), на экране —
# текст с харакатами как в мусхафе (поле ar).
#
# Проверка:
#   python -m tamra.dua --out output/dua --ids ilm
#   TAMRA_LESSON_FAKE_TTS=1 python -m tamra.dua --out output/dua --ids ilm   (без ключа, тишина)
import argparse
import array
import json
import os
import subprocess
import wave

from PIL import Image, ImageDraw, ImageFilter

from tamra import lessons, facts
from tamra.lessons import W, H, FPS, SR, font, fit

DARK_INK = (40, 30, 25)
GREEN_D = (15, 110, 86)
MUTED = (120, 105, 95)
GOLD = (242, 199, 110)
WHITE = (255, 255, 255)

AR_STYLE = (
    "You are a kind Muslim teacher reciting a short dua from the Quran for small children. "
    "Recite ONLY the Arabic words given, in correct classical Quranic Arabic with proper tajweed: "
    "clear doubled consonants (shadda), full long vowels, the letter ʿayn from the throat, "
    "no Russian accent. Slow, calm and clear so a child can repeat after you. "
    "Do not add any other words.")

# ── банк дуа ───────────────────────────────────────────────────────────────
# parts: (ar — как на экране, speak — что читает голос, translit, перевод части)
DUAS = {
    "ilm": {
        "n": 1,
        "title": "Дуа о знании",
        "when": "Читай его перед учёбой и перед уроками Tamra!",
        "source": "Коран, сура Та-Ха, 20:114",
        "full_ar": "رَبِّ زِدْنِي عِلْمًا",
        "full_speak": "رَبِّ زِدْنِي عِلْمَا",
        "full_translit": "Рабби зидни ильма",
        "meaning": "Господи, прибавь мне знания!",
        "parts": [
            ("رَبِّ", "رَبِّ", "Рабби", "Господи,"),
            ("زِدْنِي", "زِدْنِي", "зидни", "прибавь мне"),
            ("عِلْمًا", "عِلْمَا", "ильма", "знания!"),
        ],
        "intro": "Ассаляму алейкум! Давай сегодня выучим дуа о знании.",
        "meaning_say": "Это дуа из Корана: Господи, прибавь мне знания! Читай его перед учёбой.",
        "hashtags": ["#дуа", "#дуадлядетей", "#исламдлядетей", "#раббизидниильма", "#учимдуа"],
    },
}

# Сколько раз ребёнок повторяет каждую часть: 1 — ролик ~50 с (шортсы держат внимание лучше
# до минуты), 2 — ~85 с, для тех, кто учит наизусть.
ROUNDS = int(os.getenv("TAMRA_DUA_ROUNDS", "1"))

CUES = {
    "listen": "Послушай.",
    "repeat": "Теперь повтори!",
    "again": "Ещё раз!",
    "whole": "А теперь целиком!",
    "outro": "Молодец! Больше уроков — в школе Тамра. Ссылка в описании.",
}


# ── звук ───────────────────────────────────────────────────────────────────

def _clip(text, path, style=None):
    if not os.path.exists(path):
        lessons._pcm(lessons.tts(text, style=style), path)
    with wave.open(path) as w:
        return array.array("h", w.readframes(w.getnframes()))


def plan(dua, wd):
    """Голос по кусочкам → список событий (что на экране, когда) и общая дорожка."""
    cl = {}
    def c(key, text, style=None):
        if key not in cl:
            cl[key] = _clip(text, os.path.join(wd, f"v_{key}.wav"), style)
        return cl[key]

    ev, segs = [], []
    t = 0.5

    def say(key, text, scene, style=None, gap=0.35, **kw):
        nonlocal t
        a = c(key, text, style)
        d = len(a) / SR
        segs.append((a, t))
        ev.append(dict(scene=scene, kind="say", start=t, end=t + d, **kw))
        t += d + gap

    def pause(scene, secs, **kw):
        nonlocal t
        ev.append(dict(scene=scene, kind="pause", start=t, end=t + secs, **kw))
        t += secs + 0.3

    n = len(dua["parts"])
    say("intro", dua["intro"], "intro", gap=0.6)
    for i, (ar, speak, tr, ru) in enumerate(dua["parts"]):
        p = dict(part=i)
        say("listen", CUES["listen"], "listen", **p)
        say(f"p{i}", speak, "listen", style=AR_STYLE, gap=0.5, ar_on=True, **p)
        say("repeat", CUES["repeat"], "repeat", gap=0.1, **p)
        pl = max(2.2, len(cl[f"p{i}"]) / SR * 1.6 + 1.0)
        pause("repeat", pl, **p)
        if ROUNDS > 1:
            say("again", CUES["again"], "listen", **p)
            say(f"p{i}", speak, "listen", style=AR_STYLE, gap=0.2, ar_on=True, **p)
            pause("repeat", pl, **p)
    say("whole", CUES["whole"], "whole")
    say("full", dua["full_speak"], "whole", style=AR_STYLE, gap=0.4, ar_on=True)
    say("repeat", CUES["repeat"], "whole_rep", gap=0.1)
    pl = max(3.5, len(cl["full"]) / SR * 1.2 + 0.8)
    pause("whole_rep", pl)
    if ROUNDS > 1:
        say("full", dua["full_speak"], "whole", style=AR_STYLE, gap=0.2, ar_on=True)
        pause("whole_rep", pl)
    say("meaning", dua["meaning_say"], "meaning", gap=0.5)
    say("outro", CUES["outro"], "outro", gap=0.2)
    total = t + 1.0

    buf = array.array("h", [0] * int(total * SR))
    for a, st in segs:
        o = int(st * SR)
        buf[o:o + len(a)] = a[:len(buf) - o]
    wav = os.path.join(wd, "voice.wav")
    with wave.open(wav, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes(buf.tobytes())
    return ev, total, wav, n


# ── картинка ───────────────────────────────────────────────────────────────

def _txt(d, xy, text, f, fill, anchor="mm"):
    lessons._draw_text(d, xy, text, f, fill, anchor=anchor)


def _base():
    bg = facts.background("oasis").copy()
    # мягкая светлая подложка сверху под карточку
    veil = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(veil).rectangle((0, 0, W, 1250), fill=(255, 250, 240, 110))
    bg.alpha_composite(veil.filter(ImageFilter.GaussianBlur(40)))
    return bg


_LOGO = None


def _logo_block():
    """Логотип школы по центру сверху (как просила): иконка-финик и надпись Tamra School."""
    global _LOGO
    if _LOGO is None:
        im = Image.new("RGBA", (W, 200), (0, 0, 0, 0))
        lg = lessons._logo()
        if lg is not None:
            lg = lg.resize((112, 112), Image.LANCZOS)
            im.alpha_composite(lg, (W // 2 - 56, 14))
        d = ImageDraw.Draw(im)
        _txt(d, (W / 2, 166), "Tamra School", font(44), GREEN_D)
        _LOGO = im
    return _LOGO


def _header(title, sub):
    im = Image.new("RGBA", (W, 190), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((70, 10, W - 70, 180), radius=85, fill=(255, 255, 255, 240))
    f, _ = fit(title, W - 220, 1, 76)
    _txt(d, (W / 2, 76), title, f, GREEN_D)
    _txt(d, (W / 2, 146), sub, font(36, "Bold"), MUTED)
    return im


def _lines(d, text, cw, size, max_lines, weight="Bold", min_size=36):
    f, lines = fit(text, cw, max_lines, size, min_size=min_size, weight=weight)
    return f, lines


def _card(top, ar, translit, ru, bar=None, ar_size=150, extra=None):
    """Белая карточка: «Часть N из M», арабский, чтение, перевод, полоска. Высота по содержимому."""
    cw = W - 120
    inner = cw - 110
    d0 = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    items = []  # (kind, text, font, color, height)
    if top:
        items.append(("t", top, font(40, "Bold"), MUTED, 70))
    if ar:
        f, _ = fit(ar, inner, 1, ar_size, min_size=70)
        fa = font(f.size, arabic=True)
        items.append(("t", ar, fa, DARK_INK, int(fa.size * 1.5)))
    if translit:
        f, _ = fit(translit, inner, 1, 72)
        items.append(("t", translit, f, GREEN_D, int(f.size * 1.35)))
    for txt, size, col in ([(ru, 52, MUTED)] if ru else []) + (extra or []):
        f, ls = _lines(d0, txt, inner, size, 3)
        for ln in ls:
            items.append(("t", ln, f, col, int(f.size * 1.3)))
    ch = 60 + sum(h for *_, h in items) + (90 if bar is not None else 40)
    im = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, cw - 1, ch - 1), radius=44, fill=(255, 253, 247, 245),
                        outline=(230, 215, 190), width=4)
    y = 40
    for _, txt, f, col, h in items:
        _txt(d, (cw / 2, y + h / 2), txt, f, col)
        y += h
    if bar is not None:
        bx0, bx1, by = 160, cw - 160, ch - 55
        d.rounded_rectangle((bx0, by - 10, bx1, by + 10), radius=10, fill=(232, 224, 210))
        if bar > 0:
            d.rounded_rectangle((bx0, by - 10, bx0 + (bx1 - bx0) * min(1, bar), by + 10), radius=10,
                                fill=(92, 200, 160))
    return im


def _bubble(text):
    f = font(44, "ExtraBold")
    d0 = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    tw = d0.textlength(text, font=f)
    im = Image.new("RGBA", (int(tw) + 90, 130), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, im.width - 1, 100), radius=40, fill=(255, 255, 255, 245))
    d.polygon([(70, 98), (110, 98), (80, 128)], fill=(255, 255, 255, 245))
    _txt(d, (im.width / 2, 50), text, f, GREEN_D)
    return im


HEAD = {
    "intro": "Учим дуа", "listen": "Послушай", "repeat": "Теперь повтори",
    "whole": "А теперь целиком", "whole_rep": "Теперь повтори", "meaning": "Что это значит?",
    "outro": "Молодец!",
}


def build(dua, wd, mp4):
    os.makedirs(wd, exist_ok=True)
    ev, total, wav, n = plan(dua, wd)
    base = _base()
    cache = {}

    def layer(e, bar):
        sc = e["scene"]
        key = (sc, e.get("part"), round(bar, 2) if bar is not None else None)
        if key in cache:
            return cache[key]
        im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        sub = f"{dua['title']} · Tamra"
        im.alpha_composite(_logo_block(), (0, 20))
        im.alpha_composite(_header(HEAD[sc], sub), (0, 225))
        if sc in ("listen", "repeat"):
            i = e["part"]
            ar, _, tr, ru = dua["parts"][i]
            card = _card(f"Часть {i + 1} из {n}", ar, tr, ru, bar=bar if bar is not None else 0)
        elif sc in ("whole", "whole_rep"):
            card = _card("Целиком", dua["full_ar"], dua["full_translit"], dua["meaning"],
                         bar=bar if bar is not None else 0, ar_size=120)
        elif sc == "intro":
            card = _card(dua["title"], dua["full_ar"], dua["full_translit"], dua["source"], ar_size=120)
        elif sc == "meaning":
            card = _card(dua["source"], dua["full_ar"], dua["meaning"], "", ar_size=110,
                         extra=[(dua["when"], 48, DARK_INK)])
        else:  # outro
            card = _card("", "", "Учи с нами!", "", extra=[
                ("Уроки с Хадижей, Марьям и другими учителями Tamra", 50, MUTED),
                ("Неделя бесплатно в боте школы:", 46, MUTED),
                ("@" + lessons.SCHOOL_BOT, 62, GREEN_D)])
        im.alpha_composite(card, (60, 445))
        if len(cache) < 400:
            cache[key] = im
        return im

    bubble = _bubble("Твоя очередь!")
    frames = int(total * FPS)
    proc = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
         "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", wav,
         "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart", mp4],
        stdin=subprocess.PIPE)
    cur = ev[0]
    for k in range(frames):
        t = k / FPS
        for e in ev:
            if e["start"] <= t:
                cur = e
        e = cur
        talking = e["kind"] == "say" and t <= e["end"]
        bar = None
        if e["kind"] == "pause" and t <= e["end"]:
            bar = (t - e["start"]) / max(0.1, e["end"] - e["start"])
            bar = round(bar * 40) / 40
        elif e["scene"] in ("repeat", "whole_rep") and e["kind"] == "pause":
            bar = 1.0
        fr = base.copy()
        fr.alpha_composite(layer(e, bar))
        # Финик внизу: говорит — рот открывается, в паузу слушает ребёнка
        mouth = 1 if talking and int(t * 7) % 2 == 0 else 0
        blink = 1 if (t % 3.7) < 0.12 else 0
        bob = int(6 * ((t * 2) % 2 - 1) ** 2)
        fin = facts.sprite("finik", 260, blink, mouth)
        fr.alpha_composite(fin, (W // 2 - fin.width // 2, 1500 - bob))
        if e["kind"] == "pause" and t <= e["end"]:
            fr.alpha_composite(bubble, (W // 2 + 40, 1380))
        proc.stdin.write(fr.convert("RGB").tobytes())
    proc.stdin.close()
    proc.wait()
    if proc.returncode:
        raise RuntimeError("ffmpeg не собрал ролик")
    return mp4, round(total, 1)


def texts_for(dua):
    tags = list(dua["hashtags"]) + ["#tamraschool", "#онлайншкола"]
    caption = (f"{dua['title']}: {dua['full_ar']} — «{dua['full_translit']}».\n"
               f"Смысл: {dua['meaning']} ({dua['source']}).\n"
               f"Слушай по частям и повторяй вслух. {dua['when']}\n\n"
               "Уроки с Хадижей, Марьям и другими учителями Tamra School."
               f"\n\n👉 Неделя бесплатно в боте школы:\nhttps://t.me/{lessons.SCHOOL_BOT}")
    return {"hook": dua["title"], "title": f"{dua['full_translit']} — {dua['title'].lower()} | Учим дуа с Tamra"[:95],
            "caption": caption, "hashtags": tags[:10], "subtitles": []}


def build_dua(did, out_dir):
    dua = DUAS[did]
    wd = os.path.join(out_dir, f"dua_{did}")
    mp4 = os.path.join(out_dir, f"dua_{dua['n']:02d}_{did}.mp4")
    path, total = build(dua, wd, mp4)
    with open(mp4 + ".texts.json", "w", encoding="utf-8") as f:
        json.dump({"tamra": texts_for(dua), "voice": lessons.last_tts_key, "seconds": total},
                  f, ensure_ascii=False, indent=1)
    print(f"[DUA] {did}: {path}, {total} с, голос: {lessons.last_tts_key}")
    return path


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join("output", "dua"))
    ap.add_argument("--ids", default="ilm")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    for x in a.ids.split(","):
        build_dua(x.strip(), a.out)
