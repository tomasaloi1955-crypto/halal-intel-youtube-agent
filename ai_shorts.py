# ai_shorts.py — сценарии Shorts нового формата: короткие, с содержанием В КАДРЕ.
#
# Отличие от ai_processor.py: там нейросеть писала сплошной текст на 140-180 слов
# (55-75 секунд), а картинку подбирал сток. Досмотр до конца — главный сигнал для
# ленты Shorts — на такой длине не вытянуть, а сток ничего зрителю не даёт.
#
# Здесь нейросеть заполняет СТРУКТУРУ конкретной рубрики (крючок, боль, сам промпт,
# три шага, результат), а Python собирает из неё и сцены для кадров, и текст озвучки.
# Просить у модели готовый массив сцен было бы хрупко — она путает поля и ломает
# монтаж; список полей с фиксированными именами она заполняет надёжно.
import json

from ai_processor import (SYSTEM_BASE, NICHE_HASHTAGS, NICHE_TAGS_JSON,
                          BRAND_HANDLE, CHANNEL_LINK, _call_gemini, _hook_block)

# Замер на живой озвучке: ElevenLabs читает по-русски ~2,2 слова в секунду, то есть
# 60 слов ≈ 27 секунд. Раньше в сценарий закладывалось 140-180 слов (55-75 секунд) —
# на такой длине Shorts не досматривают, а досмотр и есть главный сигнал для ленты.
LENGTH_RULE = """ДЛИНА: весь ролик — 25-30 секунд, это 55-68 слов ВСЕГО на все реплики
вместе. Каждая реплика короткая, разговорная, на «ты». Не пересказывай — говори только
то, чего нет на экране: экран показывает суть, голос её объясняет."""

SCREEN_RULE = """ТЕКСТ НА ЭКРАН пиши отдельно от реплики и КОРОТКО (не больше 8 слов):
это надпись, а не предложение. Голос и надпись не должны дословно совпадать."""


def _shorts_script(scenes):
    """Текст озвучки — это просто реплики сцен подряд. Отдельного скрипта нет:
    иначе голос и картинка разъезжаются."""
    return " ".join((s.get("say") or "").strip() for s in scenes if s.get("say"))


def _pack(scenes, c, rubric):
    """Приводит ответ нейросети к контракту, который ждут main.py и соцсети."""
    script = _shorts_script(scenes)
    return {
        "rubric": rubric,
        "scenes": scenes,
        "shorts_script": script,
        "bg_queries": ["3 англ. запроса для ФОНОВЫХ фото — предметы и обстановка по теме выпуска, БЕЗ людей и лиц: рабочий стол с ноутбуком, экран, техника, абстракция. Первым ставь кадр с компьютером/экраном"],
  "title_shorts": c.get("title_shorts", "")[:100],
        "cover_text": c.get("cover_text", ""),
        "cover_subtitle": c.get("cover_subtitle", ""),
        "tags": c.get("tags") or [],
        "description": c.get("description", ""),
        "bg_queries": c.get("bg_queries") or [],
    }


# ── рубрика «Промпт дня» ─────────────────────────────────────────────────────
# Прямой аналог «арабского слова дня»: зритель уносит с собой одну готовую вещь.
# Кадр с промптом — то, ради чего ставят на паузу и сохраняют ролик, а сохранение
# для ленты Shorts весит больше, чем просмотр.

PROMPT_CARD_RUBRIC = "Промпт дня"


def process_prompt_card(topic):
    task = topic.get("task", "")
    who = topic.get("who", "предприниматель")
    prompt = f"""{SYSTEM_BASE}
{_hook_block()}
Рубрика «Промпт дня»: один готовый промпт, который зритель копирует и применяет
сегодня же. Задача выпуска: {task}
Для кого: {who}

{LENGTH_RULE}
{SCREEN_RULE}

ГЛАВНОЕ ТРЕБОВАНИЕ: поле prompt_text — это САМ ПРОМПТ, который можно скопировать
дословно и вставить в ChatGPT. Он должен быть рабочим и конкретным: роль, задача,
ограничения, и плейсхолдер в квадратных скобках для данных зрителя. 30-45 слов.
Не описание промпта, не «попроси нейросеть» — именно текст промпта.

Верни ТОЛЬКО валидный JSON:
{{
  "hook_say": "первая фраза, 10-14 слов — конкретика, которая останавливает пролистывание",
  "hook_text": "та же мысль на экран, до 7 слов",
  "pain_say": "8-12 слов: на что предприниматель тратит время сейчас",
  "pain_text": "на экран, до 6 слов",
  "prompt_say": "18-26 слов: короткая подводка И зачитанное вслух начало самого промпта — пока ты его читаешь, зритель успевает переписать карточку с экрана",
  "prompt_text": "САМ ПРОМПТ ДОСЛОВНО, 30-45 слов, с плейсхолдером в [квадратных скобках]",
  "prompt_app": "в каком инструменте его вставлять: ChatGPT, Claude или Gemini",
  "steps_say": "8-12 слов: как применить",
  "steps": ["шаг 1, до 5 слов", "шаг 2, до 5 слов", "шаг 3, до 5 слов"],
  "result_say": "8-12 слов: что зритель получит, с конкретикой",
  "result_number": "короткая величина результата, напр. '−6 часов' или 'за 40 секунд'",
  "result_text": "расшифровка числа, до 8 слов",
  "cta_say": "финальная реплика: короткий вывод по совести + ОДИН конкретный вопрос зрителю",
  "cta_text": "на экран, до 6 слов",
  "bg_queries": ["3 англ. запроса для ФОНОВЫХ фото — предметы и обстановка по теме выпуска, БЕЗ людей и лиц: рабочий стол с ноутбуком, экран, техника, абстракция. Первым ставь кадр с компьютером/экраном"],
  "title_shorts": "заголовок до 60 символов, без стоп-слов и капслока",
  "cover_text": "3-5 слов для обложки",
  "cover_subtitle": "подзаголовок 4-6 слов",
  "tags": {NICHE_TAGS_JSON},
  "description": "описание 120-160 слов. ПЕРВАЯ строка — ❓ и тот же вопрос, что в cta_say. Затем ПОЛНЫЙ текст промпта отдельным блоком (его ищут в описании) и разбор. В конце: 'Полный разбор — в Telegram → {CHANNEL_LINK}. Внедрение ИИ под ключ — {BRAND_HANDLE}.' и хэштеги: {NICHE_HASHTAGS}"
}}"""
    c = _call_gemini(prompt)
    if not isinstance(c, dict) or not c.get("prompt_text"):
        return None

    steps = (c.get("steps") or [])[:3]
    scenes = [
        {"kind": "hook", "say": c.get("hook_say", ""), "text": c.get("hook_text", "")},
        {"kind": "text", "say": c.get("pain_say", ""), "text": c.get("pain_text", ""),
         "label": "Сейчас это делается так"},
        {"kind": "prompt", "say": c.get("prompt_say", ""), "text": c["prompt_text"],
         "app": (c.get("prompt_app") or "ChatGPT")[:18]},
        {"kind": "steps", "say": c.get("steps_say", ""), "steps": steps, "active": 1},
        {"kind": "number", "say": c.get("result_say", ""),
         "number": c.get("result_number", ""), "text": c.get("result_text", ""),
         "label": "Что это даёт"},
        {"kind": "cta", "say": c.get("cta_say", ""), "text": c.get("cta_text", "")},
    ]
    return _pack(scenes, c, PROMPT_CARD_RUBRIC)


# ── рубрика «ИИ за 20 секунд» ────────────────────────────────────────────────
# Одна конкретная фишка инструмента, разложенная на три шага. Шаги подсвечиваются
# по очереди ровно в такт голосу — это и создаёт ощущение движения без стока.

TRICK_RUBRIC = "ИИ за 20 секунд"


def process_ai_trick(topic):
    tool = topic.get("tool_name", "")
    trick = topic.get("trick", "")
    prompt = f"""{SYSTEM_BASE}
{_hook_block()}
Рубрика «ИИ за 20 секунд»: одна малоизвестная фишка инструмента, которую зритель
повторит сразу после ролика.
Инструмент: {tool}
Фишка: {trick}

{LENGTH_RULE}
{SCREEN_RULE}

Шаги должны быть ДЕЙСТВИЯМИ, которые реально выполняются в интерфейсе («открой…»,
«нажми…», «вставь…»), а не общими словами. Если фишка платная или есть подвох —
честно скажи об этом в cta_say, не продавай зрителю иллюзию.

Верни ТОЛЬКО валидный JSON:
{{
  "hook_say": "первая фраза, 10-14 слов — конкретный факт про инструмент, не вопрос",
  "hook_text": "на экран, до 7 слов",
  "what_say": "8-12 слов: что именно умеет эта фишка",
  "what_text": "на экран, до 6 слов",
  "steps": ["шаг 1, до 5 слов", "шаг 2, до 5 слов", "шаг 3, до 5 слов"],
  "step_says": ["реплика к шагу 1, 6-10 слов", "реплика к шагу 2, 6-10 слов", "реплика к шагу 3, 6-10 слов"],
  "result_say": "8-12 слов: что получится в итоге",
  "result_number": "короткая величина, напр. 'за 15 секунд'",
  "result_text": "расшифровка, до 8 слов",
  "cta_say": "вывод по совести + ОДИН конкретный вопрос зрителю",
  "cta_text": "на экран, до 6 слов",
  "bg_queries": ["3 англ. запроса для ФОНОВЫХ фото — предметы и обстановка по теме выпуска, БЕЗ людей и лиц: рабочий стол с ноутбуком, экран, техника, абстракция. Первым ставь кадр с компьютером/экраном"],
  "title_shorts": "заголовок до 60 символов",
  "cover_text": "3-5 слов",
  "cover_subtitle": "4-6 слов",
  "tags": {NICHE_TAGS_JSON},
  "description": "описание 120-160 слов. ПЕРВАЯ строка — ❓ и тот же вопрос. Затем шаги списком. В конце: 'Полный разбор — в Telegram → {CHANNEL_LINK}. Внедрение ИИ под ключ — {BRAND_HANDLE}.' и хэштеги: {NICHE_HASHTAGS}"
}}"""
    c = _call_gemini(prompt)
    if not isinstance(c, dict) or not c.get("steps"):
        return None

    steps = (c.get("steps") or [])[:3]
    says = (c.get("step_says") or [])[:3]
    scenes = [
        {"kind": "hook", "say": c.get("hook_say", ""), "text": c.get("hook_text", "")},
        {"kind": "text", "say": c.get("what_say", ""), "text": c.get("what_text", ""),
         "label": tool[:28]},
    ]
    # Один и тот же список шагов, но подсвечивается очередной — глаз ведут по кадру.
    for i in range(len(steps)):
        scenes.append({"kind": "steps", "say": says[i] if i < len(says) else "",
                       "steps": steps, "active": i, "label": "По шагам"})
    scenes += [
        {"kind": "number", "say": c.get("result_say", ""),
         "number": c.get("result_number", ""), "text": c.get("result_text", ""),
         "label": "Результат"},
        {"kind": "cta", "say": c.get("cta_say", ""), "text": c.get("cta_text", "")},
    ]
    return _pack(scenes, c, TRICK_RUBRIC)


# ── рубрика «Вау-новость» ────────────────────────────────────────────────────
# Новость осталась, но раз в неделю и в другом виде: не пересказ, а одна цифра,
# которую невозможно забыть, плюс честный ответ «а мне-то что с этого».

NEWS_RUBRIC = "Вау-новость"


def process_wow_news(article):
    prompt = f"""{SYSTEM_BASE}
{_hook_block()}
Рубрика «Вау-новость»: одна свежая новость про ИИ, поданная так, чтобы зритель
запомнил ЦИФРУ и понял, что это меняет лично для него.

{LENGTH_RULE}
{SCREEN_RULE}

Поле wow_number — самое главное: это одно короткое число или величина из новости
(«$1,7 млрд», «в 40 раз», «за 3 секунды»). Не выдумывай цифру: если её в новости
нет, возьми самый конкретный факт и выражай его величиной честно.

Верни ТОЛЬКО валидный JSON:
{{
  "hook_say": "первая фраза, 10-14 слов — сам факт, без раскачки и без вопроса",
  "hook_text": "на экран, до 7 слов",
  "wow_number": "одна короткая величина из новости",
  "wow_text": "что это за число, до 8 слов",
  "what_say": "10-14 слов: что именно произошло, простыми словами",
  "what_text": "на экран, до 6 слов",
  "me_say": "10-14 слов: что это меняет для предпринимателя уже сейчас",
  "me_text": "на экран, до 6 слов",
  "conscience_say": "8-12 слов: честная оценка — кому это реально полезно и нет ли здесь обмана клиента",
  "conscience_text": "на экран, до 6 слов",
  "cta_say": "ОДИН конкретный вопрос зрителю по теме новости",
  "cta_text": "на экран, до 6 слов",
  "bg_queries": ["3 англ. запроса для ФОНОВЫХ фото — предметы и обстановка по теме выпуска, БЕЗ людей и лиц: рабочий стол с ноутбуком, экран, техника, абстракция. Первым ставь кадр с компьютером/экраном"],
  "title_shorts": "заголовок до 60 символов, без стоп-слов и капслока",
  "cover_text": "3-5 слов",
  "cover_subtitle": "4-6 слов",
  "tags": {NICHE_TAGS_JSON},
  "description": "описание 120-160 слов. ПЕРВАЯ строка — ❓ и тот же вопрос. В конце: 'Полный разбор — в Telegram → {CHANNEL_LINK}. Внедрение ИИ под ключ — {BRAND_HANDLE}.' и хэштеги: {NICHE_HASHTAGS}"
}}

Новость: {article['title']}
{article.get('summary', '')[:4000]}"""
    c = _call_gemini(prompt)
    if not isinstance(c, dict) or not c.get("hook_say"):
        return None

    scenes = [
        {"kind": "hook", "say": c.get("hook_say", ""), "text": c.get("hook_text", "")},
        {"kind": "number", "say": c.get("what_say", ""),
         "number": c.get("wow_number", ""), "text": c.get("wow_text", ""),
         "label": "Цифра дня"},
        {"kind": "text", "say": c.get("me_say", ""), "text": c.get("me_text", ""),
         "label": "Что это меняет для тебя"},
        {"kind": "text", "say": c.get("conscience_say", ""),
         "text": c.get("conscience_text", ""), "label": "По совести"},
        {"kind": "cta", "say": c.get("cta_say", ""), "text": c.get("cta_text", "")},
    ]
    return _pack(scenes, c, NEWS_RUBRIC)


# ── рубрика «Халяль или харам?» ──────────────────────────────────────────────
# Единственный формат, который не повторит ни один из тысячи одинаковых AI-каналов.
# Финальный кадр — выбор А/Б: ответить одной буквой легко, поэтому комментарии
# пишут те, кто обычно молчит.

VERDICT_RUBRIC = "Халяль или харам?"


def process_verdict_short(topic):
    practice = topic.get("practice", "")
    prompt = f"""{SYSTEM_BASE}
{_hook_block()}
Фирменная рубрика «Халяль или харам?»: честный разбор спорного приёма применения ИИ.
Приём: {practice}

{LENGTH_RULE}
{SCREEN_RULE}

Вердикт не должен быть трусливым, но и не выдавай себя за муфтия: формулировка —
«халяль, если…» / «харам, если…», с опорой на понятные критерии (честность к
клиенту, отсутствие обмана и скрытого вреда). Поле verdict — РОВНО одно из:
"Халяль", "Харам", "Зависит".

В options дай два РАЗНЫХ живых мнения, за каждым из которых стоит своя правда —
иначе выбирать нечего и комментариев не будет.

Верни ТОЛЬКО валидный JSON:
{{
  "hook_say": "первая фраза, 10-14 слов — конкретная сцена, где этот приём применяют",
  "hook_text": "на экран, до 7 слов",
  "how_say": "10-14 слов: как это работает на практике",
  "how_text": "на экран, до 6 слов",
  "verdict": "Халяль | Харам | Зависит",
  "verdict_say": "10-14 слов: вердикт и главный критерий, по которому он вынесен",
  "verdict_text": "условие вердикта одной строкой, до 10 слов",
  "choice_say": "8-12 слов: предложи выбрать А или Б в комментариях",
  "options": ["мнение А, до 8 слов", "мнение Б, до 8 слов"],
  "cta_say": "короткая финальная реплика",
  "cta_text": "на экран, до 6 слов",
  "bg_queries": ["3 англ. запроса для ФОНОВЫХ фото — предметы и обстановка по теме выпуска, БЕЗ людей и лиц: рабочий стол с ноутбуком, экран, техника, абстракция. Первым ставь кадр с компьютером/экраном"],
  "title_shorts": "заголовок до 60 символов, можно с вопросом",
  "cover_text": "3-5 слов",
  "cover_subtitle": "4-6 слов",
  "tags": {NICHE_TAGS_JSON},
  "description": "описание 120-160 слов. ПЕРВАЯ строка — ❓ и вопрос «А или Б?» с расшифровкой вариантов. В конце: 'Полный разбор — в Telegram → {CHANNEL_LINK}. Внедрение ИИ под ключ — {BRAND_HANDLE}.' и хэштеги: {NICHE_HASHTAGS}"
}}"""
    c = _call_gemini(prompt)
    if not isinstance(c, dict) or not c.get("verdict"):
        return None

    scenes = [
        {"kind": "hook", "say": c.get("hook_say", ""), "text": c.get("hook_text", "")},
        {"kind": "text", "say": c.get("how_say", ""), "text": c.get("how_text", ""),
         "label": "Как это работает"},
        {"kind": "verdict", "say": c.get("verdict_say", ""),
         "verdict": c.get("verdict", ""), "text": c.get("verdict_text", "")},
        {"kind": "choice", "say": c.get("choice_say", ""),
         "options": c.get("options") or []},
        {"kind": "cta", "say": c.get("cta_say", ""), "text": c.get("cta_text", "")},
    ]
    return _pack(scenes, c, VERDICT_RUBRIC)


# ── рубрика «ИИ-новости + кейс» ─────────────────────────────────────────────
# Две новости ИИ и между ними короткая вставка «а у меня это уже работает так»:
# живая автоматизация Фариды (promo_bank.py). Новость даёт повод досмотреть,
# вставка показывает, что автор не пересказчик, а делает это руками, и зовёт
# в Telegram за таким же решением. Ролик длиннее остальных рубрик (45-55 с),
# поэтому каждая реплика всё равно короткая, а картинка меняется каждые 5-8 с.

NEWS_PROMO_RUBRIC = "ИИ-новости + кейс"

NEWS_PROMO_LENGTH = """ДЛИНА: весь ролик — 45-55 секунд, это 100-120 слов ВСЕГО на все
реплики вместе. Реплики короткие, разговорные, на «ты». Не пересказывай заголовок,
который и так виден на экране: голос объясняет, что это значит."""


def _source_name(article):
    """Короткое имя источника для плашки: домен статьи или название ленты."""
    import re as _re
    link = article.get("link", "")
    m = _re.match(r"https?://(?:www\.)?([^/]+)", link)
    if m and "t.me" not in m.group(1):
        return m.group(1)
    return (article.get("source") or "")[:40]


def process_news_promo(articles):
    """articles — 2-8 свежих новостей. Возвращает content для publish_brand_shorts
    плюс поля _main_link/_second_link, чтобы вызывающий пометил новости как
    использованные и снял снимки заголовков."""
    from promo_bank import listing as promo_listing, by_id as promo_by_id, PROMOS, clip_path
    arts = [a for a in (articles or []) if a.get("title")][:8]
    if len(arts) < 2:
        return None
    news_list = "\n\n".join(
        f"[{i}] Источник: {_source_name(a)}\nЗаголовок: {a['title']}\n{a.get('summary', '')[:900]}"
        for i, a in enumerate(arts))

    prompt = f"""{SYSTEM_BASE}
{_hook_block()}
Рубрика «{NEWS_PROMO_RUBRIC}»: две свежие новости ИИ, а между ними короткая вставка
о том, как автор канала (Фарида, делает автоматизацию для бизнеса) уже применяет
похожее у себя. Вставка — не реклама в лоб, а мост: «пока они делают X, у меня
это уже работает так». Вставка звучит от первого лица, женский род.

{NEWS_PROMO_LENGTH}
{SCREEN_RULE}

ШАГ 1. Из списка новостей выбери ГЛАВНУЮ (main) и ВТОРУЮ, покороче (second) —
две разные темы. Бери то, что понятно без техбэкграунда и что можно потрогать:
новый инструмент, новая возможность, то, что уже можно применить в работе.
НЕ бери главной: новости о том, что ИИ-контент плох или людям надоел, увольнения,
суды, скандалы, взломы и уязвимости, смерти, политику, игры с насилием и 18+
(канал халяльный). С такой новостью вставка
про автоматизацию звучит как противоречие.
ЦИФРЫ: каждое число бери из текста новости ДОСЛОВНО, с тем же названием теста или
показателя. Не округляй («почти вдвое», «в разы») и не приписывай число другому тесту.
Если в новости модель обошла конкурентов только в одном тесте, так и скажи.
ШАГ 2. Выбери ОДИН кейс автора, который ближе всего к главной новости. Факты кейса
бери ТОЛЬКО из описания ниже, ничего не добавляй и не придумывай цифр.

Кейсы автора:
{promo_listing()}

Новости:
{news_list}

Верни ТОЛЬКО валидный JSON:
{{
  "main": номер главной новости,
  "second": номер второй новости,
  "promo_id": "id кейса из списка",
  "hook_say": "первая фраза, 10-14 слов — сам факт главной новости, без вопроса",
  "hook_text": "на экран, до 7 слов",
  "main_headline_ru": "заголовок главной новости по-русски, до 12 слов, без кликбейта",
  "main_say": "14-20 слов: что произошло, простыми словами, с конкретикой из новости",
  "number": "одна короткая величина из главной новости, которой НЕТ в hook_say и main_say, или пустая строка",
  "number_text": "что это за число, до 8 слов (пусто, если цифры нет)",
  "number_say": "8-12 слов про эту цифру (пусто, если цифры нет)",
  "me_say": "10-14 слов: что это меняет для предпринимателя уже сейчас",
  "me_text": "на экран, до 6 слов",
  "promo_say": "18-26 слов от первого лица: мост от новости к кейсу и сам кейс. Мост продолжает мысль новости (то же самое, только уже у меня работает), а не спорит с ней",
  "promo_text": "на экран под окном с записью, до 8 слов",
  "second_headline_ru": "заголовок второй новости по-русски, до 10 слов",
  "second_say": "12-16 слов: вторая новость коротко и почему она интересна",
  "cta_say": "два коротких предложения: ОДИН конкретный вопрос зрителю по теме главной новости (до 10 слов), затем 'А настроить такое — пиши в Telegram.'",
  "cta_text": "на экран, до 6 слов",
  "bg_queries": ["3 англ. запроса для ФОНОВЫХ фото — предметы и обстановка по теме, БЕЗ людей и лиц: экран, ноутбук, техника, абстракция. Первым — кадр с компьютером"],
  "title_shorts": "заголовок до 60 символов про главную новость, без стоп-слов и капслока",
  "cover_text": "3-5 слов",
  "cover_subtitle": "4-6 слов",
  "tags": {NICHE_TAGS_JSON},
  "description": "описание 120-160 слов. ПЕРВАЯ строка — ❓ и тот же вопрос. Дальше обе новости по 1-2 предложения с названием источника. В конце: 'Хотите такую же автоматизацию — пишите {BRAND_HANDLE}. Полный разбор — в Telegram → {CHANNEL_LINK}.' и хэштеги: {NICHE_HASHTAGS}"
}}"""
    c = _call_gemini(prompt)
    if not isinstance(c, dict) or not c.get("hook_say"):
        return None

    def _idx(v, default):
        try:
            v = int(v)
            return v if 0 <= v < len(arts) else default
        except Exception:
            return default

    mi = _idx(c.get("main"), 0)
    si = _idx(c.get("second"), 1 if mi != 1 else 0)
    if si == mi:
        si = next(i for i in range(len(arts)) if i != mi)
    main, second = arts[mi], arts[si]
    promo = promo_by_id(c.get("promo_id")) or PROMOS[0]
    clip = clip_path(promo)

    scenes = [
        {"kind": "hook", "say": c.get("hook_say", ""), "text": c.get("hook_text", "")},
        {"kind": "headline", "say": c.get("main_say", ""),
         "text": c.get("main_headline_ru", "") or main["title"],
         "source": _source_name(main), "link": main.get("link"),
         "orig_title": main.get("title"), "label": "Новость дня"},
    ]
    if (c.get("number") or "").strip() and (c.get("number_say") or "").strip():
        scenes.append({"kind": "number", "say": c.get("number_say", ""),
                       "number": c.get("number", ""), "text": c.get("number_text", ""),
                       "label": "Цифра"})
    scenes += [
        {"kind": "text", "say": c.get("me_say", ""), "text": c.get("me_text", ""),
         "label": "Что это меняет для тебя"},
        {"kind": "promo", "say": c.get("promo_say", ""),
         "text": c.get("promo_text", "") or promo["screen"],
         "name": promo["name"], "offer": promo["offer"],
         "clip": clip, "has_clip": bool(clip), "label": "Как это у меня"},
        {"kind": "headline", "say": c.get("second_say", ""),
         "text": c.get("second_headline_ru", "") or second["title"],
         "source": _source_name(second), "link": second.get("link"),
         "orig_title": second.get("title"), "label": "И ещё новость"},
        {"kind": "cta", "say": c.get("cta_say", ""), "text": c.get("cta_text", "")},
    ]
    out = _pack(scenes, c, NEWS_PROMO_RUBRIC)
    out["_main_link"] = main.get("link")
    out["_second_link"] = second.get("link")
    out["_promo_id"] = promo["id"]
    return out


# ── формат «Бит и Байт»: два робота обсуждают новости ИИ ────────────────────
# Та же рубрика «ИИ-новости + кейс», но вместо одного диктора — диалог.
# Бит любопытный и задаёт вопросы зрителя, Байт спокойно объясняет. Рисует и
# озвучивает ролик dialog_show.py.

DIALOG_RUBRIC = "Бит и Байт: новости ИИ"


def process_news_dialog(articles):
    from promo_bank import listing as promo_listing, by_id as promo_by_id, PROMOS, clip_path
    arts = [a for a in (articles or []) if a.get("title")][:8]
    if len(arts) < 2:
        return None
    news_list = "\n\n".join(
        f"[{i}] Источник: {_source_name(a)}\nЗаголовок: {a['title']}\n{a.get('summary', '')[:900]}"
        for i, a in enumerate(arts))

    prompt = f"""{SYSTEM_BASE}
Формат ролика: два робота-ведущих обсуждают новости ИИ, как два друга за столом.
Бит (who="bit") — любопытный, немного наивный, задаёт вопросы, которые возникли бы
у зрителя, шутит. Байт (who="bait") — спокойный, знает факты, объясняет простыми
словами. Оба говорят на «ты» друг с другом, живо, разговорно, без канцелярита.
Людей они не изображают: это роботы, и об этом можно пошутить.

ШАГ 1. Выбери ГЛАВНУЮ (main) и ВТОРУЮ (second) новость — две разные темы, обе ПРО ИИ
(нейросети, модели, ИИ-агенты, ИИ в продуктах). Спутники, смартфоны, связь без ИИ не бери.
Бери новый инструмент, новую возможность, то, что можно применить в работе.
НЕ бери: взломы, суды, увольнения, скандалы, смерти, политику, игры с насилием и 18+,
новости о том, что ИИ-контент плох (кейс про автоматизацию с ними противоречит).
ЦИФРЫ: каждое число бери из текста новости ДОСЛОВНО, с тем же названием показателя.
Не округляй и не приписывай число другому тесту. Не выдумывай фактов.

ШАГ 2. Выбери ОДИН кейс автора канала, ближе всего к главной новости. Факты кейса —
ТОЛЬКО из описания ниже. Автора называй «автор канала» (женский род).
Кейсы:
{promo_listing()}

Новости:
{news_list}

ШАГ 3. Напиши диалог из 10-13 реплик, каждая до 16 слов, всего 120-150 слов
(это 50-60 секунд). Порядок:
- hook: Бит цепляет главной новостью одной фразой (факт, не вопрос «знаешь ли ты»);
- news1: 4-5 реплик про главную новость: что вышло, одна конкретная цифра, «а мне-то что?»;
- promo: 1-2 реплики Байта — естественный мост от новости к кейсу автора канала
  (например: «нас с тобой, кстати, тоже собирает агент автора канала...»), в конце
  он говорит, что автор настроит такое и для бизнеса зрителя;
- news2: 2-3 реплики про вторую новость, коротко;
- cta: Бит задаёт зрителю ОДИН конкретный вопрос, Байт добавляет «А настроить такое —
  пиши автору в Telegram».

Верни ТОЛЬКО валидный JSON:
{{
  "main": номер главной новости,
  "second": номер второй новости,
  "promo_id": "id кейса",
  "hook_text": "надпись на экране к началу, до 6 слов",
  "main_headline_ru": "заголовок главной новости по-русски, до 12 слов",
  "second_headline_ru": "заголовок второй новости по-русски, до 10 слов",
  "promo_text": "надпись в окне кейса, до 7 слов",
  "cta_text": "вопрос зрителю на экран, до 6 слов",
  "lines": [{{"who": "bit|bait", "beat": "hook|news1|promo|news2|cta", "say": "реплика"}}],
  "bg_queries": ["3 англ. запроса для фоновых фото — предметы и обстановка, БЕЗ людей"],
  "title_shorts": "заголовок до 60 символов про главную новость",
  "cover_text": "3-5 слов",
  "cover_subtitle": "4-6 слов",
  "tags": {NICHE_TAGS_JSON},
  "description": "описание 100-150 слов. Первая строка — ❓ и тот же вопрос зрителю. Дальше обе новости по 1-2 предложения с названием источника. В конце: 'Хотите такую же автоматизацию — пишите {BRAND_HANDLE}. Полный разбор — в Telegram → {CHANNEL_LINK}.' и хэштеги: {NICHE_HASHTAGS}"
}}"""
    c = _call_gemini(prompt)
    if not isinstance(c, dict) or not c.get("lines"):
        # Длинный JSON с диалогом иногда приходит битым — вторая попытка обычно проходит.
        c = _call_gemini(prompt)
    if not isinstance(c, dict) or not c.get("lines"):
        return None

    def _idx(v, default):
        try:
            v = int(v)
            return v if 0 <= v < len(arts) else default
        except Exception:
            return default

    mi = _idx(c.get("main"), 0)
    si = _idx(c.get("second"), 1 if mi != 1 else 0)
    if si == mi:
        si = next(i for i in range(len(arts)) if i != mi)
    main, second = arts[mi], arts[si]
    promo = promo_by_id(c.get("promo_id")) or PROMOS[0]
    clip = clip_path(promo)

    boards = {
        "hook": {"kind": "hook", "text": c.get("hook_text", "") or c.get("main_headline_ru", "")},
        "news1": {"kind": "news", "label": "Новость дня", "source": _source_name(main),
                  "text": c.get("main_headline_ru", "") or main["title"]},
        "promo": {"kind": "promo", "name": promo["name"],
                  "text": c.get("promo_text", "") or promo["screen"],
                  "has_clip": bool(clip), "clip": clip},
        "news2": {"kind": "news", "label": "И ещё новость", "source": _source_name(second),
                  "text": c.get("second_headline_ru", "") or second["title"]},
        "cta": {"kind": "cta", "text": c.get("cta_text", "")},
    }
    lines = []
    for ln in c["lines"]:
        say = (ln.get("say") or "").strip()
        if not say:
            continue
        who = "bait" if ln.get("who") == "bait" else "bit"
        beat = ln.get("beat") if ln.get("beat") in boards else "news1"
        lines.append({"who": who, "beat": beat, "say": say, "board": dict(boards[beat])})
    if len(lines) < 4:
        return None

    names = {"bit": "Бит", "bait": "Байт"}
    script = "\n".join(f"{names[l['who']]}: {l['say']}" for l in lines)
    return {
        "format": "dialog",
        "rubric": DIALOG_RUBRIC,
        "lines": lines,
        "shorts_script": script,
        "title_shorts": (c.get("title_shorts") or "")[:100],
        "cover_text": c.get("cover_text", ""),
        "cover_subtitle": c.get("cover_subtitle", ""),
        "tags": c.get("tags") or [],
        "description": c.get("description", ""),
        "bg_queries": c.get("bg_queries") or [],
        "_main_link": main.get("link"),
        "_second_link": second.get("link"),
        "_promo_id": promo["id"],
    }
