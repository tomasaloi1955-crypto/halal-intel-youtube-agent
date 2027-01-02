# lessons.py — автоматические шортсы Tamra School: тема → сценарий → голос → ролик.
#
# Формат взят с пробного ролика «Урок за минуту: дроби» (декабрь 2026), который понравился
# основательнице: тёмный фон школы, шапка Tamra с рубрикой, карточка учительницы, крупные
# надписи по ходу объяснения, субтитры, в конце неделя бесплатно в боте школы (@имя бота крупно)
# и «Подпишитесь на канал».
#
#   1. Тема — из tamra/lesson_topics.py, по кругу (нейросеть темы не выбирает).
#   2. Сценарий — Gemini пишет JSON: фразы учительницы и что показать на экране к каждой.
#   3. Проверка — каждый пример и ответ пересчитывает код (как в школе: урок без проверки
#      детям не попадает). Ошибся — сценарий пишется заново, до 3 раз.
#   4. Голос — Gemini TTS, голос Sulafat (тот же, что в уроках на сайте), по одной фразе.
#   5. Кадры — Pillow, сборка — ffmpeg. 1080×1920, около минуты, без музыки.
#
# Публикует не этот модуль: бот (tamra/bot.py) присылает готовый ролик в Telegram с кнопками,
# и на YouTube он уходит только после «✅ В очередь».
#
# Окружение:
#   GEMINI_API_KEY                 — сценарий (и запасной ключ для голоса)
#   GEMINI_TTS_API_KEY             — платный ключ голоса (как на сайте); нет — TAMRA_GEMINI_API_KEY,
#                                    потом GEMINI_API_KEY
#   TAMRA_GEMINI_TTS_MODEL         — модель голоса (по умолчанию как на сайте)
#   TAMRA_GEMINI_VOICE             — голос, по умолчанию Sulafat
#   GROQ_API_KEY                   — запасной автор сценария, если Gemini не ответил
#
# Проверка без Telegram:  python -m tamra.lessons --out output/trial --n 2
import ast
import base64
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import array
import wave
import urllib.error
import urllib.request
from fractions import Fraction

from PIL import Image, ImageDraw, ImageFont, ImageFilter, features

from tamra import brand, lesson_topics

W, H, FPS = 1080, 1920, 30
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# цвета сайта Tamra (тёмная тема) — как в пробном ролике
BG = (17, 19, 42)
CARD = (26, 29, 59)
LINE = (45, 49, 96)
INK = (238, 237, 251)
MUTED = (166, 169, 204)
GREEN = (92, 200, 160)
GOLD = (242, 199, 110)
RED = (236, 110, 110)
DEEPGREEN = (15, 110, 86)

# Бот школы: его имя крупно в конце ролика, ссылка — в описании YouTube и под роликом в Telegram.
SCHOOL_BOT = (os.getenv("TAMRA_SCHOOL_BOT") or "Tolibatulgilm_bot").lstrip("@")

CTA_SAY = [
    "Такие уроки ведут Хадижа, Марьям и другие учителя Tamra.",
    "Попробуйте неделю бесплатно в нашем телеграм-боте, ссылка под видео.",
    "Подпишитесь на канал: здесь каждый день новые уроки и новости школы.",
]

# Приветствие: на экране и в субтитрах — как пишется, а голосу — как произносить.
# 27.12.2026 из пяти вариантов (--greetings) основательница выбрала прежнее написание.
# Другое написание для голоса можно задать в TAMRA_LESSON_GREETING.
GREETING_SHOW = "Ассаляму алейкум!"
GREETING_SAY = os.getenv("TAMRA_LESSON_GREETING", "Ассаляму алейкум!")

SCENE_TYPES = ("big", "formula", "list", "compare", "letter", "question", "answer")

EMOJI = re.compile(
    "[\U0001F000-\U0001FAFF\U00002600-\U000027BF\U0000FE00-\U0000FE0F"
    "\U00002190-\U000021FF\U00002B00-\U00002BFF\U0001F1E6-\U0001F1FF]+")
ARABIC = re.compile(r"[؀-ۿݐ-ݿﭐ-﷿ﹰ-﻿]")
# в сценариях не должно быть цитат Корана и хадисов (правило школы, brand.SCHOOL_FACTS)
FORBIDDEN = re.compile(r"(аят\w*|\bсур[аеуы]\b|хадис\w*)", re.I)
# школа исламская: никакой «магии», «волшебства», «колдовства» даже в шутку
MAGIC = re.compile(r"(маги[яюией]\b|магическ\w*|волшеб\w*|колдов\w*|чудес\w* фокус)", re.I)


# ── сценарий ───────────────────────────────────────────────────────────────

def _prompt(rubric, subject, topic, teacher):
    name, subj_title = teacher
    common = f"""Ты пишешь сценарий короткого вертикального ролика (YouTube Shorts) для исламской
онлайн-школы Tamra. Ведёт учительница {name}. Рубрика: «{lesson_topics.RUBRICS[rubric]}».
Тема: «{topic}».

Ролик уже начинается фразой «Ассаляму алейкум! Я {name}, учительница школы Tamra.» и
заканчивается призывом попробовать школу — их НЕ пиши. Ты пишешь только середину: 10–14 сцен.
Каждая сцена — одна фраза учительницы (say) и то, что в это время на экране (show).

Правила:
- Говори просто, тепло, на «ты», как с ребёнком 7–11 лет. Фраза — до 16 слов.
- Первая сцена — крючок: удивительный вопрос или факт по теме, чтобы ребёнок досмотрел
  («А ты знал, что…?», «Почему…?»), сцена big — не question: question в ролике один,
  после объяснения и примеров. Дальше каждая сцена — новая картинка или пример.
- Вся середина вместе — 60–80 секунд речи (примерно 140–190 слов): лучше чуть длиннее,
  но понятно (её слова 2 янв 2027: «удлинить ролики с понятным объяснением»).
- Объясняй по шагам, как живой учитель у доски: сначала что мы делаем и зачем, потом правило
  простыми словами, шаг за шагом. Не пропускай шаги и не прыгай от мысли к мысли.
- Если есть приём или трюк (например, умножение на 9 на пальцах) — объясни, ПОЧЕМУ он
  работает и как именно его делать: что загибаем, что считаем слева, что справа.
- Школу в середине не упоминай: о ней скажут в конце.
- Цифры в say пиши словами так, как их надо произнести («семь умножить на восемь»),
  а на экране (show) — цифрами («7 × 8 = 56»). Дроби на экране — через слэш: 3/4.
- Никаких цитат Корана и хадисов, никаких слов «аят», «сура», «хадис». Ничего, что
  противоречит исламу. Примеры из жизни мусульманской семьи можно: финики, лепёшка, намаз.
- Текст на экране короткий: до 40 символов в строке, без эмодзи.
- Не пиши «магия», «волшебство», «колдовство» даже в шутку — говори «секрет», «приём».
- Названия школы на экране и в тексте — латиницей: Tamra.

Типы show:
  {{"type": "big", "text": "крупная надпись", "sub": "мелкая подпись или пусто"}}
  {{"type": "formula", "text": "7 × 8 = 56", "note": "подпись под формулой или пусто"}}
  {{"type": "list", "items": ["2–4 коротких пункта"]}}
  {{"type": "compare", "wrong": "как НЕ надо", "right": "как надо"}}
  {{"type": "letter", "arabic": "арабская буква или слог с огласовкой", "text": "как читается русскими буквами"}}
  {{"type": "question", "text": "вопрос зрителю"}}  — после него в ролике 3 секунды отсчёта
  {{"type": "answer", "text": "правильный ответ"}}

"check" — каждое арифметическое утверждение ролика для проверки программой:
выражение только из чисел, + - * / ( ) и правильный ответ числом.
Например {{"expr": "7*8", "value": "56"}}, {{"expr": "3/4+1/4", "value": "1"}}.
Если в ролике нет вычислений — пустой список.
"""
    if rubric == "puzzle":
        task = """Это задачка для 2–4 класса, которую интересно решить взрослому вместе с ребёнком:
в ней 2–3 действия вычислений и числовой ответ (не «одна четвёртая» с ходу, а настоящая
задача: сколько всего, сколько осталось, на сколько больше, сколько каждому).
1–2 сцены — условие (big или list с числами), потом сцена question
(«Как думаешь, ...? Пиши ответ в комментариях!»), потом answer с ответом и 1–2 сцены
с решением по шагам (formula, каждое действие — отдельной формулой «a + b = c»).
В check — каждое действие решения и итоговый ответ."""
    elif rubric == "parents":
        task = f"""Это ролик для родителей (обращайся на «вы», говорит учительница {name}).
Объясни тему просто и честно, только по фактам ниже, ничего не выдумывай: никаких цифр,
отзывов и результатов, которых нет в фактах. Цены не называй.
ФАКТЫ О ШКОЛЕ:
{brand.SCHOOL_FACTS}"""
    elif subject == "arabic":
        task = """Это урок арабского для начинающих. На экране арабские буквы и слоги
показывай сценой letter с правильными огласовками. Только буквы, слоги и простые слова
(не цитаты). В say арабские слоги пиши арабскими буквами с огласовками, чтобы их верно
произнёс голос."""
    elif subject in ("chemistry", "biology", "physics"):
        task = """Это урок естественных наук. Объясни явление на примере из жизни ребёнка
(кухня, двор, пустыня, финиковая пальма, верблюд). Только проверенные школьные факты, без
выдуманных чисел: если называешь число — только общеизвестное (100 градусов, 206 костей).
Если не уверен в числе — не называй его вовсе. Сравнения должны быть верными по науке
(притяжение Земли — не магнит и не щит). Все подписи на экране должны совпадать со словами.
Никаких опытов с огнём, кислотами, электричеством из розетки, бытовой химией и лекарствами —
не предлагай ребёнку ничего повторять дома, кроме совсем безопасного (вода, соль, лёд, бумага).
Перед вопросом — 3 разных примера из жизни, каждый отдельной сценой.
В конце вопрос зрителю (question) на понимание, а не на число, и ответ (answer)."""
    elif subject == "chinese":
        task = """Это урок китайского для начинающих (путунхуа). Китайские слова в say пиши
иероглифами (их прочтёт голос), объяснение — по-русски. На экране: сцена big, где text —
иероглифы, а sub — пиньинь с тонами и перевод, например {"type": "big", "text": "你好",
"sub": "nǐ hǎo — привет"}. 2–3 слова или иероглифа за урок, каждое повтори дважды.
Только простые бытовые слова, без религиозных и политических тем."""
    elif subject == "english":
        task = """Это урок английского. Английские слова в say пиши латиницей (их прочтёт
английский голос), объяснение — по-русски. Объясни правило по шагам, потом 3 примера —
каждый отдельной сценой, потом вопрос зрителю (question) и ответ (answer)."""
    else:
        task = """Объясни правило по шагам, потом покажи РОВНО 3 разобранных примера — каждый
отдельной сценой (formula или big) и каждый проговори полностью, от условия до ответа.
Только после трёх примеров — вопрос зрителю (question), потом ответ (answer) с коротким
объяснением, как его получили."""
    return common + "\n" + task + """

Верни ТОЛЬКО JSON:
{
  "title": "тема на экран в начале, до 30 символов",
  "scenes": [{"say": "...", "show": {...}}],
  "check": [{"expr": "...", "value": "..."}],
  "yt_title": "заголовок YouTube до 70 символов, цепляющий, без хэштегов",
  "description": "2–3 короткие строки для описания ролика, по сути урока, без хэштегов",
  "hashtags": ["#до", "#4", "#тегов", "#по_теме"]
}"""


def _parse_json(text):
    text = (text or "").strip()
    return json.loads(text[text.find("{"):text.rfind("}") + 1])


def _gemini_text(prompt):
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        return None
    model = os.getenv("TAMRA_LESSON_MODEL", "gemini-2.5-flash")
    body = json.dumps({"contents": [{"parts": [{"text": prompt}]}],
                       "generationConfig": {"responseMimeType": "application/json",
                                            "temperature": 0.8}}).encode()
    req = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        data=body, headers={"x-goog-api-key": key, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=180) as r:
        data = json.loads(r.read())
    parts = data["candidates"][0]["content"]["parts"]
    return _parse_json("".join(p.get("text", "") for p in parts))


def _groq_text(prompt):
    key = os.getenv("GROQ_API_KEY")
    if not key:
        return None
    body = json.dumps({"model": os.getenv("GROQ_MODEL", "openai/gpt-oss-120b"), "temperature": 0.7,
                       "messages": [{"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request("https://api.groq.com/openai/v1/chat/completions", data=body,
                                 headers={"Authorization": f"Bearer {key}",
                                          "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=180) as r:
        data = json.loads(r.read())
    return _parse_json(data["choices"][0]["message"]["content"])


# безопасный пересчёт арифметики: только числа и + - * / ( ) **
_OPS = {ast.Add: lambda a, b: a + b, ast.Sub: lambda a, b: a - b,
        ast.Mult: lambda a, b: a * b, ast.Div: lambda a, b: a / b,
        ast.FloorDiv: lambda a, b: a // b, ast.Mod: lambda a, b: a % b}


def _num(node):
    if isinstance(node, ast.Expression):
        return _num(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return Fraction(str(node.value))
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        v = _num(node.operand)
        return -v if isinstance(node.op, ast.USub) else v
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_num(node.left), _num(node.right))
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Pow):
        e = _num(node.right)
        if e.denominator != 1 or abs(e) > 10:
            raise ValueError("степень")
        return _num(node.left) ** int(e)
    raise ValueError(f"не арифметика: {ast.dump(node)[:60]}")


def _normalize_math(s):
    s = str(s).replace("×", "*").replace("·", "*").replace("÷", "/").replace("−", "-")
    s = s.replace("–", "-").replace(",", ".").replace(" ", "")
    s = re.sub(r"(?<=\d):(?=\d)", "/", s)  # 12:3 — деление
    return s


def calc(expr):
    return _num(ast.parse(_normalize_math(expr), mode="eval"))


def _check_math(script):
    """Пересчитывает check и все формулы вида «a = b» на экране. Ошибка → текст ошибки."""
    for c in script.get("check") or []:
        try:
            if calc(c["expr"]) != calc(c["value"]):
                return f"check: {c['expr']} ≠ {c['value']}"
        except (KeyError, ValueError, SyntaxError, ZeroDivisionError, TypeError) as e:
            return f"check не читается: {c} ({e})"
    for sc in script["scenes"]:
        show = sc["show"]
        if show["type"] != "formula":
            continue
        sides = show["text"].split("=")
        if len(sides) < 2:
            continue
        vals = []
        for side in sides:
            try:
                vals.append(calc(side))
            except Exception:  # слова, буквы, «?» — такую сторону не проверить
                vals = None
                break
        if vals and any(v != vals[0] for v in vals):
            return f"формула неверна: {show['text']}"
    return None


def _clean(text, limit):
    return EMOJI.sub("", str(text or "")).strip()[:limit]


def _validate(raw, rubric=""):
    """Приводит ответ нейросети к нужному виду. Плохой ответ → ValueError."""
    scenes = []
    for sc in raw.get("scenes") or []:
        say = _clean(sc.get("say"), 220)
        show = sc.get("show") or {}
        t = show.get("type")
        if not say or t not in SCENE_TYPES:
            continue
        s = {"type": t}
        if t == "list":
            s["items"] = [_clean(x, 44) for x in (show.get("items") or []) if _clean(x, 44)][:4]
            if not s["items"]:
                continue
        elif t == "compare":
            s["wrong"], s["right"] = _clean(show.get("wrong"), 40), _clean(show.get("right"), 40)
            if not s["right"]:
                continue
        elif t == "letter":
            s["arabic"], s["text"] = _clean(show.get("arabic"), 24), _clean(show.get("text"), 30)
            if not s["arabic"]:
                continue
        else:
            s["text"] = _clean(show.get("text"), 60)
            s["sub"] = _clean(show.get("sub") or show.get("note"), 60)
            if not s["text"]:
                continue
        scenes.append({"say": say, "show": s})
    if len(scenes) < 4:
        raise ValueError(f"мало сцен: {len(scenes)}")
    types = [x["show"]["type"] for x in scenes]
    if rubric == "minute" and "question" in types and \
            len(types) - 1 - types[::-1].index("question") < 5:
        raise ValueError("до вопроса нужно объяснение и 3 примера — вопрос слишком рано")
    if rubric == "puzzle" and ("question" not in types or "answer" not in types
                               or len(raw.get("check") or []) < 2):
        raise ValueError("в задачке нужны вопрос, ответ и хотя бы два действия в check")
    words = sum(len(s["say"].split()) for s in scenes)
    if words > 210:
        raise ValueError(f"слишком длинно: {words} слов")
    all_text = json.dumps(scenes, ensure_ascii=False)
    if FORBIDDEN.search(all_text):
        raise ValueError("в сценарии цитаты/упоминания Корана или хадисов")
    if MAGIC.search(all_text + " " + str(raw.get("yt_title")) + " " + str(raw.get("description"))):
        raise ValueError("слова «магия/волшебство» нельзя — скажи «секрет», «приём», «трюк»")
    tags = [t if str(t).startswith("#") else "#" + str(t) for t in (raw.get("hashtags") or [])
            if str(t).strip()][:5]
    return {
        "title": _clean(raw.get("title"), 34) or "Урок",
        "scenes": scenes,
        "check": raw.get("check") or [],
        "yt_title": _clean(raw.get("yt_title"), 80),
        "description": _clean(raw.get("description"), 600),
        "hashtags": tags,
    }


FACT_CHECK_SUBJECTS = ("chemistry", "biology", "physics", "chinese", "math", "russian",
                       "english", "arabic")


def _fact_check(script, subject):
    """Вторая нейросеть-«строгий учитель» проверяет точность фактов. None — всё верно."""
    subj = lesson_topics.TEACHERS[subject][1]
    lines = "\n".join(f"- говорит: {sc['say']} | на экране: {json.dumps(sc['show'], ensure_ascii=False)}"
                      for sc in script["scenes"])
    prompt = f"""Ты строгий учитель предмета «{subj}» и научный редактор детских роликов.
Проверь сценарий короткого урока для детей 7–11 лет на тему «{script['topic']}».
Ищи: фактические и научные ошибки, неверные или сомнительные числа, вводящие в заблуждение
сравнения, расхождения между словами и надписью на экране, опасные советы, а также
НЕПОНЯТНОЕ объяснение: пропущенный шаг, трюк без объяснения, как его делать, меньше трёх
примеров до вопроса. Для китайского —
ошибки в иероглифах, пиньине, тонах и переводе. Простые упрощения для детей допустимы, если
они не ложны.
СЦЕНАРИЙ:
{lines}
Не придирайся к допустимым вариантам записи: изменение тонов 不 и 一 можно писать и по словарю,
и по произношению; нейтральный тон — с пометкой или без. Отмечай только настоящие ошибки.
Верни ТОЛЬКО JSON: {{"ok": true или false, "problems": ["коротко, что не так и как верно"]}}"""
    try:
        res = _gemini_text(prompt)
    except Exception as e:
        return f"проверка фактов не ответила: {str(e)[:120]}"
    if not res:
        return "проверка фактов не ответила"
    if res.get("ok") and not res.get("problems"):
        return None
    return "; ".join(str(p) for p in (res.get("problems") or ["проверка не прошла"]))[:600]


def write_script(rubric, subject, topic, attempts=3):
    if subject in FACT_CHECK_SUBJECTS and rubric == "minute":
        attempts = max(attempts, 4)
    teacher = lesson_topics.TEACHERS[subject]
    prompt = _prompt(rubric, subject, topic, teacher)
    last = ""
    for i in range(attempts):
        raw = None
        for writer in (_gemini_text, _groq_text):
            try:
                raw = writer(prompt + (f"\n\nПрошлая попытка отклонена: {last}. Исправь." if last else ""))
                if raw:
                    break
            except Exception as e:
                print(f"[LESSON] {writer.__name__}: {str(e)[:200]}")
        if not raw:
            last = "нейросеть не ответила"
            time.sleep(20 * (i + 1))  # 503 «перегружено» у Gemini обычно проходит за минуту
            continue
        try:
            script = _validate(raw, rubric)
        except ValueError as e:
            last = str(e)
            print(f"[LESSON] сценарий отклонён: {last}")
            continue
        err = _check_math(script)
        if err:
            last = err
            print(f"[LESSON] арифметика не сошлась: {err}")
            continue
        script.update(rubric=rubric, subject=subject, topic=topic,
                      teacher=teacher[0], subject_title=teacher[1])
        if subject in FACT_CHECK_SUBJECTS and rubric == "minute":
            err = _fact_check(script, subject)
            if err:
                last = "научный редактор нашёл ошибки: " + err
                print(f"[LESSON] {last}")
                continue
        return script
    raise RuntimeError(f"сценарий не получился за {attempts} попытки: {last}")


# ── голос ──────────────────────────────────────────────────────────────────

TTS_MODELS = [m for m in [os.getenv("TAMRA_GEMINI_TTS_MODEL", "gemini-3.8-flash-tts"),
                          os.getenv("TAMRA_GEMINI_TTS_FALLBACK", "gemini-3.8-flash-lite-tts")] if m]
TTS_VOICE = os.getenv("TAMRA_GEMINI_VOICE", "Sulafat")
TTS_STYLE = os.getenv("TAMRA_LESSON_STYLE", (
    "A warm, lively, kind school teacher in a short educational video for children. "
    "Clear and friendly, a little brighter than a normal lesson, not rushed. "
    "Russian text in natural Russian; Arabic letters and syllables in correct Modern Standard "
    "Arabic with full vowels, like a native teacher; English words in natural English. "
    "Read the text exactly as written, word for word: never skip or merge words. "
    "In math, say every operation and every number."))
last_tts_key = ""


def _tts_keys():
    names = ["GEMINI_TTS_API_KEY", "TAMRA_GEMINI_API_KEY", "GEMINI_API_KEY"]
    out = []
    for n in names:
        v = (os.getenv(n) or "").strip()
        if v and v not in [k for _, k in out]:
            out.append((n, v))
    return out


def tts(text, attempts=6, style=None):
    """Фраза → WAV (байты) голосом Sulafat. Ключи и модели перебираются по порядку."""
    global last_tts_key
    if os.getenv("TAMRA_LESSON_FAKE_TTS"):  # проверка кадров без ключа: тишина по длине фразы
        n = int(SR * max(1.2, len(text.split()) * 0.38))
        import io
        b = io.BytesIO()
        with wave.open(b, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
            w.writeframes(b"\x2c\x01" * n)
        last_tts_key = "тишина (проверка)"
        return b.getvalue()
    keys = _tts_keys()
    if not keys:
        raise RuntimeError("нет ключа Gemini для голоса (GEMINI_TTS_API_KEY / GEMINI_API_KEY)")
    combos = [(n, k, m) for n, k in keys for m in TTS_MODELS]
    last = ""
    for attempt in range(attempts * len(combos)):
        name, key, model = combos[attempt % len(combos)]
        body = json.dumps({
            "model": model,
            "input": [{"type": "user_input", "content": [{
                "type": "text", "text": text,
                "annotations": [{"type": "speech_metadata", "style": style or TTS_STYLE}]}]}],
            "response_format": {"type": "audio", "mime_type": "audio/wav"},
            "generation_config": {"speech_config": [{"voice": TTS_VOICE}]},
        }).encode()
        req = urllib.request.Request(
            "https://generativelanguage.googleapis.com/v1beta/interactions", data=body,
            headers={"x-goog-api-key": key, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                data = json.loads(r.read())
            audio = [c.get("data") for st in data.get("steps", []) if st.get("type") == "model_output"
                     for c in st.get("content", []) if c.get("type") == "audio"]
            if audio and audio[-1]:
                last_tts_key = f"{name} · {model}"
                return base64.b64decode(audio[-1])
            last = "ответ без звука"
        except urllib.error.HTTPError as e:
            last = f"{name}/{model} HTTP {e.code}: {e.read().decode(errors='replace')[:200]}"
        except Exception as e:  # сеть
            last = f"{name}/{model} {type(e).__name__}: {e}"
        print(f"[LESSON] голос: {last}")
        if (attempt + 1) % len(combos) == 0:
            time.sleep(min(10 * 2 ** (attempt // len(combos)), 60))
    raise RuntimeError(f"голос не получился: {last}")


def _speakable(text):
    """Что произносит голос: Tamra → Тамра (иначе читает по-английски)."""
    t = re.sub(r"Tamra\s+School", "Тамра", text)
    return re.sub(r"Tamra", "Тамра", t)


SR = 24000


def _pcm(wav_bytes, path):
    """Любой звук → моно 24 кГц s16, сохраняет WAV. Возвращает array('h')."""
    raw_in = path + ".src"
    with open(raw_in, "wb") as f:
        f.write(wav_bytes)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", raw_in, "-ac", "1", "-ar", str(SR),
                    "-af", "silenceremove=start_periods=1:start_threshold=-50dB,areverse,"
                           "silenceremove=start_periods=1:start_threshold=-50dB,areverse",
                    path], check=True)
    os.remove(raw_in)
    with wave.open(path) as w:
        return array.array("h", w.readframes(w.getnframes()))


# ── шрифты ─────────────────────────────────────────────────────────────────

def _font_file(names):
    for n in names:
        p = n if os.path.isabs(n) else os.path.join(_ROOT, n)
        if os.path.exists(p):
            return p
    return None


FONT_MAIN = _font_file([os.path.join("brand", "fonts", "Nunito.ttf"),
                        os.path.join("brand", "fonts", "Manrope-ExtraBold.ttf"),
                        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"])
FONT_AR = _font_file([os.path.join("brand", "fonts", "NotoNaskhArabic.ttf"),
                      "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Bold.ttf",
                      "/usr/share/fonts/truetype/freefont/FreeSerifBold.ttf",
                      "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"])
# Китайский: весь ролик рисуется шрифтом Noto Sans CJK (в нём есть и кириллица, и латиница),
# иначе иероглифы вышли бы квадратиками. Включается в build для subject == "chinese".
FONT_CJK = _font_file(["/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
                       "/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc"])
CJK_MODE = False
_fc = {}


def font(size, weight="ExtraBold", arabic=False):
    cjk = CJK_MODE and not arabic and FONT_CJK
    k = (size, weight, arabic, bool(cjk))
    if k not in _fc:
        if cjk:
            _fc[k] = ImageFont.truetype(FONT_CJK, size, index=2)  # 2 — упрощённый китайский (SC)
            return _fc[k]
        f = ImageFont.truetype(FONT_AR if arabic else FONT_MAIN, size)
        try:
            f.set_variation_by_name("Bold" if arabic else weight)
        except Exception:
            pass
        _fc[k] = f
    return _fc[k]


def _draw_text(d, xy, text, f, fill, anchor="la"):
    kw = {}
    if ARABIC.search(text) and features.check("raqm"):
        kw = {"direction": "rtl", "language": "ar"}
    d.text(xy, text, font=f, fill=fill, anchor=anchor, **kw)


def _wrap(text, f, max_w, d):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if d.textlength(t, font=f) <= max_w or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def fit(text, max_w, max_lines, size, min_size=40, weight="ExtraBold"):
    """Подбирает размер так, чтобы текст влез в max_lines строк шириной max_w."""
    d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    ar = bool(ARABIC.search(text))
    while True:
        f = font(size, weight, arabic=ar)
        lines = _wrap(text, f, max_w, d)
        if (len(lines) <= max_lines and all(d.textlength(l, font=f) <= max_w for l in lines)) \
                or size <= min_size:
            return f, lines
        size -= 4


# ── кадры ──────────────────────────────────────────────────────────────────

def ease(x):
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def _logo():
    for p in (os.path.join(_ROOT, "tamra", "assets", "logo.png"),):
        if os.path.exists(p):
            return Image.open(p).convert("RGBA")
    return None


def static_layer(script):
    im = Image.new("RGB", (W, H), BG)
    glow = Image.new("RGB", (W, H), BG)
    ImageDraw.Draw(glow).ellipse((-300, 300, W + 300, 1500), fill=(28, 40, 70))
    im = Image.blend(im, glow.filter(ImageFilter.GaussianBlur(160)), 0.9)
    d = ImageDraw.Draw(im)
    lg = _logo()
    if lg:
        lg = lg.resize((96, 96), Image.LANCZOS)
        im.paste(lg, (60, 70), lg)
    d.text((176, 76), "Tamra", font=font(64), fill=INK)
    d.text((178, 146), "онлайн-школа", font=font(30, "SemiBold"), fill=MUTED)
    chip = lesson_topics.RUBRICS[script["rubric"]]
    f = font(34, "Bold")
    tw = d.textlength(chip, font=f)
    d.rounded_rectangle((W - 60 - tw - 56, 92, W - 60, 152), 30, fill=DEEPGREEN)
    d.text((W - 60 - tw - 28, 99), chip, font=f, fill=INK)
    d.rounded_rectangle((60, 220, W - 60, 340), 28, fill=CARD, outline=LINE, width=3)
    d.ellipse((84, 236, 172, 324), fill=GOLD)
    d.text((128, 280), script["teacher"][0], font=font(54), fill=BG, anchor="mm")
    who = "Учительница " + script["teacher"]
    d.text((196, 244), who, font=fit(who, W - 320, 1, 42)[0], fill=INK)
    d.text((198, 294), script["subject_title"], font=font(30, "SemiBold"), fill=MUTED)
    return im


CW, CH = W - 120, 1080   # область содержимого: x 60…1020, y 400…1480
CY0 = 400


def _card(size, r=40, fill=CARD, outline=LINE):
    im = Image.new("RGBA", size, (0, 0, 0, 0))
    ImageDraw.Draw(im).rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), r, fill=fill,
                                         outline=outline, width=3)
    return im


def _text_block(lines, f, fill, spacing=1.18, center=True, width=CW):
    d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    lh = int(f.size * spacing)
    im = Image.new("RGBA", (width, lh * len(lines) + 20), (0, 0, 0, 0))
    dd = ImageDraw.Draw(im)
    for i, l in enumerate(lines):
        x = (width - d.textlength(l, font=f)) / 2 if center else 0
        _draw_text(dd, (x, i * lh), l, f, fill)
    return im


_FRAC = re.compile(r"(\d+)\s*/\s*(\d+)")


def formula_img(text, size=150, color=INK):
    """Формула одной строкой; дроби a/b рисуются двухэтажными."""
    d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    while True:
        parts, pos = [], 0
        for m in _FRAC.finditer(text):
            if m.start() > pos:
                parts.append(("t", text[pos:m.start()]))
            parts.append(("f", m.group(1), m.group(2)))
            pos = m.end()
        if pos < len(text):
            parts.append(("t", text[pos:]))
        f, fs = font(size), font(int(size * 0.72))
        widths = []
        for p in parts:
            if p[0] == "t":
                widths.append(d.textlength(p[1], font=f))
            else:
                widths.append(max(d.textlength(p[1], font=fs), d.textlength(p[2], font=fs)) + 30)
        total = sum(widths)
        if total <= CW - 40 or size <= 60:
            break
        size -= 10
    h = int(size * 1.9)
    im = Image.new("RGBA", (int(total) + 10, h), (0, 0, 0, 0))
    dd = ImageDraw.Draw(im)
    x, mid = 0, h // 2
    for p, w in zip(parts, widths):
        if p[0] == "t":
            dd.text((x, mid), p[1], font=f, fill=color, anchor="lm")
        else:
            cx = x + w / 2
            dd.text((cx, mid - 12), p[1], font=fs, fill=color, anchor="md")
            dd.line((x + 8, mid, x + w - 8, mid), fill=color, width=max(6, size // 18))
            dd.text((cx, mid + 14), p[2], font=fs, fill=color, anchor="ma")
        x += w
    return im


def _mark(kind, size=90):
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    col = GREEN if kind == "ok" else RED
    d.ellipse((0, 0, size - 1, size - 1), fill=col)
    w = max(8, size // 10)
    if kind == "ok":
        d.line((size * .27, size * .52, size * .44, size * .69, size * .74, size * .33), fill=BG, width=w,
               joint="curve")
    else:
        d.line((size * .3, size * .3, size * .7, size * .7), fill=BG, width=w)
        d.line((size * .7, size * .3, size * .3, size * .7), fill=BG, width=w)
    return im


def content(show, title, p=1.0, reveal=99, count=None):
    """Картинка содержимого сцены (RGBA CW×CH). p — проявление 0…1, reveal — пунктов списка."""
    im = Image.new("RGBA", (CW, CH), (0, 0, 0, 0))
    t = show["type"]
    if t == "title":
        f, lines = fit(title, CW - 100, 3, 120)
        tb = _text_block(lines, f, INK, width=CW - 100)
        ar_h = 340 if show.get("arabic") else 0
        card = _card((CW, tb.height + 220 + ar_h))
        card.alpha_composite(tb, (50, 110))
        if ar_h:
            _draw_text(ImageDraw.Draw(card), (CW / 2, 110 + tb.height + 170), show["arabic"],
                       _arabic_glyph(show["arabic"], 260, CW - 200), GOLD, anchor="mm")
        dd = ImageDraw.Draw(card)
        dd.rounded_rectangle((CW / 2 - 90, 60, CW / 2 + 90, 72), 6, fill=GOLD)
        im.alpha_composite(card, (0, (CH - card.height) // 2))
    elif t in ("big", "question", "answer"):
        color = {"big": INK, "question": GOLD, "answer": GREEN}[t]
        f, lines = fit(show["text"], CW - 100, 4, 110 if t != "big" else 100)
        tb = _text_block(lines, f, color, width=CW - 100)
        sub = show.get("sub") or ("Правильно!" if t == "answer" else "")
        sb = None
        if sub:
            fs, sl = fit(sub, CW - 120, 2, 52, weight="Bold")
            sb = _text_block(sl, fs, MUTED, width=CW - 100)
        extra = 150 if t in ("question", "answer") else 0
        hgt = tb.height + (sb.height + 30 if sb else 0) + 160 + extra
        card = _card((CW, hgt), outline=GOLD if t == "question" else (GREEN if t == "answer" else LINE))
        y = 80
        if t == "question":
            ImageDraw.Draw(card).text((CW / 2, 70), "?", font=font(130), fill=GOLD, anchor="mt")
            y += extra
        if t == "answer":
            mk = _mark("ok", 120)
            card.alpha_composite(mk, ((CW - 120) // 2, 60))
            y += extra
        card.alpha_composite(tb, (50, y))
        if sb:
            card.alpha_composite(sb, (50, y + tb.height + 30))
        im.alpha_composite(card, (0, (CH - hgt) // 2))
        if count is not None:  # отсчёт после вопроса
            n, frac = count
            r = 110
            cx, cy = CW // 2, (CH + hgt) // 2 + 150
            if cy + r > CH:
                cy = CH - r - 10
            dd = ImageDraw.Draw(im)
            dd.ellipse((cx - r, cy - r, cx + r, cy + r), fill=CARD, outline=LINE, width=6)
            dd.arc((cx - r, cy - r, cx + r, cy + r), -90, -90 + 360 * (1 - frac), fill=GOLD, width=12)
            dd.text((cx, cy), str(n), font=font(120), fill=INK, anchor="mm")
    elif t == "formula":
        fi = formula_img(show["text"])
        sb = None
        if show.get("sub"):
            fs, sl = fit(show["sub"], CW - 120, 2, 52, weight="Bold")
            sb = _text_block(sl, fs, MUTED, width=CW - 100)
        hgt = fi.height + (sb.height + 20 if sb else 0) + 140
        card = _card((CW, hgt))
        card.alpha_composite(fi, ((CW - fi.width) // 2, 70))
        if sb:
            card.alpha_composite(sb, (50, 70 + fi.height + 20))
        im.alpha_composite(card, (0, (CH - hgt) // 2))
    elif t == "list":
        items = show["items"]
        f = font(64)
        d0 = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        rows = []
        for it in items:
            ff, ls = fit(it, CW - 220, 2, 64)
            rows.append((ff, ls))
        rh = [int(ff.size * 1.2) * len(ls) + 70 for ff, ls in rows]
        y = (CH - sum(rh) - 30 * (len(rows) - 1)) // 2
        for i, ((ff, ls), h) in enumerate(zip(rows, rh)):
            if i >= reveal:
                break
            card = _card((CW, h), r=34)
            dd = ImageDraw.Draw(card)
            dd.ellipse((36, h / 2 - 30, 96, h / 2 + 30), fill=GOLD)
            dd.text((66, h / 2), str(i + 1), font=font(40), fill=BG, anchor="mm")
            tb = _text_block(ls, ff, INK, center=False, width=CW - 170)
            card.alpha_composite(tb, (130, 35))
            im.alpha_composite(card, (0, y))
            y += h + 30
    elif t == "compare":
        y = CH // 2 - 250
        for kind, txt in (("bad", show.get("wrong")), ("ok", show["right"])):
            if not txt:
                continue
            f, ls = fit(txt, CW - 240, 2, 90)
            tb = _text_block(ls, f, RED if kind == "bad" else GREEN, center=False, width=CW - 220)
            h = tb.height + 100
            card = _card((CW, h), outline=RED if kind == "bad" else GREEN)
            card.alpha_composite(_mark(kind, 96), (40, (h - 96) // 2))
            card.alpha_composite(tb, (170, 50))
            if kind == "bad":
                dd = ImageDraw.Draw(card)
                tw = min(CW - 220, int(max(ImageDraw.Draw(Image.new("RGB", (8, 8))).textlength(l, font=f) for l in ls)))
                yy = 50 + f.size * 0.62
                dd.line((170, yy, 170 + tw, yy), fill=RED, width=8)
            im.alpha_composite(card, (0, y))
            y += h + 50
    elif t == "letter":
        fa = font(300, arabic=True)
        d0 = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        size = 300
        while d0.textlength(show["arabic"], font=fa) > CW - 160 and size > 120:
            size -= 20
            fa = font(size, arabic=True)
        card = _card((CW, 760))
        dd = ImageDraw.Draw(card)
        _draw_text(dd, (CW / 2, 330), show["arabic"], fa, GOLD, anchor="mm")
        if show.get("text"):
            dd.text((CW / 2, 640), show["text"], font=fit(show["text"], CW - 100, 1, 90)[0],
                    fill=INK, anchor="mm")
        im.alpha_composite(card, (0, (CH - 760) // 2))
    elif t == "cta" and show.get("subscribe"):
        # последний кадр: «подпишитесь» и бот школы крупно — его можно найти в Telegram по имени
        card = _card((CW, 900))
        dd = ImageDraw.Draw(card)
        dd.rounded_rectangle((90, 70, CW - 90, 230), 80, fill=RED)
        dd.text((CW / 2, 150), "Подпишитесь", font=font(84), fill=INK, anchor="mm")
        dd.text((CW / 2, 300), "каждый день новый урок", font=font(50, "Bold"), fill=MUTED, anchor="mm")
        dd.text((CW / 2, 360), "и новости школы", font=font(50, "Bold"), fill=MUTED, anchor="mm")
        dd.line((140, 450, CW - 140, 450), fill=LINE, width=3)
        dd.text((CW / 2, 530), "Неделя бесплатно в Telegram:", font=font(48, "Bold"), fill=INK, anchor="mm")
        handle = "@" + SCHOOL_BOT
        dd.text((CW / 2, 640), handle, font=fit(handle, CW - 80, 1, 92)[0], fill=GOLD, anchor="mm")
        dd.text((CW / 2, 760), "ссылка под видео", font=font(46, "Bold"), fill=GREEN, anchor="mm")
        im.alpha_composite(card, (0, (CH - 900) // 2))
    elif t == "cta":
        lg = _logo()
        card = _card((CW, 820))
        dd = ImageDraw.Draw(card)
        if lg:
            lg = lg.resize((260, 260), Image.LANCZOS)
            card.alpha_composite(lg, ((CW - 260) // 2, 70))
        dd.text((CW / 2, 400), "Tamra", font=font(110), fill=INK, anchor="mm")
        dd.text((CW / 2, 490), "Хадижа, Марьям и другие учителя", font=font(46, "Bold"), fill=MUTED,
                anchor="mm")
        if show.get("button"):
            dd.rounded_rectangle((120, 580, CW - 120, 720), 70, fill=GREEN)
            dd.text((CW / 2, 650), "Неделя бесплатно", font=font(68), fill=BG, anchor="mm")
            handle = "@" + SCHOOL_BOT
            dd.text((CW / 2, 775), handle, font=fit(handle, CW - 120, 1, 56)[0], fill=GOLD, anchor="mm")
        im.alpha_composite(card, (0, (CH - 820) // 2))
    elif t in ("picture", "word", "forms", "quiz"):
        alphabet_content(show, im, count)
    if p < 1.0:  # проявление: лёгкий подъём + прозрачность
        a = ease(p)
        sh = Image.new("RGBA", (CW, CH), (0, 0, 0, 0))
        sh.alpha_composite(im, (0, int((1 - a) * 60)))
        alpha = sh.getchannel("A").point(lambda v: int(v * a))
        sh.putalpha(alpha)
        im = sh
    return im


# ── картинки-эмодзи и новые сцены рубрики «Арабский алфавит» (tamra/alphabet.py) ──

FONT_EMOJI = _font_file(["/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf",
                         "/usr/share/fonts/noto/NotoColorEmoji.ttf",
                         os.path.join("brand", "fonts", "NotoColorEmoji.ttf")])
_emoji_cache = {}


def emoji_img(ch, size):
    """Цветная картинка-эмодзи (Noto Color Emoji) нужного размера. Нет шрифта — None."""
    k = (ch, size)
    if k in _emoji_cache:
        return _emoji_cache[k]
    im = None
    if FONT_EMOJI:
        try:
            f = ImageFont.truetype(FONT_EMOJI, 109)
            tmp = Image.new("RGBA", (220, 220), (0, 0, 0, 0))
            ImageDraw.Draw(tmp).text((110, 110), ch, font=f, embedded_color=True, anchor="mm")
            bb = tmp.getbbox()
            if bb:
                tmp = tmp.crop(bb)
                r = size / max(tmp.size)
                im = tmp.resize((max(1, int(tmp.width * r)), max(1, int(tmp.height * r))), Image.LANCZOS)
        except Exception as e:
            print(f"[LESSON] эмодзи {ch!r} не нарисовалось: {e}")
    _emoji_cache[k] = im
    return im


def _arabic_glyph(text, size, max_w):
    fa = font(size, arabic=True)
    d0 = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    while d0.textlength(text, font=fa) > max_w and size > 90:
        size -= 16
        fa = font(size, arabic=True)
    return fa


def alphabet_content(show, im, count=None):
    """Сцены picture / word / forms / quiz. Рисует на im (RGBA CW×CH)."""
    t = show["type"]
    d0 = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    if t in ("picture", "word"):
        hgt = 1000
        card = _card((CW, hgt), outline=GOLD if t == "picture" else LINE)
        dd = ImageDraw.Draw(card)
        if t == "picture":
            fa = _arabic_glyph(show["arabic"], 280, CW / 2 - 60)
            _draw_text(dd, (CW * 0.73, 330), show["arabic"], fa, GOLD, anchor="mm")
            dd.text((CW / 2, 330), "=", font=font(110), fill=MUTED, anchor="mm")
            em = emoji_img(show.get("emoji", ""), 300)
            if em:
                card.alpha_composite(em, (int(CW * 0.27 - em.width / 2), 330 - em.height // 2))
        else:
            fa = _arabic_glyph(show["arabic"], 240, CW - 140)
            _draw_text(dd, (CW / 2, 240), show["arabic"], fa, GOLD, anchor="mm")
            em = emoji_img(show.get("emoji", ""), 260)
            if em:
                card.alpha_composite(em, ((CW - em.width) // 2, 400))
        y = 760 if t == "picture" else 750
        if show.get("text"):
            f, ls = fit(show["text"], CW - 120, 2, 84)
            tb = _text_block(ls, f, INK, width=CW - 100)
            card.alpha_composite(tb, (50, y - (tb.height - 20) // 2 - 40 if len(ls) > 1 else y - 50))
        im.alpha_composite(card, (0, (CH - hgt) // 2))
    elif t == "forms":
        cols = show["forms"]  # [(глиф, подпись)] — в порядке чтения: справа налево
        n = len(cols)
        gap = 30
        cw = (CW - gap * (n - 1)) // n
        hgt = 720
        top = (CH - hgt) // 2 + 80
        if show.get("text"):
            f, ls = fit(show["text"], CW - 40, 1, 64)
            ImageDraw.Draw(im).text((CW / 2, top - 70), ls[0], font=f, fill=MUTED, anchor="mm")
        for i, (g, label) in enumerate(cols):
            x = CW - (i + 1) * cw - i * gap   # первая форма — справа
            card = _card((cw, hgt - 80), outline=GOLD if i == 0 else LINE)
            dd = ImageDraw.Draw(card)
            fa = _arabic_glyph(g, 230, cw - 40)
            _draw_text(dd, (cw / 2, 270), g, fa, GOLD, anchor="mm")
            fl = fit(label, cw - 30, 1, 50, min_size=30, weight="Bold")[0]
            dd.text((cw / 2, hgt - 160), label, font=fl, fill=INK, anchor="mm")
            im.alpha_composite(card, (x, top))
    elif t == "quiz":
        opts, ok, reveal = show["options"], show["correct"], show.get("reveal")
        f, ls = fit(show["text"], CW - 80, 2, 84)
        tb = _text_block(ls, f, GREEN if reveal else GOLD, width=CW - 60)
        im.alpha_composite(tb, (30, 40))
        n = len(opts)
        gap = 40
        tw = (CW - gap * (n - 1)) // n
        ty = 40 + tb.height + 60
        for i, g in enumerate(opts):
            x = CW - (i + 1) * tw - i * gap
            good = reveal and i == ok
            dim = reveal and i != ok
            card = _card((tw, tw + 40), outline=GREEN if good else LINE,
                         fill=(20, 52, 52) if good else CARD)
            dd = ImageDraw.Draw(card)
            fa = _arabic_glyph(g, 220, tw - 40)
            _draw_text(dd, (tw / 2, (tw + 40) / 2), g, fa, MUTED if dim else GOLD, anchor="mm")
            if good:
                card.alpha_composite(_mark("ok", 90), (tw - 105, 15))
            im.alpha_composite(card, (x, ty))
        if count is not None and not reveal:
            k, frac = count
            r = 110
            cx, cy = CW // 2, ty + tw + 40 + 200
            dd = ImageDraw.Draw(im)
            dd.ellipse((cx - r, cy - r, cx + r, cy + r), fill=CARD, outline=LINE, width=6)
            dd.arc((cx - r, cy - r, cx + r, cy + r), -90, -90 + 360 * (1 - frac), fill=GOLD, width=12)
            dd.text((cx, cy), str(k), font=font(120), fill=INK, anchor="mm")
    return im


def subtitle_img(text):
    f, lines = fit(text, W - 220, 3, 54, min_size=36, weight="Bold")
    tb = _text_block(lines, f, INK, width=W - 200)
    card = _card((W - 120, tb.height + 50), r=30, fill=(12, 14, 32), outline=LINE)
    card.alpha_composite(tb, (40, 25))
    return card


# ── сборка ─────────────────────────────────────────────────────────────────

def build(script, workdir, out_path):
    """Сценарий → mp4. Возвращает путь к ролику и длину в секундах."""
    global CJK_MODE
    CJK_MODE = script.get("subject") == "chinese"
    os.makedirs(workdir, exist_ok=True)
    tail = f" Я {script['teacher']}, учительница школы Tamra."
    intro = {"say": GREETING_SHOW + tail, "speak": GREETING_SAY + tail,
             "show": {"type": "title", "arabic": script.get("title_arabic")}}
    cta = [{"say": CTA_SAY[0], "show": {"type": "cta"}},
           {"say": CTA_SAY[1], "show": {"type": "cta", "button": True}},
           {"say": CTA_SAY[2], "show": {"type": "cta", "subscribe": True}}]
    scenes = [intro] + script["scenes"] + cta

    # голос по фразам и раскладка по времени
    timeline, segs, t = [], [], 0.4
    for i, sc in enumerate(scenes):
        if i and sc["show"] is not scenes[i - 1]["show"] and sc["show"]["type"] != "cta":
            t += 0.25
        speak = sc.get("speak") or sc["say"]  # что говорит голос; в субтитрах — sc["say"]
        path = os.path.join(workdir, f"l{i:02d}_{hashlib.md5(speak.encode()).hexdigest()[:8]}.wav")
        if os.path.exists(path):
            with wave.open(path) as w:
                pcm = array.array("h", w.readframes(w.getnframes()))
        else:
            pcm = _pcm(tts(_speakable(speak)), path)
        dur = len(pcm) / SR
        segs.append((pcm, t))
        timeline.append({"i": i, "start": t, "end": t + dur, "show": sc["show"], "sub": sc["say"]})
        t += dur + 0.3
        if sc["show"]["type"] == "question" or (sc["show"]["type"] == "quiz"
                                                 and not sc["show"].get("reveal")):
            timeline.append({"i": i, "start": t, "end": t + 3.0, "show": sc["show"], "sub": None,
                             "count": True})
            t += 3.2
    total = t + 1.0
    buf = array.array("h", bytes(int(total * SR) * 2))
    for pcm, st in segs:
        o = int(st * SR)
        buf[o:o + len(pcm)] = pcm[:len(buf) - o]
    voice = os.path.join(workdir, "voice.wav")
    with wave.open(voice, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(buf.tobytes())

    # кадры → ffmpeg
    static = static_layer(script)
    subs = {}
    proc = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
         "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", voice,
         "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "160k", "-af", "loudnorm=I=-16:TP=-1.5",
         "-movflags", "+faststart", "-shortest", out_path], stdin=subprocess.PIPE)
    prev_key, prev_bytes = None, None
    n_frames = int(total * FPS)
    for fr in range(n_frames):
        now = fr / FPS
        cur = None
        for seg in timeline:
            if seg["start"] - 0.25 <= now:
                cur = seg
        if cur is None:
            cur = timeline[0]
        first = next(s for s in timeline if s["show"] is cur["show"])
        p = min(1.0, (now - first["start"] + 0.25) / 0.45)
        p = round(p, 2) if p < 1 else 1.0
        reveal, count = 99, None
        show = cur["show"]
        if show["type"] == "list":
            span = max(0.5, cur["end"] - cur["start"])
            n = len(show["items"])
            reveal = 1 + int(max(0.0, now - cur["start"]) / span * n) if not cur.get("count") else n
            reveal = min(n, reveal)
        if cur.get("count"):
            k = now - cur["start"]
            count = (max(1, 3 - int(k)), round(k % 1, 1))
        sub = cur["sub"] if cur["sub"] and now <= cur["end"] + 0.3 else None
        key = (id(show), p, reveal, count, sub)
        if key != prev_key:
            fim = static.copy().convert("RGBA")
            fim.alpha_composite(content(show, script["title"], p, reveal, count), (60, CY0))
            if sub:
                if sub not in subs:
                    subs[sub] = subtitle_img(sub)
                si = subs[sub]
                fim.alpha_composite(si, (60, 1540 + max(0, (230 - si.height) // 2)))
            prev_bytes = fim.convert("RGB").tobytes()
            prev_key = key
        proc.stdin.write(prev_bytes)
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError("ffmpeg не собрал ролик")
    return out_path, round(total, 1)


def texts_for(script):
    """Тексты для бота и площадок (как у роликов «День N»)."""
    tags = list(script.get("hashtags") or [])
    for tg in ["#tamraschool", "#урокзаминуту" if script["rubric"] == "minute" else "#задачка"
               if script["rubric"] == "puzzle" else "#семейноеобучение", "#онлайншкола"]:
        if tg not in tags:
            tags.append(tg)
    title = script.get("yt_title") or f"{script['title']} | {lesson_topics.RUBRICS[script['rubric']]}"
    caption = (script.get("description") or script["title"]).strip()
    caption += (f"\n\nВедёт {script['teacher']}, учительница Tamra School."
                "\nПодпишитесь на канал: каждый день новый урок."
                f"\n\n👉 Неделя бесплатно в боте школы:\nhttps://t.me/{SCHOOL_BOT}")
    return {"hook": script["title"], "title": title[:90], "caption": caption,
            "hashtags": tags[:10], "subtitles": []}


def new_topic(rubric, subject, avoid, attempts=3):
    """Готовые темы предмета кончились — нейросеть предлагает новую, не похожую на прежние."""
    subj = lesson_topics.TEACHERS[subject][1]
    kind = "задачи для 2–4 класса" if rubric == "puzzle" else f"урока «{subj}» для детей 7–11 лет"
    seen = list(avoid)[-80:]
    for _ in range(attempts):
        try:
            res = _gemini_text(f"""Предложи ОДНУ новую тему для короткого {kind} в исламской
онлайн-школе Tamra: конкретную, понятную ребёнку, из школьной программы. Она не должна
повторять и быть похожей на эти, уже вышедшие темы:
{chr(10).join('- ' + str(x) for x in seen)}
Без цитат Корана и хадисов, без «магии». Верни ТОЛЬКО JSON: {{"topic": "тема до 60 символов"}}""")
        except Exception as e:
            print(f"[LESSON] новая тема: {str(e)[:150]}")
            continue
        t = _clean((res or {}).get("topic"), 70)
        if t and not lesson_topics.is_used(t, avoid):
            return t
    raise RuntimeError("не нашлось новой темы, которая не повторяет прежние")


def make(cursor, workdir, weekday=None, avoid=()):
    """Следующий выпуск → (mp4, script, texts). cursor меняется на месте.
    weekday — день недели (0 = пн): с TAMRA_LESSON_WEEK предмет берётся по дню.
    avoid — заголовки уже вышедших роликов: похожие темы пропускаются."""
    rubric, subject, topic = lesson_topics.next_lesson(cursor, weekday, avoid)
    if topic is None:
        topic = new_topic(rubric, subject, list(avoid) + cursor.get("used", []))
        cursor.setdefault("used", []).append(topic)
    print(f"[LESSON] {rubric} · {subject} · {topic}")
    script = write_script(rubric, subject, topic)
    os.makedirs(workdir, exist_ok=True)
    with open(os.path.join(workdir, "script.json"), "w", encoding="utf-8") as f:
        json.dump(script, f, ensure_ascii=False, indent=1)
    out, total = build(script, workdir, os.path.join(workdir, "lesson.mp4"))
    print(f"[LESSON] готово: {out}, {total} с, голос: {last_tts_key}")
    return out, script, texts_for(script)


GREETING_VARIANTS = [
    ("как сейчас", "Ассаляму алейкум!", None),
    ("ударения + дефис", "Ас-саля́му але́йкум!", None),
    ("ударения слитно", "Ассаля́му але́йкум!", None),
    ("подсказка голосу", "Ас-саля́му але́йкум!", TTS_STYLE + (
        " The greeting at the very start is the Arabic «as-salāmu ʿalaykum»: say it like a native "
        "Arabic speaker, soft and natural, with stress on «lā» and «lay», then continue in Russian.")),
    ("арабскими буквами", "السَّلَامُ عَلَيْكُمْ!", None),
]


def greetings_demo(out_path, teacher="Хадижа"):
    """Ролик-сравнение: каждое написание приветствия голосом Sulafat, номер крупно на экране."""
    import subprocess
    wd = out_path + "_parts"
    os.makedirs(wd, exist_ok=True)
    parts = []
    for n, (label, greet, style) in enumerate(GREETING_VARIANTS, 1):
        pcm = _pcm(tts(_speakable(f"{greet} Я {teacher}, учительница школы Tamra."), style=style),
                   os.path.join(wd, f"g{n}.wav"))
        im = Image.new("RGB", (W, H), BG)
        d = ImageDraw.Draw(im)
        d.text((W / 2, 700), str(n), font=font(380), fill=GOLD, anchor="mm")
        d.text((W / 2, 1020), label, font=font(70), fill=INK, anchor="mm")
        png = os.path.join(wd, f"g{n}.png")
        im.save(png)
        seg = os.path.join(wd, f"g{n}.mp4")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", png,
                        "-i", os.path.join(wd, f"g{n}.wav"), "-af", "apad=pad_dur=0.8",
                        "-c:v", "libx264", "-tune", "stillimage", "-pix_fmt", "yuv420p", "-r", "30",
                        "-c:a", "aac", "-ar", "48000", "-shortest", seg], check=True)
        parts.append(seg)
        print(f"[LESSON] приветствие {n} ({label}): {len(pcm) / SR:.1f} с · {last_tts_key}")
    lst = os.path.join(wd, "list.txt")
    with open(lst, "w") as f:
        f.writelines(f"file '{os.path.abspath(x)}'\n" for x in parts)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst,
                    "-c", "copy", out_path], check=True)
    return out_path


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join("output", "lessons_trial"))
    ap.add_argument("--n", type=int, default=1)
    ap.add_argument("--plan", default="", help="через запятую: minute:math,puzzle,parents")
    ap.add_argument("--topic", default="", help="тема вместо случайной (для пробы)")
    ap.add_argument("--script", default="", help="готовый script.json — без нейросети для текста")
    ap.add_argument("--greetings", action="store_true", help="ролик-сравнение вариантов приветствия")
    a = ap.parse_args()
    if a.greetings:
        os.makedirs(a.out, exist_ok=True)
        print(greetings_demo(os.path.join(a.out, "privetstvie_varianty.mp4")))
    if a.script:
        sc = json.load(open(a.script, encoding="utf-8"))
        print(build(sc, os.path.join(a.out, "from_script"), os.path.join(a.out, "from_script.mp4")))
        sys.exit(0)
    cur = {}
    plan = [x for x in a.plan.split(",") if x] or [None] * a.n
    for k, item in enumerate(plan[:max(a.n, len([x for x in plan if x]))]):
        if item:
            rubric, _, subject = item.partition(":")
            subject = subject or {"puzzle": "math", "parents": "parents"}.get(rubric, "math")
            bank = {"puzzle": "puzzle", "parents": "parents"}.get(rubric, subject)
            cur.setdefault(bank, int(time.time()) % len(lesson_topics.TOPICS[bank]))
            topic = a.topic or lesson_topics.TOPICS[bank][cur[bank] % len(lesson_topics.TOPICS[bank])]
            cur[bank] += 1
            sc = write_script(rubric, subject, topic)
            wd = os.path.join(a.out, f"{k + 1}_{rubric}_{subject}")
            os.makedirs(wd, exist_ok=True)
            json.dump(sc, open(os.path.join(wd, "script.json"), "w", encoding="utf-8"),
                      ensure_ascii=False, indent=1)
            mp4 = os.path.join(a.out, f"{k + 1}_{rubric}_{subject}.mp4")
            print(build(sc, wd, mp4), "голос:", last_tts_key)
            json.dump({**texts_for(sc), "voice": last_tts_key},
                      open(mp4 + ".texts.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        else:
            mp4, sc, tx = make(cur, os.path.join(a.out, str(k + 1)))
