# bot.py — Telegram-бот Tamra School: сырые клипы + озвучка → готовый ролик «День N».
#
# Как пользоваться (всё в чате с ботом):
#   1. Присылаешь клипы и/или фото (скриншоты экрана тоже) — в том порядке, в каком они
#      должны идти в ролике.
#   2. Присылаешь озвучку: голосовое или аудиофайл. Можно добавить текстовую заметку —
#      «сегодня делала тест по математике», нейросеть учтёт её в хуке и подписи.
#   3. Бот склеивает ролик под длину озвучки, ставит плашку «ДЕНЬ N», хук, субтитры,
#      призыв в конце, делает обложку и пишет подпись с хэштегами — и присылает превью.
#   4. Кнопка «✅ В очередь» — ролик встаёт в очередь публикаций. Бот выкладывает по одному
#      ролику в день в своё время (по умолчанию 19:00 по Алматы) в YouTube, Instagram, TikTok.
#      «🔁 Другой хук» — нейросеть перепишет тексты. «❌ Удалить» — черновик в корзину.
#      Свой хук/подпись: напиши «хук: …» или «подпись: …» (относится к последнему черновику).
#
# Каждое новое голосовое — новый ролик: можно наговорить несколько дней подряд за раз,
# бот соберёт каждый отдельно и пронумерует по порядку.
#
# Только озвучка, без клипов — кадры подбираются со стока (tamra/stock.py: руки, ноутбук,
# стол; каждый клип проверяет ИИ — лиц быть не должно).
#
# Сборка стартует сама, когда есть озвучка и минуту ничего не приходило.
# Без озвучки — напиши «готово», ролик соберётся немым, с хуком и призывом.
#
# Окружение:
#   TAMRA_TG_TOKEN    — токен ОТДЕЛЬНОГО бота от @BotFather (не тот, что у Халяль Интеллидженс)
#   TAMRA_TG_CHAT_ID  — твой chat id; если не задан, хозяином станет первый, кто напишет /start
#   TAMRA_PUBLISH_HOUR, TAMRA_TZ — час публикации и часовой пояс (по умолчанию 19 и +5, Алматы);
#                       час можно поменять и из чата: «время 20»
#   GEMINI_API_KEY, ELEVENLABS_API_KEY (необязательно) + ключи площадок (см. tamra/publish.py)
#
# Запуск: python -m tamra.bot          — постоянно (сервер, Render)
#         python -m tamra.bot --once   — один проход (GitHub Actions по расписанию)
import os
import sys
import json
import time
import shutil
import subprocess
import uuid
import requests
from datetime import datetime, timezone, timedelta
from dotenv import load_dotenv

load_dotenv()

from paths import dpath  # noqa: E402
from tamra import montage, writer, stock, scripts, yt_auth, faces, rawcut, cover_art, socials  # noqa: E402

TOKEN = os.getenv("TAMRA_TG_TOKEN", "")
STATE_FILE = dpath("tamra_state.json")
WORK = dpath(os.path.join("output", "tamra"))
IDLE_BEFORE_BUILD = 60       # сек тишины после последнего файла — и можно собирать
IDLE_BEFORE_RAW = 180        # видео без озвучки ждём дольше: вдруг озвучка ещё придёт
TG_DOWNLOAD_LIMIT = 20 * 1024 * 1024  # Bot API не отдаёт файлы тяжелее 20 МБ

HELP = (
    "Ассаляму алейкум! Я собираю ролики «День N» для Tamra School.\n\n"
    "1️⃣ Пришли клипы и/или фото (скриншоты тоже) — в нужном порядке.\n"
    "2️⃣ Пришли озвучку — голосовым или аудиофайлом.\n"
    "3️⃣ По желанию — заметку текстом: о чём сегодняшний день.\n\n"
    "Нет своих клипов — пришли только озвучку: подберу кадры сама "
    "(руки, ноутбук, рабочий стол — без лиц).\n\n"
    "Я склею ролик под озвучку, добавлю «ДЕНЬ N», хук, субтитры, обложку и подпись "
    "и пришлю превью. Дальше — кнопка «В очередь»: публикую по одному ролику в день.\n"
    "Можно наговорить несколько дней сразу — каждое голосовое станет отдельным роликом.\n\n"
    "Команды:\n"
    "• готово — собрать сейчас (можно и без озвучки)\n"
    "• текст — текст озвучки для следующего дня (текст 7 — для дня 7)\n"
    "• темы — все 30 тем роликов\n"
    "• кадры — подобрать новые кадры для последнего черновика\n"
    "• обложка — нарисовать другую обложку для последнего черновика\n"
    "• урок — собрать урок-шортс по следующей теме (сами приходят каждый день и выходят в 19:00)\n"
    "• очередь — что и когда выйдет\n"
    "• ютуб — подключить YouTube-канал с телефона\n"
    "• канал — подключить Telegram-канал (ролики будут выходить и туда)\n"
    "• реклама — прислать готовый рекламный ролик: он уйдёт на все площадки после «✅ В очередь»\n"
    "• upload — прислать свой ролик: сразу уйдёт на все площадки, без очереди\n"
    "• ротация — какая реклама выходит по вторникам и пятницам\n"
    "• инста, тредс, тикток — подключить Instagram, Threads, TikTok\n"
    "• площадки — что подключено\n"
    "• сейчас — опубликовать следующий ролик из очереди немедленно\n"
    "• убрать 5 — убрать «День 5» из очереди\n"
    "• время 20 — публиковать в 20:00\n"
    "• хук: текст — свой хук на экран\n"
    "• подпись: текст — своя подпись\n"
    "• день 12 — поставить номер дня\n"
    "• сброс — очистить присланное\n\n"
    "Боту доступны видео до 20 МБ. Запись экрана тяжелее — сохрани её в CapCut "
    "в 720p, 30 кадров, и пришли файлом (скрепка → Файл)."
)


# ── состояние ──────────────────────────────────────────────────────────────

def _empty_batch():
    return {"media": [], "voice": None, "notes": [], "hook": None, "caption": None, "updated": 0}


def load_state():
    # Файла нет — первый запуск. Файл есть, но не читается (например, застрял git-конфликт) —
    # падаем, НЕ начиная с чистого листа: иначе бот забудет хозяйку, примет и выбросит
    # присланные видео. Упавший проход не трогает Telegram — сообщения дождутся.
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, encoding="utf-8") as f:
            st = json.load(f)
    else:
        st = {}
    st.setdefault("offset", 0)
    st.setdefault("owner", None)
    st.setdefault("day", 1)
    st.setdefault("batch", _empty_batch())
    st.setdefault("drafts", [])
    if st.get("draft"):  # старый формат: один черновик
        st["drafts"].append(st["draft"])
    st.pop("draft", None)
    st.setdefault("pending", [])   # закрытые пачки (по одной на голосовое), ждут сборки
    st.setdefault("queue", [])     # одобренные ролики, по одному в день
    st.setdefault("history", [])
    st.setdefault("stock_used", [])
    st.setdefault("publish_hour", int(os.getenv("TAMRA_PUBLISH_HOUR", "19")))
    st.setdefault("last_publish_date", None)
    st.setdefault("last_fail_notice", None)
    st.setdefault("tg_channel", None)   # {"id", "username", "title"} — куда ещё публикуем
    st.setdefault("lessons", {"cursor": {}, "last_date": None})  # авто-уроки (lessons.py)
    st.setdefault("ads", {"bank": [], "last_date": None})  # ротация рекламы (maybe_post_ad)
    st.setdefault("essays", {"n": 0, "last_date": None})  # рубрика «Минусы обычной школы» (essay.py)
    st.setdefault("alphabet", {"next": 1, "last_date": None, "last_try": None})  # серия букв
    st.setdefault("facts", {"cursor": 0, "done": {}, "pending": []})  # «А ты знал?» (maybe_facts)
    used_days = [d["day"] for d in st["drafts"] + st["queue"] if d.get("day")]
    st["day"] = max([st["day"]] + [x + 1 for x in used_days])  # номер следующего ролика
    return st


def save_state(st):
    os.makedirs(os.path.dirname(STATE_FILE) or ".", exist_ok=True)
    tmp = STATE_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=2)
    os.replace(tmp, STATE_FILE)


# ── Telegram ───────────────────────────────────────────────────────────────

def api(method, files=None, **params):
    url = f"https://api.telegram.org/bot{TOKEN}/{method}"
    if files:
        data = {k: (json.dumps(v) if isinstance(v, (dict, list)) else v) for k, v in params.items()}
        r = requests.post(url, data=data, files=files, timeout=300)
    else:
        r = requests.post(url, json=params, timeout=65)
    return r.json()


def send(chat, text, **kw):
    """Сообщение хозяйке. Обрыв связи с Telegram не роняет работу бота: три попытки, потом
    пропускаем (29 дек из-за обрыва после публикации потерялись отчёт и запись в истории)."""
    for i in range(0, max(1, len(text)), 4000):
        for attempt in range(3):
            try:
                api("sendMessage", chat_id=chat, text=text[i:i + 4000], disable_web_page_preview=True, **kw)
                break
            except Exception as e:
                print(f"[TAMRA] Сообщение не ушло (попытка {attempt + 1}): {e}")
                time.sleep(5 * (attempt + 1))


def download(file_id, dest):
    info = api("getFile", file_id=file_id)
    path = info.get("result", {}).get("file_path")
    if not path:
        raise RuntimeError(f"Telegram не отдал файл: {info.get('description', info)}")
    r = requests.get(f"https://api.telegram.org/file/bot{TOKEN}/{path}", timeout=300)
    r.raise_for_status()
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    with open(dest, "wb") as f:
        f.write(r.content)
    return dest


def _ext(name, default):
    return name.rsplit(".", 1)[-1].lower() if name and "." in name else default


def classify(msg):
    """Что за вложение: ("video"|"photo"|"voice", file_id, ext, size) или None."""
    if msg.get("video"):
        v = msg["video"]
        return "video", v["file_id"], _ext(v.get("file_name"), "mp4"), v.get("file_size", 0)
    if msg.get("video_note"):
        v = msg["video_note"]
        return "video", v["file_id"], "mp4", v.get("file_size", 0)
    if msg.get("animation"):
        v = msg["animation"]
        return "video", v["file_id"], "mp4", v.get("file_size", 0)
    if msg.get("photo"):
        p = msg["photo"][-1]  # самое большое разрешение
        return "photo", p["file_id"], "jpg", p.get("file_size", 0)
    if msg.get("voice"):
        v = msg["voice"]
        return "voice", v["file_id"], "ogg", v.get("file_size", 0)
    if msg.get("audio"):
        a = msg["audio"]
        return "voice", a["file_id"], _ext(a.get("file_name"), "m4a"), a.get("file_size", 0)
    if msg.get("document"):
        d = msg["document"]
        mime, name = d.get("mime_type", ""), d.get("file_name", "")
        kind = ("video" if mime.startswith("video/") else "photo" if mime.startswith("image/")
                else "voice" if mime.startswith("audio/") else None)
        if kind:
            default = {"video": "mp4", "photo": "jpg", "voice": "m4a"}[kind]
            return kind, d["file_id"], _ext(name, default), d.get("file_size", 0)
    return None


# ── сборка и публикация ────────────────────────────────────────────────────

def _prepare_raw(spec, workdir):
    """Сырой ролик со своим голосом: склейка, вырезание пауз и «эээ», ускорение при нужде.
    Возвращает (видео без звука, звук) или None, если в присланных видео нет звука."""
    rawdir = os.path.join(workdir, "raw")
    v_out, a_out = os.path.join(rawdir, "cut.mp4"), os.path.join(rawdir, "cut.wav")
    if os.path.exists(v_out) and os.path.exists(a_out):
        return v_out, a_out
    os.makedirs(rawdir, exist_ok=True)
    paths = [download(m["file_id"], os.path.join(workdir, "src", f"{i:02d}.{m['ext']}"))
             for i, m in enumerate(spec["media"]) if m["kind"] == "video"]
    if not paths or not any(rawcut.has_audio(p) for p in paths):
        return None
    joined = rawcut.join(paths, os.path.join(rawdir, "joined.mp4"))
    if not spec.get("cut"):  # план резки считаем один раз — пересборка режет так же
        speech = os.path.join(rawdir, "speech.wav")
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", joined, "-vn", "-ac", "1",
                        "-ar", "16000", speech], check=True, timeout=600)
        words = writer.elevenlabs_words(speech) or writer.groq_words(speech)
        spec["cut"] = rawcut.plan(joined, words)
    return rawcut.apply(joined, spec["cut"], v_out, a_out, rawdir)


def _fetch_sources(spec, workdir):
    if spec.get("raw"):
        prepared = _prepare_raw(spec, workdir)
        if prepared:
            return [{"path": prepared[0], "kind": "video"}], prepared[1]
        spec["raw"] = False  # звука в видео нет — обычный монтаж
    voice = None
    if spec.get("voice"):
        v = spec["voice"]
        voice = os.path.join(workdir, "src", f"voice.{v['ext']}")
        if not os.path.exists(voice):
            download(v["file_id"], voice)
    media = []
    for i, m in enumerate(spec["media"]):
        p = download(m["file_id"], os.path.join(workdir, "src", f"{i:02d}.{m['ext']}"))
        media.append({"path": p, "kind": m["kind"]})
    if not media:
        media = _stock_media(spec, voice, os.path.join(workdir, "src"))
    return media, voice


def _stock_media(spec, voice, srcdir):
    """Клипов нет — берём сток. Подобранные клипы запоминаются в черновике, чтобы
    пересборка (другой хук, публикация) дала тот же видеоряд без повторной проверки."""
    if spec.get("stock_fallback"):
        return _fallback_media(spec, srcdir)
    if spec.get("stock_clips"):
        out = []
        for c in spec["stock_clips"]:
            raw = stock.download(c["url"], os.path.join(srcdir, f"raw_{c['id']}.mp4"))
            path = os.path.join(srcdir, f"stock_{c['id']}.mp4")
            faces.blur_video(raw, path)  # при пересборке лица размываются так же, как при подборе
            os.remove(raw)
            out.append({"path": path, "kind": "video"})
        return out
    seconds = montage.duration(voice) if voice else 15
    count = max(3, min(8, int(seconds / 4) + 1))  # новый кадр примерно каждые 4 секунды
    picked = stock.pick(count, spec.get("stock_exclude", []), srcdir,
                        queries=(spec.get("texts") or {}).get("stock_queries"))
    if not picked:
        # Сток не дал ни одного клипа без лиц и взрослых — не роняем сборку: фоном идёт
        # нарисованная картинка в стиле обложки (с плавным наездом), а если и её нет —
        # фирменный фон с логотипом. Субтитры, хук и озвучка — как обычно.
        print("[TAMRA] Сток пуст — фон из нарисованной картинки")
        spec["stock_fallback"] = True
        return _fallback_media(spec, srcdir)
    spec["stock_clips"] = [{"id": c["id"], "url": c["url"]} for c in picked]
    return [{"path": c["path"], "kind": "video"} for c in picked]


def _fallback_media(spec, srcdir):
    """Фон без стока: картинка обложки (тот же seed — та же картинка) или фирменный фон."""
    art = os.path.join(os.path.dirname(srcdir), "cover_art.jpg")
    if not os.path.exists(art):
        seed = spec.setdefault("cover_seed", cover_art.new_seed())
        if not cover_art.generate((spec.get("texts") or {}).get("cover_scene"), seed, art):
            art = montage.draw_brand_bg(os.path.join(srcdir, "brand_bg.png"))
    return [{"path": art, "kind": "photo"}]


def render(draft):
    """Собирает видео черновика (или берёт уже собранное). Возвращает (mp4, обложка)."""
    workdir = os.path.join(WORK, draft["id"])
    if draft.get("kind") in ("lesson", "ad", "essay", "fact"):  # готовый ролик, лежит в Telegram
        out = os.path.join(workdir, f"{draft['kind']}.mp4")
        if not os.path.exists(out):
            download(draft["video_file_id"], out)
        return out, None
    out = os.path.join(workdir, f"tamra_day{draft['day']}.mp4")
    cover = os.path.splitext(out)[0] + "_cover.jpg"
    if os.path.exists(out) and os.path.exists(cover) and draft.get("rendered_hook") == draft["texts"]["hook"]:
        return out, cover
    media, voice = _fetch_sources(draft, workdir)
    montage.build(media, voice, draft["day"], draft["texts"]["hook"],
                  draft["texts"]["subtitles"], os.path.join(workdir, "work"), out,
                  cover_png=_cover_png(draft, workdir))
    draft["rendered_hook"] = draft["texts"]["hook"]
    return out, cover


def _cover_png(draft, workdir):
    """Игровая обложка из кубиков (cover_art). Не вышло нарисовать — ролик без неё, как раньше."""
    if draft.get("cover_off"):
        return None
    art = os.path.join(workdir, "cover_art.jpg")
    png = os.path.join(workdir, "cover_full.png")
    try:
        if not os.path.exists(art):
            seed = draft.setdefault("cover_seed", cover_art.new_seed())  # тот же seed — та же картинка
            source = cover_art.generate(draft["texts"].get("cover_scene"), seed, art)
            draft["cover_note"] = ("" if source == "gemini" else
                                   f"Обложку рисовала запасная нейросеть — Gemini не ответил: "
                                   f"{cover_art.last_error or 'неизвестно'}")
            if not source:
                print("[TAMRA] Обложка не нарисовалась — ролик без неё")
                return None
        return cover_art.compose(art, draft["texts"]["hook"], draft["day"], png)
    except Exception as e:
        print(f"[TAMRA] Обложка не собралась: {e}")
        return None


def _write_texts(draft):
    voice = None
    if draft.get("raw"):
        _, voice = _fetch_sources(draft, os.path.join(WORK, draft["id"]))
    if draft.get("voice"):
        workdir = os.path.join(WORK, draft["id"])
        v = draft["voice"]
        voice = os.path.join(workdir, "src", f"voice.{v['ext']}")
        if not os.path.exists(voice):
            download(v["file_id"], voice)
    texts = writer.write(draft["day"], draft["notes"], voice)
    if draft.get("hook_override"):
        texts["hook"] = draft["hook_override"]
    if draft.get("caption_override"):
        texts["caption"] = draft["caption_override"]
    draft["texts"] = texts


def _buttons(draft_id):
    return {"inline_keyboard": [[
        {"text": "✅ В очередь", "callback_data": f"q:{draft_id}"},
        {"text": "🔁 Другой хук", "callback_data": f"redo:{draft_id}"},
        {"text": "❌ Удалить", "callback_data": f"del:{draft_id}"},
    ]]}


def send_preview(chat, draft):
    if draft.get("kind") in ("lesson", "ad", "essay", "fact"):
        return send_ready_preview(chat, draft)
    video, cover = render(draft)
    t = draft["texts"]
    with open(cover, "rb") as f:
        api("sendPhoto", chat_id=chat, caption=f"Обложка · День {draft['day']}",
            files={"photo": ("cover.jpg", f, "image/jpeg")})
    with open(video, "rb") as f:
        res = api("sendVideo", chat_id=chat, supports_streaming=True, width=1080, height=1920,
                  caption=f"🎬 День {draft['day']}\nХук: {t['hook']}\nYouTube: {t['title']}"[:1024],
                  reply_markup=_buttons(draft["id"]),
                  files={"video": (os.path.basename(video), f, "video/mp4")})
    if not res.get("ok"):
        send(chat, f"Не смогла прислать видео: {res.get('description')}")
    send(chat, "Подпись (для копирования):\n\n" + writer.full_caption(t))
    if draft.get("cover_note"):
        send(chat, "ℹ️ " + draft["cover_note"])


def _taken_stock(st):
    """Стоковые клипы, которые уже вышли или стоят в черновиках/очереди, — не повторяем."""
    ids = list(st["stock_used"])
    for d in st["drafts"] + st["queue"]:
        ids += [c["id"] for c in d.get("stock_clips", [])]
    return ids[-400:]


def build_draft(st, chat, b=None):
    """Собирает ролик из пачки b (по умолчанию — текущая). Номер дня — следующий по порядку."""
    current = b is None
    b = st["batch"] if current else b
    if not b["media"] and not b["voice"]:
        send(chat, "Пришли озвучку (и, если есть, свои клипы или фото) — потом соберу ролик.")
        return
    draft = {"id": datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_") + uuid.uuid4().hex[:4],
             "day": st["day"], "media": b["media"], "voice": b["voice"], "notes": b["notes"],
             "hook_override": b.get("hook"), "caption_override": b.get("caption"),
             "stock_exclude": _taken_stock(st),
             # видео без отдельной озвучки — значит, озвучка в самом видео
             "raw": not b["voice"] and any(m["kind"] == "video" for m in b["media"])}
    if current:
        st["batch"] = _empty_batch()
    st["day"] += 1
    st["drafts"].append(draft)
    what = ("твоё видео: убираю паузы и «эээ»" if draft["raw"]
            else f"{len(draft['media'])} клип(ов)" if draft["media"]
            else "подбираю кадры по смыслу озвучки")
    send(chat, f"⏳ Собираю «День {draft['day']}»: {what}"
               f"{', с озвучкой' if draft['voice'] or draft['raw'] else ', без озвучки'}. Это 1–3 минуты…")
    try:
        _write_texts(draft)
        send_preview(chat, draft)
        c = draft.get("cut")
        if c:
            send(chat, f"✂️ Вырезала паузы: было {c['orig']} с, стало {c['final']} с"
                       + (f", ускорила в {c['speed']} раза." if c["speed"] > 1 else "."))
    except Exception as e:
        print(f"[TAMRA] Сборка не удалась: {e}")
        send(chat, f"🔴 Не получилось собрать «День {draft['day']}»: {str(e)[:300]}\n"
                   "Материалы сохранены — напиши «готово», чтобы попробовать ещё раз.")
        st["drafts"].remove(draft)
        if st["day"] == draft["day"] + 1:
            st["day"] = draft["day"]  # номер не пропадает
        st["pending"].insert(0, {**_empty_batch(), "media": draft["media"], "voice": draft["voice"],
                                 "notes": draft["notes"], "hook": draft.get("hook_override"),
                                 "caption": draft.get("caption_override"),
                                 "updated": time.time(), "auto_failed": True})  # сама не повторяю


def _find_draft(st, draft_id=None):
    """Черновик по id; без id — последний присланный."""
    if draft_id:
        return next((d for d in st["drafts"] if d["id"] == draft_id), None)
    return st["drafts"][-1] if st["drafts"] else None


def _drop_draft(st, d):
    shutil.rmtree(os.path.join(WORK, d["id"]), ignore_errors=True)
    st["drafts"] = [x for x in st["drafts"] if x["id"] != d["id"]]


# ── очередь и расписание ───────────────────────────────────────────────────

def _tz():
    return timezone(timedelta(hours=float(os.getenv("TAMRA_TZ", "5"))))


def _slot_dates(st, n):
    """Даты выхода для первых n роликов очереди: по одному в день, начиная с ближайшего слота."""
    now = datetime.now(_tz())
    first = now.date()
    if st.get("last_publish_date") == first.isoformat():
        first += timedelta(days=1)  # сегодня уже выходил ролик
    return [first + timedelta(days=i) for i in range(n)]


def _fmt_date(d):
    months = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа",
              "сентября", "октября", "ноября", "декабря"]
    return f"{d.day} {months[d.month - 1]}"


def label(d):
    """Как называть ролик в сообщениях: «День 7» или «Урок: Таблица на 9»."""
    if d.get("kind") == "lesson":
        return f"Урок: {d['texts']['hook']}"
    if d.get("kind") == "ad":
        return f"Реклама: {d['texts']['hook']}"
    if d.get("kind") == "essay":
        return f"Минусы школы: {d['texts']['hook']}"
    return f"День {d['day']}"


def _queue_name(d):
    return label(d) if d.get("kind") in ("lesson", "ad", "essay") else f"День {d['day']}: {d['texts']['hook']}"


def queue_text(st):
    if not st["queue"]:
        return "Очередь пуста. Одобри черновик кнопкой «✅ В очередь»."
    dates = _slot_dates(st, len(st["queue"]))
    lines = [f"• {_fmt_date(dt)}, {st['publish_hour']}:00 — {_queue_name(d)}"
             for dt, d in zip(dates, st["queue"])]
    return "🗓 Очередь публикаций:\n" + "\n".join(lines)


def enqueue(st, chat, d):
    st["drafts"] = [x for x in st["drafts"] if x["id"] != d["id"]]
    st["queue"].append(d)
    # «Минусы школы» — первыми (выходят в свою субботу), потом «Дни», потом уроки по порядку одобрения
    st["queue"].sort(key=lambda x: -1 if x.get("kind") == "essay" else (x.get("day") or 10 ** 6))
    dates = _slot_dates(st, len(st["queue"]))
    for x, day in zip(st["queue"], dates):
        x["slot"] = day.isoformat()  # день выхода: пропущенный слот бот догонит в следующую смену
    dt = dates[st["queue"].index(d)]
    send(chat, f"✅ «{label(d)}» в очереди — выйдет {_fmt_date(dt)} в {st['publish_hour']}:00.\n\n"
               + queue_text(st))


def publish_item(st, chat, d):
    """Публикует ролик из очереди. True — хотя бы одна площадка приняла."""
    from tamra.publish import publish_all
    # Снимаем ролик с очереди ДО публикации: если процесс упадёт посередине,
    # следующий запуск не выложит его второй раз.
    st["queue"] = [x for x in st["queue"] if x["id"] != d["id"]]
    save_state(st)
    try:
        video, cover = render(d)
        results = publish_all(video, d["texts"], writer.full_caption(d["texts"]),
                              yt_token=yt_auth.token_json(st), thumb=cover,
                              tg_channel=st.get("tg_channel"), st=st)
    except Exception as e:
        st["queue"].insert(0, d)
        send(chat, f"🔴 «{label(d)}» не опубликован: {str(e)[:300]}. Остаётся в очереди.")
        return False
    if not any(v.startswith("✅") for v in results.values()):
        st["queue"].insert(0, d)
        # не пересобирать и не стучаться в площадки каждые 20 секунд — следующая попытка через час
        st["next_publish_try"] = time.time() + 3600
        today = datetime.now(_tz()).date().isoformat()
        if st.get("last_fail_notice") != today:  # не спамим каждые 15 минут
            st["last_fail_notice"] = today
            send(chat, f"⏸ «{label(d)}» ждёт в очереди — ни одна площадка не приняла:\n"
                       + "\n".join(f"{k}: {v}" for k, v in results.items()))
        return False
    # сначала запоминаем выход, потом отчёт: отчёт может не дойти, а история должна остаться
    st["history"] = (st["history"] + [{
        "day": d["day"], "date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "hook": d["texts"]["hook"], "results": results}])[-90:]
    st["stock_used"] = (st["stock_used"] + [c["id"] for c in d.get("stock_clips", [])])[-300:]
    save_state(st)
    send(chat, f"🚀 Вышел «{label(d)}»:\n" + "\n".join(f"{k}: {v}" for k, v in results.items()))
    shutil.rmtree(os.path.join(WORK, d["id"]), ignore_errors=True)
    return True


def publish_due(st):
    """Пришло время дня и сегодня ещё ничего не выходило — публикуем следующий из очереди."""
    chat = os.getenv("TAMRA_TG_CHAT_ID", "").strip() or st.get("owner")
    now = datetime.now(_tz())
    today = now.date().isoformat()
    if chat and st.get("meta_refresh_check") != today:
        st["meta_refresh_check"] = today
        problems = socials.refresh_meta(st)
        if problems:
            send(chat, "⚠️ " + "\n".join(problems) + "\nЕсли повторится — подключи заново: «инста» или «тредс».")
    # смены GitHub идут неровно: если в 19:00 бот не работал, ролик выходит в первую же смену после
    missed = bool(st["queue"]) and (st["queue"][0].get("slot") or today) < today
    if (chat and st["queue"] and (now.hour >= st["publish_hour"] or missed)
            and st.get("last_publish_date") != today
            and time.time() >= st.get("next_publish_try", 0)):
        if publish_item(st, chat, st["queue"][0]):
            st["last_publish_date"] = today
            if st["queue"]:
                send(chat, queue_text(st))


# ── обработка сообщений ────────────────────────────────────────────────────

def _is_owner(st, chat, text):
    allowed = os.getenv("TAMRA_TG_CHAT_ID", "").strip() or st.get("owner")
    if allowed:
        return str(chat) == str(allowed)
    if text.startswith("/start"):
        st["owner"] = str(chat)  # первый, кто написал /start, — хозяин бота
        return True
    return False


CHANNEL_HOWTO = (
    "Подключаем Telegram-канал:\n\n"
    "1️⃣ Открой канал → название вверху → «Изменить» → «Администраторы» → «Добавить администратора».\n"
    "2️⃣ Найди меня по имени и добавь. Право «Публикация сообщений» должно быть включено.\n"
    "3️⃣ Пришли мне адрес канала, например: канал @tamra_school\n"
    "   Если у канала нет адреса (закрытый) — перешли мне сюда любой пост из канала.\n\n"
    "Отключить: «канал выкл»."
)


def connect_channel(st, chat, ref):
    """Проверяет, что бот — админ канала с правом публикации, и запоминает канал."""
    info = api("getChat", chat_id=ref)
    if not info.get("ok"):
        send(chat, "Не нашла такой канал. Проверь адрес (начинается с @) или сначала добавь меня "
                   "в канал администратором — закрытый канал я вижу только после этого.\n\n"
                   + CHANNEL_HOWTO)
        return
    ch = info["result"]
    if ch.get("type") != "channel":
        send(chat, "Это не канал. Пришли адрес именно канала, например: канал @tamra_school")
        return
    me = api("getMe").get("result", {})
    member = api("getChatMember", chat_id=ch["id"], user_id=me.get("id")).get("result", {})
    if member.get("status") not in ("administrator", "creator") or member.get("can_post_messages") is False:
        send(chat, f"Канал «{ch.get('title')}» нашла, но я в нём не администратор "
                   "(или нет права «Публикация сообщений»).\n\n" + CHANNEL_HOWTO)
        return
    st["tg_channel"] = {"id": ch["id"], "username": ch.get("username"), "title": ch.get("title")}
    st.pop("await_channel", None)
    send(chat, f"✅ Telegram-канал «{ch.get('title')}» подключён. Ролики из очереди будут выходить "
               "и туда — в то же время, что и на остальных площадках.")


def handle_message(st, msg):
    chat = msg["chat"]["id"]
    text = (msg.get("text") or msg.get("caption") or "").strip()
    low = text.lower()
    if not _is_owner(st, chat, low):
        return
    b = st["batch"]

    origin = msg.get("forward_origin") or {}
    fwd_chat = origin.get("chat") if origin.get("type") == "channel" else msg.get("forward_from_chat")
    if fwd_chat and fwd_chat.get("type") == "channel" and st.get("await_channel"):
        connect_channel(st, chat, fwd_chat["id"])  # пересланный пост — подключаем его канал
        return

    b.pop("auto_failed", None)  # что-то новое пришло — можно снова собирать автоматически
    att = classify(msg)
    if att:
        kind, fid, ext, size = att
        if size and size > TG_DOWNLOAD_LIMIT:
            # без этого флага бот собрал бы ролик на стоке, хотя ты ждёшь своё видео
            b["oversize"] = True
            send(chat, f"Файл {size // (1024 * 1024)} МБ — боту доступно до 20 МБ, этот не взяла. "
                       "Пришли его сжатым (при отправке выбери качество 480p/720p) или обрежь покороче. "
                       "Или напиши «готово» — соберу на стоковых кадрах.")
            return
        if kind == "video" and (st.get("await_post") or low.startswith(POST_WORDS)):
            st.pop("await_post", None)
            st.pop("await_ad", None)
            word = next((w for w in POST_WORDS if low.startswith(w)), "")
            body = text[len(word):].lstrip(" :—-\n") if word else text
            post_now(st, chat, fid, ext, body)
            return
        if kind == "video" and (st.get("await_ad") or low.startswith("реклама")):
            st.pop("await_ad", None)
            body = text[len("реклама"):].lstrip(" :—-\n") if low.startswith("реклама") else text
            make_ad_draft(st, chat, fid, ext, body)
            return
        if kind == "voice":
            if b["voice"]:
                # новое голосовое — новый ролик: прошлую пачку закрываем и соберём отдельно
                st["pending"].append(b)
                st["batch"] = b = _empty_batch()
                send(chat, "Это уже следующий ролик — прошлый соберу отдельно.")
            b["voice"] = {"file_id": fid, "ext": ext}
        else:
            b["media"].append({"kind": kind, "file_id": fid, "ext": ext})
        if text:  # подпись к видео — тоже заметка
            b["notes"].append(text)
        # время отправки, а не обработки: в Actions сообщение могло прийти минуты назад,
        # и тогда собирать можно уже в этом же проходе
        b["updated"] = msg.get("date", time.time())
        group = msg.get("media_group_id")
        if group and group == b.get("last_group"):
            return  # альбом приходит пачкой сообщений — отвечаем один раз, на первое
        b["last_group"] = group
        got = f"клипов/фото: {len(b['media'])}, озвучка: {'есть' if b['voice'] else 'нет'}"
        tail = ("\nСвоих клипов нет — подберу кадры с руками и ноутбуком сама. "
                "Хочешь свои — пришли их в ближайшую минуту." if kind == "voice" and not b["media"]
                else "\nЕсли это ролик с твоим голосом — через 3 минуты соберу из него сама: "
                     "уберу паузы и «эээ». Будет отдельная озвучка — пришли её сейчас."
                if kind == "video" and not b["voice"] else "")
        send(chat, f"👌 Приняла ({got}).{tail}")
        return

    if not text:
        return
    if low in ("/start", "/help", "помощь", "help", "/старт", "старт", "/помощь"):
        send(chat, HELP)
        return
    if low in ("готово", "/go", "собрать", "/build", "собери"):
        build_all(st, chat, force=True)
        return
    if low in ("урок", "/lesson", "новый урок"):
        send(chat, "⏳ Собираю урок по следующей теме, это 3–5 минут…")
        make_lesson(st, chat)
        return
    if low in ("сброс", "/reset", "отмена", "/cancel"):
        st["batch"] = _empty_batch()
        st["pending"] = []
        for d in list(st["drafts"]):
            _drop_draft(st, d)
        send(chat, "Очистила присланное и черновики (очередь не трогала). Присылай новое.")
        return
    if low in ("ок", "да", "в очередь", "/queue_add"):
        d = _find_draft(st)
        if d:
            enqueue(st, chat, d)
        else:
            send(chat, "Нет черновика. Пришли озвучку — соберу ролик.")
        return
    if low in ("ютуб", "youtube", "/youtube", "ютуб подключить"):
        try:
            url = yt_auth.auth_url()
        except Exception as e:
            send(chat, f"🔴 Не получилось сделать ссылку: {str(e)[:200]}")
            return
        send(chat, "Подключаем YouTube:\n\n"
                   "1️⃣ Открой ссылку ниже на телефоне.\n"
                   "2️⃣ Выбери свой Google-аккаунт, затем канал TAMRA SCHOOL.\n"
                   "3️⃣ Если Google напишет «Приложение не проверено» — «Дополнительно» → «Перейти».\n"
                   "4️⃣ Нажми «Разрешить». Откроется страница с ошибкой «localhost» — так и должно быть.\n"
                   "5️⃣ Скопируй адрес этой страницы целиком (он начинается с http://localhost) "
                   "и пришли мне сюда.\n\n" + url)
        return
    if low in ("канал", "/channel", "телеграм", "телеграм канал", "канал подключить"):
        ch = st.get("tg_channel")
        st["await_channel"] = True
        send(chat, (f"Сейчас подключён канал «{ch['title']}». Чтобы сменить — пришли другой.\n\n"
                    if ch else "") + CHANNEL_HOWTO)
        return
    if low in ("канал выкл", "канал отключить", "канал нет"):
        st["tg_channel"] = None
        st.pop("await_channel", None)
        send(chat, "Telegram-канал отключён — туда больше не публикую.")
        return
    if low.startswith(("канал ", "/channel ")):
        ref = text.split(None, 1)[1].strip()
        for pre in ("https://t.me/", "http://t.me/", "t.me/"):
            if ref.lower().startswith(pre):
                ref = "@" + ref[len(pre):].split("/")[0]
        if not ref.startswith("@") and not ref.lstrip("-").isdigit():
            ref = "@" + ref
        connect_channel(st, chat, ref)
        return
    if "localhost" in low and ("code=" in low or "error=" in low):
        if "error=" in low:
            send(chat, "Google не дал доступ (нажата «Отмена»?). Напиши «ютуб» и попробуй ещё раз.")
            return
        try:
            token, name = yt_auth.exchange(yt_auth.extract_code(text))
        except Exception as e:
            send(chat, f"🔴 Не получилось подключить: {str(e)[:250]}\n"
                       "Ссылка живёт несколько минут — напиши «ютуб» и пройди заново.")
            return
        st["yt_token_enc"] = yt_auth.encrypt(token)
        warn = "" if "tamra" in name.lower() else (
            "\n⚠️ Похоже, это не канал Tamra School. Если ошиблась — напиши «ютуб» и выбери нужный.")
        send(chat, f"✅ YouTube подключён: канал «{name}». Ролики из очереди будут выходить туда.{warn}\n\n"
                   + queue_text(st))
        return
    if low in ("кадры", "новые кадры", "/frames"):
        d = _find_draft(st)
        if d and d.get("kind") == "lesson":
            send(chat, "У урока нет стоковых кадров. Нужен другой урок — нажми «🔁 Другой урок» под превью.")
            return
        if not d or d.get("media"):
            send(chat, "Новые кадры подбираю только для черновика без своих клипов. "
                       "Ролик из очереди сначала верни: «убрать N».")
            return
        old = [c["id"] for c in d.pop("stock_clips", [])]
        d["stock_exclude"] = list(d.get("stock_exclude", [])) + old  # те же клипы не берём
        d.pop("rendered_hook", None)
        shutil.rmtree(os.path.join(WORK, d["id"], "src"), ignore_errors=True)
        send(chat, f"Подбираю новые кадры для «День {d['day']}»…")
        try:
            send_preview(chat, d)
        except Exception as e:
            send(chat, f"🔴 Не получилось: {str(e)[:300]}")
        return
    if low in ("обложка", "новая обложка", "/cover"):
        d = _find_draft(st)
        if not d:
            send(chat, "Нет черновика. Ролик из очереди сначала верни: «убрать N».")
            return
        if d.get("kind") == "lesson":
            send(chat, "Для урока обложка — первый кадр ролика, отдельно её не рисую.")
            return
        d["cover_seed"] = cover_art.new_seed()
        d.pop("cover_off", None)
        d.pop("rendered_hook", None)
        for f in ("cover_art.jpg", "cover_full.png"):
            p = os.path.join(WORK, d["id"], f)
            if os.path.exists(p):
                os.remove(p)
        send(chat, f"Рисую новую обложку для «День {d['day']}»…")
        try:
            send_preview(chat, d)
        except Exception as e:
            send(chat, f"🔴 Не получилось: {str(e)[:300]}")
        return
    if low in ("темы", "/topics"):
        send(chat, "30 тем роликов:\n" + scripts.titles() + "\n\nНапиши «текст 7» — пришлю текст дня 7.")
        return
    if low in ("текст", "/text") or low.startswith(("текст ", "/text ")):
        parts = low.split()
        try:
            n = int(parts[1]) if len(parts) > 1 else st["day"]
        except ValueError:
            n = st["day"]
        send(chat, scripts.script_text(n) or f"Для дня {n} текста нет — напиши «темы».")
        return
    if low in ("очередь", "/queue"):
        send(chat, queue_text(st))
        return
    if low in ("сейчас", "/now", "опубликовать", "публикуй", "/publish"):
        if st["queue"]:
            if publish_item(st, chat, st["queue"][0]):
                st["last_publish_date"] = datetime.now(_tz()).date().isoformat()
        else:
            send(chat, "Очередь пуста — сначала одобри черновик кнопкой «✅ В очередь».")
        return
    if low.startswith(("убрать ", "/remove ")):
        try:
            n = int(low.split()[1])
            d = next(x for x in st["queue"] if x["day"] == n)
        except (ValueError, IndexError, StopIteration):
            send(chat, "В очереди нет такого дня. Напиши «очередь», чтобы посмотреть.")
            return
        st["queue"].remove(d)
        st["drafts"].append(d)
        send(chat, f"«День {n}» убрала из очереди — он снова черновик. " + queue_text(st))
        return
    if low.startswith(("время ", "/time ")):
        try:
            h = int(low.split()[1].split(":")[0])
            assert 0 <= h <= 23
            st["publish_hour"] = h
            send(chat, f"Буду публиковать в {h}:00. " + queue_text(st))
        except (ValueError, IndexError, AssertionError):
            send(chat, "Напиши так: время 19")
        return
    if low.startswith(("день ", "/day ")):
        try:
            n = max(1, int(low.split()[1]))
        except (ValueError, IndexError):
            send(chat, "Напиши так: день 12")
            return
        d = _find_draft(st)
        if d:  # меняем номер последнего черновика, следующий пойдёт за ним
            d["day"] = n
            d.pop("rendered_hook", None)
            st["day"] = n + 1
            send(chat, f"Последний черновик теперь «День {n}», следующий будет «День {n + 1}».")
        else:
            st["day"] = n
            send(chat, f"Следующий ролик будет «День {n}».")
        return
    if handle_social_command(st, chat, msg, text, low):
        return
    for prefix, key, field in (("хук:", "hook", "hook_override"), ("подпись:", "caption", "caption_override")):
        if low.startswith(prefix):
            value = text[len(prefix):].strip()
            d = _find_draft(st)
            if d:
                d[field] = value
                d["texts"][key] = value
                send(chat, "Обновила, пересобираю превью…")
                try:
                    send_preview(chat, d)
                except Exception as e:
                    send(chat, f"🔴 Не получилось пересобрать: {str(e)[:300]}")
            else:
                b[key] = value
                b["updated"] = time.time()
                send(chat, f"Запомнила {'хук' if key == 'hook' else 'подпись'} для следующего ролика.")
            return
    if text.startswith("/"):
        send(chat, "Не знаю такой команды. Напиши «помощь» — пришлю список.")
        return
    b["notes"].append(text)
    b["updated"] = msg.get("date", time.time())
    send(chat, "📝 Заметку учту в хуке и подписи.")


# ── реклама и площадки ─────────────────────────────────────────────────────
#
# «реклама» + готовый ролик (или ролик с подписью «реклама …») → черновик без монтажа.
# Превью с кнопками: «🚀 Сейчас» — сразу на все площадки; «🔄 В ротацию» — выходит по кругу
# в дни рекламы (maybe_post_ad). Площадки: YouTube, Instagram, Threads, TikTok, Telegram-канал.

AD_DEFAULT = {
    "hook": "Ребёнок плачет над домашкой? Это не лень",
    "title": "Ребёнок плачет над домашкой? Это не лень | Tamra School",
    "caption": ("Ему просто нужен учитель, который объяснит ещё раз. Терпеливо.\n"
                "В онлайн-школе Tamra ребёнка ждут учителя Хадижа, Марьям и другие: объясняют "
                "спокойно, столько раз, сколько нужно, в любое время дня.\n"
                "С дошкольного возраста до 11 класса: вместо школы или чтобы подтянуть предметы.\n"
                "Первая неделя бесплатно, ссылка в профиле."),
    "hashtags": ["#tamraschool", "#tamra", "#онлайншкола", "#домашка", "#учеба", "#мамы", "#репетитор"],
    "subtitles": [],
}

AD_HOWTO = (
    "Пришли готовый рекламный ролик (видео до 20 МБ). Подпись к нему — текст поста: "
    "первая строка станет заголовком, остальное — подписью. Без подписи возьму текст рекламы "
    "«Ребёнок плачет над домашкой?».\n\n"
    "Под превью: «🚀 Сейчас» — выложить сразу на все площадки; «🔄 В ротацию» — ролик будет "
    "выходить по кругу в дни рекламы (вт и пт в 13:00). Список — «ротация»."
)


def _ad_buttons(draft_id):
    return {"inline_keyboard": [[
        {"text": "🚀 Сейчас", "callback_data": f"now:{draft_id}"},
        {"text": "🔄 В ротацию", "callback_data": f"rot:{draft_id}"},
        {"text": "❌ Удалить", "callback_data": f"del:{draft_id}"},
    ]]}


def _ad_texts(body):
    t = json.loads(json.dumps(AD_DEFAULT))
    lines = [x.strip() for x in (body or "").strip().splitlines() if x.strip()]
    if lines:
        t["hook"] = lines[0][:100]
        t["title"] = f"{lines[0][:80]} | Tamra School"
        rest = [x for x in lines[1:] if not x.startswith("#")]
        tags = [w for x in lines for w in x.split() if w.startswith("#")]
        t["caption"] = "\n".join(rest) if rest else lines[0]
        if tags:
            t["hashtags"] = tags[:15]
    return t


# «upload» + свой ролик (или ролик с подписью «upload …»; «выложи» — запасное слово) → сразу на все подключённые площадки,
# без превью и без очереди: ежедневный слот уроков не занимает. Ссылку на бота школы
# добавляет publish.py (YouTube, TikTok, Telegram, Threads).
POST_WORDS = ("/upload", "upload", "выложи", "выложить", "сразу", "/post")  # в подсказках — только upload

OWN_DEFAULT = {
    "hook": "Tamra School",
    "title": "Онлайн-школа Tamra | Tamra School",
    "caption": ("Онлайн-школа Tamra: учителя Хадижа, Марьям и другие объясняют спокойно, "
                "столько раз, сколько нужно.\nС дошкольного возраста до 11 класса."),
    "hashtags": ["#tamraschool", "#tamra", "#онлайншкола", "#учеба", "#мамы"],
    "subtitles": [],
}

POST_HOWTO = (
    "Пришли свой ролик (видео до 20 МБ) — выложу его сразу на все подключённые площадки, "
    "без очереди. Подпись к видео станет текстом поста: первая строка — заголовок YouTube, "
    "остальное — подпись. Ссылку на бота школы добавлю сама.\n\n"
    "Можно и одним сообщением: видео с подписью «upload Заголовок». Что подключено — «площадки»."
)


def _own_texts(body):
    if not (body or "").strip():
        return json.loads(json.dumps(OWN_DEFAULT))
    t = _ad_texts(body)
    if "#" not in body:  # свои хэштеги не прислала — общие школьные, без «домашки» из рекламы
        t["hashtags"] = list(OWN_DEFAULT["hashtags"])
    return t


def publish_now(st, chat, d, skip=()):
    """Сразу публикует готовый ролик (реклама или свой) на все площадки, мимо очереди."""
    from tamra.publish import publish_all
    send(chat, f"🚀 Выкладываю «{d['texts']['hook']}» на все площадки, это 2–5 минут…")
    try:
        video, _ = render(d)
        results = publish_all(video, d["texts"], writer.full_caption(d["texts"]),
                              yt_token=yt_auth.token_json(st), thumb=None,
                              tg_channel=st.get("tg_channel"), st=st, skip=skip)
    except Exception as e:
        send(chat, f"🔴 Не получилось выложить: {str(e)[:300]}")
        return False
    st["history"] = (st["history"] + [{
        "day": None, "date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "hook": d["texts"]["hook"], "results": results, "now": True}])[-90:]
    save_state(st)
    send(chat, f"🚀 Вышел «{d['texts']['hook']}»:\n" + "\n".join(f"{k}: {v}" for k, v in results.items()))
    shutil.rmtree(os.path.join(WORK, d["id"]), ignore_errors=True)
    return True


# ── ротация рекламы ──────────────────────────────────────────────────────
# В дни рекламы (TAMRA_AD_DAYS, по умолчанию вт и пт) в TAMRA_AD_HOUR (13:00) бот сам выкладывает
# рекламный ролик на все площадки — отдельно от урока в 19:00. Ролики берутся по кругу:
# сначала тот, что выходил давно. В ротации — ролики из tamra/assets/ads/ и всё, что одобрено
# кнопкой «🔄 В ротацию» под превью рекламы. «ротация» — список, «ротация убрать 2» — убрать.

ADS_DIR = os.path.join(os.path.dirname(__file__), "assets", "ads")


def _ad_bank(st):
    bank = st["ads"]["bank"]
    known = {a.get("path") for a in bank} | set(st["ads"].get("removed", []))
    if os.path.isdir(ADS_DIR):
        for name in sorted(os.listdir(ADS_DIR)):
            rel = os.path.join("tamra", "assets", "ads", name)
            if name.endswith(".mp4") and rel not in known:
                bank.append({"id": "file_" + os.path.splitext(name)[0], "path": rel,
                             "texts": json.loads(json.dumps(AD_DEFAULT)), "last_used": None})
    return bank


def add_to_rotation(st, chat, d):
    st["drafts"] = [x for x in st["drafts"] if x["id"] != d["id"]]
    _ad_bank(st).append({"id": d["id"], "file_id": d["video_file_id"], "texts": d["texts"],
                         "last_used": None})
    send(chat, f"🔄 «{d['texts']['hook']}» в ротации рекламы.\n\n" + rotation_text(st))


def rotation_text(st):
    bank = _ad_bank(st)
    days = ["пн", "вт", "ср", "чт", "пт", "сб", "вс"]
    when = ", ".join(days[int(x)] for x in os.getenv("TAMRA_AD_DAYS", "1,4").split(",") if x.strip())
    if not bank:
        return "Ротация рекламы пуста. Пришли «реклама» и ролик, потом нажми «🔄 В ротацию»."
    lines = [f"{i}. {a['texts']['hook']}" + (f" (выходил {a['last_used']})" if a.get("last_used") else "")
             for i, a in enumerate(bank, 1)]
    return (f"🔄 Реклама выходит: {when} в {os.getenv('TAMRA_AD_HOUR', '13')}:00, по кругу.\n"
            + "\n".join(lines) + "\n\nУбрать: «ротация убрать 2».")


def maybe_post_ad(st):
    if os.getenv("TAMRA_ADS", "off").lower() not in ("on", "1", "true", "yes"):
        return
    chat = os.getenv("TAMRA_TG_CHAT_ID", "").strip() or st.get("owner")
    now = datetime.now(_tz())
    days = {int(x) for x in os.getenv("TAMRA_AD_DAYS", "1,4").split(",") if x.strip()}
    today = now.date().isoformat()
    if (not chat or now.weekday() not in days or now.hour < int(os.getenv("TAMRA_AD_HOUR", "13"))
            or st["ads"].get("last_date") == today or today < os.getenv("TAMRA_AD_START", "")):
        return
    bank = _ad_bank(st)
    if not bank:
        return
    st["ads"]["last_date"] = today  # одна попытка в день, даже если площадки не примут
    ad = min(bank, key=lambda a: a.get("last_used") or "")
    ad["last_used"] = today
    save_state(st)
    d = {"id": "ad_" + datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S"), "kind": "ad", "day": None,
         "texts": ad["texts"], "video_file_id": ad.get("file_id")}
    if ad.get("path"):
        out = os.path.join(WORK, d["id"], "ad.mp4")
        os.makedirs(os.path.dirname(out), exist_ok=True)
        shutil.copy(ad["path"], out)
    publish_now(st, chat, d)



# ── серия «Арабский алфавит» (tamra/alphabet.py) ─────────────────────────
# 28 роликов по буквам. Собирает их заранее workflow tamra_alphabet_build.yml и кладёт в релиз
# GitHub «tamra-alphabet» (alphabet_NN.mp4 + alphabet_NN.mp4.texts.json). Бот в дни букв
# (TAMRA_ALPHABET_DAYS, пн/ср/сб) в TAMRA_ALPHABET_HOUR (13:00) берёт следующую букву по порядку
# и выкладывает на все площадки. После 28-й серия закончена.

def _alphabet_url(name):
    repo = os.getenv("GITHUB_REPOSITORY") or "tomasaloi1955-crypto/halal-intel-youtube-agent"
    tag = os.getenv("TAMRA_ALPHABET_RELEASE", "tamra-alphabet")
    return f"https://github.com/{repo}/releases/download/{tag}/{name}"


def maybe_post_letter(st):
    if os.getenv("TAMRA_ALPHABET", "off").lower() not in ("on", "1", "true", "yes"):
        return
    chat = os.getenv("TAMRA_TG_CHAT_ID", "").strip() or st.get("owner")
    a = st.setdefault("alphabet", {"next": 1, "last_date": None, "last_try": None})
    now = datetime.now(_tz())
    days = {int(x) for x in os.getenv("TAMRA_ALPHABET_DAYS", "0,2,5").split(",") if x.strip()}
    today = now.date().isoformat()
    if (not chat or a["next"] > 28 or now.weekday() not in days
            or now.hour < int(os.getenv("TAMRA_ALPHABET_HOUR", "13"))
            or a.get("last_date") == today or today < os.getenv("TAMRA_ALPHABET_START", "")):
        return
    hour_key = now.strftime("%Y-%m-%dT%H")
    if a.get("last_try") == hour_key:  # ролика ещё нет в релизе — пробуем раз в час
        return
    a["last_try"] = hour_key
    n = a["next"]
    d = {"id": f"alphabet_{n:02d}_{now.strftime('%Y%m%d')}", "kind": "ad", "day": None}
    out = os.path.join(WORK, d["id"], "ad.mp4")
    try:
        os.makedirs(os.path.dirname(out), exist_ok=True)
        r = requests.get(_alphabet_url(f"alphabet_{n:02d}.mp4.texts.json"), timeout=60)
        r.raise_for_status()
        d["texts"] = r.json()["tamra"]
        r = requests.get(_alphabet_url(f"alphabet_{n:02d}.mp4"), timeout=300)
        r.raise_for_status()
        with open(out, "wb") as f:
            f.write(r.content)
    except Exception as e:
        print(f"[TAMRA] буква {n}: ролика нет ({e})")
        if a.get("missing_notice") != today:
            a["missing_notice"] = today
            send(chat, f"🔴 Ролик буквы {n} из 28 ещё не собран — попробую ещё раз через час.")
        return
    a["last_date"] = today
    save_state(st)
    if publish_now(st, chat, d):
        a["next"] = n + 1
        a.setdefault("posted", []).append({"n": n, "date": today})
        save_state(st)
        if n == 28:
            send(chat, "🎉 Серия «Арабский алфавит» закончена: вышли все 28 букв.")


# ── серия «Учим дуа» (tamra/dua.py) ──────────────────────────────────────
# Дуа для детей: «Послушай» → «Теперь повтори» по частям → целиком → смысл. Ролики собирает заранее
# workflow tamra_dua_build.yml в релиз «tamra-dua» (dua_NN.mp4 + dua_NN.mp4.texts.json).
# Слоты TAMRA_DUA_SLOTS — «день:час» через запятую (3:13,6:10 — чт 13:00 и вс 10:00 по Алматы).
# За TAMRA_DUA_LEAD часов до слота бот присылает ролик превью с кнопкой «❌ Не выпускать»;
# в слот выкладывает на все площадки. Дуа идут по кругу 1…TAMRA_DUA_COUNT.

def _dua_url(name):
    repo = os.getenv("GITHUB_REPOSITORY") or "tomasaloi1955-crypto/halal-intel-youtube-agent"
    return f"https://github.com/{repo}/releases/download/{os.getenv('TAMRA_DUA_RELEASE', 'tamra-dua')}/{name}"


def _dua_slots(now):
    out = []
    for x in os.getenv("TAMRA_DUA_SLOTS", "3:13,6:10").split(","):
        if ":" in x:
            wd, h = (int(v) for v in x.split(":"))
            if now.weekday() == wd:
                out.append(now.replace(hour=h, minute=0, second=0, microsecond=0))
    return out


def maybe_post_dua(st):
    if os.getenv("TAMRA_DUA", "off").lower() not in ("on", "1", "true", "yes"):
        return
    chat = os.getenv("TAMRA_TG_CHAT_ID", "").strip() or st.get("owner")
    if not chat:
        return
    ds = st.setdefault("dua", {"next": 1, "pending": None, "done": [], "posted": []})
    now = datetime.now(_tz())
    today = now.date().isoformat()
    if today < os.getenv("TAMRA_DUA_START", ""):
        return
    lead = int(os.getenv("TAMRA_DUA_LEAD", "2"))
    count = int(os.getenv("TAMRA_DUA_COUNT", "10"))
    # 1) превью заранее
    for slot in _dua_slots(now):
        key = slot.isoformat()
        if key in ds["done"] or now < slot - timedelta(hours=lead) or now >= slot or ds.get("pending"):
            continue
        hour_key = now.strftime("%Y-%m-%dT%H")
        if ds.get("last_try") == hour_key:  # ролика ещё нет в релизе — пробуем раз в час
            continue
        ds["last_try"] = hour_key
        n = (ds["next"] - 1) % count + 1
        d = {"id": f"dua_{n:02d}_{now.strftime('%Y%m%d_%H')}", "kind": "ad", "day": None,
             "slot": key, "n": n}
        out = os.path.join(WORK, d["id"], "ad.mp4")
        try:
            os.makedirs(os.path.dirname(out), exist_ok=True)
            r = requests.get(_dua_url(f"dua_{n:02d}.mp4.texts.json"), timeout=60)
            r.raise_for_status()
            d["texts"] = r.json()["tamra"]
            r = requests.get(_dua_url(f"dua_{n:02d}.mp4"), timeout=300)
            r.raise_for_status()
            with open(out, "wb") as f:
                f.write(r.content)
        except Exception as e:
            print(f"[TAMRA] дуа {n}: ролика нет ({e})")
            if ds.get("missing_notice") != today:
                ds["missing_notice"] = today
                send(chat, f"🔴 Ролик дуа №{n} ещё не собран — попробую ещё раз через час.")
            continue
        ds["done"] = (ds["done"] + [key])[-20:]
        with open(out, "rb") as f:
            res = api("sendVideo", chat_id=chat, supports_streaming=True, width=1080, height=1920,
                caption=(f"🤲 Учим дуа · №{n}\nВыйдет сегодня в {slot.hour}:00.\n"
                         f"YouTube: {d['texts']['title']}")[:1024],
                reply_markup={"inline_keyboard": [[{"text": "❌ Не выпускать",
                                                    "callback_data": f"ddel:{d['id']}"}]]},
                files={"video": ("tamra_dua.mp4", f, "video/mp4")})
        if res.get("ok"):  # смена бота может закончиться до слота — ролик возьмём из Telegram
            d["video_file_id"] = res["result"]["video"]["file_id"]
        ds["pending"] = d
        save_state(st)
    # 2) выпустить в свой час
    d = ds.get("pending")
    if d and now >= datetime.fromisoformat(d["slot"]):
        ds["pending"] = None
        save_state(st)
        if publish_now(st, chat, d):
            ds["next"] = d["n"] % count + 1
            ds["posted"] = (ds["posted"] + [{"n": d["n"], "date": today}])[-50:]
            save_state(st)


def dua_callback(st, chat, draft_id):
    ds = st.setdefault("dua", {"next": 1, "pending": None, "done": [], "posted": []})
    d = ds.get("pending")
    if not d or d["id"] != draft_id:
        send(chat, "Это дуа уже вышло или убрано.")
        return
    ds["pending"] = None
    ds["next"] = d["n"] % int(os.getenv("TAMRA_DUA_COUNT", "10")) + 1  # в следующий слот — следующее
    shutil.rmtree(os.path.join(WORK, d["id"]), ignore_errors=True)
    send(chat, f"❌ Дуа №{d['n']} не выйдет. В следующий раз выйдет №{ds['next']}.")


def post_now(st, chat, file_id, ext, body):
    draft_id = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_") + uuid.uuid4().hex[:4]
    workdir = os.path.join(WORK, draft_id)
    try:
        src = download(file_id, os.path.join(workdir, f"src.{ext}"))
        out = os.path.join(workdir, "ad.mp4")
        if ext != "mp4":
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", src, "-c:v", "libx264",
                            "-c:a", "aac", "-movflags", "+faststart", out], check=True)
        else:
            shutil.copy(src, out)
    except Exception as e:
        send(chat, f"🔴 Не получилось взять ролик: {str(e)[:300]}")
        return
    publish_now(st, chat, {"id": draft_id, "kind": "ad", "day": None, "texts": _own_texts(body),
                           "video_file_id": file_id})


def make_ad_draft(st, chat, file_id, ext, body):
    draft_id = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_") + uuid.uuid4().hex[:4]
    workdir = os.path.join(WORK, draft_id)
    send(chat, "⏳ Беру рекламный ролик…")
    try:
        src = download(file_id, os.path.join(workdir, f"src.{ext}"))
        out = os.path.join(workdir, "ad.mp4")
        if ext != "mp4":
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", src, "-c:v", "libx264",
                            "-c:a", "aac", "-movflags", "+faststart", out], check=True)
        else:
            shutil.copy(src, out)
        texts = _ad_texts(body)
        with open(out, "rb") as f:  # заново как видео: файл-документ Telegram не покажет плеером
            res = api("sendVideo", chat_id=chat, supports_streaming=True,
                      caption=f"📣 Реклама\nЗаголовок: {texts['hook']}"[:1024],
                      reply_markup=_ad_buttons(draft_id),
                      files={"video": ("tamra_ad.mp4", f, "video/mp4")})
        if not res.get("ok"):
            raise RuntimeError(res.get("description") or "Telegram не принял видео")
    except Exception as e:
        print(f"[TAMRA] Реклама не принята: {e}")
        send(chat, f"🔴 Не получилось взять ролик: {str(e)[:300]}")
        return
    st["drafts"].append({"id": draft_id, "kind": "ad", "day": None, "texts": texts,
                         "video_file_id": res["result"]["video"]["file_id"], "media": [], "notes": []})
    send(chat, "Подпись (для копирования):\n\n" + writer.full_caption(texts)
         + "\n\nПоменять: «хук: …» или «подпись: …».\n\n" + socials.status_text(st))


def send_ready_preview(chat, draft):
    """Превью готового ролика (урок или реклама) — по file_id, без пересборки."""
    t = draft["texts"]
    if draft["kind"] == "ad":
        caption, kb = f"📣 Реклама\nЗаголовок: {t['hook']}", _ad_buttons(draft["id"])
    elif draft["kind"] == "essay":
        caption, kb = f"📉 Минусы школы\nYouTube: {t['title']}", _essay_buttons(draft["id"])
    else:
        caption, kb = f"🎓 Урок\nYouTube: {t['title']}", _lesson_buttons(draft["id"])
    res = api("sendVideo", chat_id=chat, video=draft["video_file_id"], supports_streaming=True,
              caption=caption[:1024], reply_markup=kb)
    if not res.get("ok"):
        send(chat, f"Не смогла прислать видео: {res.get('description')}")
    send(chat, "Подпись (для копирования):\n\n" + writer.full_caption(t))


INSTA_HOWTO = (
    "Подключаем Instagram школы — проще всего через Buffer, ключи не нужны.\n\n"
    "1️⃣ Instagram школы должен быть профессиональным: Настройки → Тип аккаунта → "
    "Переключиться на профессиональный (бизнес или автор).\n"
    "2️⃣ publish.buffer.com → «Каналы» (Channels) → «Подключить канал» → Instagram → войди в Instagram школы.\n"
    "3️⃣ Готово: напиши «площадки» — Instagram появится с пометкой «через Buffer».\n\n"
    "Без Buffer тоже можно: ключ из своего приложения Meta, пришли «инста ключ»."
)

THREADS_HOWTO = (
    "Подключаем Threads школы.\n\n"
    "1️⃣ developers.facebook.com → твоё приложение → «Варианты использования» → «Доступ к API Threads» "
    "→ разрешения threads_basic и threads_content_publish.\n"
    "2️⃣ «Роли приложения» → добавь Threads-аккаунт школы тестировщиком и прими приглашение "
    "в Threads: Настройки → Аккаунт → Сайты.\n"
    "3️⃣ «Генератор ключей пользователя» → ключ для аккаунта школы.\n"
    "4️⃣ Пришли мне: тредс ключ\n\n"
    "Сообщение с ключом я сразу удалю. Продлеваю ключ сама."
)


def handle_social_command(st, chat, msg, text, low):
    """Команды «реклама», «площадки», «инста», «тредс», «тикток». True — команда обработана."""
    if low in ("ротация", "реклама список", "/ads"):
        send(chat, rotation_text(st))
        return True
    if low.startswith("ротация убрать"):
        bank = _ad_bank(st)
        try:
            a = bank[int(low.split()[-1]) - 1]
        except (ValueError, IndexError):
            send(chat, "Напиши так: ротация убрать 2")
            return True
        bank.remove(a)
        if a.get("path"):
            st["ads"].setdefault("removed", []).append(a["path"])
        send(chat, f"Убрала «{a['texts']['hook']}» из ротации.\n\n" + rotation_text(st))
        return True
    if low in POST_WORDS:
        st["await_post"] = True
        st.pop("await_ad", None)
        send(chat, POST_HOWTO)
        return True
    if low in ("реклама", "/ad", "реклама новая"):
        st["await_ad"] = True
        send(chat, AD_HOWTO)
        return True
    if low in ("площадки", "/platforms", "соцсети"):
        send(chat, socials.status_text(st))
        return True
    for word, key, howto, connect, name in (
            ("инста", "ig", INSTA_HOWTO, socials.connect_instagram, "Instagram"),
            ("тредс", "threads", THREADS_HOWTO, socials.connect_threads, "Threads")):
        if low == word:
            send(chat, howto)
            return True
        if low in (f"{word} выкл", f"{word} отключить"):
            socials.drop(st, key)
            send(chat, f"{name} отключён — туда больше не публикую.")
            return True
        if low.startswith(word + " "):
            token = text.split(None, 1)[1].strip()
            api("deleteMessage", chat_id=chat, message_id=msg["message_id"])  # ключ не держим в чате
            try:
                who = connect(st, token)
            except Exception as e:
                send(chat, f"🔴 {name} не принял ключ: {str(e)[:250]}\nНапиши «{word}», чтобы посмотреть шаги.")
                return True
            send(chat, f"✅ {name} подключён: @{who}. Ролики из очереди будут выходить и туда.\n\n"
                       + socials.status_text(st))
            return True
    if low in ("тикток", "tiktok", "/tiktok"):
        send(chat, "TikTok школы проще подключить через Buffer — тогда ролики выходят сразу, "
                   "а не в черновики: publish.buffer.com → «Каналы» → «Подключить канал» → TikTok → "
                   "войди в TikTok школы (не в TikTok Халяль Интеллидженс). Потом напиши «площадки».\n\n"
                   "Если Buffer не подходит — ниже вход через своё приложение (ролики будут в черновиках).")
        try:
            url = socials.tiktok_auth_url(st)
        except Exception as e:
            send(chat, f"🔴 Не получилось сделать ссылку: {str(e)[:200]}")
            return True
        send(chat, "Подключаем TikTok школы:\n\n"
                   "1️⃣ Открой ссылку ниже и войди в TikTok школы.\n"
                   "2️⃣ Нажми «Разрешить». Откроется страница GitHub — так и должно быть.\n"
                   "3️⃣ Скопируй адрес этой страницы целиком и пришли мне сюда.\n\n"
                   "Ролики будут приходить в черновики TikTok: там останется нажать «Опубликовать». "
                   "Сразу публиковать TikTok разрешает только после проверки приложения.\n\n" + url)
        return True
    if low in ("тикток выкл", "тикток отключить"):
        socials.drop(st, "tiktok")
        send(chat, "TikTok отключён — туда больше не публикую.")
        return True
    if socials.TT_REDIRECT.lower() in low and ("code=" in low or "error=" in low):
        try:
            who = socials.tiktok_exchange(st, text)
        except Exception as e:
            send(chat, f"🔴 TikTok не подключился: {str(e)[:250]}\nНапиши «тикток» и пройди заново.")
            return True
        send(chat, f"✅ TikTok подключён: {who}.\n\n" + socials.status_text(st))
        return True
    return False


def handle_callback(st, cq):
    chat = cq["message"]["chat"]["id"]
    api("answerCallbackQuery", callback_query_id=cq["id"])
    if not _is_owner(st, chat, ""):
        return
    action, _, draft_id = (cq.get("data") or "").partition(":")
    action = {"pub": "q"}.get(action, action)  # кнопки старых превью
    if action in ("fredo", "fdel"):  # «А ты знал?»
        fact_callback(st, chat, action, draft_id)
        return
    if action == "ddel":  # «Учим дуа»
        dua_callback(st, chat, draft_id)
        return
    d = _find_draft(st, draft_id or None)
    if not d:
        queued = next((x for x in st["queue"] if x["id"] == draft_id), None)
        # урок, который сам встал в очередь (TAMRA_LESSON_AUTO): его можно убрать или заменить до выхода
        if queued and queued.get("kind") in ("lesson", "essay") and action in ("del", "redo"):
            st["queue"] = [x for x in st["queue"] if x["id"] != draft_id]
            shutil.rmtree(os.path.join(WORK, draft_id), ignore_errors=True)
            if action == "del":
                send(chat, f"«{label(queued)}» убран из очереди и не выйдет.")
            elif queued.get("kind") == "essay":
                send(chat, "Убрала эту историю из очереди. Собираю следующую…")
                make_essay(st, chat)
            else:
                send(chat, "Убрала этот урок из очереди. Собираю другой, следующий по списку тем…")
                make_lesson(st, chat)
            return
        send(chat, "Этот ролик уже в очереди." if queued else "Этот черновик уже опубликован или удалён.")
        return
    if action == "q":
        enqueue(st, chat, d)
    elif action == "rot":
        add_to_rotation(st, chat, d)
    elif action == "now":
        st["drafts"] = [x for x in st["drafts"] if x["id"] != d["id"]]  # второй раз не выложится
        save_state(st)
        if not publish_now(st, chat, d):
            st["drafts"].append(d)
    elif action == "del":
        _drop_draft(st, d)
        send(chat, f"Черновик «{label(d)}» удалён.")
    elif action == "redo" and d.get("kind") == "essay":
        _drop_draft(st, d)
        send(chat, "Собираю следующую историю…")
        make_essay(st, chat)
    elif action == "redo" and d.get("kind") == "lesson":
        _drop_draft(st, d)
        send(chat, "Собираю другой урок, следующий по списку тем…")
        make_lesson(st, chat)
    elif action == "redo":
        d.pop("hook_override", None)
        send(chat, f"Переписываю тексты «День {d['day']}»…")
        try:
            _write_texts(d)
            send_preview(chat, d)
        except Exception as e:
            send(chat, f"🔴 Не получилось: {str(e)[:300]}")


# ── авто-уроки (tamra/lessons.py) ──────────────────────────────────────────
#
# В дни уроков (TAMRA_LESSON_DAYS, по умолчанию пн, ср, пт, вс) в TAMRA_LESSON_HOUR (10:00)
# бот сам собирает шортс по следующей теме и присылает превью. На YouTube урок уходит
# после «✅ В очередь» — в общий слот публикаций (по одному ролику в день).
# TAMRA_LESSON_AUTO=on — урок сам встаёт в очередь (кнопка не нужна); под превью остаются
# «🔁 Другой урок» и «❌ Не выпускать», чтобы до выхода его можно было заменить или убрать.
# Выключить: TAMRA_LESSONS=off. Команда «урок» — собрать следующий прямо сейчас.

def _lesson_auto():
    return os.getenv("TAMRA_LESSON_AUTO", "off").lower() in ("on", "1", "true", "yes")


def _lesson_buttons(draft_id):
    if _lesson_auto():
        return {"inline_keyboard": [[
            {"text": "🔁 Другой урок", "callback_data": f"redo:{draft_id}"},
            {"text": "❌ Не выпускать", "callback_data": f"del:{draft_id}"},
        ]]}
    return {"inline_keyboard": [[
        {"text": "✅ В очередь", "callback_data": f"q:{draft_id}"},
        {"text": "🔁 Другой урок", "callback_data": f"redo:{draft_id}"},
        {"text": "❌ Удалить", "callback_data": f"del:{draft_id}"},
    ]]}


def make_lesson(st, chat):
    """Собирает следующий урок по кругу тем и присылает превью. True — получилось."""
    from tamra import lessons
    ls = st["lessons"]
    draft_id = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_") + uuid.uuid4().hex[:4]
    workdir = os.path.join(WORK, draft_id)
    cursor = dict(ls["cursor"])
    try:
        # темы не повторяются: всё, что уже выходило или стоит в очереди
        avoid = ([h.get("hook") for h in st["history"] if h.get("hook")]
                 + [d["texts"]["hook"] for d in st["queue"] + st["drafts"] if d.get("texts")]
                 + [d.get("lesson", {}).get("topic") for d in st["queue"] + st["drafts"]
                    if d.get("lesson")])
        try:  # и темы «А ты знал?», которые выйдут в ближайшие недели
            from tamra import facts_bank
            avoid += [f["title"].replace("А ты знал?", "") for f in facts_bank.FACTS]
        except Exception as e:
            print(f"[TAMRA] банк фактов не прочитался: {e}")
        video, script, texts = lessons.make(cursor, workdir, datetime.now(_tz()).weekday(),
                                            [x for x in avoid if x])
    except Exception as e:
        print(f"[TAMRA] Урок не собрался: {e}")
        ls["cursor"] = cursor  # тема с ошибкой пропускается, иначе застряли бы на ней
        send(chat, f"🔴 Не получилось собрать урок: {str(e)[:300]}")
        return False
    ls["cursor"] = cursor
    caption = (f"🎓 {lesson_topics_label(script)}\nТема: {script['topic']}\n"
               f"YouTube: {texts['title']}")[:1024]
    with open(video, "rb") as f:
        res = api("sendVideo", chat_id=chat, supports_streaming=True, width=1080, height=1920,
                  caption=caption, reply_markup=_lesson_buttons(draft_id),
                  files={"video": ("tamra_lesson.mp4", f, "video/mp4")})
    if not res.get("ok"):
        send(chat, f"Не смогла прислать урок: {res.get('description')}")
        return False
    fid = res["result"]["video"]["file_id"]
    d = {"id": draft_id, "kind": "lesson", "day": None, "texts": texts,
         "video_file_id": fid, "media": [], "notes": [],
         "lesson": {k: script[k] for k in ("rubric", "subject", "topic")}}
    st["drafts"].append(d)
    send(chat, "Подпись (для копирования):\n\n" + writer.full_caption(texts))
    if _lesson_auto():
        enqueue(st, chat, d)  # сам встаёт в очередь; «❌ Не выпускать» под превью убирает его
    return True


def lesson_topics_label(script):
    from tamra import lesson_topics
    return f"{lesson_topics.RUBRICS[script['rubric']]} · {script['teacher']} · {script['subject_title']}"


def maybe_make_lesson(st):
    if os.getenv("TAMRA_LESSONS", "on").lower() in ("off", "0", "false", "no"):
        return
    chat = os.getenv("TAMRA_TG_CHAT_ID", "").strip() or st.get("owner")
    if not chat:
        return
    now = datetime.now(_tz())
    days = {int(x) for x in os.getenv("TAMRA_LESSON_DAYS", "0,2,4,6").split(",") if x.strip()}
    if now.weekday() not in days or now.hour < int(os.getenv("TAMRA_LESSON_HOUR", "10")):
        return
    if _essay_today(now) and not _essay_hour():  # история в слот 19:00 вместо урока
        return
    ls = st["lessons"]
    today = now.date().isoformat()
    if ls.get("last_date") == today:
        return
    # не копим: если два урока ещё ждут решения (или уже два в очереди), новый не делаем
    if sum(1 for d in st["drafts"] if d.get("kind") == "lesson") >= 2:
        return
    if _lesson_auto() and sum(1 for d in st["queue"] if d.get("kind") == "lesson") >= 2:
        return
    ls["last_date"] = today  # одна попытка в день: ошибка не должна жечь квоту каждые 20 секунд
    save_state(st)
    make_lesson(st, chat)


# ── рубрика «Минусы обычной школы» (tamra/essay.py) ───────────────────────────
#
# Раз в неделю (TAMRA_ESSAY_DAY, 5 = суббота) в TAMRA_LESSON_HOUR бот собирает следующую историю
# из tamra/essay_bank.py, присылает превью и сам ставит её первой в очередь: в этот день она выходит
# в общий слот (19:00) вместо урока. Под превью «🔁 Другая история» и «❌ Не выпускать».
# Первый выпуск — не раньше TAMRA_ESSAY_START. Выключить: TAMRA_ESSAYS=off.

def _essay_on():
    return os.getenv("TAMRA_ESSAYS", "off").lower() in ("on", "1", "true", "yes")


def _essay_hour():
    """TAMRA_ESSAY_HOUR — своё время выхода истории (тогда урок в 19:00 в этот день тоже выходит)."""
    v = os.getenv("TAMRA_ESSAY_HOUR", "").strip()
    return int(v) if v else None


def _essay_today(now):
    if not _essay_on():
        return False
    start = os.getenv("TAMRA_ESSAY_START", "")
    days = {int(x) for x in os.getenv("TAMRA_ESSAY_DAY", "5").split(",") if x.strip()}
    return now.weekday() in days and now.date().isoformat() >= start


def _essay_buttons(draft_id):
    return {"inline_keyboard": [[
        {"text": "🔁 Другая история", "callback_data": f"redo:{draft_id}"},
        {"text": "❌ Не выпускать", "callback_data": f"del:{draft_id}"},
    ]]}


def make_essay(st, chat):
    from tamra import essay, essay_bank
    es = st["essays"]
    n = es.get("n", 0)
    es["n"] = n + 1  # история с ошибкой пропускается, иначе застряли бы на ней
    ep = essay_bank.episode(n)
    draft_id = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_") + uuid.uuid4().hex[:4]
    workdir = os.path.join(WORK, draft_id)
    out = os.path.join(workdir, "essay.mp4")
    try:
        essay.build(ep, os.path.join(workdir, "work"), out)
    except Exception as e:
        print(f"[TAMRA] История не собралась: {e}")
        send(chat, f"🔴 Не получилось собрать «Минусы школы»: {str(e)[:300]}")
        return False
    texts = essay.texts_for(ep)
    with open(out, "rb") as f:
        res = api("sendVideo", chat_id=chat, supports_streaming=True, width=1080, height=1920,
                  caption=f"📉 Минусы школы · выпуск {n + 1}\nYouTube: {texts['title']}"[:1024],
                  reply_markup=_essay_buttons(draft_id),
                  files={"video": ("tamra_minusy.mp4", f, "video/mp4")})
    if not res.get("ok"):
        send(chat, f"Не смогла прислать историю: {res.get('description')}")
        return False
    d = {"id": draft_id, "kind": "essay", "day": None, "texts": texts,
         "video_file_id": res["result"]["video"]["file_id"], "media": [], "notes": [],
         "essay": ep["id"]}
    hour = _essay_hour()
    if hour is not None:  # выйдет сама в свой час мимо общей очереди
        now = datetime.now(_tz())
        d["publish_at"] = now.replace(hour=hour, minute=0, second=0, microsecond=0).isoformat()
    st["drafts"].append(d)
    send(chat, "Подпись (для копирования):\n\n" + writer.full_caption(texts))
    if hour is None:
        enqueue(st, chat, d)  # сам встаёт первым в очередь; «❌ Не выпускать» под превью убирает его
    else:
        send(chat, f"📉 История выйдет сегодня в {hour}:00. Не нужна — «❌ Не выпускать».")
    return True


def maybe_make_essay(st):
    chat = os.getenv("TAMRA_TG_CHAT_ID", "").strip() or st.get("owner")
    if not chat:
        return
    now = datetime.now(_tz())
    for d in [x for x in st["drafts"] if x.get("kind") == "essay" and x.get("publish_at")]:
        if now >= datetime.fromisoformat(d["publish_at"]):
            st["drafts"] = [x for x in st["drafts"] if x["id"] != d["id"]]  # второй раз не выйдет
            save_state(st)
            publish_now(st, chat, d)
    if not _essay_today(now) or now.hour < int(os.getenv("TAMRA_LESSON_HOUR", "10")):
        return
    es = st["essays"]
    today = now.date().isoformat()
    if es.get("last_date") == today:
        return
    es["last_date"] = today  # одна попытка в день
    save_state(st)
    make_essay(st, chat)


def build_all(st, chat, force=False):
    """Собирает закрытые пачки по порядку, затем текущую. force — по команде «готово»:
    и неудавшиеся раньше, и текущую без ожидания."""
    built = 0
    for b in list(st["pending"]):
        if force or not b.get("auto_failed"):
            st["pending"].remove(b)
            build_draft(st, chat, b)
            save_state(st)
            built += 1
    b = st["batch"]
    idle = time.time() - b["updated"]
    raw_ready = (not b["voice"] and any(m["kind"] == "video" for m in b["media"])
                 and idle >= IDLE_BEFORE_RAW)
    if force or (not b.get("auto_failed") and (raw_ready or (
                 b["voice"] and (b["media"] or not b.get("oversize"))
                 and idle >= IDLE_BEFORE_BUILD))):
        if b["voice"] or b["media"] or not built:
            build_draft(st, chat)  # пустая пачка — подскажет, что прислать


def maybe_autobuild(st):
    """Озвучка на месте (клипы — свои или со стока), минуту ничего не приходило — собираем."""
    chat = os.getenv("TAMRA_TG_CHAT_ID", "").strip() or st.get("owner")
    if chat:
        build_all(st, chat)


def process(st, updates):
    for upd in updates:
        st["offset"] = upd["update_id"] + 1
        try:
            if upd.get("message"):
                handle_message(st, upd["message"])
            elif upd.get("callback_query"):
                handle_callback(st, upd["callback_query"])
        except Exception as e:
            print(f"[TAMRA] Ошибка обработки сообщения: {e}")
        save_state(st)


# ── «А ты знал?» (tamra/facts.py, банк tamra/facts_bank.py) ─────────────────
# Каждый день в часы TAMRA_FACT_SLOTS (по умолчанию 10 и 15 по Алматы) выходит факт из банка по кругу.
# За TAMRA_FACT_LEAD часов до слота бот собирает ролик (один запрос голоса) и присылает превью
# с кнопками «🔁 Другой факт» / «❌ Не выпускать»; в слот ролик сам уходит на все площадки.
# В дни TAMRA_FACT_YT_SKIP_DAYS (пн, ср, сб — там выходят буквы и общий лимит YouTube занят)
# второй и следующие факты дня идут без YouTube. Выключено, пока TAMRA_FACTS не «on».

def _facts_on():
    return os.getenv("TAMRA_FACTS", "off").lower() in ("on", "1", "true", "yes")


def _fact_buttons(draft_id):
    return {"inline_keyboard": [[
        {"text": "🔁 Другой факт", "callback_data": f"fredo:{draft_id}"},
        {"text": "❌ Не выпускать", "callback_data": f"fdel:{draft_id}"},
    ]]}


def make_fact(st, chat, slot_iso):
    from tamra import facts, facts_bank
    fs = st["facts"]
    order = facts_bank.ORDER
    fid = order[fs["cursor"] % len(order)]
    fs["cursor"] += 1
    draft_id = "fact_" + datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_") + uuid.uuid4().hex[:4]
    workdir = os.path.join(WORK, draft_id)
    os.makedirs(workdir, exist_ok=True)
    fact = facts_bank.BY_ID[fid]
    try:
        video, _ = facts.build(fact, os.path.join(workdir, "work"), os.path.join(workdir, "fact.mp4"))
    except Exception as e:
        print(f"[TAMRA] Факт {fid} не собрался: {e}")
        send(chat, f"🔴 Не получилось собрать факт «{fact['title']}»: {str(e)[:300]}")
        return False
    texts = {"hook": fact["title"], "title": fact["title"][:90],
             "caption": fact["title"] + "\n\nКаждый день интересные факты и уроки от школы Tamra.",
             "hashtags": ["#аТыЗнал", "#tamraschool", "#" + {"math": "математика", "physics": "физика"}.get(
                 fact["rubric"], "природа"), "#детям", "#shorts"], "subtitles": []}
    when = datetime.fromisoformat(slot_iso).strftime("%d.%m %H:%M")
    with open(video, "rb") as f:
        res = api("sendVideo", chat_id=chat, supports_streaming=True, width=1080, height=1920,
                  caption=f"💡 А ты знал? · выйдет {when}\n{fact['title']}"[:1024],
                  reply_markup=_fact_buttons(draft_id), files={"video": ("tamra_fact.mp4", f, "video/mp4")})
    if not res.get("ok"):
        send(chat, f"Не смогла прислать факт: {res.get('description')}")
        return False
    fs["pending"].append({"id": draft_id, "kind": "fact", "day": None, "fact": fid, "slot": slot_iso,
                          "texts": texts, "video_file_id": res["result"]["video"]["file_id"]})
    return True


def maybe_facts(st):
    if not _facts_on():
        return
    chat = os.getenv("TAMRA_TG_CHAT_ID", "").strip() or st.get("owner")
    if not chat:
        return
    fs = st["facts"]
    now = datetime.now(_tz())
    today = now.date().isoformat()
    if today < os.getenv("TAMRA_FACT_START", ""):
        return
    slots = sorted(int(x) for x in os.getenv("TAMRA_FACT_SLOTS", "10,15").split(",") if x.strip())
    lead = int(os.getenv("TAMRA_FACT_LEAD", "2"))
    skip_days = {int(x) for x in os.getenv("TAMRA_FACT_YT_SKIP_DAYS", "0,2,5").split(",") if x.strip()}
    # в эти дни факты вовсе без YouTube (вс 10:00 — дуа, лимит загрузок общий)
    skip_all = {int(x) for x in os.getenv("TAMRA_FACT_YT_SKIP_ALL_DAYS", "").split(",") if x.strip()}
    # 1) собрать заранее
    for h in slots:
        key = f"{today}T{h:02d}"
        slot = now.replace(hour=h, minute=0, second=0, microsecond=0)
        if key in fs["done"] or now < slot.replace(hour=max(0, h - lead)) or now >= slot:
            continue
        fs["done"][key] = "build"  # одна попытка на слот: ошибка не жжёт квоту голоса каждые 20 с
        save_state(st)
        make_fact(st, chat, slot.isoformat())
        save_state(st)
    # 2) выпустить в свой час
    for d in list(fs["pending"]):
        slot = datetime.fromisoformat(d["slot"])
        if now < slot:
            continue
        fs["pending"].remove(d)
        first = int(slot.hour) == slots[0]
        skip = ("YouTube",) if ((slot.weekday() in skip_days and not first)
                                or slot.weekday() in skip_all) else ()
        save_state(st)
        publish_now(st, chat, d, skip=skip)
    # старые отметки не копим
    fs["done"] = {k: v for k, v in fs["done"].items() if k >= (now.date().replace(day=1)).isoformat()}


def fact_callback(st, chat, action, draft_id):
    fs = st["facts"]
    d = next((x for x in fs["pending"] if x["id"] == draft_id), None)
    if not d:
        send(chat, "Этот факт уже вышел или убран.")
        return
    fs["pending"].remove(d)
    if action == "fdel":
        send(chat, f"❌ Не выпускаю «{d['texts']['hook']}».")
        return
    send(chat, "🔁 Собираю другой факт на это же время…")
    make_fact(st, chat, d["slot"])


def poll_once():
    """Один проход: забрать накопившиеся сообщения, при необходимости собрать ролик."""
    st = load_state()
    res = api("getUpdates", offset=st["offset"], timeout=0,
              allowed_updates=["message", "callback_query"])
    process(st, res.get("result", []))
    # подтверждаем Telegram, что всё забрали: даже если состояние не сохранится
    # (сбой коммита в Actions), те же сообщения не придут второй раз
    api("getUpdates", offset=st["offset"], timeout=0, limit=1)
    maybe_autobuild(st)
    save_state(st)
    maybe_make_essay(st)
    maybe_make_lesson(st)
    save_state(st)
    maybe_post_ad(st)
    save_state(st)
    maybe_post_letter(st)
    maybe_post_dua(st)
    maybe_facts(st)
    save_state(st)
    publish_due(st)
    save_state(st)


def poll_loop():
    print("[TAMRA] Бот Tamra School слушает Telegram…")
    st = load_state()
    while True:
        try:
            res = api("getUpdates", offset=st["offset"], timeout=25,
                      allowed_updates=["message", "callback_query"])
            process(st, res.get("result", []))
            maybe_autobuild(st)
            maybe_make_essay(st)
            maybe_make_lesson(st)
            maybe_post_ad(st)
            maybe_post_letter(st)
            maybe_post_dua(st)
            maybe_facts(st)
            publish_due(st)
            save_state(st)
        except Exception as e:
            print(f"[TAMRA] Ошибка опроса (не критично): {e}")
            time.sleep(5)


if __name__ == "__main__":
    if not TOKEN:
        sys.exit("Нет TAMRA_TG_TOKEN — создай бота в @BotFather и положи токен в окружение.")
    if "--once" in sys.argv:
        poll_once()
    else:
        poll_loop()
