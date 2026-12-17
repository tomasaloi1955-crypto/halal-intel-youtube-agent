# video_maker.py — Veo 3 + Pexels + Pixabay
import requests
import os
import io
import re
import time
import random
import subprocess
from PIL import Image, ImageDraw, ImageFont
from dotenv import load_dotenv
import google.generativeai as genai

from people_filter import keep_if_clean  # жёсткий запрет людей в стоковых кадрах

load_dotenv()

PEXELS_API_KEY = os.getenv("PEXELS_API_KEY")
PIXABAY_API_KEY = os.getenv("PIXABAY_API_KEY", "")
OUTPUT_DIR = "output"

# Шрифты с поддержкой кириллицы — кросс-платформенно (Windows / Linux / Mac)
_FONT_CANDIDATES = {
    True: [  # bold — сначала вшитый современный Montserrat (одинаково на ПК и в облаке)
        "brand/fonts/Montserrat-ExtraBold.ttf",
        "brand/fonts/Montserrat-Bold.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    ],
    False: [  # regular
        "brand/fonts/Montserrat-Bold.ttf",
        "C:/Windows/Fonts/arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
    ],
}


def load_font(size, bold=False):
    for path in _FONT_CANDIDATES[bold]:
        try:
            return ImageFont.truetype(path, size)
        except Exception:
            continue
    return ImageFont.load_default()


# Ссылка на ТГ-канал — плашка внизу каждого Shorts
TG_CHANNEL = "t.me/Halalaifreya"
# Короткий баннер — влезает в кадр шортса (720px), современный синий шрифт
AUTOMATION_BANNER = "БИЗНЕС НА АВТОПИЛОТЕ"
BANNER_BLUE = "0x2E9BFF"  # модный электрик-синий (ffmpeg 0xRRGGBB)

# Аватар робота-талисмана — постоянный знак канала в кадре Shorts (см. make_robot_avatar.py).
# Слева, ниже верхнего баннера (y=120) и не пересекается с лого брендов (справа, y=230)
# и с титрами (внизу, y=h-270).
BRAND_AVATAR = os.path.join("brand", "robot_avatar.png")
AVATAR_H = 168
AVATAR_X = 36
AVATAR_Y = 250


def _ffmpeg_fontfile():
    """
    Шрифт для drawtext. Двоеточие диска (C:) ломает парсер фильтра ffmpeg,
    поэтому копируем шрифт в output/_font.ttf и отдаём относительный путь без двоеточия.
    """
    dst = os.path.join(OUTPUT_DIR, "_font.ttf")
    try:
        if not os.path.exists(dst):
            import shutil
            for src in _FONT_CANDIDATES[True] + _FONT_CANDIDATES[False]:
                if os.path.exists(src):
                    os.makedirs(OUTPUT_DIR, exist_ok=True)
                    shutil.copyfile(src, dst)
                    break
        if os.path.exists(dst):
            return dst.replace("\\", "/")
    except Exception as e:
        print(f"[FONT] Не удалось подготовить шрифт для надписей: {e}")
    return None


def _next_shorts_index():
    """Счётчик выпущенных Shorts — нужен чтобы баннер про автоматизацию шёл через раз."""
    p = os.path.join(OUTPUT_DIR, ".shorts_count")
    n = 0
    try:
        if os.path.exists(p):
            n = int((open(p).read().strip() or "0"))
    except Exception:
        n = 0
    n += 1
    try:
        os.makedirs(OUTPUT_DIR, exist_ok=True)
        with open(p, "w") as f:
            f.write(str(n))
    except Exception:
        pass
    return n


def _build_overlay_filter(add_automation):
    """drawtext-оверлеи для Shorts: ТГ-канал снизу всегда, автоматизация — опционально (через раз)."""
    font = _ffmpeg_fontfile()
    if not font:
        return None
    parts = [
        # ТГ-канал снизу — Montserrat, тонкая тёмная плашка
        f"drawtext=fontfile={font}:text='{TG_CHANNEL}':"
        f"fontcolor=white:fontsize=32:box=1:boxcolor=black@0.5:boxborderw=16:"
        f"borderw=1:bordercolor=black@0.6:x=(w-text_w)/2:y=h-text_h-60"
    ]
    if add_automation:
        # Верхний баннер: короткий, синий-электрик, современный шрифт, с обводкой чтобы читался на любом фоне.
        # fontsize=42: текст ~600px + плашка ≈ 650px < 720px — с комфортным отступом от краёв.
        parts.append(
            f"drawtext=fontfile={font}:text='{AUTOMATION_BANNER}':"
            f"fontcolor={BANNER_BLUE}:fontsize=42:box=1:boxcolor=black@0.45:boxborderw=20:"
            f"borderw=3:bordercolor=white@0.85:x=(w-text_w)/2:y=120"
        )
    return ",".join(parts)


def _build_shorts_overlay(add_automation, logos, duration, w, h):
    """Оверлеи Shorts: drawtext (ТГ снизу + баннер сверху), постоянный аватар ведущей
    слева и лого брендов картинкой в правом углу.

    Аватар робота висит весь ролик: канал безликий (сток + титры), и одинаковый
    персонаж в углу — единственное, что даёт узнавание «это Халяль Интеллидженс»
    без съёмки живого человека. Файл делается разово через make_robot_avatar.py;
    нет файла — просто пропускаем, рендер не ломается."""
    draw = _build_overlay_filter(add_automation)  # цепочка drawtext или None
    logos = (logos or [])[:2]  # на маленьком экране максимум 2 знака
    avatar = BRAND_AVATAR if os.path.exists(BRAND_AVATAR) else None
    segs, inputs, cur = [], [], "0:v"
    idx = 2  # входы pass2: 0=montage, 1=audio, 2..=картинки-оверлеи
    if draw:
        segs.append(f"[{cur}]{draw}[txt]")
        cur = "txt"
    if avatar:
        inputs += ["-i", avatar]
        segs.append(f"[{idx}:v]scale=-1:{AVATAR_H}[av]")
        segs.append(f"[{cur}][av]overlay={AVATAR_X}:{AVATAR_Y}[avo]")
        cur = "avo"
        idx += 1
    for k, logo in enumerate(logos):
        inputs += ["-i", logo]
        a = max(1.0, (k + 1) * duration / (len(logos) + 1) - 2.0)
        b = a + 4.5
        segs.append(f"[{idx}:v]scale=-1:120[lg{k}]")
        segs.append(f"[{cur}][lg{k}]overlay=W-w-40:230:"
                    f"enable='between(t,{a:.1f},{b:.1f})'[ov{k}]")
        cur = f"ov{k}"
        idx += 1
    if not segs:
        return None, []
    segs[-1] = re.sub(rf"\[{cur}\]$", "[outv]", segs[-1])
    return ";".join(segs), inputs

# ---- ТЕХНО b-roll (канал про технологии): роботы, компьютеры, ИИ, чипы, техно-города, машины ----
BROLL_QUERIES = [
    "robot automation factory", "robotic arm assembly",
    "artificial intelligence visualization", "ai neural network abstract",
    "computer code programming screen", "software interface ui animation",
    "data center server room", "semiconductor microchip macro", "circuit board macro",
    "futuristic technology hologram", "digital particles glowing network",
    "self driving electric car", "tesla electric car", "drone flying technology",
    "dubai futuristic skyline night", "shanghai china city night lights",
    "smart city technology aerial", "automated warehouse robots",
    "glowing cpu processor macro", "abstract data flow visualization",
    "smartphone app interface close up", "laptop keyboard code close up",
]


# Доп. тематические техно-запросы по ключевым словам новости/урока
def _sanitize_keyword(kw):
    """Выкидывает из ключа «людские»/«здоровье» слова. Возвращает очищенную строку или ''."""
    kw = (kw or "").lower().strip()
    words = [w for w in re.split(r"[\s,]+", kw) if w and w not in BANNED_QUERY_WORDS]
    return " ".join(words).strip()


def _topical_tech(keywords):
    """Тематические ОБЪЕКТНЫЕ запросы по смыслу новости: тема + техно-модификатор, без людей."""
    out = []
    for kw in (keywords or []):
        clean = _sanitize_keyword(kw)
        if clean:
            out.append(f"{clean} {random.choice(OBJECT_MODIFIERS)}")
    return out


def _dt_escape(text):
    """Готовит текст для drawtext: убирает символы, ломающие фильтр ffmpeg."""
    text = text.replace("\\", " ").replace("'", " ").replace(":", " ")
    text = text.replace("%", " процентов ").replace('"', " ")
    text = re.sub(r"[#@{}\[\]]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def generate_captions(script_text, n=10):
    """Gemini делает короткие подписи-акценты (2-4 слова) для ключевых моментов."""
    try:
        genai.configure(api_key=os.getenv("GEMINI_API_KEY"))
        m = genai.GenerativeModel("gemini-2.5-flash")
        p = (f"Из текста сделай ровно {n} КОРОТКИХ подписей для экрана (2-4 слова каждая), "
             f"КАПСОМ, без кавычек и нумерации, по одной на строке. Это ключевые моменты по порядку:\n\n"
             f"{script_text[:4000]}")
        r = m.generate_content(p)
        lines = [_dt_escape(l).upper() for l in r.text.splitlines() if l.strip()]
        lines = [l for l in lines if 2 <= len(l) <= 40][:n]
        return lines
    except Exception as e:
        print(f"[CAPTIONS] {e}")
        return []


def _captions_drawtext(captions, duration, w, h):
    """Цепочка drawtext: крупная подпись по очереди в свой временной слот."""
    font = _ffmpeg_fontfile()
    if not font or not captions:
        return None
    slot = duration / len(captions)
    fs = 56 if w >= 1280 else 48
    y = h - 175 if w >= 1280 else h - 270
    parts = []
    for i, cap in enumerate(captions):
        txt = _dt_escape(cap.upper())[:40]
        if not txt:
            continue
        a = i * slot + 0.4
        b = a + min(slot - 0.8, 4.0)
        parts.append(
            f"drawtext=fontfile={font}:text='{txt}':fontcolor=0xFFDD40:fontsize={fs}:"
            f"box=1:boxcolor=black@0.6:boxborderw=18:x=(w-text_w)/2:y={y}:"
            f"enable='between(t,{a:.1f},{b:.1f})'"
        )
    return ",".join(parts) if parts else None


# ---- Лого брендов: показываем фирменный знак при упоминании ----
BRAND_DOMAINS = {
    "telegram": "telegram.org", "телеграм": "telegram.org", "тг ": "telegram.org",
    "whatsapp": "whatsapp.com", "вотсап": "whatsapp.com", "ватсап": "whatsapp.com",
    "instagram": "instagram.com", "инстаграм": "instagram.com",
    "openai": "openai.com", "chatgpt": "openai.com", "чат gpt": "openai.com", "чатгпт": "openai.com",
    "altman": "openai.com", "альтман": "openai.com",
    "youtube": "youtube.com", "ютуб": "youtube.com",
    "gemini": "google.com", "google": "google.com", "гугл": "google.com",
    "deepmind": "deepmind.com", "pichai": "google.com", "пичаи": "google.com",
    "anthropic": "anthropic.com", "claude": "anthropic.com", "клод": "anthropic.com",
    "apple": "apple.com", "эпл": "apple.com", "айфон": "apple.com", "iphone": "apple.com",
    "тим кук": "apple.com", "cook": "apple.com",
    " hp ": "hp.com", "hewlett": "hp.com",
    "microsoft": "microsoft.com", "майкрософт": "microsoft.com", "copilot": "microsoft.com",
    "gates": "microsoft.com", "гейтс": "microsoft.com",
    "tesla": "tesla.com", "тесла": "tesla.com",
    "nvidia": "nvidia.com", "нвидиа": "nvidia.com", "huang": "nvidia.com", "хуанг": "nvidia.com",
    "samsung": "samsung.com", "самсунг": "samsung.com",
    " meta ": "meta.com", "facebook": "meta.com", "цукерберг": "meta.com", "zuckerberg": "meta.com",
    "tiktok": "tiktok.com", "тикток": "tiktok.com",
    # люди → бренд компании (показываем фирменный знак)
    "amazon": "amazon.com", "амазон": "amazon.com", "aws": "amazon.com",
    "bezos": "amazon.com", "безос": "amazon.com",
    "musk": "tesla.com", "маск": "tesla.com", "spacex": "spacex.com", "спейсикс": "spacex.com",
    " xai": "x.ai", "grok": "x.ai", "грок": "x.ai",
    "intel": "intel.com", "интел": "intel.com", "amd": "amd.com",
    "sony": "sony.com", "сони": "sony.com",
    "deepseek": "deepseek.com", "дипсик": "deepseek.com",
    "mistral": "mistral.ai", "perplexity": "perplexity.ai", "midjourney": "midjourney.com",
    "boston dynamics": "bostondynamics.com", "бостон дайнамикс": "bostondynamics.com",
}

# Слова, которые НЕ должны попадать в поиск видеоряда (люди/тело/здоровье и т.п.) —
# канал про технику: минимум людей, никаких «учёных»/«докторов»/«тела».
BANNED_QUERY_WORDS = {
    "people", "person", "man", "woman", "women", "men", "girl", "boy", "human", "face",
    "body", "portrait", "model", "crowd", "team", "doctor", "nurse", "patient", "health",
    "healthcare", "medical", "medicine", "hospital", "fitness", "gym", "yoga", "beauty",
    "scientist", "laboratory", "lab", "student", "teacher", "worker", "hands", "smile",
    "человек", "люди", "женщина", "мужчина", "девушка", "врач", "здоровье", "учёный", "ученый",
}
# Чем заменяем/дополняем тематику, чтобы кадр был про технику, а не про людей.
OBJECT_MODIFIERS = ["technology", "robot", "abstract 3d render", "close up macro"]


def _logo_chip(im, size=132, pad=20, radius=26):
    """Лого на белой скруглённой плашке — выглядит аккуратно при любом исходнике."""
    im = im.convert("RGBA")
    lw, lh = im.size
    scale = (size - 2 * pad) / max(lw, lh)
    im = im.resize((max(1, int(lw * scale)), max(1, int(lh * scale))), Image.LANCZOS)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, size - 1, size - 1], radius=radius, fill=255)
    card = Image.composite(Image.new("RGBA", (size, size), (255, 255, 255, 255)),
                           Image.new("RGBA", (size, size), (255, 255, 255, 0)), mask)
    card.alpha_composite(im, ((size - im.size[0]) // 2, (size - im.size[1]) // 2))
    return card


def fetch_brand_logos(script_text, slug, max_logos=3):
    """Делает лого-бейджи упомянутых брендов (favicon → белая плашка). Фирменный знак ТГ и т.п."""
    text = " " + script_text.lower() + " "
    found, seen = [], set()
    for kw, domain in BRAND_DOMAINS.items():
        if len(found) >= max_logos:
            break
        if kw in text and domain not in seen:
            seen.add(domain)
            try:
                r = requests.get(
                    f"https://www.google.com/s2/favicons?domain={domain}&sz=128", timeout=15)
                if r.status_code != 200 or len(r.content) < 200:
                    continue
                chip = _logo_chip(Image.open(io.BytesIO(r.content)))
                path = os.path.join(OUTPUT_DIR, f"{slug}_logo_{len(found)}.png")
                chip.save(path)
                found.append(path)
            except Exception as e:
                print(f"[LOGO] {domain}: {e}")
    if found:
        print(f"[LOGO] Бренды на экране: {[os.path.basename(p) for p in found]}")
    return found


def _build_long_overlay(captions, logos, duration, w, h):
    """Собирает filter_complex для длинного видео: подписи + лого. Возвращает (filter, доп.входы)."""
    cap = _captions_drawtext(captions, duration, w, h)
    logos = logos or []
    inputs, segs, cur = [], [], "0:v"

    if cap:
        segs.append(f"[{cur}]{cap}[capv]")
        cur = "capv"

    for k, logo in enumerate(logos):
        idx = 2 + k  # входы: 0=montage, 1=audio, 2..=лого
        inputs += ["-i", logo]
        a = max(1.0, (k + 1) * duration / (len(logos) + 1) - 2.5)
        b = a + 5.0
        segs.append(f"[{idx}:v]scale=-1:120[lg{k}]")
        segs.append(f"[{cur}][lg{k}]overlay=W-w-45:45:"
                    f"enable='between(t,{a:.1f},{b:.1f})'[ov{k}]")
        cur = f"ov{k}"

    if not segs:
        return None, []

    # Переименовываем последнюю выходную метку в [outv]
    segs[-1] = re.sub(rf"\[{cur}\]$", "[outv]", segs[-1])
    return ";".join(segs), inputs


# Сцены для Veo 3 по теме
VEO3_SCENE_PROMPTS = {
    "openai":     "Futuristic AI neural network glowing blue circuits, cinematic, 4K",
    "anthropic":  "Abstract AI consciousness golden light particles flowing, cinematic",
    "chatgpt":    "Digital conversation interface holographic display, dark background, cinematic",
    "claude":     "Elegant AI assistant golden amber light, neural patterns, cinematic",
    "gemini":     "Google DeepMind AI colorful data streams, cinematic 4K",
    "robot":      "Humanoid robot in modern office, photorealistic, cinematic",
    "автоматизация": "Business automation workflow glowing connections, dark background, cinematic",
    "бизнес":     "Modern entrepreneur using AI holographic display, cinematic",
    "цветочный":  "Beautiful flower shop with digital ordering system, warm lighting, cinematic",
    "салон":      "Modern beauty salon with digital booking system, cinematic",
    "default":    "Futuristic AI technology abstract visualization, dark background, golden light, cinematic 4K",
}


def detect_scene_prompt(keywords, script_text=""):
    text = " ".join(keywords).lower() + " " + script_text[:300].lower()
    for key, prompt in VEO3_SCENE_PROMPTS.items():
        if key != "default" and key in text:
            return prompt
    return VEO3_SCENE_PROMPTS["default"]


def generate_veo3_clip(prompt, output_path, max_wait=120):
    """Generate video clip using Google Veo 3 via Gemini API."""
    try:
        genai.configure(api_key=os.getenv("GEMINI_API_KEY"))

        print(f"[VEO3] Генерирую клип: {prompt[:60]}...")

        # Use Veo 3 via Gemini
        model = genai.ImageGenerationModel("veo-003")
        operation = model.generate_videos(
            prompt=prompt,
            config=genai.GenerateVideosConfig(
                aspect_ratio="16:9",
                duration_seconds=8,
                number_of_videos=1,
            )
        )

        # Wait for completion
        start = time.time()
        while not operation.done:
            if time.time() - start > max_wait:
                print("[VEO3] Timeout — переключаемся на Pexels")
                return None
            time.sleep(5)
            operation.refresh()

        if operation.result and operation.result.generated_videos:
            video = operation.result.generated_videos[0]
            os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
            with open(output_path, "wb") as f:
                f.write(video.video.video_bytes)
            print(f"[VEO3] Клип сохранён: {output_path}")
            return output_path

    except Exception as e:
        print(f"[VEO3] Ошибка: {e} — переключаемся на Pexels")
    return None


def fetch_pexels_videos(query, count=8):
    clips = []
    headers = {"Authorization": PEXELS_API_KEY}
    try:
        url = (f"https://api.pexels.com/videos/search?query={query}"
               f"&per_page=15&orientation=landscape&size=medium")
        resp = requests.get(url, headers=headers, timeout=15)
        data = resp.json()
        for video in data.get("videos", []):
            for vf in video.get("video_files", []):
                if vf.get("quality") in ["hd", "sd"] and vf.get("width", 0) >= 1280:
                    clips.append({"url": vf["link"]})
                    break
            if len(clips) >= count:
                break
    except Exception as e:
        print(f"[PEXELS] Error: {e}")
    return clips


def fetch_diverse_clips(queries, target, slug):
    """Качает МНОГО уникальных предметных клипов из разных запросов — чтобы видео не повторялось."""
    paths, seen = [], set()
    for q in queries:
        if len(paths) >= target:
            break
        for clip in fetch_pexels_videos(q, count=6):
            u = clip["url"]
            if u in seen:
                continue
            seen.add(u)
            p = os.path.join(OUTPUT_DIR, f"{slug}_bc_{len(paths)}.mp4")
            if keep_if_clean(download_media(u, p)):
                paths.append(p)
            if len(paths) >= target:
                break
    print(f"[VIDEO] Собрано уникальных клипов: {len(paths)} (цель {target})")
    return paths


def fetch_pexels_photos(query, count=3):
    photos = []
    headers = {"Authorization": PEXELS_API_KEY}
    try:
        url = f"https://api.pexels.com/v1/search?query={query}&per_page=5&orientation=landscape"
        resp = requests.get(url, headers=headers, timeout=15)
        data = resp.json()
        for photo in data.get("photos", []):
            src = photo.get("src", {})
            img_url = src.get("large2x") or src.get("large")
            if img_url:
                photos.append({"url": img_url})
            if len(photos) >= count:
                break
    except Exception as e:
        print(f"[PEXELS PHOTO] Error: {e}")
    return photos


def download_media(url, path):
    try:
        resp = requests.get(url, stream=True, timeout=30)
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "wb") as f:
            for chunk in resp.iter_content(chunk_size=8192):
                f.write(chunk)
        return path
    except Exception as e:
        print(f"[DOWNLOAD] Error: {e}")
        return None


def photo_to_video(photo_path, duration=5, output_path=None):
    if not output_path:
        output_path = photo_path.rsplit(".", 1)[0] + "_vid.mp4"
    cmd = [
        "ffmpeg", "-y", "-loop", "1", "-i", photo_path,
        "-vf", f"scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,zoompan=z='min(zoom+0.001,1.3)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={duration*24}:s=1280x720,fps=24",
        "-t", str(duration), "-c:v", "libx264", "-preset", "ultrafast", "-crf", "26",
        "-pix_fmt", "yuv420p", output_path
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, timeout=120)
        if result.returncode == 0:
            return output_path
    except Exception as e:
        print(f"[KEN BURNS] Error: {e}")
    return None


def create_title_card(text, output_path):
    try:
        img = Image.new("RGB", (1920, 1080), color=(5, 5, 20))
        draw = ImageDraw.Draw(img)
        for y in range(1080):
            ratio = y / 1080
            draw.line([(0, y), (1920, y)], fill=(int(5+ratio*15), int(5+ratio*10), int(20+ratio*50)))
        draw.rectangle([0, 0, 8, 1080], fill=(212, 175, 55))
        font = load_font(80, bold=True)
        font_sm = load_font(36)
        words = text.split()
        lines, current = [], ""
        for word in words:
            test = current + " " + word if current else word
            if len(test) > 30:
                lines.append(current)
                current = word
            else:
                current = test
        if current:
            lines.append(current)
        y_start = 540 - len(lines) * 50
        for line in lines:
            draw.text((960, y_start), line, font=font, fill=(212, 175, 55), anchor="mm")
            y_start += 100
        draw.text((960, 1030), "Халяль Интеллидженс", font=font_sm, fill=(100, 100, 120), anchor="mm")
        os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
        img.save(output_path, "JPEG", quality=92)
        return output_path
    except Exception as e:
        print(f"[TITLE CARD] Error: {e}")
        return None


def get_media_duration(path, default=50.0):
    """Длительность медиафайла в секундах через ffprobe."""
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", path],
            capture_output=True, text=True, timeout=30,
        )
        return float(out.stdout.strip())
    except Exception as e:
        print(f"[FFPROBE] Не удалось определить длительность ({e}), беру {default}с")
        return default


def assemble_video(audio_path, media_clips, output_path, is_shorts=False,
                   add_automation=False, captions=None, logos=None):
    """
    Два прохода:
    1) Склейка клипов в montage.mp4. Для длинных — каждый клип обрезается до короткого
       сегмента, чтобы из множества клипов собрать дорожку ≈ длины аудио (без повторов).
       Для Shorts — целый кадр по центру + размытый фон.
    2) montage зацикливаем под длину аудио, добавляем звук и оверлеи:
       Shorts → ТГ-плашка/баннер; длинные → крупные подписи + лого брендов.
    """
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    w, h = (720, 1280) if is_shorts else (1280, 720)
    duration = get_media_duration(audio_path)
    n = max(1, len(media_clips))

    # Для длинных: сегмент на клип так, чтобы покрыть всю длину (минимум повторов)
    seg = None
    if not is_shorts:
        seg = max(6.0, min(15.0, duration / n))

    # --- Проход 1: нормализуем/обрезаем и склеиваем ---
    montage = os.path.join(OUTPUT_DIR, "_montage.mp4")
    inputs, filters = [], []
    for i, cp in enumerate(media_clips):
        inputs += ["-i", cp]
        if is_shorts:
            filters.append(
                f"[{i}:v]split=2[bg{i}s][fg{i}s];"
                f"[bg{i}s]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},"
                f"scale=90:-2,scale={w}:{h},setsar=1[bg{i}];"
                f"[fg{i}s]scale={w}:{h}:force_original_aspect_ratio=decrease,setsar=1[fg{i}];"
                f"[bg{i}][fg{i}]overlay=(W-w)/2:(H-h)/2,setsar=1,fps=24[v{i}]"
            )
        else:
            filters.append(
                f"[{i}:v]trim=0:{seg:.1f},setpts=PTS-STARTPTS,"
                f"scale={w}:{h}:force_original_aspect_ratio=increase,"
                f"crop={w}:{h},setsar=1,fps=24[v{i}]"
            )
    concat_in = "".join(f"[v{i}]" for i in range(n))
    filter_complex = ";".join(filters) + f";{concat_in}concat=n={n}:v=1:a=0[outv]"

    cmd1 = ["ffmpeg", "-y", *inputs,
            "-filter_complex", filter_complex, "-map", "[outv]",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "26",
            "-pix_fmt", "yuv420p", montage]
    try:
        r1 = subprocess.run(cmd1, capture_output=True, text=True, timeout=1500)
        if r1.returncode != 0:
            print(f"[VIDEO] Монтаж (проход 1) ошибка: {r1.stderr[-400:]}")
            return None
    except Exception as e:
        print(f"[VIDEO] Монтаж (проход 1) исключение: {e}")
        return None

    # --- Проход 2: длина под аудио + звук + оверлеи ---
    if is_shorts:
        overlay, extra_inputs = _build_shorts_overlay(add_automation, logos, duration, w, h)
    else:
        overlay, extra_inputs = _build_long_overlay(captions, logos, duration, w, h)

    def run_pass2(use_overlay):
        cmd2 = ["ffmpeg", "-y", "-stream_loop", "-1", "-i", montage, "-i", audio_path]
        if use_overlay and overlay:
            cmd2 += [*extra_inputs, "-filter_complex", overlay,
                     "-map", "[outv]", "-map", "1:a:0"]
        else:
            cmd2 += ["-map", "0:v:0", "-map", "1:a:0"]
        cmd2 += ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "26",
                 "-c:a", "aac", "-b:a", "192k", "-t", f"{duration:.2f}",
                 "-pix_fmt", "yuv420p", "-movflags", "+faststart", output_path]
        return subprocess.run(cmd2, capture_output=True, text=True, timeout=1500)

    try:
        r2 = run_pass2(use_overlay=True)
        if r2.returncode != 0 and overlay:
            print(f"[VIDEO] Оверлей не сработал, собираю без него: {r2.stderr[-200:]}")
            r2 = run_pass2(use_overlay=False)
        if r2.returncode == 0:
            print(f"[VIDEO] Готово: {output_path}")
            return output_path
        print(f"[VIDEO] FFmpeg error (проход 2): {r2.stderr[-400:]}")
    except Exception as e:
        print(f"[VIDEO] Error: {e}")
    return None


def _build_queries(pexels_keywords):
    """Сначала ТЕМАТИЧЕСКИЕ объектные запросы (кадр по смыслу текста), потом техно-пул (роботы/чипы).
    Так видеоряд согласуется с новостью, а не берётся наугад."""
    topical = _topical_tech(pexels_keywords)[:3]
    pool = list(BROLL_QUERIES)
    random.shuffle(pool)
    return (topical + pool)[:20]


def make_video(audio_path, pexels_keywords, title_slug, is_shorts=False, script_text=""):
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    duration = get_media_duration(audio_path)
    queries = _build_queries(pexels_keywords)

    if is_shorts:
        # Shorts: предметные клипы (число растёт вместе с длиной сценария, иначе при более
        # длинном ролике монтаж из 6 клипов просто зацикливается и выглядит однообразно)
        # + лого упомянутых брендов (Amazon/Apple/Claude…)
        target = min(10, max(6, int(duration / 10)))
        clips = fetch_diverse_clips(queries, target=target, slug=f"{title_slug}_s")
        captions = None
        logos = fetch_brand_logos(script_text, f"{title_slug}_s", max_logos=2)
    else:
        # Длинное: много уникальных клипов под всю длину + подписи + лого брендов
        target = min(45, max(14, int(duration / 10) + 4))
        clips = fetch_diverse_clips(queries, target=target, slug=title_slug)
        print("[VIDEO] Генерирую подписи-акценты...")
        captions = generate_captions(script_text, n=12)
        logos = fetch_brand_logos(script_text, title_slug)

    # Резерв: если клипов мало — фото с Ken Burns
    if len(clips) < 2:
        photos = fetch_pexels_photos(f"technology {(' '.join(pexels_keywords))[:30]}", count=3)
        for i, photo in enumerate(photos):
            pp = os.path.join(OUTPUT_DIR, f"{title_slug}_ph_{i}.jpg")
            if keep_if_clean(download_media(photo["url"], pp)):
                vid = photo_to_video(pp, duration=5)
                if vid:
                    clips.append(vid)

    if not clips:
        # Все стоковые кадры отклонены (люди / проверка не прошла) — фирменная карточка.
        card = create_title_card("Халяль Интеллидженс", os.path.join(OUTPUT_DIR, f"{title_slug}_card.jpg"))
        vid = photo_to_video(card, duration=5) if card else None
        if vid:
            clips.append(vid)

    if not clips:
        print("[VIDEO] Нет медиафайлов")
        return None

    suffix = "shorts" if is_shorts else "long"
    output_path = os.path.join(OUTPUT_DIR, f"{title_slug}_{suffix}.mp4")
    add_automation = bool(is_shorts and (_next_shorts_index() % 2 == 1))
    return assemble_video(audio_path, clips, output_path, is_shorts,
                          add_automation=add_automation, captions=captions, logos=logos)


def _wrap_text(draw, text, font, max_width):
    """Разбивает текст на строки по ширине (для обложки)."""
    words, lines, cur = text.split(), [], ""
    for w in words:
        test = (cur + " " + w).strip()
        if draw.textlength(test, font=font) <= max_width or not cur:
            cur = test
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def _thumbnail_background(bg_query, W, H):
    """Фон обложки: затемнённое фото с Pexels (для кликабельности) или резервный градиент."""
    if bg_query:
        try:
            for photo in fetch_pexels_photos(bg_query, count=4):
                tmp = os.path.join(OUTPUT_DIR, "_thumb_bg.jpg")
                if keep_if_clean(download_media(photo["url"], tmp)):
                    bg = Image.open(tmp).convert("RGB")
                    scale = max(W / bg.width, H / bg.height)
                    bg = bg.resize((max(W, int(bg.width * scale)), max(H, int(bg.height * scale))))
                    left, top = (bg.width - W) // 2, (bg.height - H) // 2
                    bg = bg.crop((left, top, left + W, top + H))
                    # затемняем, чтобы текст читался поверх фото
                    return Image.blend(bg, Image.new("RGB", (W, H), (0, 0, 0)), 0.55)
        except Exception as e:
            print(f"[THUMBNAIL BG] {e} — беру градиент")
    img = Image.new("RGB", (W, H), (5, 5, 20))
    d = ImageDraw.Draw(img)
    for y in range(H):
        r = y / H
        d.line([(0, y), (W, y)], fill=(int(5 + r * 15), int(5 + r * 10), int(20 + r * 50)))
    return img


def create_thumbnail(cover_text, cover_subtitle, output_path, bg_query=None):
    """
    Фирменная обложка в стиле образца (HTML/CSS: градиент + 3D-текст + ведущая).
    Если HTML-рендер недоступен — запасной вариант на PIL (фото-фон + текст).
    """
    try:
        from thumbnail_html import render as _render_html
        if _render_html(cover_text, cover_subtitle, output_path):
            print(f"[THUMBNAIL] Готово (HTML-шаблон): {output_path}")
            return output_path
        print("[THUMBNAIL] HTML-рендер не дал результат, беру запасной PIL")
    except Exception as e:
        print(f"[THUMBNAIL] HTML недоступен ({e}), беру запасной PIL")

    try:
        W, H = 1280, 720
        img = _thumbnail_background(bg_query, W, H)
        draw = ImageDraw.Draw(img)
        draw.rectangle([0, 0, 14, H], fill=(212, 175, 55))  # золотая полоса слева

        # Заголовок — крупно, заглавными, с чёрной обводкой (читается на любом фоне)
        text = (cover_text or "").upper()
        size = 112
        font_big = load_font(size, bold=True)
        lines = _wrap_text(draw, text, font_big, W - 170)
        while len(lines) > 3 and size > 60:
            size -= 10
            font_big = load_font(size, bold=True)
            lines = _wrap_text(draw, text, font_big, W - 170)
        line_h = size + 14
        y = (H - len(lines) * line_h) // 2 - 30
        for line in lines:
            draw.text((W // 2, y), line, font=font_big, fill=(255, 221, 64),
                      anchor="ma", stroke_width=6, stroke_fill=(0, 0, 0))
            y += line_h

        # Подзаголовок — белым в красной плашке (акцент)
        sub = (cover_subtitle or "").upper()
        if sub:
            font_sub = load_font(50, bold=True)
            tw = draw.textlength(sub, font=font_sub)
            bx, by = (W - tw) // 2 - 26, y + 8
            draw.rectangle([bx, by, bx + tw + 52, by + 78], fill=(200, 30, 30))
            draw.text((W // 2, by + 39), sub, font=font_sub, fill=(255, 255, 255), anchor="mm")

        # Бренд внизу
        font_sm = load_font(34, bold=True)
        draw.text((W // 2, H - 32), "Халяль Интеллидженс", font=font_sm,
                  fill=(235, 235, 245), anchor="mm", stroke_width=2, stroke_fill=(0, 0, 0))

        os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
        img.save(output_path, "JPEG", quality=95)
        return output_path
    except Exception as e:
        print(f"[THUMBNAIL] Error: {e}")
        return None


# ── Фирменные Shorts: кадры несут содержание, а не сток ──────────────────────
# Раньше видеоряд Shorts набирался случайными клипами с Pexels: к словам диктора
# он отношения не имел, и зритель не получал из картинки ничего. Теперь ролик
# собирается из кадров, нарисованных в shorts_frames.py (сам промпт, сам шаг, сама
# цифра), и кадры сменяются ровно в такт голосу (shorts_timing.py).

from paths import dpath as _dpath

EPISODE_FILE = _dpath("shorts_episode.json")


def next_episode_number():
    """Сквозной номер выпуска — он и делает из роликов сериал.

    Хранится в DATA_DIR (состояние коммитится обратно в репозиторий), а не в
    output/: иначе в GitHub Actions счётчик обнулялся бы на каждом запуске и все
    ролики выходили бы под номером 1."""
    n = 0
    try:
        if os.path.exists(EPISODE_FILE):
            import json as _json
            with open(EPISODE_FILE, encoding="utf-8") as f:
                n = int(_json.load(f).get("episode", 0))
    except Exception:
        n = 0
    n += 1
    try:
        import json as _json
        with open(EPISODE_FILE, "w", encoding="utf-8") as f:
            _json.dump({"episode": n}, f)
    except Exception as e:
        print(f"[EPISODE] Номер не сохранён: {e}")
    return n


# Фон для Shorts: своё фото на каждую сцену, чтобы визуал менялся по ходу ролика.
# Это НЕ возврат к старому стоковому видеоряду: фотография уходит под вуаль, сильно
# размывается и служит фактурой, а содержание по-прежнему лежит в кадре поверх неё.
# Первый запрос всегда «рабочий стол с компьютером» — под кадром, где печатается
# промпт, должен быть именно экран, а не абстракция.
SHORTS_BG_FALLBACK = [
    "laptop screen code dark desk",
    "modern workspace desk computer night",
    "abstract technology particles dark",
    "server room blue light",
    "microchip circuit macro dark",
]


BG_W, BG_H = 1120, 1992  # запас по краям: кадр 720x1280 ездит внутри этой картинки


def _normalize_bg(path):
    """Приводит фото к единому размеру BG_W x BG_H (обрезка по центру).

    Обязательный шаг, а не оптимизация: Pexels отдаёт снимки разной высоты
    (1880x1253 и 1880x1058 в одном наборе), а демультиплексор concat требует, чтобы
    все кадры списка были одного размера — иначе сборка ведёт себя непредсказуемо."""
    try:
        im = Image.open(path).convert("RGB")
        k = max(BG_W / im.width, BG_H / im.height)
        im = im.resize((max(BG_W, int(im.width * k)), max(BG_H, int(im.height * k))),
                       Image.LANCZOS)
        left, top = (im.width - BG_W) // 2, (im.height - BG_H) // 2
        im.crop((left, top, left + BG_W, top + BG_H)).save(path, "JPEG", quality=88)
        return True
    except Exception as e:
        print(f"[SHORTS-BG] {os.path.basename(path)}: не привёл к размеру ({e})")
        return False


def fetch_scene_backgrounds(queries, count, slug):
    """count путей к фото — по одному на сцену. Меньше нашли → пускаем по кругу."""
    if not PEXELS_API_KEY:
        return []
    wanted = [q for q in (queries or []) if _sanitize_keyword(q)]
    wanted = (wanted + SHORTS_BG_FALLBACK)[:5]

    paths = []
    for i, q in enumerate(wanted):
        if len(paths) >= count:
            break
        try:
            photos = fetch_pexels_photos(q, count=3)
        except Exception as e:
            print(f"[SHORTS-BG] «{q}»: {e}")
            continue
        for ph in photos:
            p = os.path.join(OUTPUT_DIR, f"{slug}_bg{i}.jpg")
            if keep_if_clean(download_media(ph["url"], p)) and _normalize_bg(p):
                paths.append(p)
                break
    if not paths:
        return []
    return [paths[i % len(paths)] for i in range(count)]


def _typing_subframes(scene, dur):
    """[(кадр, длительность)] для одной сцены.

    Обычная сцена — один кадр. Кадр с промптом разворачивается в раскадровку: текст
    набирается на экране. Это и есть «на фоне комп, и там пишется промпт» — статичная
    надпись читается как подпись, а набор текста читается как живой экран.
    Последний кадр держится до конца сцены с полным текстом: его переписывают."""
    if scene.get("kind") != "prompt" or not scene.get("text"):
        return [(scene, dur)]
    typing = min(dur * 0.55, 3.6)
    n = max(6, min(26, int(typing * 7)))
    step = typing / n
    out = []
    for i in range(n):
        # 0.995, а не 1.0 — пока текст набирается, должна быть видна каретка
        out.append(({**scene, "progress": min(0.995, (i + 1) / n)}, step))
    out.append(({**scene, "progress": 1.0}, max(0.5, dur - typing)))
    return out


def _concat_list(items, path):
    """Файл-список для демультиплексора concat: кадр + сколько он висит.

    Через него весь ролик отдаётся ffmpeg как ОДИН вход вместо десятков отдельных
    (раскадровка печати промпта — это два-три десятка картинок, и на отдельных входах
    сборка занимала минуты). Последний файл дублируется без длительности — иначе
    concat обрезает последний кадр, это известная особенность демультиплексора."""
    lines = ["ffconcat version 1.0"]
    for src, dur in items:
        lines.append(f"file '{os.path.abspath(src).replace(os.sep, '/')}'")
        lines.append(f"duration {dur:.3f}")
    if items:
        lines.append(f"file '{os.path.abspath(items[-1][0]).replace(os.sep, '/')}'")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return path


def make_brand_shorts(scenes, rubric, episode, audio_path, output_path,
                      slug="shorts", alignment=None, bg_queries=None,
                      spans=None, render_frames=None, clip_slot=None, stock_bg=True):
    """Собирает вертикальный ролик из фирменных кадров под готовую озвучку.

    scenes — список словарей вида {"kind": "prompt", "say": "...", ...}
    (kind рисуется shorts_frames.render_scene, say — то, что произносит диктор).

    Ролик идёт в два слоя. Снизу — тематическая фотография, размытая и медленно
    плывущая: своя на каждую сцену, поэтому визуал меняется по ходу ролика. Сверху —
    накладка с текстом, она остаётся пиксельно резкой, потому что не масштабируется.
    Так фон оживляет кадр, но читаемость промпта не страдает.

    Если фотографий нет (нет ключа Pexels или сеть не ответила) — кадры рисуются
    на сплошном фирменном фоне, ролик всё равно собирается."""
    from shorts_frames import render_scene
    from shorts_timing import scene_spans

    if not scenes:
        print("[SHORTS] Пустой список сцен")
        return None
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    # spans и render_frames задаёт формат «диалог» (dialog_show.py): там длительность
    # каждой реплики известна точно, а кадры анимированы и рисуются по-своему.
    if spans is None:
        duration = get_media_duration(audio_path, default=25.0)
        spans = scene_spans(scenes, duration, alignment)
    total = sum(d for _, d in spans)

    # stock_bg=False — у формата своя нарисованная студия, фото сзади не нужны.
    backgrounds = fetch_scene_backgrounds(bg_queries, len(scenes), slug) if stock_bg else []
    layered = bool(backgrounds)
    if not layered:
        print("[SHORTS] Фото для фона нет — рисую на сплошном фирменном фоне")

    if render_frames:
        rendered = render_frames(scenes, spans, layered)
        frames = []
    else:
        # Кадр с промптом разворачивается в раскадровку печати, остальные идут как есть.
        frames = []
        for scene, (_, dur) in zip(scenes, spans):
            for sub, sdur in _typing_subframes(scene, dur):
                frames.append((sub, sdur))
        rendered = []
    for j, (scene, dur) in enumerate(frames):
        path = os.path.join(OUTPUT_DIR, f"{slug}_f{j:03d}.png")
        try:
            render_scene(scene, rubric, episode, path, transparent=layered)
        except Exception as e:
            print(f"[SHORTS] Кадр {j} ({scene.get('kind')}) не отрисовался: {e}")
            continue
        rendered.append((path, dur))
    if not rendered:
        print("[SHORTS] Ни один кадр не отрисовался")
        return None

    ov_list = _concat_list(rendered, os.path.join(OUTPUT_DIR, f"{slug}_ov.txt"))
    cmd = ["ffmpeg", "-y"]
    parts = []

    if layered:
        bg_list = _concat_list(list(zip(backgrounds, [d for _, d in spans])),
                               os.path.join(OUTPUT_DIR, f"{slug}_bg.txt"))
        cmd += ["-f", "concat", "-safe", "0", "-i", bg_list]
        # Медленный дрейф по синусу: кадр дышит, но взгляд не уводит от текста.
        # Порядок фильтров важен. Тяжёлые scale и boxblur стоят ДО fps — они отработают
        # по разу на фотографию. Дешёвый crop стоит ПОСЛЕ fps: только так выражение с
        # `t` пересчитывается на каждом кадре и фон реально едет. Если поставить crop
        # раньше, он посчитается один раз на сцену и фон будет стоять намертво.
        parts.append(
            "[0:v]scale=1120:1992:force_original_aspect_ratio=increase,"
            "boxblur=7:1,eq=saturation=0.85,setsar=1,fps=30,"
            "crop=720:1280:x='(iw-ow)/2+70*sin(t*0.21)':y='(ih-oh)/2+50*sin(t*0.16)'[bg]")
        cmd += ["-f", "concat", "-safe", "0", "-i", ov_list]
        parts.append("[1:v]setsar=1,fps=30,format=rgba[ov]")
        parts.append("[bg][ov]overlay=0:0:format=auto,format=yuv420p[outv]")
        audio_idx = 2
    else:
        cmd += ["-f", "concat", "-safe", "0", "-i", ov_list]
        parts.append("[0:v]setsar=1,fps=30,format=yuv420p[outv]")
        audio_idx = 1

    # Записи экрана кейсов (сцены kind="promo" с полем clip) — поверх всего, ровно
    # в окно, которое нарисовал кадр (shorts_frames.PROMO_SLOT), и только на время
    # своей сцены. Запись короче сцены крутится по кругу, длиннее — обрезается.
    clip_inputs = []
    starts, acc = [], 0.0
    for _, d in spans:
        starts.append(acc)
        acc += d
    for sc, st, (_, d) in zip(scenes, starts, spans):
        if sc.get("kind") == "promo" and sc.get("clip") and os.path.exists(sc["clip"]):
            clip_inputs.append((sc["clip"], st, d))
    if clip_inputs:
        from shorts_frames import PROMO_SLOT
        sx, sy, sw, sh = clip_slot or PROMO_SLOT
        parts[-1] = parts[-1].replace("format=yuv420p[outv]", "format=yuv420p[base0]")
        cur = "base0"
        for k, (clip, st, d) in enumerate(clip_inputs):
            idx = audio_idx + k
            cmd += ["-stream_loop", "-1", "-i", clip]
            parts.append(
                f"[{idx}:v]scale={sw}:{sh}:force_original_aspect_ratio=decrease,"
                f"setsar=1,fps=30,trim=duration={d:.3f},setpts=PTS-STARTPTS+{st:.3f}/TB[clip{k}]")
            nxt = "outv" if k == len(clip_inputs) - 1 else f"base{k + 1}"
            parts.append(
                f"[{cur}][clip{k}]overlay=x={sx}+({sw}-overlay_w)/2:y={sy}+({sh}-overlay_h)/2:"
                f"eof_action=pass:enable='between(t,{st:.3f},{st + d:.3f})',format=yuv420p[{nxt}]")
            cur = nxt
        audio_idx += len(clip_inputs)

    cmd += ["-i", audio_path,
            "-filter_complex", ";".join(parts),
            "-map", "[outv]", "-map", f"{audio_idx}:a:0",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
            "-c:a", "aac", "-b:a", "192k", "-t", f"{total:.2f}",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart", output_path]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=1500)
        if r.returncode != 0:
            print(f"[SHORTS] FFmpeg: {r.stderr[-700:]}")
            return None
    except Exception as e:
        print(f"[SHORTS] Сборка не удалась: {e}")
        return None
    print(f"[SHORTS] Готово: {output_path} ({total:.1f}с, {len(scenes)} сцен, "
          f"{len(rendered)} кадров, фон: {'фото' if layered else 'сплошной'})")
    return output_path
