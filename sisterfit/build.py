# sisterfit/build.py — сборка ежедневного ролика SisterFit (YouTube Shorts + TikTok).
#
# По кругу: упражнение дня → совет сестре → челлендж 30 секунд. Тексты — из sisterfit/bank.py.
# Голос — Gemini TTS «Sulafat» (тот же ключ и код, что у уроков Tamra: tamra/lessons.tts).
# Музыки нет. Свои записи тренировок владелицы в ролики не попадают — только 2D-сестра.
#
#   python -m sisterfit.build --preview   собрать и прислать в чат уведомлений, не публиковать
#   python -m sisterfit.build --publish   собрать и выложить (YouTube + TikTok через Buffer)
#   python -m sisterfit.build --local out.mp4 [--kind exercise|tip|challenge]  без голоса (проверка кадров)
#
# Переменные: GEMINI_TTS_API_KEY (или GEMINI_API_KEY) — голос; SISTERFIT_YOUTUBE_TOKEN_JSON —
# ключ YouTube-канала SisterFit; BUFFER_API_KEY + SISTERFIT_BUFFER_TIKTOK (id канала TikTok в Buffer,
# только явный id — чтобы ролик не ушёл в чужой TikTok); TELEGRAM_BOT_TOKEN/TELEGRAM_ALERT_CHAT_ID.
import array
import io
import json
import math
import os
import subprocess
import sys
import tempfile
import wave

from PIL import Image, ImageDraw

from sisterfit import art, bank

FPS = 24
SR = 24000
STATE = os.path.join(os.getenv("DATA_DIR", "state"), "sisterfit_state.json")
BOT = os.getenv("SISTERFIT_BOT", "@Sisters_training_bot")
STYLE = ("A warm, kind, encouraging female fitness coach speaking to Muslim sisters at home. "
         "Calm and clear, friendly, not rushed, no exaggerated excitement. Natural Russian. "
         "Read the text exactly as written, word for word. "
         "Make a clear pause of about one second between paragraphs.")
KINDS = ["exercise", "tip", "challenge"]


# ── состояние ────────────────────────────────────────────────────────────

def load_state():
    try:
        with open(STATE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"n": 0, "ex": 0, "tip": 0, "day": 1, "history": []}


def save_state(st):
    os.makedirs(os.path.dirname(STATE) or ".", exist_ok=True)
    st["history"] = st.get("history", [])[-60:]
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=1)


# ── голос ────────────────────────────────────────────────────────────────

def speakable(text):
    t = text.replace("(с.а.в.)", ", мир ему и благословение Аллаха,")
    t = t.replace("SisterFit", "Систерфит").replace("«", "").replace("»", "")
    return t.replace(" — ", ", ").replace("–", " до ")


def tts(text):
    """→ список сэмплов 16 бит 24 кГц (array 'h')."""
    if os.getenv("SISTERFIT_FAKE_TTS"):
        return array.array("h", bytes(2 * int(SR * max(1.0, len(text.split()) * 0.4))))
    from tamra import lessons
    lessons.TTS_STYLE = STYLE
    raw = lessons.tts(speakable(text))
    with wave.open(io.BytesIO(raw)) as w:
        rate, ch, sw = w.getframerate(), w.getnchannels(), w.getsampwidth()
        frames = w.readframes(w.getnframes())
    if (rate, ch, sw) != (SR, 1, 2):  # на всякий случай приводим через ffmpeg
        p = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", "pipe:0", "-f", "s16le", "-ac", "1",
                            "-ar", str(SR), "pipe:1"], input=raw, capture_output=True, check=True)
        frames = p.stdout
    a = array.array("h")
    a.frombytes(frames)
    return a


# ── план ролика: сегменты с длительностью, голосом и рисованием ─────────

class Seg:
    def __init__(self, dur, draw, voice=(), fixed=False, floor=True):
        self.dur, self.draw, self.voice, self.fixed, self.floor = dur, draw, list(voice), fixed, floor


def plan_exercise(ex):
    fn, rep_len = art.MOVES[ex["move"]]
    reps = ex["reps"]
    work = reps * rep_len

    def intro(d, t):
        art.header(d)
        art.text_c(d, 130, "Упражнение дня", 58)
        art.text_c(d, 210, f"{ex['name']} — {ex['sub']}", 36, art.ROSE)
        art.sister(d, art.idle(t))

    def reps_(d, t):
        art.header(d)
        art.text_c(d, 130, "Упражнение дня", 58)
        art.text_c(d, 210, ex["name"], 36, art.ROSE)
        n = min(reps - 1, int(t // rep_len))
        art.sister(d, fn((t % rep_len) / rep_len))
        art.ring(d, 590, 380, 90, (n + 1) / reps, f"{n + 1}/{reps}")
        art.card(d, 1105, ex["tips"][min(2, int(t // (work / 3)))], 32)

    def done(d, t):
        art.header(d)
        art.text_c(d, 130, "Упражнение дня", 58)
        art.text_c(d, 285, "Ты молодец!", 56, art.ROSE)
        art.sister(d, art.idle(t))

    tips_v = [(i * work / 3 + 0.4, tip) for i, tip in enumerate(ex["tips"])]
    return [Seg(3.0, intro, [(0.2, f"Упражнение дня: {ex['name']}. {ex['why']}")]),
            Seg(work, reps_, tips_v, fixed=True),
            Seg(2.4, done, [(0.2, "Молодец, сестра! Повтори ещё два подхода.")]),
            Seg(5.0, lambda d, t: art.cta(d, t, BOT), [(0.3, bank.CTA_VOICE)])]


def _icon(d, kind, t):
    if kind == "glass":
        art.glass(d, 520, 420, min(1, t / 6))
    elif kind == "plate":
        d.ellipse([art.P(420, 410), art.P(640, 630)], fill=art.WHITE, outline=art.PLUM, width=6 * art.S)
        d.pieslice([art.P(440, 430), art.P(620, 610)], 90, 270, fill=(150, 200, 120))
        d.pieslice([art.P(440, 430), art.P(620, 610)], 270, 360, fill=(220, 150, 120))
        d.pieslice([art.P(440, 430), art.P(620, 610)], 0, 90, fill=(240, 210, 140))
    elif kind == "moon":
        d.ellipse([art.P(440, 400), art.P(620, 580)], fill=(250, 220, 140))
        d.ellipse([art.P(480, 380), art.P(650, 550)], fill=(252, 224, 230))
    elif kind == "steps":
        for i in range(4):
            if t * 2 > i:
                x, y = 470 + (i % 2) * 70, 600 - i * 60
                d.ellipse([art.P(x, y), art.P(x + 40, y + 62)], fill=art.ROSE)
    else:  # heart
        s = 1 + 0.06 * math.sin(t * 6)
        cx, cy, r = 530, 500, 55 * s
        d.ellipse([art.P(cx - 2 * r, cy - r), art.P(cx, cy + r)], fill=art.ROSE)
        d.ellipse([art.P(cx, cy - r), art.P(cx + 2 * r, cy + r)], fill=art.ROSE)
        d.polygon([art.P(cx - 2 * r + 4, cy + 20), art.P(cx + 2 * r - 4, cy + 20), art.P(cx, cy + 2.4 * r)], fill=art.ROSE)


def plan_tip(tip):
    cards = tip["cards"]

    def scene(n_cards):
        def draw(d, t):
            art.header(d)
            art.text_c(d, 130, "Совет сестре", 58)
            art.text_c(d, 210, tip["title"], 38, art.ROSE)
            d.ellipse([art.P(90, 700), art.P(330, 730)], fill=art.FLOOR)
            pose = art.idle(t)
            if tip["icon"] == "glass":
                pose.update(hands=[(-14, 176), (-70, 40)], front=[False, True])
            hp = art.sister(d, pose, cx=200, scale=0.62, floor=715)
            if tip["icon"] == "glass":
                d.rounded_rectangle([art.P(hp[0] - 20, hp[1] - 60), art.P(hp[0] + 20, hp[1] + 4)], radius=8 * art.S,
                                    fill=(140, 196, 230), outline=art.PLUM, width=3 * art.S)
            _icon(d, tip["icon"], t + n_cards * 3)
            y = 790
            for s in cards[max(0, n_cards - 2):n_cards]:
                y = art.card(d, y, s, 30) + 30
            if tip.get("source") and n_cards == len(cards):
                f = art.font(18, False)
                tw = d.textlength(tip["source"], font=f) / art.S
                d.text(art.P(360 - tw / 2, 1205), tip["source"], font=f, fill=(150, 110, 130))
            art.ai_mark(d)
        return draw

    segs = [Seg(2.2, scene(0), [(0.2, f"Совет сестре: {tip['title']}.")], floor=False)]
    for i, c in enumerate(cards):
        segs.append(Seg(2.8, scene(i + 1), [(0.15, c)], floor=False))
    segs.append(Seg(5.0, lambda d, t: art.cta(d, t, BOT), [(0.3, bank.CTA_VOICE)]))
    return segs


def plan_challenge(day, item):
    move, name, cue = item
    fn, rep_len = art.MOVES[move]

    def top(d):
        art.header(d)
        art.text_c(d, 120, "Челлендж 30 секунд", 44)
        art.pill(d, 195, f"День {day} из {bank.CHALLENGE_DAYS}", 28, art.WHITE, art.PLUM)

    def intro(d, t):
        top(d)
        art.sister(d, art.idle(t))
        art.ring(d, 560, 380, 90, 0, "Старт")
        art.card(d, 1105, name, 32)

    def count(d, t):
        top(d)
        art.sister(d, art.idle(t))
        art.ring(d, 560, 380, 90, 0, str(3 - min(2, int(t))))
        art.card(d, 1105, name, 32)

    def work(d, t):
        top(d)
        art.sister(d, fn((t / rep_len) % 1))
        art.ring(d, 560, 380, 90, t / 30, max(0, 30 - int(t)))
        msg = cue if t < 10 else ("Дыши ровно, не спеши" if t < 20 else "Ещё чуть-чуть!")
        art.card(d, 1105, msg, 32)

    last = day >= bank.CHALLENGE_DAYS
    end_text = ("Ты прошла все 30 дней! Завтра начинаем новый круг." if last
                else f"Получилось? Напиши «сделала» в комментариях. Завтра — день {day + 1}")

    def outro(d, t):
        top(d)
        art.sister(d, art.idle(t))
        art.ring(d, 560, 380, 90, 1, 0)
        art.card(d, 1060, end_text, 30)

    return [Seg(3.2, intro, [(0.2, f"Челлендж тридцать секунд, день {day}. Сегодня — {name}. Повторяй за мной!")]),
            Seg(3.0, count, [], fixed=True),
            Seg(30.0, work, [(0.1, "Начали!"), (10.0, cue), (20.0, "Ещё десять секунд!"), (25.0, "Последние пять!")], fixed=True),
            Seg(3.5, outro, [(0.2, "Стоп! " + end_text)]),
            Seg(5.0, lambda d, t: art.cta(d, t, BOT), [(0.3, bank.CTA_VOICE)])]


# ── что сегодня ──────────────────────────────────────────────────────────

def pick(st, kind=None):
    kind = kind or KINDS[st["n"] % 3]
    if kind == "exercise":
        ex = bank.EXERCISES[st["ex"] % len(bank.EXERCISES)]
        return kind, ex, plan_exercise(ex)
    if kind == "tip":
        tip = bank.TIPS[st["tip"] % len(bank.TIPS)]
        return kind, tip, plan_tip(tip)
    day = (st["day"] - 1) % bank.CHALLENGE_DAYS + 1
    item = bank.CHALLENGE[(day - 1) % len(bank.CHALLENGE)]
    return kind, {"day": day, "name": item[1]}, plan_challenge(day, item)


def advance(st, kind, item):
    st["n"] += 1
    if kind == "exercise":
        st["ex"] += 1
    elif kind == "tip":
        st["tip"] += 1
    else:
        st["day"] = item["day"] % bank.CHALLENGE_DAYS + 1
    st.setdefault("history", []).append({"kind": kind, "id": item.get("id") or f"day{item.get('day')}"})


def texts(kind, item):
    """Название, описание, теги."""
    link = "https://t.me/" + BOT.lstrip("@")
    tail = (f"\n\nПолные тренировки для сестёр — в закрытом канале. Вход через бота: {link}\n"
            "Дома, без инвентаря, 25–30 минут.\n\n#SisterFit #тренировкидома #спортдлясестёр #мусульманка #здоровье")
    if kind == "exercise":
        title = f"Упражнение дня: {item['name']} — дома без инвентаря"
        desc = f"{item['name']} — {item['sub']}. {item['why']}\n\n" + "\n".join("• " + t for t in item["tips"])
    elif kind == "tip":
        title = f"Совет сестре: {item['title']}"
        desc = "\n".join("• " + c for c in item["cards"]) + (f"\n{item['source']}" if item.get("source") else "")
    else:
        title = f"Челлендж 30 секунд · день {item['day']}: {item['name']}"
        desc = (f"День {item['day']} из {bank.CHALLENGE_DAYS}. Повторяй за сестрой 30 секунд и напиши "
                "«сделала» в комментариях.")
    tags = ["SisterFit", "тренировки дома", "спорт для сестёр", "фитнес для мусульманок", "здоровье"]
    return title, desc + tail, tags


# ── сборка ───────────────────────────────────────────────────────────────

def split_voice(a, n):
    """Одна озвучка всего ролика → n кусков по паузам между абзацами.
    Бесплатный ключ Gemini даёт 10 озвучек в день, поэтому весь ролик — одним запросом."""
    if n <= 1:
        return [a]
    win = int(SR * 0.02)
    loud = [max(abs(v) for v in a[i:i + win]) > 500 for i in range(0, len(a) - win, win)]
    gaps, start = [], None
    for i, l in enumerate(loud + [True]):
        if not l and start is None:
            start = i
        elif l and start is not None:
            if (i - start) * 0.02 >= 0.3 and start > 0 and i < len(loud):
                gaps.append((i - start, start, i))
            start = None
    if len(gaps) >= n - 1:
        cuts = sorted(gaps, reverse=True)[:n - 1]
        cuts = sorted((st_ + en) // 2 * win for _, st_, en in cuts)
        bounds = [0] + cuts + [len(a)]
        return [a[bounds[i]:bounds[i + 1]] for i in range(n)]
    return None


def trim(a):
    """Срезать тишину по краям куска."""
    i, j = 0, len(a)
    while i < j and abs(a[i]) < 400:
        i += 1
    while j > i and abs(a[j - 1]) < 400:
        j -= 1
    return a[max(0, i - int(SR * 0.05)):min(len(a), j + int(SR * 0.08))]


def voice_clips(lines, voice=True):
    if not voice:
        return [array.array("h") for _ in lines]
    if os.getenv("SISTERFIT_FAKE_TTS"):
        return [tts(t) for t in lines]
    whole = tts("\n\n".join(l.rstrip(".!?") + "." if not l.rstrip().endswith(("!", "?", ".")) else l for l in lines))
    parts = split_voice(whole, len(lines))
    if parts is None:  # пауз не хватило — делим по длине текста
        tot = sum(len(l) for l in lines)
        parts, pos = [], 0
        for l in lines:
            k = int(len(whole) * len(l) / tot)
            parts.append(whole[pos:pos + k])
            pos += k
    return [trim(p) for p in parts]


def render(segs, out_path, voice=True):
    # голос → длительности
    lines = [text for s in segs for _, text in s.voice]
    audio = iter(voice_clips(lines, voice))
    clips = []  # (абсолютное время, сэмплы)
    t0 = 0.0
    for s in segs:
        need = s.dur
        for off, text in s.voice:
            a = next(audio)
            clips.append((t0 + off, a))
            if not s.fixed:
                need = max(need, off + len(a) / SR + 0.35)
        s.dur = need
        t0 += s.dur
    total = t0
    track = array.array("h", bytes(2 * int(total * SR + SR)))
    for start, a in clips:
        i0 = int(start * SR)
        for j, v in enumerate(a):
            if i0 + j < len(track):
                track[i0 + j] = max(-32768, min(32767, track[i0 + j] + v))
    tmp = tempfile.mkdtemp()
    wav = os.path.join(tmp, "voice.wav")
    with wave.open(wav, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes(track.tobytes())
    bg_floor, bg_plain = art.background(True), art.background(False)
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                          "-s", f"{art.W}x{art.H}", "-r", str(FPS), "-i", "-", "-i", wav,
                          "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "22", "-preset", "fast",
                          "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart", out_path],
                         stdin=subprocess.PIPE)
    for i in range(int(total * FPS)):
        t = i / FPS
        acc = 0.0
        for s in segs:
            if t < acc + s.dur or s is segs[-1]:
                im = (bg_floor if s.floor else bg_plain).copy()
                d = ImageDraw.Draw(im)
                s.draw(d, t - acc)
                if s.draw.__name__ != "<lambda>":
                    art.ai_mark(d)
                break
            acc += s.dur
        p.stdin.write(im.resize((art.W, art.H), Image.LANCZOS).tobytes())
    p.stdin.close()
    p.wait()
    return total


def publish(video, kind, item):
    import telegram_notify
    title, desc, tags = texts(kind, item)
    done = []
    token = os.getenv("SISTERFIT_YOUTUBE_TOKEN_JSON", "").strip()
    if token:
        from tamra.publish import youtube_short
        vid = youtube_short(video, title, desc, tags, token_json=token)
        if vid:
            done.append(f"YouTube https://youtube.com/shorts/{vid}")
    else:
        print("[SISTERFIT] нет SISTERFIT_YOUTUBE_TOKEN_JSON — YouTube пропущен")
    ch_id = os.getenv("SISTERFIT_BUFFER_TIKTOK", "").strip()
    if ch_id:
        import buffer_poster
        for org in buffer_poster.organizations():
            for ch in buffer_poster.channels(org["id"]):
                if ch["id"] == ch_id:
                    caption = f"{title}\n\nПолные тренировки — в закрытом канале для сестёр, бот {BOT} в профиле.\n#SisterFit #тренировкидома #спортдлясестёр"
                    buffer_poster.post_video(video, caption, org["id"], ch, ai_generated=True)
                    done.append(f"TikTok {ch.get('name')}")
    else:
        print("[SISTERFIT] нет SISTERFIT_BUFFER_TIKTOK — TikTok пропущен")
    telegram_notify.alert_ok("SisterFit: " + (", ".join(done) if done else "ролик собран, но площадки не подключены")
                             + f"\n{title}")
    return done


def main(argv):
    st = load_state()
    kind = None
    if "--kind" in argv:
        kind = argv[argv.index("--kind") + 1]
    kind, item, segs = pick(st, kind)
    if "--local" in argv:
        out = argv[argv.index("--local") + 1]
        os.environ["SISTERFIT_FAKE_TTS"] = os.environ.get("SISTERFIT_FAKE_TTS", "1")
        render(segs, out)
        print(out)
        return
    out = os.path.join(tempfile.mkdtemp(), f"sisterfit_{kind}.mp4")
    total = render(segs, out)
    title, desc, _ = texts(kind, item)
    print(f"[SISTERFIT] {kind}: {title} ({total:.1f} с) → {out}")
    if "--preview" in argv:
        import telegram_notify
        telegram_notify.send_preview_video(out, f"Предпросмотр SisterFit (не опубликован)\n{title}")
        with open(os.getenv("GITHUB_OUTPUT", os.devnull), "a") as f:
            f.write(f"video={out}\n")
        return
    if "--publish" in argv:
        done = publish(out, kind, item)
        if done:
            advance(st, kind, item)
            save_state(st)


if __name__ == "__main__":
    main(sys.argv[1:])
