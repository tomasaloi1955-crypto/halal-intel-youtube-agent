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
REF = os.path.join(os.path.dirname(__file__), "ref", "obrazec_akvarel.jpg")
REF2 = os.path.join(os.path.dirname(__file__), "ref", "obrazec_nikab.jpg")

IMG_PROMPT = (
    "Image 1 sets the exact art style and scene: soft watercolor and pencil illustration, warm beige palette, cozy "
    "living room with sofa, wooden side table with a mug, green potted plants, sunlight patches on a wooden floor, a light "
    "exercise mat. Image 2 shows only the clothing idea: a NIQAB. Draw one modest Muslim woman STANDING upright in the "
    "middle of the mat, facing the viewer, in the watercolor style of image 1. She wears a light beige khimar and a niqab: "
    "her whole face is completely covered by opaque light beige fabric, no eyes, no skin of the face visible at all. "
    "The top edge of the frame cuts at the chin so the head is mostly out of frame. She wears a loose long light beige "
    "tunic with long sleeves that reaches BELOW THE KNEES, loose light trousers gathered at the ankles, light socks. "
    "Feet shoulder-width apart, arms relaxed along the body, ready to start squats. Vertical 9:16 composition, "
    "nothing tight or revealing, no text, no logo.")

VIDEO_PROMPTS = [
    ("The woman does slow, smooth bodyweight squats on the mat: she pushes her hips back and down, knees bend in the "
     "direction of the toes, both arms rise straight forward to shoulder height, then she stands back up and lowers her "
     "arms. Two calm repetitions. Static camera, the head always stays above the frame, watercolor style unchanged, "
     "clothes stay loose and long."),
    ("Front view. The woman squats down slowly with arms stretched forward, holds for a moment, and rises up; "
     "smooth natural motion, correct form, feet stay on the mat. Static camera, soft watercolor illustration style "
     "preserved; the face is always fully covered by an opaque niqab, no eyes; loose modest clothing."),
]
NEG = ("uncovered face, eyes, visible face skin, hair, extra fingers, extra limbs, deformed hands, distorted body, tight clothes, "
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
    ref = "data:image/jpeg;base64," + base64.b64encode(open(REF, "rb").read()).decode()
    ref2 = "data:image/jpeg;base64," + base64.b64encode(open(REF2, "rb").read()).decode()
    body = {"prompt": IMG_PROMPT, "image_urls": [ref, ref2], "num_images": 1, "output_format": "png", "aspect_ratio": "9:16"}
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
    for i, prompt in enumerate(VIDEO_PROMPTS, 1):
        try:
            res = call("fal-ai/kling-video/v2.5-turbo/standard/image-to-video",
                       {"prompt": prompt, "image_url": img_url, "duration": "5", "negative_prompt": NEG,
                        "cfg_scale": 0.5}, f"клип {i}")
            download(res["video"]["url"], os.path.join(OUT, f"prisedaniya_{i}.mp4"))
        except Exception as e:  # один неудачный клип не останавливает пробу
            print(f"[FAL] клип {i} не получился: {e}")


if __name__ == "__main__":
    main()
