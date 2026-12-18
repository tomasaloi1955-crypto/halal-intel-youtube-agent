# main.py
import os, re, sys, time, json, glob, schedule, logging
from datetime import datetime
from dotenv import load_dotenv

# Принудительный UTF-8 для вывода — иначе на Windows print('→','✅') падает с UnicodeEncodeError
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except Exception:
        pass

from rss_parser import fetch_latest_news, mark_seen, fetch_article_text
from ai_processor import (process_digest, process_automation, process_tool_review,
                          pick_most_interesting)
from ai_shorts import (process_prompt_card, process_ai_trick, process_wow_news,
                       process_verdict_short, process_news_promo,
                       process_news_dialog)
from voice_gen import generate_voice, generate_voice_timed
from video_maker import (make_video, create_thumbnail, make_brand_shorts,
                         next_episode_number)
from youtube_uploader import upload_video
from tiktok_uploader import upload_to_tiktok
import buffer_poster
from threads_poster import post_once as threads_post_once, generate_post as generate_social_post
from instagram_poster import post_once as instagram_post_once
from content_schedule import (get_today_content_type, get_automation_topic,
                              get_tool_review_topic, get_verdict_topic, get_schedule_info,
                              get_prompt_topic, get_trick_topic)
from telegram_notify import alert_fail, alert_ok

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.FileHandler("agent.log", encoding="utf-8"), logging.StreamHandler()],
)
log = logging.getLogger(__name__)
OUTPUT_DIR = "output"


def slugify(text, max_len=30):
    text = re.sub(r"[^\w\s-]", "", text.lower())
    text = re.sub(r"[\s_-]+", "_", text)
    return text[:max_len]


def cleanup_raw_assets(slug):
    """Вызывать ТОЛЬКО после подтверждённой публикации (vid_id получен от YouTube).
    Удаляет исходники b-roll (_bc_), Ken Burns фото (_ph_) и лого (_logo_) — они уже
    вшиты в финальное видео. Финальный *_shorts.mp4/*_long.mp4 и обложку не трогает —
    их имена не содержат этих меток, так что под шаблоны они не попадают."""
    patterns = [f"{slug}*_bc_*.mp4", f"{slug}*_ph_*.jpg", f"{slug}*_ph_*_vid.mp4",
                f"{slug}*_logo_*.png", f"{slug}*_f[0-9][0-9][0-9].png",
                f"{slug}*_bg[0-9].jpg"]
    for pat in patterns:
        for p in glob.glob(os.path.join(OUTPUT_DIR, pat)):
            try:
                os.remove(p)
            except OSError:
                pass


def publish_shorts(content, slug):
    """Shorts: ElevenLabs озвучка → Veo3 видео → YouTube."""
    audio_path = os.path.join(OUTPUT_DIR, f"{slug}_shorts.mp3")
    audio = generate_voice(content["shorts_script"], audio_path, is_shorts=True)
    if not audio:
        log.error("Shorts: озвучка не удалась")
        alert_fail("Shorts — озвучка (ElevenLabs)", content.get("title_shorts", "")[:60])
        return None

    video = make_video(audio, content["pexels_keywords"], f"{slug}_s",
                       is_shorts=True, script_text=content["shorts_script"])
    if not video:
        log.error("Shorts: монтаж не удался")
        alert_fail("Shorts — монтаж видео", content.get("title_shorts", "")[:60])
        return None

    thumb = os.path.join(OUTPUT_DIR, f"{slug}_s_thumb.jpg")
    create_thumbnail(content["cover_text"], content["cover_subtitle"], thumb,
                     bg_query=" ".join(content.get("pexels_keywords", [])[:2]))

    vid_id = upload_video(video, thumb, content["title_shorts"],
                          content["description"], content["tags"], is_shorts=True)
    if vid_id:
        log.info(f"✅ Shorts: https://youtube.com/shorts/{vid_id}")
        alert_ok(f"Shorts опубликован: https://youtube.com/shorts/{vid_id}")
        cleanup_raw_assets(slug)
    else:
        alert_fail("Shorts — заливка", content.get("title_shorts", "")[:60])

    # Тот же вертикальный ролик — в TikTok (пропускается, если TikTok не настроен)
    try:
        tags = content.get("tags", []) or []
        caption = content.get("title_shorts", "")[:150] + " " + " ".join(f"#{t.replace(' ', '')}" for t in tags[:5])
        _publish_tiktok(video, caption.strip())
        _publish_instagram(video, caption.strip())
    except Exception as e:
        log.error(f"TikTok публикация: {e}")

    return vid_id


def publish_brand_shorts(content, slug, publish=True, voice_path=None):
    """Shorts нового формата: содержание рисуется в кадре, кадры меняются в такт голосу.

    Отличие от publish_shorts(): там озвучка ложилась на случайный сток с Pexels.
    Здесь ролик собирается из фирменных кадров (shorts_frames.py), а тайминги берутся
    из посимвольной разметки ElevenLabs — приём, на котором держится арабский канал."""
    if os.getenv("PREVIEW_ONLY", "").strip() in ("1", "true", "yes"):
        publish = False  # предпросмотр в облаке: никакой заливки, что бы ни вызвали
    if content.get("format") == "dialog":
        return _publish_dialog(content, slug, publish)
    scenes = content.get("scenes") or []
    if not scenes:
        log.error("Shorts: сценарий без сцен — нечего показывать в кадре")
        return None

    episode = next_episode_number()
    log.info(f"Выпуск #{episode} — {content.get('rubric', '')} ({len(scenes)} кадров)")

    audio_path = os.path.join(OUTPUT_DIR, f"{slug}_shorts.mp3")
    if voice_path:
        # Своя запись голоса: разметки по словам нет, кадры лягут пропорционально
        # длине реплик (shorts_timing._from_text_length).
        log.info(f"Озвучка — своя запись: {voice_path}")
        audio, alignment = voice_path, None
    else:
        audio, alignment = generate_voice_timed(content["shorts_script"], audio_path)
    if not audio:
        log.error("Shorts: озвучка не удалась")
        alert_fail("Shorts — озвучка (ElevenLabs)", content.get("title_shorts", "")[:60])
        return None
    if not alignment:
        log.warning("Тайминги не пришли — кадры лягут пропорционально длине реплик")

    video = os.path.join(OUTPUT_DIR, f"{slug}_s_shorts.mp4")
    video = make_brand_shorts(scenes, content.get("rubric", ""), episode,
                              audio, video, slug=f"{slug}_s", alignment=alignment,
                              bg_queries=content.get("bg_queries"))
    if not video:
        log.error("Shorts: монтаж не удался")
        alert_fail("Shorts — монтаж видео", content.get("title_shorts", "")[:60])
        return None

    return _finish_shorts(content, slug, video, episode, publish)


def _publish_dialog(content, slug, publish):
    """Ролик-диалог «Нура и Тимур» (dialog_show.py): две озвучки, анимированные кадры."""
    from dialog_show import make_dialog_shorts
    episode = next_episode_number()
    log.info(f"Выпуск #{episode} — {content.get('rubric', '')} "
             f"({len(content.get('lines') or [])} реплик)")
    video = make_dialog_shorts(content, episode, slug)
    if not video:
        log.error("Диалог: озвучка или монтаж не удались")
        alert_fail("Нура и Тимур — сборка ролика", content.get("title_shorts", "")[:60])
        return None
    return _finish_shorts(content, slug, video, episode, publish)


def _finish_shorts(content, slug, video, episode, publish):
    thumb = os.path.join(OUTPUT_DIR, f"{slug}_s_thumb.jpg")
    create_thumbnail(content.get("cover_text", ""), content.get("cover_subtitle", ""), thumb)

    if not publish:
        # Предпросмотр: ролик, обложка и тексты лежат в output/, никуда не уходят.
        meta = os.path.join(OUTPUT_DIR, f"{slug}_preview.json")
        with open(meta, "w", encoding="utf-8") as f:
            json.dump({k: v for k, v in content.items() if not k.startswith("_")},
                      f, ensure_ascii=False, indent=2)
        log.info(f"👀 Предпросмотр готов (не опубликован): {video}, {thumb}, {meta}")
        return video

    vid_id = upload_video(video, thumb, content["title_shorts"],
                          content["description"], content["tags"], is_shorts=True)
    if vid_id:
        log.info(f"✅ Shorts: https://youtube.com/shorts/{vid_id}")
        alert_ok(f"Shorts #{episode} опубликован: https://youtube.com/shorts/{vid_id}")
        cleanup_raw_assets(slug)
    else:
        alert_fail("Shorts — заливка", content.get("title_shorts", "")[:60])

    try:
        tags = content.get("tags") or []
        caption = (content.get("title_shorts", "")[:150] + " " +
                   " ".join(f"#{t.replace(' ', '')}" for t in tags[:5]))
        _publish_tiktok(video, caption.strip())
        _publish_instagram(video, caption.strip())
    except Exception as e:
        log.error(f"TikTok публикация: {e}")

    return vid_id



def _publish_instagram(video, caption):
    """Instagram Reels через Buffer — только если в Buffer подключён Instagram.
    Нет Buffer или Instagram — тихо пропускаем (запасного пути нет)."""
    try:
        if not buffer_poster.enabled():
            return None
        from contact import with_contact
        pid = buffer_poster.post_instagram(video, with_contact(caption))
        if pid:
            log.info(f"✅ Instagram: Buffer опубликует Reels через пару минут (пост {pid})")
        return pid
    except Exception as e:
        log.error(f"Instagram публикация: {e}")
        return None


def _publish_tiktok(video, caption):
    """TikTok: если подключён Buffer (секрет BUFFER_API_KEY) — открытая публикация
    через Buffer; иначе, как раньше, черновик через своё приложение TikTok."""
    from contact import with_contact
    caption = with_contact(caption)
    if buffer_poster.enabled():
        pid = buffer_poster.post_tiktok(video, caption)
        if pid:
            log.info(f"✅ TikTok: Buffer опубликует ролик через пару минут (пост {pid})")
            return pid
        log.error("TikTok через Buffer не вышел — отправляю черновиком")
    pid = upload_to_tiktok(video, caption=caption)
    if pid:
        log.info(f"✅ TikTok: черновик отправлен (publish_id={pid})")
    return pid

def _run_short(label, topic_desc, content, slug):
    """Общий хвост для всех новых рубрик: сгенерировали → опубликовали."""
    if not content:
        log.error(f"{label}: генерация сценария не удалась (часто это квота Gemini)")
        alert_fail(f"{label} — генерация сценария", topic_desc[:60])
        return None
    vid_id = publish_brand_shorts(content, slug)
    if vid_id:
        content["_video_id"] = vid_id  # чтобы соцсети взяли настоящую обложку видео
    return content


def run_prompt_card():
    """«Промпт дня» — готовый промпт в кадре, который зритель сохраняет себе."""
    log.info("=== ПРОМПТ ДНЯ ===")
    topic = get_prompt_topic()
    log.info(f"Задача: {topic['task'][:70]}")
    return _run_short("Промпт дня", topic["task"],
                      process_prompt_card(topic), slugify(topic["task"]))


def run_ai_trick():
    """«ИИ за 20 секунд» — одна фишка инструмента, разложенная на три шага."""
    log.info("=== ИИ ЗА 20 СЕКУНД ===")
    topic = get_trick_topic()
    log.info(f"{topic['tool_name']}: {topic['trick'][:60]}")
    return _run_short("ИИ за 20 секунд", topic["trick"],
                      process_ai_trick(topic),
                      slugify(f"{topic['tool_name']} {topic['trick']}"))


def run_wow_news():
    """«Вау-новость» — одна новость в неделю, поданная через запоминающуюся цифру."""
    log.info("=== ВАУ-НОВОСТЬ ===")
    pool = fetch_latest_news(max_articles=25, persist=False)
    if not pool:
        log.info("Нет новых статей")
        return None
    log.info(f"Кандидатов: {len(pool)} — выбираю самую интересную...")
    article = pool[pick_most_interesting(pool)]
    mark_seen(article["link"])
    log.info(f"Новость: {article['title'][:70]}")

    # RSS даёт только тизер без единого факта — для вау-цифры этого мало, дочитываем статью.
    full_text = fetch_article_text(article["link"])
    if full_text and len(full_text) > len(article.get("summary", "")):
        article = {**article, "summary": full_text}
    else:
        log.warning("Полный текст статьи не получен — работаю с коротким RSS-тизером")

    return _run_short("Вау-новость", article["title"],
                      process_wow_news(article), slugify(article["title"]))


def run_news_promo(publish=True):
    """«ИИ-новости + кейс» — две новости ИИ и между ними живой пример автоматизации
    автора (promo_bank.py). publish=False собирает ролик в output/ и ничего не публикует."""
    log.info("=== ИИ-НОВОСТИ + КЕЙС ===" + ("" if publish else " (предпросмотр)"))
    pool = fetch_latest_news(max_articles=25, persist=False)
    if not pool or len(pool) < 2:
        log.info("Мало свежих новостей для рубрики")
        return None
    # Вставка-кейс звучит естественно только после новости о новой возможности.
    # Взломы, суды, увольнения, скандалы и игры отсекаем до выбора: просьбу «не бери»
    # в промпте нейросеть выполняет не всегда.
    bad = re.compile(
        r"(?<![а-яё])(?:уязвим|взлом|хакер|утечк|закрыт[а-яё]* ключ|суд(?:а|е|ом|ы|ах)?\b|"
        r"иск(?:а|е|ом|и)?\b|уволь|увольн|сокращени[ея] штат|скандал|погиб|смерт|войн|"
        r"видеоигр|игр(?:а|у|ы|е|ой)\b|игров|музык|песн|певиц|певец|трек(?:а|и|ов)?\b|"
        r"обман|жульн|сжульнич|списыв|мошен|диплом)|"
        r"cyberpunk|hdcp|lyria|suno|"
        r"\b(?:hack|breach|vulnerab|exploit|leak|lawsuit|sue[sd]?|layoff|"
        r"fired|scandal|dead|death|war|election|game[s]?|gaming|music|song[s]?|singer|"
        r"cheat\w*|fraud|scam\w*|diploma)\b", re.I)
    # Рубрика про ИИ: в ленты попадают и просто техно-новости (спутники, смартфоны).
    ai = re.compile(
        r"(?<![а-яё])(?:ии(?![а-яё])|нейросет|искусственн[а-яё]* интеллект|чат-?бот|"
        r"ии-агент|языков[а-яё]* модел|генеративн)|\b(?:ai|llm|gpt|chatgpt|openai|"
        r"anthropic|claude|gemini|deepmind|copilot|mistral|deepseek|qwen|llama|grok|"
        r"neural|machine learning)\b", re.I)
    clean = [a for a in pool if not bad.search(a["title"] + " " + a.get("summary", "")[:300])]
    on_topic = [a for a in clean if ai.search(a["title"] + " " + a.get("summary", "")[:300])]
    if len(on_topic) >= 2:
        pool = on_topic
    elif len(clean) >= 2:
        pool = clean
    # Порядок: сначала самая интересная по мнению ИИ, потом остальные свежие.
    first = pick_most_interesting(pool)
    ordered = [pool[first]] + [a for i, a in enumerate(pool) if i != first]
    cands = []
    for a in ordered[:6]:
        txt = fetch_article_text(a["link"]) if "t.me/" not in a["link"] else ""
        cands.append({**a, "summary": txt} if txt and len(txt) > len(a.get("summary", "")) else a)

    fmt = (os.getenv("NEWS_FORMAT") or "dialog").strip().lower()
    content = process_news_dialog(cands) if fmt == "dialog" else process_news_promo(cands)
    if not content:
        log.error("ИИ-новости + кейс: генерация сценария не удалась (часто это квота Gemini)")
        alert_fail("ИИ-новости + кейс — генерация сценария", ordered[0]["title"][:60])
        return None
    slug = slugify("np_" + (content.get("title_shorts") or ordered[0]["title"]))
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    # Скриншот настоящего заголовка — для доверия: «это не я придумала».
    try:
        from headline_shot import shoot_headline
        for i, sc in enumerate(content.get("scenes") or []):
            if sc.get("kind") == "headline" and sc.get("link"):
                sc["shot"] = shoot_headline(sc["link"],
                                            os.path.join(OUTPUT_DIR, f"{slug}_hl{i}.png"),
                                            expect=sc.get("orig_title"))
    except Exception as e:
        log.warning(f"Снимки заголовков: {e}")

    if publish:
        for k in ("_main_link", "_second_link"):
            if content.get(k):
                mark_seen(content[k])
    else:
        # Для своей озвучки: текст, который читать, лежит рядом с роликом.
        with open(os.path.join(OUTPUT_DIR, f"{slug}_ТЕКСТ_ДЛЯ_ОЗВУЧКИ.txt"), "w",
                  encoding="utf-8") as f:
            f.write(content.get("shorts_script", ""))
        with open(os.path.join(OUTPUT_DIR, f"{slug}_content.json"), "w",
                  encoding="utf-8") as f:
            json.dump(content, f, ensure_ascii=False, indent=2)

    if not publish:
        video = publish_brand_shorts(content, slug, publish=False)
        if video and os.getenv("PREVIEW_TO_TELEGRAM", "").strip() == "1":
            from telegram_notify import send_preview_video
            send_preview_video(video, "👀 Предпросмотр, НЕ опубликован\n\n"
                               + content.get("title_shorts", ""))
        return video
    return _run_short("ИИ-новости + кейс", content.get("title_shorts", ""), content, slug)


def build_from_content(content_json, voice_file=None, publish=False):
    """Пересобрать ролик из сохранённого сценария — например, с твоей озвучкой:
    python main.py --news-promo-build output/np_xxx_content.json my_voice/np.m4a"""
    with open(content_json, encoding="utf-8") as f:
        content = json.load(f)
    slug = os.path.basename(content_json).replace("_content.json", "")
    if voice_file and voice_file.rsplit(".", 1)[-1].lower() != "mp3":
        import subprocess
        mp3 = os.path.join(OUTPUT_DIR, f"{slug}_myvoice.mp3")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", voice_file,
                        "-ar", "44100", "-ac", "1", "-b:a", "192k", mp3], check=True)
        voice_file = mp3
    if publish:
        for k in ("_main_link", "_second_link"):
            if content.get(k):
                mark_seen(content[k])
    return publish_brand_shorts(content, slug, publish=publish, voice_path=voice_file)


def run_verdict_short():
    """«Халяль или харам?» — фирменная рубрика, финальный кадр даёт выбор А/Б."""
    log.info("=== ХАЛЯЛЬ ИЛИ ХАРАМ? ===")
    topic = get_verdict_topic()
    log.info(f"Приём: {topic['practice'][:60]}")
    return _run_short("Халяль или харам", topic["practice"],
                      process_verdict_short(topic), slugify(topic["practice"]))


def publish_long(content, slug):
    """
    Длинное видео: твоя озвучка из папки my_voice/ → Veo3 видео → YouTube.
    Агент проверяет папку my_voice/ — если файл есть, монтирует и выгружает.
    """
    audio = generate_voice(content["long_script"], "", is_shorts=False, slug=slug)
    if not audio:
        log.warning(f"⏳ Длинное видео ждёт твою озвучку → положи MP3 в папку my_voice/{slug}.mp3")
        # Сохраняем скрипт чтобы не потерять
        script_path = os.path.join("my_voice", f"{slug}_SCRIPT.txt")
        os.makedirs("my_voice", exist_ok=True)
        with open(script_path, "w", encoding="utf-8") as f:
            f.write(content["long_script"])
        log.info(f"📝 Скрипт сохранён: {script_path}")
        return None

    video = make_video(audio, content["pexels_keywords"], f"{slug}_l",
                       is_shorts=False, script_text=content["long_script"])
    if not video:
        return None

    thumb = os.path.join(OUTPUT_DIR, f"{slug}_l_thumb.jpg")
    create_thumbnail(content["cover_text"], content["cover_subtitle"], thumb,
                     bg_query=" ".join(content.get("pexels_keywords", [])[:2]))

    vid_id = upload_video(video, thumb, content["title_long"],
                          content["description"], content["tags"], is_shorts=False)
    if vid_id:
        log.info(f"✅ Длинное видео: https://youtube.com/watch?v={vid_id}")
        cleanup_raw_assets(slug)
    return vid_id


def run_digest():
    log.info("=== ДАЙДЖЕСТ НОВОСТЕЙ ===")
    # Собираем пул и выбираем самую интересную (не помечаем seen до выбора)
    pool = fetch_latest_news(max_articles=25, persist=False)
    if not pool:
        log.info("Нет новых статей")
        return
    log.info(f"Кандидатов: {len(pool)} — выбираю самую интересную...")
    idx = pick_most_interesting(pool)
    article = pool[idx]
    mark_seen(article["link"])  # помечаем использованной только выбранную
    log.info(f"Новость: {article['title'][:70]}")

    # RSS даёт только тизер в 1-2 предложения без единого факта — этого не хватает,
    # чтобы написать содержательный сценарий. Дочитываем саму статью для выбранной новости
    # (только для неё одной — не тратим время на весь пул из 12 кандидатов).
    full_text = fetch_article_text(article["link"])
    if full_text and len(full_text) > len(article.get("summary", "")):
        log.info(f"Полный текст статьи получен ({len(full_text)} симв.) — используем вместо тизера")
        article = {**article, "summary": full_text}
    else:
        log.warning("Полный текст статьи не получен — работаю с коротким RSS-тизером")

    content = process_digest(article)
    if not content:
        log.error("Дайджест: генерация сценария не удалась (см. лог выше — часто это квота Gemini)")
        alert_fail("Дайджест — генерация сценария (Gemini)", article["title"][:60])
        return None
    slug = slugify(article["title"])

    # Shorts каждый день (новости → ElevenLabs). Длинные идут отдельно из очереди.
    vid_id = publish_shorts(content, slug)
    if vid_id:
        content["_video_id"] = vid_id  # чтобы соцсети взяли настоящую обложку видео
    return content


def run_automation():
    log.info("=== УРОК ПО АВТОМАТИЗАЦИИ ===")
    topic = get_automation_topic()
    log.info(f"Тема: {topic['title']}")
    content = process_automation(topic)
    if not content:
        log.error("Автоматизация: генерация сценария не удалась (см. лог выше — часто это квота Gemini)")
        alert_fail("Автоматизация — генерация сценария (Gemini)", topic["title"][:60])
        return None
    slug = slugify(topic["title"])

    # Shorts — ElevenLabs. Длинные уроки идут из заранее начитанной очереди (run_long_queue).
    vid_id = publish_shorts(content, slug)
    if vid_id:
        content["_video_id"] = vid_id  # чтобы соцсети взяли настоящую обложку видео
    return content


def run_tool_review():
    log.info("=== ОБЗОР ИИ-ИНСТРУМЕНТА ===")
    topic = get_tool_review_topic()
    log.info(f"Инструмент: {topic['tool_name']}")
    content = process_tool_review(topic)
    if not content:
        log.error("Обзор инструмента: генерация сценария не удалась (см. лог выше — часто это квота Gemini)")
        alert_fail("Обзор инструмента — генерация сценария (Gemini)", topic["title"][:60])
        return None
    slug = slugify(topic["title"])

    vid_id = publish_shorts(content, slug)
    if vid_id:
        content["_video_id"] = vid_id  # чтобы соцсети взяли настоящую обложку видео
    return content


from paths import dpath
import shutil
QUEUE_FILE = dpath("long_queue.json")
VOICE_DIR = dpath("my_voice")
SEED_QUEUE = "seed/queue_seed.json"


def _seed_data():
    """На свежем диске (Render) разворачиваем стартовую очередь из seed/ в DATA_DIR."""
    try:
        if not os.path.exists(QUEUE_FILE) and os.path.exists(SEED_QUEUE):
            os.makedirs(os.path.dirname(QUEUE_FILE) or ".", exist_ok=True)
            shutil.copyfile(SEED_QUEUE, QUEUE_FILE)
            log.info("Очередь длинных развёрнута из seed/")
    except Exception as e:
        log.error(f"seed error: {e}")


def _find_recording(slug):
    """Точное совпадение записи озвучки по slug."""
    for ext in ("mp3", "ogg", "wav", "m4a"):
        p = os.path.join(VOICE_DIR, f"{slug}.{ext}")
        if os.path.exists(p):
            return p
    return None


def run_long_queue():
    """
    Публикует заранее начитанные длинные видео из long_queue.json,
    когда наступила дата публикации и есть твоя запись в my_voice/<slug>.<ext>.
    Шортсы по новостям идут отдельно и каждый день.
    """
    if not os.path.exists(QUEUE_FILE):
        return
    try:
        with open(QUEUE_FILE, encoding="utf-8") as f:
            queue = json.load(f)
    except Exception as e:
        log.error(f"Очередь длинных: не читается ({e})")
        return

    today = datetime.now().date().isoformat()
    changed = False

    for item in queue:
        if item.get("published"):
            continue
        if item["publish_date"] > today:
            continue  # ещё рано

        audio = _find_recording(item["slug"])
        # Если локального файла нет, но есть ссылка из Telegram — скачиваем сейчас
        if not audio and item.get("audio_file_id"):
            ext = item.get("audio_ext", "oga")
            dest = os.path.join(VOICE_DIR, f"{item['slug']}.{ext}")
            try:
                from telegram_intake import download_by_file_id
                if download_by_file_id(item["audio_file_id"], dest):
                    audio = dest
                    log.info(f"Озвучка скачана из Telegram: {item['slug']}")
            except Exception as e:
                log.error(f"Не удалось скачать озвучку из Telegram: {e}")
        if not audio:
            log.warning(f"⏳ Длинное «{item['topic'][:45]}» к публикации ({item['publish_date']}), "
                        f"но озвучки ещё нет — жду (пришли аудио боту).")
            continue

        c = item["content"]
        log.info(f"🎬 Публикую длинное из очереди: {item['topic'][:50]}")
        video = make_video(audio, c["pexels_keywords"], f"{item['slug']}_l",
                           is_shorts=False, script_text=c["long_script"])
        if not video:
            log.error("Длинное: монтаж не удался — повторю в следующий цикл.")
            continue

        thumb = os.path.join(OUTPUT_DIR, f"{item['slug']}_l_thumb.jpg")
        create_thumbnail(c["cover_text"], c["cover_subtitle"], thumb,
                         bg_query=" ".join(c.get("pexels_keywords", [])[:2]))

        vid_id = upload_video(video, thumb, c["title_long"],
                              c["description"], c["tags"], is_shorts=False)
        if vid_id:
            item["published"] = True
            item["video_id"] = vid_id
            changed = True
            log.info(f"✅ Длинное: https://youtube.com/watch?v={vid_id}")
            alert_ok(f"Длинное опубликовано: {item['topic'][:40]}\nhttps://youtube.com/watch?v={vid_id}")
            cleanup_raw_assets(item["slug"])
        else:
            log.error("Длинное: заливка не удалась — повторю в следующий цикл.")
            alert_fail("Длинное — заливка", item["topic"][:60])

    if changed:
        with open(QUEUE_FILE, "w", encoding="utf-8") as f:
            json.dump(queue, f, ensure_ascii=False, indent=2)


def run_agent():
    _seed_data()
    info = get_schedule_info()
    log.info("=" * 55)
    log.info(f"{datetime.now().strftime('%Y-%m-%d %H:%M')} | {info['day']} | {info['label']}")

    todays_content = None
    try:
        # Shorts — каждый день, рубрика по расписанию. Старые типы (digest/tool_review/
        # automation) оставлены в диспетчере: они больше не в расписании, но если
        # понадобится вернуть формат, достаточно поправить SCHEDULE.
        content_type = get_today_content_type()
        runners = {
            "prompt_card": run_prompt_card,
            "ai_trick": run_ai_trick,
            "wow_news": run_wow_news,
            "news_promo": run_news_promo,
            "halal_verdict": run_verdict_short,
            "digest": run_digest,
            "tool_review": run_tool_review,
            "automation": run_automation,
        }
        todays_content = runners.get(content_type, run_prompt_card)()

        # Длинные — из заранее начитанной очереди (по расписанию, 2/нед)
        run_long_queue()
    except Exception as e:
        log.exception("Критический сбой цикла")
        alert_fail("Цикл агента", str(e)[:200])

    # Текстовый пост — раз в день, на реальном факте сегодняшнего видео, с настоящей обложкой
    # видео как картинкой (если контента нет — сработает резервная тема внутри generate_social_post).
    # Генерация — ОДНА на обе площадки (не тратим второй вызов ИИ и не расходимся в смысле),
    # а публикация в Threads и Instagram друг от друга не зависит: выключен/не настроен один —
    # второй всё равно получит готовый пост.
    social_text = social_image = None
    try:
        social_text, social_image = generate_social_post(todays_content)
    except Exception as e:
        log.error(f"Генерация соц-поста: {e}")

    if social_text:
        try:
            threads_post_once(text=social_text, image_url=social_image)
        except Exception as e:
            log.error(f"Threads пост: {e}")
        try:
            instagram_post_once(text=social_text, image_url=social_image)
        except Exception as e:
            log.error(f"Instagram пост: {e}")

    # Разбор в Telegram-канал — сердце воронки (каждый Shorts зовёт «полный разбор в
    # Telegram»). Постится, только если задан секрет TELEGRAM_CHANNEL_ID.
    try:
        from telegram_channel_poster import post_once as tg_channel_post_once, post_poll as tg_channel_post_poll
        tg_channel_post_once(content=todays_content,
                             video_id=(todays_content or {}).get("_video_id"))
        # Опрос недели — вовлечение без камеры и без озвучки, по пятницам.
        if datetime.now().weekday() == 4:
            tg_channel_post_poll(content=todays_content)
    except Exception as e:
        log.error(f"Telegram-канал пост: {e}")

    log.info("Цикл завершён.")


def start_scheduler():
    log.info("🕌 Халяль Интеллидженс агент запущен")
    log.info("Пн Ср Пт — Нура и Тимур | Вт Чт — ИИ за 20 секунд | Сб — Халяль или харам? | Вс — Вау-новость")
    log.info("Shorts → ElevenLabs | Длинные → твоя озвучка из my_voice/")

    _seed_data()  # развернуть очередь на свежем диске (Render) до старта приёма

    # Telegram-приём озвучек (/next → текст, аудио → сохранение) фоновым потоком
    if os.getenv("TELEGRAM_BOT_TOKEN"):
        import threading
        from telegram_intake import poll_loop
        threading.Thread(target=poll_loop, daemon=True).start()
        log.info("📩 Telegram-интейк озвучек включён")

    run_agent()
    schedule.every().day.at("04:00").do(run_agent)  # 09:00 Алматы = 04:00 UTC

    while True:
        schedule.run_pending()
        time.sleep(60)


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        if sys.argv[1] == "--once":
            _seed_data()
            # Разовый опрос Telegram — забрать присланные озвучки (для GitHub Actions)
            try:
                from telegram_intake import poll_once
                poll_once()
            except Exception as e:
                log.error(f"tg poll_once: {e}")
            run_agent()
        elif sys.argv[1] == "--digest":
            run_digest()
        elif sys.argv[1] == "--automation":
            run_automation()
        elif sys.argv[1] == "--tool-review":
            run_tool_review()
        elif sys.argv[1] == "--verdict":
            run_verdict_short()
        elif sys.argv[1] == "--prompt":
            run_prompt_card()
        elif sys.argv[1] == "--trick":
            run_ai_trick()
        elif sys.argv[1] == "--wow-news":
            run_wow_news()
        elif sys.argv[1] == "--news-promo":
            run_news_promo()
        elif sys.argv[1] == "--news-promo-dry":
            # собрать ролик в output/, ничего не публикуя
            run_news_promo(publish=False)
        elif sys.argv[1] == "--news-promo-build":
            # пересобрать из сохранённого сценария, по желанию со своей озвучкой
            build_from_content(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
        elif sys.argv[1] == "--check-voice":
            # Проверяет папку my_voice и монтирует если есть файлы
            import glob
            files = glob.glob("my_voice/*.mp3") + glob.glob("my_voice/*.ogg")
            if files:
                log.info(f"Найдено {len(files)} файлов озвучки. Монтируем...")
                run_agent()
            else:
                log.info("Папка my_voice/ пуста. Положи туда MP3 файл.")
    else:
        start_scheduler()
