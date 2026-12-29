"""Разовая публикация пробного шортса «Урок за минуту: дроби» на YouTube Tamra School (29.12.2026).

Только YouTube: TikTok, Instagram и Telegram-канал не трогаются. Ключ канала — тот же, что
у бота школы (state/tamra_state.json или секрет TAMRA_YOUTUBE_TOKEN_JSON).
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tamra import publish, yt_auth  # noqa: E402

st_path = ROOT / "state" / "tamra_state.json"
st = json.loads(st_path.read_text(encoding="utf-8")) if st_path.exists() else {}
token = yt_auth.token_json(st)
if not token:
    sys.exit("Нет ключа YouTube Tamra School — ничего не выложено")

title = "Что такое дробь? Урок за минуту с учительницей Хадижей"
caption = ("Хадижа объясняет дроби на лепёшке и финике: что такое числитель и знаменатель. "
           "В конце задачка: успеешь ответить за 3 секунды?\n\n"
           "Уроки в Tamra ведут Хадижа, Марьям и другие учителя, от дошкольников до 11 класса.")
tags = ["Tamra", "дроби", "математика", "урок за минуту", "онлайн школа", "числитель", "знаменатель"]
vid = publish.youtube_short(str(Path(__file__).with_name("drobi.mp4")), title,
                            publish._with_bot(caption, "yt"), tags, token_json=token)
if not vid:
    sys.exit("YouTube не вернул номер ролика")
print(f"ВЫЛОЖЕНО: https://youtube.com/shorts/{vid}")
