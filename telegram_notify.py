# telegram_notify.py — уведомления в Telegram (алерты о сбоях + успехах автопилота)
import os
import requests
from dotenv import load_dotenv

load_dotenv()

TG_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TG_CHAT = os.getenv("TELEGRAM_ALERT_CHAT_ID", "")


def notify(text):
    """Шлёт сообщение в Telegram. Тихо выходит, если токен/chat_id не заданы."""
    if not TG_TOKEN or not TG_CHAT:
        return False
    try:
        r = requests.post(
            f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage",
            json={"chat_id": TG_CHAT, "text": text, "disable_web_page_preview": True},
            timeout=15,
        )
        return r.ok
    except Exception as e:
        print(f"[TG] Алерт не отправлен: {e}")
        return False


def alert_fail(stage, reason):
    """Алерт о сбое — чтобы ты сразу узнала, а не через неделю тишины."""
    notify(f"🔴 СБОЙ: {stage}\nПричина: {reason}\nПроверь агента «Халяль Интеллидженс».")


def alert_ok(text):
    """Короткое уведомление об успешной публикации."""
    notify(f"✅ {text}")


def send_preview_video(path, caption=""):
    """Шлёт готовый ролик-предпросмотр тебе в чат алертов — посмотреть со звуком
    на телефоне до публикации. Тихо выходит, если токен/chat_id не заданы."""
    if not TG_TOKEN or not TG_CHAT or not path or not os.path.exists(path):
        return False
    try:
        with open(path, "rb") as f:
            r = requests.post(
                f"https://api.telegram.org/bot{TG_TOKEN}/sendVideo",
                data={"chat_id": TG_CHAT, "caption": caption[:1000],
                      "supports_streaming": "true"},
                files={"video": (os.path.basename(path), f, "video/mp4")},
                timeout=180,
            )
        if not r.ok:
            print(f"[TG] Предпросмотр не отправлен: {r.status_code} {r.text[:200]}")
        else:
            print("[TG] Предпросмотр отправлен в чат уведомлений")
        return r.ok
    except Exception as e:
        print(f"[TG] Предпросмотр не отправлен: {e}")
        return False
