# sisterfit/fal_trial.py — проба ИИ-анимации SisterFit через fal.ai (по да владелицы, ~$0,50):
# 1) Nano Banana рисует сестру по её акварельному образцу: кадр без головы, длинная туника, стоя на коврике;
# 2) Kling 2.5 Turbo оживляет картинку — приседания (2 клипа по 5 с).
# Результат: папка out/ (картинка + клипы) — workflow кладёт её в ветку sisterfit-trial-files и шлёт в чат уведомлений.
import base64
import json
import os
import sys
import time
import urllib.error
import urllib.request

KEY = os.environ["FAL_KEY"]
OUT = "out"
REF = os.path.join(os.path.dirname(__file__), "ref", "kadr_s_litsom.png")

IMG_PROMPT = (
    "Keep EXACTLY the same woman from the reference image: same face shape, same eyes and eyebrows, same light beige "
    "hijab, same loose light beige long tunic and loose trousers, same soft watercolor and pencil illustration style, "
    "same cozy living room with plants, sofa and wooden table, same exercise mat. Add a light beige NIQAB that covers "
    "her nose, mouth, cheeks and chin; only her eyes stay visible. Draw her STANDING upright in the middle of the mat, "
    "facing the viewer, full body from head to feet, feet shoulder-width apart, arms relaxed along the body, ready to "
    "start squats. The tunic reaches below the knees. Vertical 9:16, nothing tight or revealing, no text, no logo.")

VIDEO_PROMPT = (
    "Front view. The woman in a niqab squats down slowly with arms stretched forward, holds for a moment, and rises up; "
    "smooth natural motion, correct form, knees over toes, feet stay on the mat. Static camera, soft watercolor "
    "illustration style preserved, the niqab always covers the lower face, loose modest clothing.")
# сравнение: одна и та же картинка и подсказка на двух моделях
VIDEO_MODELS = [
    ("kling", "fal-ai/kling-video/v2.5-turbo/standard/image-to-video",
     {"duration": "5", "cfg_scale": 0.5}),
    # LTX убран по её слову 26 дек («ужас, не используй») — только Kling
]
NEG = ("uncovered mouth, uncovered nose, hair, extra fingers, extra limbs, deformed hands, distorted body, tight clothes, "
       "exposed skin, style change, photo realistic, text")


def call(model, payload, label):
    req = urllib.request.Request(f"https://queue.fal.run/{model}", data=json.dumps(payload).encode(),
                                 headers={"Authorization": f"Key {KEY}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            job = json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"{label}: HTTP {e.code} {e.read().decode(errors='replace')[:500]}")
    print(f"[FAL] {label}: задача {job.get('request_id')}")
    status_url, resp_url = job["status_url"], job["response_url"]
    for _ in range(180):
        time.sleep(5)
        with urllib.request.urlopen(urllib.request.Request(status_url, headers={"Authorization": f"Key {KEY}"}),
                                    timeout=60) as r:
            st = json.loads(r.read())
        if st.get("status") == "COMPLETED":
            break
    else:
        raise RuntimeError(f"{label}: не дождалась")
    with urllib.request.urlopen(urllib.request.Request(resp_url, headers={"Authorization": f"Key {KEY}"}),
                                timeout=120) as r:
        return json.loads(r.read())


def download(url, path):
    with urllib.request.urlopen(url, timeout=300) as r, open(path, "wb") as f:
        f.write(r.read())
    print(f"[FAL] сохранено {path} ({os.path.getsize(path)} байт)")


def main():
    os.makedirs(OUT, exist_ok=True)
    ref = "data:image/png;base64," + base64.b64encode(open(REF, "rb").read()).decode()
    body = {"prompt": IMG_PROMPT, "image_urls": [ref], "num_images": 1, "output_format": "png", "aspect_ratio": "9:16"}
    try:
        res = call("fal-ai/nano-banana/edit", body, "картинка")
    except RuntimeError as e:
        if "HTTP 422" not in str(e):
            raise
        print(f"[FAL] {e} — повтор без aspect_ratio")  # неверные поля fal не списывает
        body.pop("aspect_ratio")
        res = call("fal-ai/nano-banana/edit", body, "картинка")
    img_url = res["images"][0]["url"]
    download(img_url, os.path.join(OUT, "sestra_start.png"))
    for name, model, extra in VIDEO_MODELS:
        body = {"prompt": VIDEO_PROMPT, "image_url": img_url, "negative_prompt": NEG, **extra}
        try:
            try:
                res = call(model, body, f"клип {name}")
            except RuntimeError as e:
                if "HTTP 422" not in str(e):
                    raise
                print(f"[FAL] {e} — повтор только с prompt и image_url")
                res = call(model, {"prompt": VIDEO_PROMPT, "image_url": img_url}, f"клип {name}")
            download(res["video"]["url"], os.path.join(OUT, f"prisedaniya_{name}.mp4"))
        except Exception as e:  # один неудачный клип не останавливает пробу
            print(f"[FAL] клип {name} не получился: {e}")


if __name__ == "__main__":
    main()
