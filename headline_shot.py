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

MAX_W, MAX_H = 1100, 420


def shoot_headline(url, out_path, timeout_ms=20000):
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
