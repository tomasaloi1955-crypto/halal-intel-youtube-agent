# sisterfit/fal_soft.py — клипы Kling для мягких тренировок SisterFit (bank.SOFT), по её да 27 дек ($2,50–4).
# Для каждого упражнения: 1) Nano Banana рисует одобренную сестру (эталон sisterfit/ref/sestra_etalon.png:
# акварель, никаб с открытыми глазами, длинная туника, уютная комната) в нужной стартовой позе;
# 2) Kling 2.5 Turbo оживляет её по технике из bank.SOFT[...]["move"] (сверена с NHS/ACE — её правило).
# SOFT_IDS="pp_core,c_stand" — переделать только эти. Результат — папка out/ (id.png, id.mp4).
import base64
import json
import os
import sys
import time
import urllib.error
import urllib.request

from sisterfit.bank import SOFT

KEY = os.environ["FAL_KEY"]
OUT = "out"
REF = os.path.join(os.path.dirname(__file__), "ref", "sestra_etalon.png")
KLING = "fal-ai/kling-video/v2.5-turbo/standard/image-to-video"
NEG = ("uncovered mouth, uncovered nose, hair, extra fingers, extra limbs, deformed hands, distorted body, "
       "tight clothes, exposed skin, style change, photo realistic, text, music")


def call(model, payload, label):
    req = urllib.request.Request(f"https://queue.fal.run/{model}", data=json.dumps(payload).encode(),
                                 headers={"Authorization": f"Key {KEY}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            job = json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"{label}: HTTP {e.code} {e.read().decode(errors='replace')[:500]}")
    print(f"[FAL] {label}: задача {job.get('request_id')}")
    for _ in range(240):
        time.sleep(5)
        with urllib.request.urlopen(urllib.request.Request(job["status_url"], headers={"Authorization": f"Key {KEY}"}),
                                    timeout=60) as r:
            if json.loads(r.read()).get("status") == "COMPLETED":
                break
    else:
        raise RuntimeError(f"{label}: не дождалась")
    with urllib.request.urlopen(urllib.request.Request(job["response_url"], headers={"Authorization": f"Key {KEY}"}),
                                timeout=120) as r:
        return json.loads(r.read())


def download(url, path):
    with urllib.request.urlopen(url, timeout=300) as r, open(path, "wb") as f:
        f.write(r.read())
    print(f"[FAL] сохранено {path} ({os.path.getsize(path)} байт)")


def image_prompt(ex):
    return ("Keep EXACTLY the same woman from the reference image: same eyes, same light beige niqab covering the nose, "
            "mouth and chin with only the eyes visible, same light beige hijab, same loose long light beige tunic "
            "reaching below the knees and loose trousers, same soft watercolor and pencil illustration style, same cozy "
            "living room with plants, sofa, wooden table and a light exercise mat. If a chair is needed, it is a sturdy "
            "wooden chair without armrests. Show her full body, clearly visible, in this starting position: "
            + ex["scene"] + ". Vertical 9:16, modest and loose clothing, nothing tight or revealing, no text, no logo.")


def video_prompt(ex):
    return ("The woman in a niqab, " + ex["scene"] + ", performs this exercise with correct technique: "
            + ex["move"] + ". Slow, smooth, controlled motion, two or three calm repetitions. Static camera, soft "
            "watercolor illustration style preserved, the niqab always covers the lower face, loose modest clothing.")


def main():
    os.makedirs(OUT, exist_ok=True)
    only = [x.strip() for x in os.getenv("SOFT_IDS", "").split(",") if x.strip()]
    ref = "data:image/png;base64," + base64.b64encode(open(REF, "rb").read()).decode()
    done, failed = [], []
    for ex in SOFT:
        if only and ex["id"] not in only:
            continue
        try:
            body = {"prompt": image_prompt(ex), "image_urls": [ref], "num_images": 1, "output_format": "png",
                    "aspect_ratio": "9:16"}
            res = call("fal-ai/nano-banana/edit", body, f"{ex['id']} картинка")
            img_url = res["images"][0]["url"]
            download(img_url, os.path.join(OUT, f"{ex['id']}.png"))
            res = call(KLING, {"prompt": video_prompt(ex), "image_url": img_url, "duration": "5",
                               "negative_prompt": NEG, "cfg_scale": 0.5}, f"{ex['id']} клип")
            download(res["video"]["url"], os.path.join(OUT, f"{ex['id']}.mp4"))
            done.append(ex["id"])
        except Exception as e:  # одно упражнение не останавливает остальные
            print(f"[FAL] {ex['id']} не получилось: {e}")
            failed.append(ex["id"])
    print(f"[FAL] готово {len(done)}: {done}; не вышло {len(failed)}: {failed}")


if __name__ == "__main__":
    main()
