# publish.py — публикация готового ролика Tamra School в Instagram Reels, YouTube Shorts, Threads,
# TikTok и Telegram-канал. Instagram, Threads и TikTok удобнее подключать из чата с ботом
# (команды «инста», «тредс», «тикток», см. tamra/socials.py); ниже — прежний способ через секреты.
#
# У Tamra School свои аккаунты, поэтому и ключи свои (префикс TAMRA_), отдельно от канала
# «Халяль Интеллидженс». Площадка без ключей просто пропускается — остальные публикуются.
#
#   Instagram: TAMRA_IG_USER_ID, TAMRA_IG_ACCESS_TOKEN
#     (как получить — шапка instagram_poster.py, только для аккаунта Tamra School)
#   YouTube:   подключается из бота командой «ютуб» (tamra/yt_auth.py) — или секретом
#     TAMRA_YOUTUBE_TOKEN_JSON: содержимое youtube_token.json канала Tamra School
#   TikTok:    TAMRA_TIKTOK_ACCESS_TOKEN, TAMRA_TIKTOK_REFRESH_TOKEN (приложение TikTok то же,
#     что у основного канала: TIKTOK_CLIENT_KEY / TIKTOK_CLIENT_SECRET)
#   Telegram-канал: подключается из бота командой «канал» (бот должен быть админом канала),
#     публикует тот же бот (TAMRA_TG_TOKEN)
import os
import re
import json
import time
import requests

GRAPH = "https://graph.facebook.com/v19.0"


def _env(k):
    return (os.getenv(k) or "").strip()


def instagram_reel(video_path, caption, thumb_offset_ms=500):
    """Reels через Instagram Graph API с прямой загрузкой файла (resumable upload) —
    публичная ссылка на видео не нужна. Возвращает id публикации или бросает исключение."""
    uid, token = _env("TAMRA_IG_USER_ID"), _env("TAMRA_IG_ACCESS_TOKEN")
    if not uid or not token:
        return None
    r = requests.post(f"{GRAPH}/{uid}/media", params={
        "access_token": token, "media_type": "REELS", "upload_type": "resumable",
        "caption": caption[:2200], "share_to_feed": "true", "thumb_offset": thumb_offset_ms,
    }, timeout=60)
    r.raise_for_status()
    container = r.json()
    with open(video_path, "rb") as f:
        up = requests.post(container["uri"], headers={
            "Authorization": f"OAuth {token}", "offset": "0",
            "file_size": str(os.path.getsize(video_path)),
        }, data=f, timeout=600)
    up.raise_for_status()

    cid = container["id"]
    for _ in range(60):  # Instagram обрабатывает видео до нескольких минут
        st = requests.get(f"{GRAPH}/{cid}", params={"access_token": token, "fields": "status_code,status"},
                          timeout=30).json()
        code = st.get("status_code")
        if code == "FINISHED":
            break
        if code in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram не принял видео: {st.get('status')}")
        time.sleep(10)
    else:
        raise RuntimeError("Instagram слишком долго обрабатывает видео")
    pub = requests.post(f"{GRAPH}/{uid}/media_publish",
                        params={"access_token": token, "creation_id": cid}, timeout=60)
    pub.raise_for_status()
    return pub.json().get("id")


# Метка «сделано с ИИ» (правила YouTube, TikTok и Instagram для синтетического контента):
# учителя Tamra и голос в роликах сгенерированы. Выключить: TAMRA_AI_LABEL=off.
AI_NOTE = "🤖 Видео сделано с помощью ИИ."


def ai_label():
    return _env("TAMRA_AI_LABEL").lower() not in ("off", "0", "false", "no")


def _with_ai_note(caption, limit):
    """Для площадок, где в API нет поля-метки (Instagram, Telegram): строка в конце подписи."""
    if not ai_label():
        return caption[:limit]
    return caption[:limit - len(AI_NOTE) - 3].rstrip() + "\n\n" + AI_NOTE


# Бот школы, куда ведут ролики (неделя бесплатно). Ссылка — в описании YouTube, внизу подписи
# TikTok и в подписи и кнопке под роликом в Telegram-канале. Метка ?start=ad_shorts_yt / _tt / _tg попадает в воронку
# рекламы на сайте (кабинет /staff), видно, откуда пришла семья. Выключить: TAMRA_BOT_LINK=off.
BOT_LINE = "👉 Неделя бесплатно в боте школы:"


def school_bot():
    if _env("TAMRA_BOT_LINK").lower() in ("off", "0", "false", "no"):
        return ""
    return (_env("TAMRA_SCHOOL_BOT") or "Tolibatulgilm_bot").lstrip("@")


def bot_url(src):
    bot = school_bot()
    return f"https://t.me/{bot}?start=ad_shorts_{src}" if bot else ""


def _with_bot(caption, src, limit=5000, extra=""):
    """Подпись со ссылкой на бота в конце (и строкой extra после неё). Если ссылка на бота
    уже есть — только добавляем метку источника; длинную подпись режем до limit сверху."""
    bot = school_bot()
    if not bot:
        tail = ("\n\n" + extra) if extra else ""
        return caption[:limit - len(tail)].rstrip() + tail
    plain = re.compile(rf"https?://t\.me/{re.escape(bot)}(?![?/\w])", re.I)
    if re.search(rf"t\.me/{re.escape(bot)}", caption, re.I):
        caption = plain.sub(bot_url(src), caption)
        tail = ("\n\n" + extra) if extra else ""
    else:
        tail = f"\n\n{BOT_LINE}\n{bot_url(src)}" + (("\n\n" + extra) if extra else "")
    return caption[:limit - len(tail)].rstrip() + tail


def youtube_short(video_path, title, description, tags, token_json=None, thumb=None):
    raw = token_json or _env("TAMRA_YOUTUBE_TOKEN_JSON")
    if not raw:
        return None
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

    creds = Credentials.from_authorized_user_info(json.loads(raw.strip().lstrip("\ufeff")))
    if not creds.valid and creds.refresh_token:
        creds.refresh(Request())
    yt = build("youtube", "v3", credentials=creds)
    if "#Shorts" not in title:
        title = title[:88] + " #Shorts"
    body = {
        "snippet": {"title": title[:100], "description": description[:5000],
                    "tags": [t.lstrip("#") for t in tags][:30],
                    "categoryId": "27",  # Education
                    "defaultLanguage": "ru"},
        # containsSyntheticMedia — галочка YouTube «изменённый или синтетический контент»
        "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False,
                   "containsSyntheticMedia": ai_label()},
    }
    req = yt.videos().insert(part="snippet,status", body=body,
                             media_body=MediaFileUpload(video_path, mimetype="video/mp4", resumable=True))
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    if thumb and os.path.exists(thumb):
        try:  # для Shorts YouTube может не принять свою обложку — тогда возьмёт первый кадр (та же картинка)
            yt.thumbnails().set(videoId=resp["id"],
                                media_body=MediaFileUpload(thumb, mimetype="image/jpeg")).execute()
        except Exception as e:
            print(f"[TAMRA] Обложку YouTube не принял: {e}")
    return resp["id"]


# Instagram школы finik.academia подключён в Buffer автоматизации («Халяль», где TikTok thomasala0):
# 30 дек владелица решила оставить его там. Остальные каналы школы — в Buffer школы.
SCHOOL_INSTAGRAM = "6b33c625ff36e1dda22a5dae"


class _buffer_key:
    """На время блока подменяет BUFFER_API_KEY (None — оставить как есть)."""
    def __init__(self, key):
        self.key, self.old = key, None

    def __enter__(self):
        if self.key:
            self.old = os.environ.get("BUFFER_API_KEY")
            os.environ["BUFFER_API_KEY"] = self.key
        return self

    def __exit__(self, *a):
        if self.key:
            if self.old is None:
                os.environ.pop("BUFFER_API_KEY", None)
            else:
                os.environ["BUFFER_API_KEY"] = self.old


def _find_by_id(wanted):
    import buffer_poster
    for org in buffer_poster.organizations():
        for ch in buffer_poster.channels(org["id"]):
            if ch["id"] == wanted:
                return org["id"], ch
    return None, None


def _buffer_target(service):
    """(organization_id, channel, ключ Buffer или None = основной ключ) для площадки школы."""
    import buffer_poster
    wanted = _env(f"TAMRA_BUFFER_{service.upper()}") or (SCHOOL_INSTAGRAM if service == "instagram" else "")
    if wanted:
        # закреплённый канал ищем в Buffer школы, потом в Buffer автоматизации (HALAL_BUFFER_API_KEY)
        for key in (None, _env("HALAL_BUFFER_API_KEY")):
            if key is not None and not key:
                continue
            with _buffer_key(key):
                if not buffer_poster.enabled():
                    continue
                org_id, ch = _find_by_id(wanted)
            if ch:
                return org_id, ch, key
        return None, None, None
    if not buffer_poster.enabled():
        return None, None, None
    own = _env("TAMRA_OWN_BUFFER").lower() == "true"
    if own:  # у школы свой аккаунт Buffer — все его каналы школьные
        return (*buffer_poster.find_channel(service), None)
    if service in ("instagram", "threads"):
        # без своего Buffer школы Instagram/Threads — только по явному id, иначе ролик ушёл бы в чужой канал
        return None, None, None
    halal = _env("BUFFER_TIKTOK_CHANNEL") or buffer_poster.HALAL_TIKTOK
    return (*buffer_poster.find_channel(service, exclude=(halal,)), None)


def _buffer_channel(service):
    """(organization_id, channel) канала школы Tamra в Buffer или (None, None).
    Можно закрепить секретом TAMRA_BUFFER_TIKTOK / TAMRA_BUFFER_INSTAGRAM (id канала)."""
    org_id, ch, _ = _buffer_target(service)
    return org_id, ch


def via_buffer(service, video_path, caption):
    """Открытая публикация через Buffer (у Buffer приложения TikTok и Instagram проверены).
    None — канала школы в Buffer нет."""
    import buffer_poster
    org_id, ch, key = _buffer_target(service)
    if not ch:
        return None
    with _buffer_key(key):
        buffer_poster.post_video(video_path, caption, org_id, ch, ai_generated=ai_label())
    return ch.get("name") or "канал"


def tiktok(video_path, caption):
    name = via_buffer("tiktok", video_path, caption)
    if name:
        return f"buffer:{name}"
    from tiktok_uploader import upload_to_tiktok, _valid_access_token
    if not _valid_access_token("TAMRA_"):
        return None
    direct = _env("TAMRA_TIKTOK_DIRECT_POST").lower() in ("1", "true", "yes")
    pid = upload_to_tiktok(video_path, caption=caption, direct_post=direct, account="TAMRA_",
                           ai_generated=ai_label())
    if not pid:
        raise RuntimeError("TikTok не принял видео (подробности в логе)")
    return pid


def telegram_channel(video_path, caption, channel, button_url=""):
    """Ролик в Telegram-канал. channel — {"id", "username", "title"} из состояния бота.
    Возвращает ссылку на пост (или «опубликовано», если у канала нет адреса)."""
    if not channel:
        return None
    token = _env("TAMRA_TG_TOKEN")
    # обложку не прикладываем: Telegram берёт превью только до 320 px и 200 КБ,
    # а первый кадр ролика у нас и так с хуком
    with open(video_path, "rb") as f:
        r = requests.post(f"https://api.telegram.org/bot{token}/sendVideo",
                          data={"chat_id": channel["id"], "caption": caption[:1024],
                                "supports_streaming": "true",
                                **({"reply_markup": json.dumps({"inline_keyboard": [[
                                    {"text": "🌴 Открыть бота Tamra", "url": button_url}]]})}
                                   if button_url else {})},
                          files={"video": (os.path.basename(video_path), f, "video/mp4")},
                          timeout=600)
    res = r.json()
    if not res.get("ok"):
        raise RuntimeError(res.get("description") or f"HTTP {r.status_code}")
    mid = res["result"]["message_id"]
    if channel.get("username"):
        return f"https://t.me/{channel['username']}/{mid}"
    return "опубликовано"


def _threads_text(texts, caption):
    from tamra import socials
    text = socials.threads_text(texts, caption)
    link = bot_url("th")
    if link and school_bot().lower() not in text.lower():  # ссылки в Threads кликабельны
        text = text[:500 - len(link) - 2 - (len(AI_NOTE) + 2 if ai_label() else 0)].rstrip() + "\n" + link
    if ai_label():  # в Threads нет поля-метки: строка в тексте, как в Instagram
        text = text[:500 - len(AI_NOTE) - 2].rstrip() + "\n" + AI_NOTE
    return text


def publish_all(video_path, texts, caption, yt_token=None, thumb=None, tg_channel=None, st=None, skip=()):
    """Публикует во все настроенные площадки. Возвращает {площадка: строка-итог для Telegram}.
    st — состояние бота: в нём ключи Instagram/Threads/TikTok, подключённые из чата (tamra/socials.py)."""
    from tamra import socials
    tags = texts.get("hashtags", [])
    ig = socials.get(st, "ig") if st else None
    th = socials.get(st, "threads") if st else None
    if st:
        socials.tiktok_seed(st)
    public = {}  # одна временная ссылка на ролик для Instagram и Threads

    def url():
        if "url" not in public:
            public["file"] = socials.PublicFile(video_path)
            public["url"] = public["file"].__enter__()
        return public["url"]

    def threads():
        name = via_buffer("threads", video_path, _threads_text(texts, caption))
        if name:
            return f"buffer:{name}"
        return th and socials.threads_video(th, url(), _threads_text(texts, caption))

    def instagram():
        ig_caption = _with_ai_note(caption, 2200)
        name = via_buffer("instagram", video_path, ig_caption)
        if name:
            return f"buffer:{name}"
        if ig:
            return socials.instagram_reel_by_url(ig, url(), ig_caption)
        return instagram_reel(video_path, ig_caption)  # ключи из секретов (старый способ)

    jobs = [
        ("Instagram", instagram,
         lambda r: (f"выйдет через пару минут (@{r[7:]})" if str(r).startswith("buffer:") else "опубликовано")),
        ("YouTube", lambda: youtube_short(video_path, texts["title"], _with_bot(caption, "yt"), tags,
                                          yt_token, thumb),
         lambda r: f"https://youtube.com/shorts/{r}"),
        ("Threads", threads,
         lambda r: (f"выйдет через пару минут (@{r[7:]})" if str(r).startswith("buffer:") else "опубликовано")),
        ("TikTok", lambda: tiktok(video_path, _with_bot(caption, "tt", 2200)),  # ссылка на бота внизу
         lambda r: (f"выйдет через пару минут (@{r[7:]})" if str(r).startswith("buffer:")
                    else "опубликовано" if _env("TAMRA_TIKTOK_DIRECT_POST").lower() in ("1", "true", "yes")
                    else "в черновиках — открой TikTok и нажми «Опубликовать»")),
        ("Telegram", lambda: telegram_channel(
            video_path, _with_bot(caption, "tg", 1018, AI_NOTE if ai_label() else ""), tg_channel,
            button_url=bot_url("tg")),
         lambda r: r if r.startswith("http") else "опубликовано"),
    ]
    results = {}
    try:
        for name, run, ok in jobs:
            if name in skip:  # например, YouTube в дни, когда общий лимит загрузок занят
                results[name] = "⏭ пропущено сегодня"
                continue
            try:
                r = run()
                results[name] = ("✅ " + ok(r)) if r else "⏭ не настроено (нет ключей)"
            except Exception as e:
                detail = getattr(getattr(e, "response", None), "text", "") or ""
                print(f"[TAMRA] {name}: {e} {detail[:300]}")
                results[name] = f"🔴 ошибка: {str(e)[:150]}"
    finally:
        if "file" in public:
            public["file"].__exit__(None, None, None)
        if st:
            socials.tiktok_store(st)
    return results
