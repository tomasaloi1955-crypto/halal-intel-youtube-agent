# contact.py — ссылка на личный Telegram автора в подписях всех площадок.
# Владелица просила полную ссылку (https://...), а не ник с собачкой.
CONTACT_URL = "https://t.me/Freya2013"
CONTACT_LINE = f"Хотите такую же автоматизацию — пишите: {CONTACT_URL}"


def with_contact(text):
    """Текст с полной ссылкой на личку: ник @Freya2013 заменяется ссылкой,
    а если ссылки в тексте нет — она дописывается отдельной строкой в конце."""
    t = (text or "").rstrip()
    t = t.replace("t.me/@Freya2013", CONTACT_URL[len("https://"):])
    if CONTACT_URL not in t:
        t = t.replace("@Freya2013", CONTACT_URL)
    if CONTACT_URL not in t:
        t = (t + "\n\n" + CONTACT_LINE) if t else CONTACT_LINE
    return t
