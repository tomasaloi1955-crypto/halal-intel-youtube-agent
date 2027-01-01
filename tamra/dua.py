# dua.py — серия шортсов Tamra «Учим дуа»: ребёнок слушает дуа по частям и повторяет.
#
# Дуа и переводы записаны вручную (нейросеть их не сочиняет), текст сверен с Кораном/сборниками.
# Порядок ролика: приветствие → «Послушай» часть 1 → «Теперь повтори» (пауза, полоска заполняется)
# → «Ещё раз» → пауза … по всем частям → «А теперь целиком» ×2 → смысл → призыв в школу.
# Картинка — оазис Tamra (рисунки из tamra/facts.py), без Финика-человечка (её слова 1 янв 2027:
# «Убери снизу человечка»). Голос — Gemini TTS Sulafat
# (lessons.tts). Голосу уходит арабский текст в чтении с остановкой (поле speak), на экране —
# текст с харакатами как в мусхафе (поле ar).
#
# Проверка:
#   python -m tamra.dua --out output/dua --ids ilm
#   TAMRA_LESSON_FAKE_TTS=1 python -m tamra.dua --out output/dua --ids ilm   (без ключа, тишина)
import argparse
import array
import json
import math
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
        "n": 1, "title": "Дуа о знании", "short_translit": "Рабби зидни ильма",
        "when": "Читай его перед учёбой и перед уроками Tamra!",
        "source": "Коран, сура Та-Ха, 20:114",
        "full_ar": "رَبِّ زِدْنِي عِلْمًا", "full_speak": "رَبِّ زِدْنِي عِلْمَا",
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
    "eat_before": {
        "n": 2, "title": "Дуа перед едой", "short_translit": "Бисмиллях",
        "when": "Говори его перед тем, как начать есть.",
        "source": "Абу Дауд 3767, ат-Тирмизи 1858",
        "full_ar": "بِسْمِ اللَّهِ", "full_speak": "بِسْمِ اللَّهْ",
        "full_translit": "Бисмиллях",
        "meaning": "С именем Аллаха!",
        "parts": [
            ("بِسْمِ", "بِسْمِ", "Бисми", "С именем"),
            ("اللَّهِ", "اللَّهْ", "Ллях", "Аллаха!"),
        ],
        "intro": "Ассаляму алейкум! Давай выучим, что говорят перед едой.",
        "meaning_say": "Перед едой мусульмане говорят: с именем Аллаха! Не забывай и ты.",
        "hashtags": ["#дуа", "#дуадлядетей", "#бисмиллях", "#дуапередедой", "#учимдуа"],
    },
    "eat_after": {
        "n": 3, "title": "Дуа после еды", "short_translit": "Альхамду лилляхи ллязи ат‘амани",
        "when": "Говори его, когда поел.",
        "source": "Абу Дауд 4023, ат-Тирмизи 3458",
        "full_ar": "الْحَمْدُ لِلَّهِ الَّذِي أَطْعَمَنِي هَذَا وَرَزَقَنِيهِ مِنْ غَيْرِ حَوْلٍ مِنِّي وَلَا قُوَّةٍ",
        "full_speak": "الْحَمْدُ لِلَّهِ الَّذِي أَطْعَمَنِي هَذَا وَرَزَقَنِيهِ مِنْ غَيْرِ حَوْلٍ مِنِّي وَلَا قُوَّهْ",
        "full_translit": "Альхамду лилляхи ллязи ат‘амани хаза ва разаканихи мин гайри хаулин минни ва ля куввах",
        "meaning": "Хвала Аллаху, который накормил меня этим и дал мне это без моей силы и мощи!",
        "parts": [
            ("الْحَمْدُ لِلَّهِ", "الْحَمْدُ لِلَّهِ", "Альхамду лилляхи", "Хвала Аллаху,"),
            ("الَّذِي أَطْعَمَنِي هَذَا", "الَّذِي أَطْعَمَنِي هَذَا", "ллязи ат‘амани хаза", "который накормил меня этим"),
            ("وَرَزَقَنِيهِ", "وَرَزَقَنِيهِ", "ва разаканихи", "и дал мне это"),
            ("مِنْ غَيْرِ حَوْلٍ مِنِّي", "مِنْ غَيْرِ حَوْلٍ مِنِّي", "мин гайри хаулин минни", "без моей силы"),
            ("وَلَا قُوَّةٍ", "وَلَا قُوَّهْ", "ва ля куввах", "и без моей мощи!"),
        ],
        "intro": "Ассаляму алейкум! Поел? Давай выучим дуа после еды.",
        "meaning_say": "Это дуа значит: хвала Аллаху, который накормил меня и дал мне эту еду.",
        "hashtags": ["#дуа", "#дуадлядетей", "#дуапослееды", "#исламдлядетей", "#учимдуа"],
    },
    "sleep": {
        "n": 4, "title": "Дуа перед сном", "short_translit": "Бисмика Ллахумма амуту ва ахья",
        "when": "Говори его, когда ложишься спать.",
        "source": "аль-Бухари 6312",
        "full_ar": "بِاسْمِكَ اللَّهُمَّ أَمُوتُ وَأَحْيَا", "full_speak": "بِاسْمِكَ اللَّهُمَّ أَمُوتُ وَأَحْيَا",
        "full_translit": "Бисмика Ллахумма амуту ва ахья",
        "meaning": "С Твоим именем, о Аллах, я умираю и оживаю.",
        "parts": [
            ("بِاسْمِكَ اللَّهُمَّ", "بِاسْمِكَ اللَّهُمَّ", "Бисмика Ллахумма", "С Твоим именем, о Аллах,"),
            ("أَمُوتُ", "أَمُوتُ", "амуту", "я умираю"),
            ("وَأَحْيَا", "وَأَحْيَا", "ва ахья", "и оживаю."),
        ],
        "intro": "Ассаляму алейкум! Давай выучим дуа перед сном.",
        "meaning_say": "Это дуа говорил Пророк, да благословит его Аллах и приветствует, когда ложился спать. Говори его и ты.",
        "hashtags": ["#дуа", "#дуадлядетей", "#дуапередсном", "#исламдлядетей", "#учимдуа"],
    },
    "wake": {
        "n": 5, "title": "Дуа после сна", "short_translit": "Альхамду лилляхи ллязи ахьяна",
        "when": "Говори его, когда просыпаешься.",
        "source": "аль-Бухари 6312",
        "full_ar": "الْحَمْدُ لِلَّهِ الَّذِي أَحْيَانَا بَعْدَ مَا أَمَاتَنَا وَإِلَيْهِ النُّشُورُ",
        "full_speak": "الْحَمْدُ لِلَّهِ الَّذِي أَحْيَانَا بَعْدَ مَا أَمَاتَنَا وَإِلَيْهِ النُّشُورْ",
        "full_translit": "Альхамду лилляхи ллязи ахьяна ба‘да ма аматана ва иляйхи ннушур",
        "meaning": "Хвала Аллаху, который оживил нас после того, как умертвил, и к Нему воскрешение.",
        "parts": [
            ("الْحَمْدُ لِلَّهِ الَّذِي أَحْيَانَا", "الْحَمْدُ لِلَّهِ الَّذِي أَحْيَانَا", "Альхамду лилляхи ллязи ахьяна", "Хвала Аллаху, который оживил нас"),
            ("بَعْدَ مَا أَمَاتَنَا", "بَعْدَ مَا أَمَاتَنَا", "ба‘да ма аматана", "после того, как умертвил"),
            ("وَإِلَيْهِ النُّشُورُ", "وَإِلَيْهِ النُّشُورْ", "ва иляйхи ннушур", "и к Нему воскрешение."),
        ],
        "intro": "Ассаляму алейкум! Проснулся? Давай выучим дуа после сна.",
        "meaning_say": "Сон похож на маленькую смерть, а утром Аллах снова дарит нам жизнь. Скажи за это спасибо Аллаху!",
        "hashtags": ["#дуа", "#дуадлядетей", "#дуапослесна", "#исламдлядетей", "#учимдуа"],
    },
    "home_leave": {
        "n": 6, "title": "Дуа при выходе из дома", "short_translit": "Бисмилляхи таваккяльту ‘аля Ллах",
        "when": "Говори его, когда выходишь из дома.",
        "source": "Абу Дауд 5095, ат-Тирмизи 3426",
        "full_ar": "بِسْمِ اللَّهِ تَوَكَّلْتُ عَلَى اللَّهِ وَلَا حَوْلَ وَلَا قُوَّةَ إِلَّا بِاللَّهِ",
        "full_speak": "بِسْمِ اللَّهِ تَوَكَّلْتُ عَلَى اللَّهِ وَلَا حَوْلَ وَلَا قُوَّةَ إِلَّا بِاللَّهْ",
        "full_translit": "Бисмилляхи, таваккяльту ‘аля Ллахи, ва ля хауля ва ля куввата илля би-Ллях",
        "meaning": "С именем Аллаха, я уповаю на Аллаха, и нет силы и мощи ни у кого, кроме Аллаха.",
        "parts": [
            ("بِسْمِ اللَّهِ", "بِسْمِ اللَّهْ", "Бисмиллях", "С именем Аллаха,"),
            ("تَوَكَّلْتُ عَلَى اللَّهِ", "تَوَكَّلْتُ عَلَى اللَّهْ", "таваккяльту ‘аля Ллах", "я уповаю на Аллаха,"),
            ("وَلَا حَوْلَ وَلَا قُوَّةَ", "وَلَا حَوْلَ وَلَا قُوَّةَ", "ва ля хауля ва ля куввата", "и нет силы и мощи"),
            ("إِلَّا بِاللَّهِ", "إِلَّا بِاللَّهْ", "илля би-Ллях", "ни у кого, кроме Аллаха."),
        ],
        "intro": "Ассаляму алейкум! Идёшь гулять? Сначала выучим дуа при выходе из дома.",
        "meaning_say": "Это дуа значит: я выхожу с именем Аллаха и надеюсь только на Него.",
        "hashtags": ["#дуа", "#дуадлядетей", "#дуапривыходеиздома", "#исламдлядетей", "#учимдуа"],
    },
    "parents": {
        "n": 7, "title": "Дуа за родителей", "short_translit": "Раббир-хамхума кама раббаяни сагыра",
        "when": "Читай его за маму и папу каждый день.",
        "source": "Коран, сура аль-Исра, 17:24",
        "full_ar": "رَبِّ ارْحَمْهُمَا كَمَا رَبَّيَانِي صَغِيرًا", "full_speak": "رَبِّ ارْحَمْهُمَا كَمَا رَبَّيَانِي صَغِيرَا",
        "full_translit": "Раббир-хамхума кама раббаяни сагыра",
        "meaning": "Господи, помилуй их, как они растили меня маленьким!",
        "parts": [
            ("رَبِّ ارْحَمْهُمَا", "رَبِّ ارْحَمْهُمَا", "Раббир-хамхума", "Господи, помилуй их,"),
            ("كَمَا رَبَّيَانِي", "كَمَا رَبَّيَانِي", "кама раббаяни", "как они растили меня"),
            ("صَغِيرًا", "صَغِيرَا", "сагыра", "маленьким!"),
        ],
        "intro": "Ассаляму алейкум! Давай выучим дуа за маму и папу.",
        "meaning_say": "Это дуа из Корана: Господи, помилуй маму и папу, как они растили меня маленьким!",
        "hashtags": ["#дуа", "#дуадлядетей", "#дуазародителей", "#исламдлядетей", "#учимдуа"],
    },
    "sharh": {
        "n": 8, "title": "Дуа, чтобы было легче", "short_translit": "Раббиш-рах ли садри",
        "when": "Читай его перед трудным делом, уроком или экзаменом.",
        "source": "Коран, сура Та-Ха, 20:25–26",
        "full_ar": "رَبِّ اشْرَحْ لِي صَدْرِي وَيَسِّرْ لِي أَمْرِي", "full_speak": "رَبِّ اشْرَحْ لِي صَدْرِي وَيَسِّرْ لِي أَمْرِي",
        "full_translit": "Раббиш-рах ли садри ва яссир ли амри",
        "meaning": "Господи, раскрой мне мою грудь и облегчи мне моё дело!",
        "parts": [
            ("رَبِّ اشْرَحْ لِي", "رَبِّ اشْرَحْ لِي", "Раббиш-рах ли", "Господи, раскрой мне"),
            ("صَدْرِي", "صَدْرِي", "садри", "мою грудь"),
            ("وَيَسِّرْ لِي أَمْرِي", "وَيَسِّرْ لِي أَمْرِي", "ва яссир ли амри", "и облегчи мне моё дело!"),
        ],
        "intro": "Ассаляму алейкум! Трудное дело впереди? Давай выучим дуа, чтобы было легче.",
        "meaning_say": "Так просил Аллаха пророк Муса, мир ему, перед трудным делом. Проси и ты!",
        "hashtags": ["#дуа", "#дуадлядетей", "#раббишрахлисадри", "#исламдлядетей", "#учимдуа"],
    },
    "hasana": {
        "n": 9, "title": "Дуа о добре", "short_translit": "Раббана атина фид-дунья хасана",
        "when": "Это дуа можно читать всегда, и в намазе тоже.",
        "source": "Коран, сура аль-Бакара, 2:201",
        "full_ar": "رَبَّنَا آتِنَا فِي الدُّنْيَا حَسَنَةً وَفِي الْآخِرَةِ حَسَنَةً وَقِنَا عَذَابَ النَّارِ",
        "full_speak": "رَبَّنَا آتِنَا فِي الدُّنْيَا حَسَنَةً وَفِي الْآخِرَةِ حَسَنَةً وَقِنَا عَذَابَ النَّارْ",
        "full_translit": "Раббана атина фид-дунья хасанатан ва фил-ахырати хасанатан ва кына ‘азабан-нар",
        "meaning": "Господь наш, дай нам добро в этой жизни и добро в Последней жизни и защити нас от Огня!",
        "parts": [
            ("رَبَّنَا آتِنَا فِي الدُّنْيَا حَسَنَةً", "رَبَّنَا آتِنَا فِي الدُّنْيَا حَسَنَهْ", "Раббана атина фид-дунья хасана", "Господь наш, дай нам добро в этой жизни"),
            ("وَفِي الْآخِرَةِ حَسَنَةً", "وَفِي الْآخِرَةِ حَسَنَهْ", "ва фил-ахырати хасана", "и добро в Последней жизни"),
            ("وَقِنَا عَذَابَ النَّارِ", "وَقِنَا عَذَابَ النَّارْ", "ва кына ‘азабан-нар", "и защити нас от Огня!"),
        ],
        "intro": "Ассаляму алейкум! Давай выучим одно из самых любимых дуа.",
        "meaning_say": "Это дуа из Корана: мы просим у Аллаха добро в этой жизни и в Последней.",
        "hashtags": ["#дуа", "#дуадлядетей", "#раббанаатина", "#исламдлядетей", "#учимдуа"],
    },
    "sneeze": {
        "n": 10, "title": "Что говорят, когда чихнул", "short_translit": "Альхамду лиЛлях — ярхамукаЛлах",
        "when": "Чихнул — скажи «Альхамду лиЛлях». Тебе ответят «ярхамукаЛлах», а ты — «яхдикумуЛлах».",
        "source": "аль-Бухари 6224",
        "full_ar": "الْحَمْدُ لِلَّهِ يَرْحَمُكَ اللَّهُ يَهْدِيكُمُ اللَّهُ وَيُصْلِحُ بَالَكُمْ",
        "full_speak": "الْحَمْدُ لِلَّهْ. يَرْحَمُكَ اللَّهْ. يَهْدِيكُمُ اللَّهُ وَيُصْلِحُ بَالَكُمْ",
        "full_translit": "Альхамду лиЛлях. ЯрхамукаЛлах. ЯхдикумуЛлаху ва юслиху балякум",
        "meaning": "Хвала Аллаху! — Да помилует тебя Аллах! — Да наставит вас Аллах и приведёт в порядок ваши дела!",
        "parts": [
            ("الْحَمْدُ لِلَّهِ", "الْحَمْدُ لِلَّهْ", "Альхамду лиЛлях", "Чихнул: «Хвала Аллаху!»"),
            ("يَرْحَمُكَ اللَّهُ", "يَرْحَمُكَ اللَّهْ", "ЯрхамукаЛлах", "Тебе: «Да помилует тебя Аллах!»"),
            ("يَهْدِيكُمُ اللَّهُ وَيُصْلِحُ بَالَكُمْ", "يَهْدِيكُمُ اللَّهُ وَيُصْلِحُ بَالَكُمْ", "ЯхдикумуЛлаху ва юслиху балякум", "Ты: «Да наставит вас Аллах и исправит ваши дела!»"),
        ],
        "intro": "Ассаляму алейкум! Апчхи! А ты знаешь, что говорят, когда чихнул?",
        "meaning_say": "Чихнул — хвали Аллаха. Тебе пожелают милости, а ты пожелай в ответ добра.",
        "hashtags": ["#дуа", "#дуадлядетей", "#альхамдулиллях", "#исламдлядетей", "#учимдуа"],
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
    cue_dir = os.getenv("TAMRA_DUA_CUES") or os.path.join(os.path.dirname(wd), "cues")
    os.makedirs(cue_dir, exist_ok=True)

    def c(key, text, style=None):
        if key not in cl:
            d = cue_dir if key in CUES else wd  # общие фразы («Послушай»…) — один раз на всю серию
            cl[key] = _clip(text, os.path.join(d, f"v_{key}.wav"), style)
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
        if isinstance(ar, list):  # строки заданы заранее (целиком — по частям дуа)
            size = ar_size
            while size > 64 and max(d0.textlength(r, font=font(size, arabic=True)) for r in ar) > inner:
                size -= 4
            fa, rows = font(size, arabic=True), ar
        else:
            f, rows = fit(ar, inner, 2, ar_size, min_size=80)
            fa = font(f.size, arabic=True)
        for row in rows:
            items.append(("t", row, fa, DARK_INK, int(fa.size * 1.45)))
    if translit:
        f, rows = fit(translit, inner, 2, 72, min_size=48)
        for row in rows:
            items.append(("t", row, f, GREEN_D, int(f.size * 1.3)))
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


def _full_rows(dua, size=104, max_w=W - 230):
    """Дуа целиком — строками по границам частей (не рвём часть посередине)."""
    d0 = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    f = font(size, arabic=True)
    rows = []
    for ar, *_ in dua["parts"]:
        if rows and d0.textlength(rows[-1] + " " + ar, font=f) <= max_w:
            rows[-1] += " " + ar
        else:
            rows.append(ar)
    return rows


def _bubble(text):
    f = font(56, "ExtraBold")
    d0 = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    tw = d0.textlength(text, font=f)
    im = Image.new("RGBA", (int(tw) + 110, 110), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, im.width - 1, 109), radius=55, fill=(255, 255, 255, 245))
    _txt(d, (im.width / 2, 55), text, f, GREEN_D)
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
        elif sc in ("whole", "whole_rep", "intro", "meaning"):
            for size in (104, 92, 80, 70, 62):  # длинное дуа — мельче, чтобы карточка влезла
                rows = _full_rows(dua, size)
                if sc == "intro":
                    card = _card(dua["title"], rows, dua["full_translit"], dua["source"], ar_size=size)
                elif sc == "meaning":
                    card = _card(dua["source"], rows, dua["meaning"], "", ar_size=size,
                                 extra=[(dua["when"], 48, DARK_INK)])
                else:
                    card = _card("Целиком", rows, dua["full_translit"], dua["meaning"],
                                 bar=bar if bar is not None else 0, ar_size=size)
                if card.height <= 1080:
                    break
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
    listen_b = _bubble("Слушай…")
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
        # внизу без персонажей: финики на песке слегка подпрыгивают, в паузу — «Твоя очередь!»
        for j, (x, y) in enumerate(((330, 1760), (470, 1800), (610, 1765), (750, 1805))):
            hop = int(10 * max(0.0, math.sin(t * 3 + j * 1.3)))
            fr.alpha_composite(facts.sprite("date", 70), (x, y - hop))
        if e["kind"] == "pause" and t <= e["end"]:
            sc_ = 1.0 + 0.06 * math.sin(t * 6)
            bb = bubble.resize((int(bubble.width * sc_), int(bubble.height * sc_)))
            fr.alpha_composite(bb, (W // 2 - bb.width // 2, 1610 - bb.height // 2))
        elif talking and e.get("ar_on"):
            fr.alpha_composite(listen_b, (W // 2 - listen_b.width // 2, 1555))
        proc.stdin.write(fr.convert("RGB").tobytes())
    proc.stdin.close()
    proc.wait()
    if proc.returncode:
        raise RuntimeError("ffmpeg не собрал ролик")
    return mp4, round(total, 1)


def texts_for(dua):
    tags = list(dua["hashtags"]) + ["#tamraschool", "#онлайншкола"]
    caption = (f"{dua['title']}: {dua['full_ar']}\n«{dua['full_translit']}».\n"
               f"Смысл: {dua['meaning']} ({dua['source']}).\n"
               f"Слушай по частям и повторяй вслух. {dua['when']}\n\n"
               "Уроки с Хадижей, Марьям и другими учителями Tamra School."
               f"\n\n👉 Неделя бесплатно в боте школы:\nhttps://t.me/{lessons.SCHOOL_BOT}")
    return {"hook": dua["title"], "title": f"{dua['title']}: {dua['short_translit']} | Учим дуа с Tamra"[:95],
            "caption": caption, "hashtags": tags[:10], "subtitles": []}


def by_n(n):
    return next(d for d in DUAS.values() if d["n"] == int(n))


def build_dua(did, out_dir):
    dua = by_n(did) if str(did).isdigit() else DUAS[did]
    wd = os.path.join(out_dir, f"dua_{dua['n']:02d}_work")
    mp4 = os.path.join(out_dir, f"dua_{dua['n']:02d}.mp4")
    path, total = build(dua, wd, mp4)
    with open(mp4 + ".texts.json", "w", encoding="utf-8") as f:
        json.dump({"tamra": texts_for(dua), "voice": lessons.last_tts_key, "seconds": total},
                  f, ensure_ascii=False, indent=1)
    print(f"[DUA] {dua['n']} {dua['title']}: {path}, {total} с, голос: {lessons.last_tts_key}")
    return path


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join("output", "dua"))
    ap.add_argument("--ids", default="ilm")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    for x in a.ids.split(","):
        build_dua(x.strip(), a.out)
