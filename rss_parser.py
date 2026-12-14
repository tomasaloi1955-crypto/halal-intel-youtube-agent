import feedparser
import html
import json
import os
import random
import re
import requests
from datetime import datetime, timedelta

# ИСТОЧНИКИ. Раньше были только TechCrunch/VentureBeat/MIT/Verge — там в основном
# раунды инвестиций и корпоративные сделки, скучно для широкой аудитории. Теперь —
# «вирусные» ИИ-новости: что обсуждают в TikTok/X, новые фишки ChatGPT/Claude/Gemini,
# скандалы, открытия, запреты ИИ на платформах, Китай vs США.
RSS_FEEDS = [
    # Русскоязычные техно-СМИ — пишут ровно такие «народные» ИИ-новости
    "https://3dnews.ru/news/rss/",
    "https://www.ixbt.com/export/news.rss",
    "https://habr.com/ru/rss/hub/artificial_intelligence/",
    "https://kod.ru/rss/",
    "https://vc.ru/rss/all",                                # бизнес и кейсы автоматизации
    # Англоязычные первоисточники: релизы из первых рук
    "https://openai.com/news/rss.xml",
    "https://deepmind.google/blog/rss.xml",
    "https://huggingface.co/blog/feed.xml",
    # Англоязычные СМИ и подборки: вирусное и обсуждаемое
    "https://techcrunch.com/category/artificial-intelligence/feed/",
    "https://www.marktechpost.com/feed/",
    "https://www.therundown.ai/feed",
    "https://hnrss.org/best?q=AI+OR+LLM+OR+Claude+OR+ChatGPT+OR+OpenAI",  # что обсуждают айтишники
    "https://www.reddit.com/r/singularity/top/.rss?t=day",  # топ дня про ИИ
    "https://www.reddit.com/r/ChatGPT/top/.rss?t=day",
    "https://www.theverge.com/ai-artificial-intelligence/rss/index.xml",
    # Убрано 14.12.2026: the-decoder.com запрещает роботам читать ленту.
]

# Публичные Telegram-каналы с ИИ-новостями (читаем веб-превью t.me/s/<канал>, бот не нужен).
# Переопределяется секретом NEWS_TG_CHANNELS="канал1,канал2" (юзернеймы без @).
DEFAULT_TG_CHANNELS = ["denissexy", "data_secrets", "ai_newz", "seeallochnaya"]

PER_SOURCE_CAP = 5  # чтобы один источник не забивал весь пул

_AI_RE = re.compile(
    r"\b(ai|a\.i\.|gpt|llm|chatgpt|openai|anthropic|claude|gemini|grok|deepseek|qwen|kimi|"
    r"mistral|copilot|midjourney|sora|veo|suno|neural|chatbot|robot|humanoid|agi)\b"
    r"|(?<![а-яё])ии(?![а-яё])|нейросет|нейронк|искусственн|чат-?бот|робот",
    re.IGNORECASE,
)

from paths import dpath
SEEN_FILE = dpath("seen_articles.json")


def load_seen():
    if os.path.exists(SEEN_FILE):
        with open(SEEN_FILE) as f:
            return set(json.load(f))
    return set()


def save_seen(seen):
    with open(SEEN_FILE, "w") as f:
        json.dump(list(seen), f)


def mark_seen(link):
    """Помечает одну статью как использованную (вызывается после выбора лучшей из пула)."""
    seen = load_seen()
    seen.add(link)
    save_seen(seen)


def fetch_article_text(url, timeout=15, max_chars=6000):
    """Скачивает страницу статьи и вытаскивает основной текст.
    RSS-лента даёт только короткий тизер (1-2 предложения без единого факта) — этого
    физически не хватает, чтобы написать содержательный сценарий или пост. Здесь мы читаем
    саму статью, чтобы у ИИ-редактора были реальные детали, цифры и контекст.
    Возвращает None при любой ошибке — вызывающий код должен упасть обратно на короткий тизер,
    а не остановить публикацию."""
    try:
        r = requests.get(url, timeout=timeout, headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                          "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
        })
        r.raise_for_status()
    except requests.RequestException as e:
        print(f"[RSS] Не удалось скачать статью {url}: {e}")
        return None

    try:
        from bs4 import BeautifulSoup
    except ImportError:
        print("[RSS] beautifulsoup4 не установлен — полный текст статьи недоступен.")
        return None

    try:
        soup = BeautifulSoup(r.text, "html.parser")
        for tag in soup(["script", "style", "nav", "header", "footer", "aside", "form", "figure"]):
            tag.decompose()
        scope = soup.find("article") or soup
        # Короткие фрагменты (подписи к картинкам, меню, кнопки "подписаться") отсеиваем по длине —
        # у нормального абзаца статьи почти всегда больше 40 символов.
        paragraphs = [p.get_text(" ", strip=True) for p in scope.find_all("p")]
        text = "\n".join(p for p in paragraphs if len(p) > 40)
        return text[:max_chars] if text else None
    except Exception as e:
        print(f"[RSS] Не удалось разобрать статью {url}: {e}")
        return None


def _is_ai(text):
    return bool(_AI_RE.search(text or ""))


# Темы, которые канал не берёт ни в каком виде: банки и кредиты, алкоголь, азарт и
# ставки, страхование, форекс и крипто-спекуляции. Ищем по ЦЕЛЫМ словам: простое
# «содержит подстроку» отсеяло бы «publish» из-за «pub» и «барьер» из-за «бар».
_HARAM_NEWS_RE = re.compile(
    r"\b(banks?|banking|loans?|mortgages?|casinos?|gambling|betting|sportsbooks?|"
    r"poker|lottery|alcohol|beer|wine|whisky|vodka|pork|tobacco|cigarettes?|"
    r"insurance|insurers?|forex|crypto\w*|bitcoin|ethereum|memecoins?)\b"
    r"|банк(?!ет)|(?<![а-яё])(кредит|ипотек|займ|микрозайм|казино|азарт|став(?:к|ок)[а-яё]* на спорт|"
    r"букмекер|лотере|алкогол|пиво|пива|пивн|вин[оау](?![а-яё])|водк|свинин|табак|сигарет|"
    r"страхов|форекс|крипт|биткоин)",
    re.IGNORECASE,
)


def is_haram_news(text):
    return bool(_HARAM_NEWS_RE.search(text or ""))


def _clean(text):
    text = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def _fetch_rss(url, seen, cutoff):
    out = []
    feed = feedparser.parse(url, agent="Mozilla/5.0 (compatible; HalalIntelBot/1.0)")
    for entry in feed.entries:
        link = entry.get("link")
        if not link or link in seen:
            continue
        published = entry.get("published_parsed") or entry.get("updated_parsed")
        if published and datetime(*published[:6]) < cutoff:
            continue
        title = _clean(entry.get("title", ""))
        summary = _clean(entry.get("summary", entry.get("description", "")))
        if not _is_ai(title + " " + summary):
            continue
        if is_haram_news(title + " " + summary):
            continue
        out.append({"title": title, "summary": summary[:1500], "link": link,
                    "source": feed.feed.get("title", url)})
        if len(out) >= PER_SOURCE_CAP:
            break
    return out


def _fetch_tg_channel(channel, seen, cutoff):
    """Читает последние посты публичного канала с t.me/s/<канал>. Заголовок — первая
    строка поста. Если в посте есть внешняя ссылка — она становится link (по ней потом
    дочитаем полную статью), иначе ссылка на сам пост."""
    try:
        from bs4 import BeautifulSoup
        r = requests.get(f"https://t.me/s/{channel}", timeout=20,
                         headers={"User-Agent": "Mozilla/5.0"})
        r.raise_for_status()
    except Exception as e:
        print(f"[TG-НОВОСТИ] {channel}: не удалось прочитать ({e})")
        return []
    soup = BeautifulSoup(r.text, "html.parser")
    out = []
    for msg in reversed(soup.select(".tgme_widget_message")):  # новые сначала
        post_id = msg.get("data-post")
        body = msg.select_one(".tgme_widget_message_text")
        if not post_id or not body:
            continue
        t = msg.select_one("time[datetime]")
        if t:
            try:
                dt = datetime.fromisoformat(t["datetime"]).replace(tzinfo=None)
                if dt < cutoff:
                    continue
            except ValueError:
                pass
        for br in body.find_all("br"):
            br.replace_with("\n")
        text = body.get_text().strip()
        if len(text) < 120 or not _is_ai(text):
            continue  # короткие репосты/реклама/мемы без текста
        if re.search(r"#?(реклама|промо|erid)", text, re.IGNORECASE):
            continue
        if is_haram_news(text):
            continue
        post_link = f"https://t.me/{post_id}"
        ext = [a["href"] for a in body.find_all("a", href=True)
               if a["href"].startswith("http") and "t.me/" not in a["href"]]
        link = ext[0] if ext else post_link
        if link in seen or post_link in seen:
            continue
        title = text.split("\n", 1)[0][:140]
        out.append({"title": title, "summary": text[:1500], "link": link,
                    "source": f"Telegram @{channel}"})
        if len(out) >= PER_SOURCE_CAP:
            break
    return out


_URL_DATE_RE = re.compile(r"/(20\d\d)/(\d{1,2})(?:/(\d{1,2}))?/")


def _stale_by_url(link, max_days=10):
    """Свежий пост в канале или на HN может ссылаться на статью полугодовой давности.
    Многие сайты пишут дату в адресе (/2026/05/04/) — по ней и отсекаем."""
    m = _URL_DATE_RE.search(link or "")
    if not m:
        return False
    try:
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3) or 28)
        return datetime(y, mo, d) < datetime.now() - timedelta(days=max_days)
    except ValueError:
        return False


def fetch_latest_news(max_articles=3, persist=True):
    """
    Собирает свежие ИИ-новости из RSS и Telegram-каналов — понемногу из каждого
    источника и вперемешку, чтобы в пул попадали разные площадки.
    При persist=False (режим пула для выбора лучшей) статьи НЕ помечаются
    использованными — это делает вызывающий код через mark_seen() только для реально
    выбранной новости, чтобы не «сжигать» остальные.
    """
    seen = load_seen()
    cutoff = datetime.now() - timedelta(hours=48)

    per_source = []
    for url in RSS_FEEDS:
        try:
            items = _fetch_rss(url, seen, cutoff)
        except Exception as e:
            print(f"[RSS] Error parsing {url}: {e}")
            items = []
        if items:
            per_source.append(items)

    channels = [c.strip().lstrip("@") for c in
                os.getenv("NEWS_TG_CHANNELS", ",".join(DEFAULT_TG_CHANNELS)).split(",") if c.strip()]
    for ch in channels:
        items = _fetch_tg_channel(ch, seen, cutoff)
        if items:
            per_source.append(items)

    # По одной новости из каждого источника по кругу — так пул разнообразный.
    random.shuffle(per_source)
    articles, titles = [], set()
    while per_source and len(articles) < max_articles:
        for items in list(per_source):
            if not items:
                per_source.remove(items)
                continue
            a = items.pop(0)
            key = re.sub(r"\W+", "", a["title"].lower())[:60]
            if a["link"] in seen or key in titles or _stale_by_url(a["link"]):
                continue
            titles.add(key)
            seen.add(a["link"])
            articles.append(a)
            if len(articles) >= max_articles:
                break

    print(f"[НОВОСТИ] Собрано кандидатов: {len(articles)}")
    if persist:
        save_seen(seen)
    return articles


if __name__ == "__main__":
    news = fetch_latest_news()
    for n in news:
        print(f"\n=== {n['title']} ===\n{n['summary'][:200]}...")
