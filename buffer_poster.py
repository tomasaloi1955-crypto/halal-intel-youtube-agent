# buffer_poster.py — открытая публикация вертикального ролика в TikTok через Buffer.
#
# Зачем: своё приложение TikTok может класть ролики только в черновики (или
# приватно) — так устроены правила TikTok для непроверенных приложений. У Buffer
# приложение проверено TikTok, и в режиме «automatic» он сам выкладывает ролик.
# Бесплатный тариф Buffer: до 3 соцсетей, TikTok входит, API на всех тарифах.
#
# БЕЗОПАСНОСТЬ: ключ не хранится в коде. Берётся из окружения (GitHub Secret):
#   BUFFER_API_KEY        — ключ из настроек Buffer (создаёт владелец аккаунта)
#   BUFFER_TIKTOK_CHANNEL — необязательно: id нужного TikTok-канала в Buffer,
#                           если там подключено несколько TikTok-аккаунтов.
#
# Поток: организация → TikTok-канал → загрузка mp4 на uploads.buffer.com →
# createPost(schedulingType=automatic, mode=customScheduled, dueAt=через пару минут).
import base64
import json
import datetime as dt
import os
import time

import requests

API = "https://api.buffer.com"
UPLOADS = "https://uploads.buffer.com/uploads"
TIMEOUT = 60


def _key():
    return os.getenv("BUFFER_API_KEY", "").strip()


def enabled():
    return bool(_key())


def _gql(query, variables=None):
    r = requests.post(
        API,
        headers={"Authorization": f"Bearer {_key()}", "Content-Type": "application/json"},
        json={"query": query, "variables": variables or {}},
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    d = r.json()
    if d.get("errors"):
        raise RuntimeError(f"Buffer API: {d['errors']}")
    return d["data"]


def organizations():
    d = _gql("query { account { organizations { id name } } }")
    return d["account"]["organizations"]


def channels(org_id):
    d = _gql("query { channels(input: { organizationId: %s }) { id name service } }" % _q(org_id))
    return d["channels"]


# TikTok «Халяль Интеллидженс» в Buffer (thomasala0). Закреплён, чтобы после подключения в Buffer
# TikTok школы Tamra автопилот не начал публиковать туда (раньше брался первый TikTok в списке).
HALAL_TIKTOK = "6b2530fdb77058c0400f643e"


def find_tiktok():
    """(organization_id, channel) TikTok-канала в Buffer или (None, None)."""
    wanted = os.getenv("BUFFER_TIKTOK_CHANNEL", "").strip() or HALAL_TIKTOK
    for org in organizations():
        for ch in channels(org["id"]):
            if wanted and ch["id"] == wanted:
                return org["id"], ch
            if not wanted and "tiktok" in str(ch.get("service", "")).lower():
                return org["id"], ch
    return None, None


def _q(s):
    """Строка как GraphQL-литерал."""
    return json.dumps(str(s), ensure_ascii=False)


def _b64(s):
    return base64.b64encode(s.encode("utf-8")).decode("ascii")


def upload_video(video_path, org_id):
    size = os.path.getsize(video_path)
    name = os.path.basename(video_path)
    headers = {
        "Authorization": f"Bearer {_key()}",
        "Tus-Resumable": "1.0.0",
        "Content-Type": "application/offset+octet-stream",
        "Upload-Length": str(size),
        "Upload-Metadata": f"filename {_b64(name)},organizationId {_b64(org_id)}",
    }
    with open(video_path, "rb") as f:
        r = requests.post(UPLOADS, headers=headers, data=f.read(), timeout=600)
    if r.status_code not in (200, 201):
        raise RuntimeError(f"Buffer загрузка видео: {r.status_code} {r.text[:300]}")
    try:
        asset = r.json() or {}
    except ValueError:
        asset = {}
    if isinstance(asset.get("asset"), dict):
        asset = asset["asset"]
    aid = asset.get("id") or r.headers.get("Location", "").rstrip("/").split("/")[-1]
    if not aid:
        raise RuntimeError(f"Buffer не вернул id видео: {r.status_code} {r.text[:300]}")
    return aid, asset.get("status")


def _wait_ready(asset_id, org_id, status):
    """Ждём, пока Buffer обработает видео (ready), не дольше ~4 минут."""
    wait, waited = 5, 0
    while status not in ("ready", None) and waited < 240:
        if status == "failed":
            raise RuntimeError("Buffer не смог обработать видео")
        time.sleep(wait)
        waited += wait
        wait = min(wait * 2, 60)
        d = _gql("query { assets(input: { organizationId: %s, ids: [%s] })"
                 " { edges { node { id status } } } }" % (_q(org_id), _q(asset_id)))
        edges = (d.get("assets") or {}).get("edges") or []
        status = edges[0]["node"]["status"] if edges else status


def find_channel(service, exclude=()):
    """(organization_id, channel) первого канала нужной площадки (tiktok, instagram, threads…),
    кроме каналов из exclude; или (None, None)."""
    for org in organizations():
        for ch in channels(org["id"]):
            if ch["id"] in exclude:
                continue
            if service in str(ch.get("service", "")).lower():
                return org["id"], ch
    return None, None


def post_video(video_path, caption, org_id, ch, ai_generated=True, delay_min=3):
    """Ролик в любой канал Buffer (TikTok, Instagram Reels, Threads). Возвращает id поста.
    В отличие от post_tiktok бросает исключение — вызывающий сам пишет ошибку."""
    service = str(ch.get("service", "")).lower()
    ai = "true" if ai_generated else "false"
    meta = {"tiktok": "tiktok: { isAiGenerated: %s }" % ai,
            "instagram": "instagram: { type: reel, shouldShareToFeed: true, isAiGenerated: %s }" % ai,
            "threads": "threads: { type: post }"}.get(service, "")
    limit = 500 if service == "threads" else 2200
    asset_id, status = upload_video(video_path, org_id)
    _wait_ready(asset_id, org_id, status)
    due = dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=delay_min)
    due_s = due.strftime("%Y-%m-%dT%H:%M:%S.000Z")
    mutation = (
        "mutation { createPost(input: {"
        f" text: {_q(caption[:limit])}, channelId: {_q(ch['id'])},"
        " schedulingType: automatic, mode: customScheduled, needsApproval: false,"
        + (f" metadata: {{ {meta} }}," if meta else "")
        + f" dueAt: {_q(due_s)},"
        f" assets: [{{ video: {{ id: {_q(asset_id)}, metadata: {{ thumbnailOffset: 1000 }} }} }}]"
        " }) { ... on PostActionSuccess { post { id dueAt status } }"
        " ... on MutationError { message } } }"
    )
    res = _gql(mutation)["createPost"]
    if res.get("message"):
        raise RuntimeError(f"Buffer: {res['message']}")
    print(f"[BUFFER] {service}: пост поставлен на {due_s} ({ch.get('name')}), id={res['post']['id']}")
    return res["post"]["id"]


# Instagram «Халяль Интеллидженс» в Buffer. Только по точному id: в той же
# организации Buffer есть Instagram школы Tamra, брать «первый попавшийся» нельзя.
# Пусто — Instagram не публикуется. Вписать id после подключения её аккаунта.
HALAL_INSTAGRAM = "6b350b46ff36e1dda2417de7"  # frey_a8973, подключён 30 дек


def find_halal_instagram():
    wanted = os.getenv("BUFFER_INSTAGRAM_CHANNEL", "").strip() or HALAL_INSTAGRAM
    if not wanted:
        return None, None
    for org in organizations():
        for ch in channels(org["id"]):
            if ch["id"] == wanted:
                return org["id"], ch
    return None, None


def post_instagram(video_path, caption, delay_min=3):
    """Reels в Instagram «Халяль Интеллидженс» через Buffer. id поста или None."""
    if not enabled():
        return None
    try:
        org_id, ch = find_halal_instagram()
        if not ch:
            return None
        return post_video(video_path, caption, org_id, ch, ai_generated=True, delay_min=delay_min)
    except Exception as e:
        print(f"[BUFFER] Instagram: ошибка публикации: {e}")
        return None


def post_tiktok(video_path, caption, delay_min=3):
    """
    Публикует ролик в TikTok через Buffer: Buffer сам выкладывает его через
    delay_min минут. Возвращает id поста в Buffer или None. Не роняет автопилот.
    """
    if not enabled():
        return None
    try:
        if not os.path.exists(video_path):
            print(f"[BUFFER] Нет файла: {video_path}")
            return None
        org_id, ch = find_tiktok()
        if not ch:
            print("[BUFFER] В Buffer не найден подключённый TikTok-канал.")
            return None
        asset_id, status = upload_video(video_path, org_id)
        _wait_ready(asset_id, org_id, status)
        due = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=delay_min))
        due_s = due.strftime("%Y-%m-%dT%H:%M:%S.000Z")
        # Значения вписаны в запрос напрямую (строки — в кавычках JSON, они же
        # валидны для GraphQL; enum-значения automatic/customScheduled — без кавычек).
        mutation = (
            "mutation { createPost(input: {"
            f" text: {_q(caption[:2200])}, channelId: {_q(ch['id'])},"
            " schedulingType: automatic, mode: customScheduled, needsApproval: false,"
            " metadata: { tiktok: { isAiGenerated: true } },"
            f" dueAt: {_q(due_s)},"
            f" assets: [{{ video: {{ id: {_q(asset_id)}, metadata: {{ thumbnailOffset: 2000 }} }} }}]"
            " }) { ... on PostActionSuccess { post { id dueAt status } }"
            " ... on MutationError { message } } }"
        )
        d = _gql(mutation)
        res = d["createPost"]
        if res.get("message"):
            print(f"[BUFFER] Пост не создан: {res['message']}")
            return None
        pid = res["post"]["id"]
        print(f"[BUFFER] TikTok: пост поставлен на {due_s} ({ch.get('name')}), id={pid}")
        return pid
    except Exception as e:
        print(f"[BUFFER] Ошибка публикации: {e}")
        return None


def post_status(post_id):
    """Статус поста в Buffer: scheduled / sending / sent / error и ссылка на ролик."""
    d = _gql("query { post(input: { id: %s }) { id status sentAt externalLink dueAt } }" % _q(post_id))
    return d["post"]


def check():
    """Проверка без публикации: ключ работает и TikTok-канал виден."""
    if not enabled():
        print("[BUFFER] Нет BUFFER_API_KEY.")
        return False
    try:
        for org in organizations():
            for ch in channels(org["id"]):
                print(f"[BUFFER] Канал: {ch.get('service')} — {ch.get('name')} (id {ch['id']})")
        org_id, ch = find_tiktok()
        print("[BUFFER] TikTok найден ✅" if ch else "[BUFFER] TikTok в Buffer не подключён ❌")
        return bool(ch)
    except Exception as e:
        print(f"[BUFFER] Проверка не прошла: {e}")
        return False


if __name__ == "__main__":
    check()
