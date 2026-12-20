# contact.py — куда вести желающих автоматизацию: бот заявок @Namazniki_shop_bot.
# У каждой площадки своя метка (?start=yt|tt|ig|tg), чтобы в заявке было видно,
# откуда пришёл человек. Прямая ссылка на личку автора есть внутри бота.
BOT = "https://t.me/Namazniki_shop_bot"
OWNER_URL = "https://t.me/Freya2013"
CONTACT_URL = BOT  # совместимость


def bot_link(src=""):
    return f"{BOT}?start={src}" if src else BOT


def with_contact(text, src=""):
    """Текст со ссылкой на бот заявок: ник/ссылка на личку автора заменяются
    ссылкой на бота, а если её нет — дописывается отдельной строкой в конце."""
    link = bot_link(src)
    t = (text or "").rstrip()
    for old in (OWNER_URL, "t.me/@Freya2013", "t.me/Freya2013", "@Freya2013"):
        t = t.replace(old, link)
    if BOT not in t:
        line = f"Хотите такую же автоматизацию — оставьте заявку: {link}"
        t = (t + "\n\n" + line) if t else line
    return t
