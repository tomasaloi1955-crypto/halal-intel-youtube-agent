# headline_shot.py — снимок ЗАГОЛОВКА статьи для кадра «новость».
#
# Зачем: зритель сразу видит, что новость настоящая, а не придумана нейросетью.
# Снимаем только сам заголовок (элемент h1), без картинок статьи и без текста
# под ним: короткая цитата заголовка со ссылкой на источник — обычная практика
# новостных обзоров, а фото из статьи принадлежат изданию, их не берём.
#
# Любая ошибка (сайт не открылся, нет h1, нет Playwright) → None, и кадр
# рисуется только текстом. Ролик из-за этого не падает.
import os
import re

MAX_W, MAX_H = 1100, 420


def _words(text):
    return {w for w in re.findall(r"[a-zа-яё0-9]{3,}", (text or "").lower())}


def _matches(h1_text, expect):
    """Заголовок на странице должен совпадать со статьёй из ленты хотя бы на треть
    слов. Иначе это не та страница: ошибка доступа, капча, стена с подпиской."""
    if not expect:
        return len((h1_text or "").strip()) >= 15
    want, got = _words(expect), _words(h1_text)
    if not want or not got:
        return False
    return len(want & got) / len(want) >= 0.34


def shoot_headline(url, out_path, timeout_ms=20000, expect=None):
    if not url or not url.startswith("http") or "t.me/" in url:
        return None
    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        print("[HEADLINE] Playwright не установлен — заголовок без снимка")
        return None
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(viewport={"width": 1200, "height": 900},
                                    device_scale_factor=1)
            page.goto(url, timeout=timeout_ms, wait_until="domcontentloaded")
            h1 = page.locator("h1").first
            h1.wait_for(state="visible", timeout=6000)
            h1_text = h1.inner_text(timeout=3000)
            if not _matches(h1_text, expect):
                print(f"[HEADLINE] На странице другой заголовок, снимок не беру: {h1_text[:60]!r}")
                browser.close()
                return None
            box = h1.bounding_box()
            if not box or box["width"] < 120 or box["height"] < 20:
                browser.close()
                return None
            pad = 18
            clip = {
                "x": max(0, box["x"] - pad),
                "y": max(0, box["y"] - pad),
                "width": min(MAX_W, box["width"] + pad * 2),
                "height": min(MAX_H, box["height"] + pad * 2),
            }
            os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
            page.screenshot(path=out_path, clip=clip)
            browser.close()
        print(f"[HEADLINE] Снимок заголовка: {out_path}")
        return out_path
    except Exception as e:
        print(f"[HEADLINE] Не снял заголовок ({url[:60]}): {e}")
        return None
