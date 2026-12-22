# socials.py — Instagram, Threads и TikTok для бота Tamra School: подключение прямо из Telegram,
# хранение ключей и временная публичная ссылка на ролик.
#
# Ключи лежат в state/tamra_state.json в поле "social", зашифрованные тем же способом, что и
# ключ YouTube (tamra/yt_auth.py). Подключение — командами в чате с ботом:
#   инста <ключ>   — Instagram (профессиональный аккаунт, ключ из «Instagram API с входом через Instagram»)
#   тредс <ключ>   — Threads (ключ из «Threads API» в том же приложении Meta)
#   тикток         — ссылка на вход в TikTok; адрес страницы после входа присылаешь боту
# Ключи Meta живут 60 дней — бот сам продлевает их раз в неделю.
#
# Instagram и Threads забирают видео по ссылке. Ссылку даёт временный файл в релизе
# «tamra-media» этого репозитория (GITHUB_TOKEN из Actions); после публикации файл удаляется.
import os
import json
import time
import secrets
import urllib.parse
import requests

from tamra import yt_auth

IG_GRAPH = "https://graph.instagram.com/v21.0"
TH_GRAPH = "https://graph.threads.net/v1.0"
TT_API = "https://open.tiktokapis.com"
TT_REDIRECT = "https://github.com/tomasaloi1955-crypto/halal-intel-youtube-agent"
REFRESH_EVERY = 7 * 86400
MEDIA_TAG = "tamra-media"


# ── хранение ───────────────────────────────────────────────────────────────

def get(st, key):
    blob = (st.get("social") or {}).get(key)
    if not blob:
        return None
    try:
        return json.loads(yt_auth.decrypt(blob))
    except Exception as e:
        print(f"[TAMRA] Не расшифровала ключ {key}: {e}")
        return None


def put(st, key, data):
    st.setdefault("social", {})[key] = yt_auth.encrypt(json.dumps(data, ensure_ascii=False))


def drop(st, key):
    (st.get("social") or {}).pop(key, None)


def _err(r):
    try:
        d = r.json()
    except ValueError:
        return f"HTTP {r.status_code}"
    e = d.get("error") or {}
    return e.get("message") or e.get("error_user_msg") or str(d)[:200]


# ── Instagram и Threads (Meta) ─────────────────────────────────────────────

def connect_instagram(st, token):
    r = requests.get(f"{IG_GRAPH}/me", params={"fields": "user_id,username", "access_token": token},
                     timeout=30)
    if r.status_code != 200:
        raise RuntimeError(_err(r))
    d = r.json()
    put(st, "ig", {"token": token, "user_id": str(d.get("user_id") or d["id"]),
                   "username": d.get("username"), "refreshed": time.time()})
    return d.get("username") or "аккаунт"


def connect_threads(st, token):
    r = requests.get(f"{TH_GRAPH}/me", params={"fields": "id,username", "access_token": token},
                     timeout=30)
    if r.status_code != 200:
        raise RuntimeError(_err(r))
    d = r.json()
    put(st, "threads", {"token": token, "user_id": str(d["id"]), "username": d.get("username"),
                        "refreshed": time.time()})
    return d.get("username") or "аккаунт"


def refresh_meta(st):
    """Продлевает ключи Instagram и Threads раз в неделю (живут 60 дней). Возвращает список
    проблем для сообщения хозяйке (пустой — всё хорошо)."""
    problems = []
    for key, url, grant, name in (
            ("ig", "https://graph.instagram.com/refresh_access_token", "ig_refresh_token", "Instagram"),
            ("threads", "https://graph.threads.net/refresh_access_token", "th_refresh_token", "Threads")):
        c = get(st, key)
        if not c or time.time() - c.get("refreshed", 0) < REFRESH_EVERY:
            continue
        try:
            r = requests.get(url, params={"grant_type": grant, "access_token": c["token"]}, timeout=30)
            if r.status_code != 200:
                raise RuntimeError(_err(r))
            c["token"] = r.json()["access_token"]
            c["refreshed"] = time.time()
            put(st, key, c)
        except Exception as e:
            c["refreshed"] = time.time() - REFRESH_EVERY + 86400  # следующая попытка через сутки
            put(st, key, c)
            problems.append(f"{name}: не продлила ключ ({str(e)[:150]})")
    return problems


def _wait_container(url, params, done=("FINISHED",), field="status"):
    for _ in range(60):  # обработка видео — до нескольких минут
        d = requests.get(url, params=params, timeout=30).json()
        code = d.get(field)
        if code in done:
            return
        if code in ("ERROR", "EXPIRED"):
            raise RuntimeError(d.get("error_message") or d.get("status") or code)
        time.sleep(10)
    raise RuntimeError("слишком долго обрабатывает видео")


def instagram_reel_by_url(c, video_url, caption):
    base = f"{IG_GRAPH}/{c['user_id']}"
    r = requests.post(f"{base}/media", params={
        "access_token": c["token"], "media_type": "REELS", "video_url": video_url,
        "caption": caption[:2200], "share_to_feed": "true"}, timeout=60)
    if r.status_code != 200:
        raise RuntimeError(_err(r))
    cid = r.json()["id"]
    _wait_container(f"{IG_GRAPH}/{cid}", {"access_token": c["token"], "fields": "status_code,status"},
                    field="status_code")
    pub = requests.post(f"{base}/media_publish",
                        params={"access_token": c["token"], "creation_id": cid}, timeout=60)
    if pub.status_code != 200:
        raise RuntimeError(_err(pub))
    return pub.json().get("id")


def threads_video(c, video_url, text):
    base = f"{TH_GRAPH}/{c['user_id']}"
    r = requests.post(f"{base}/threads", params={
        "access_token": c["token"], "media_type": "VIDEO", "video_url": video_url,
        "text": text[:500]}, timeout=60)
    if r.status_code != 200:
        raise RuntimeError(_err(r))
    cid = r.json()["id"]
    _wait_container(f"{TH_GRAPH}/{cid}", {"access_token": c["token"], "fields": "status,error_message"})
    pub = requests.post(f"{base}/threads_publish",
                        params={"access_token": c["token"], "creation_id": cid}, timeout=60)
    if pub.status_code != 200:
        raise RuntimeError(_err(pub))
    return pub.json().get("id")


def threads_text(texts, caption):
    """Threads: до 500 знаков, один тег. Хук + подпись без хэштегов + #tamraschool."""
    body = (texts.get("caption") or caption).strip()
    hook = (texts.get("hook") or "").strip()
    text = f"{hook}\n\n{body}" if hook and not body.startswith(hook) else body
    return (text[:480].rstrip() + "\n#tamraschool")[:500]


# ── TikTok ─────────────────────────────────────────────────────────────────

def tiktok_auth_url(st):
    key = os.getenv("TAMRA_TIKTOK_CLIENT_KEY") or os.getenv("TIKTOK_CLIENT_KEY", "")
    if not key:
        raise RuntimeError("нет TIKTOK_CLIENT_KEY")
    st["tt_state"] = secrets.token_urlsafe(12)
    return "https://www.tiktok.com/v2/auth/authorize/?" + urllib.parse.urlencode({
        "client_key": key.strip(), "scope": "user.info.basic,video.upload", "response_type": "code",
        "redirect_uri": TT_REDIRECT, "state": st["tt_state"]})


def tiktok_exchange(st, pasted_url):
    q = urllib.parse.parse_qs(urllib.parse.urlparse(pasted_url.strip()).query)
    if q.get("error"):
        raise RuntimeError("TikTok не дал доступ")
    code = (q.get("code") or [""])[0]
    if not code:
        raise RuntimeError("в адресе нет кода")
    if st.get("tt_state") and (q.get("state") or [""])[0] != st["tt_state"]:
        raise RuntimeError("это адрес от старой ссылки — напиши «тикток» и пройди заново")
    key = (os.getenv("TAMRA_TIKTOK_CLIENT_KEY") or os.getenv("TIKTOK_CLIENT_KEY", "")).strip()
    secret = (os.getenv("TAMRA_TIKTOK_CLIENT_SECRET") or os.getenv("TIKTOK_CLIENT_SECRET", "")).strip()
    r = requests.post(f"{TT_API}/v2/oauth/token/", data={
        "client_key": key, "client_secret": secret, "code": code,
        "grant_type": "authorization_code", "redirect_uri": TT_REDIRECT}, timeout=60)
    d = r.json()
    if "access_token" not in d:
        raise RuntimeError(d.get("error_description") or str(d)[:200])
    tok = {"access_token": d["access_token"], "refresh_token": d["refresh_token"],
           "expires_at": int(time.time()) + int(d.get("expires_in", 86400)) - 120}
    name = ""
    try:
        u = requests.get(f"{TT_API}/v2/user/info/", params={"fields": "display_name"},
                         headers={"Authorization": f"Bearer {tok['access_token']}"}, timeout=30).json()
        name = u.get("data", {}).get("user", {}).get("display_name", "")
    except Exception:
        pass
    put(st, "tiktok", {**tok, "name": name})
    st.pop("tt_state", None)
    return name or "аккаунт"


def tiktok_seed(st):
    """Кладёт ключ TikTok из состояния в файл, который читает tiktok_uploader (аккаунт TAMRA_)."""
    c = get(st, "tiktok")
    if not c:
        return
    from tiktok_uploader import _save_tokens
    _save_tokens({k: c[k] for k in ("access_token", "refresh_token", "expires_at")}, "TAMRA_")


def tiktok_store(st):
    """После публикации забирает обновлённый ключ (TikTok меняет его раз в сутки)."""
    c = get(st, "tiktok")
    if not c:
        return
    from tiktok_uploader import _load_tokens
    tok = _load_tokens("TAMRA_")
    if tok and tok.get("access_token") != c.get("access_token"):
        c.update({k: tok[k] for k in ("access_token", "refresh_token", "expires_at") if k in tok})
        put(st, "tiktok", c)


# ── временная публичная ссылка на ролик ─────────────────────────────────────

class PublicFile:
    """with PublicFile(path) as url: ... — файл в релизе tamra-media, после выхода удаляется."""

    def __init__(self, path):
        self.path = path
        self.asset_id = None
        self.repo = os.getenv("GITHUB_REPOSITORY", "")
        self.token = os.getenv("GITHUB_TOKEN", "")
        self.h = {"Authorization": f"Bearer {self.token}", "Accept": "application/vnd.github+json"}

    def _release(self):
        api = f"https://api.github.com/repos/{self.repo}/releases"
        r = requests.get(f"{api}/tags/{MEDIA_TAG}", headers=self.h, timeout=30)
        if r.status_code == 200:
            return r.json()["id"]
        r = requests.post(api, headers=self.h, timeout=30, json={
            "tag_name": MEDIA_TAG, "name": "Временные файлы публикаций Tamra", "prerelease": True,
            "body": "Бот Tamra кладёт сюда ролик на время публикации в Instagram и Threads и сразу удаляет."})
        r.raise_for_status()
        return r.json()["id"]

    def __enter__(self):
        if not self.repo or not self.token:
            raise RuntimeError("нет GITHUB_TOKEN — негде взять ссылку на видео")
        rid = self._release()
        name = f"tamra_{int(time.time())}_{secrets.token_hex(3)}.mp4"
        with open(self.path, "rb") as f:
            r = requests.post(f"https://uploads.github.com/repos/{self.repo}/releases/{rid}/assets",
                              params={"name": name}, data=f, timeout=600,
                              headers={**self.h, "Content-Type": "video/mp4"})
        r.raise_for_status()
        a = r.json()
        self.asset_id = a["id"]
        return a["browser_download_url"]

    def __exit__(self, *exc):
        if self.asset_id:
            try:
                requests.delete(f"https://api.github.com/repos/{self.repo}/releases/assets/{self.asset_id}",
                                headers=self.h, timeout=30)
            except Exception as e:
                print(f"[TAMRA] Не удалила временный файл: {e}")
        return False


def _buffer_names():
    """Имена каналов школы в Buffer (TikTok, Instagram) или None."""
    try:
        from tamra.publish import _buffer_channel
        return tuple((_buffer_channel(s)[1] or {}).get("name") for s in ("tiktok", "instagram", "threads"))
    except Exception as e:
        print(f"[TAMRA] Buffer недоступен: {e}")
        return None, None, None


def status_text(st):
    """Что подключено — для команды «площадки»."""
    ig, th, tt = get(st, "ig"), get(st, "threads"), get(st, "tiktok")
    ch = st.get("tg_channel")
    yt = bool(st.get("yt_token_enc") or os.getenv("TAMRA_YOUTUBE_TOKEN_JSON"))
    ig_env = bool(os.getenv("TAMRA_IG_USER_ID") and os.getenv("TAMRA_IG_ACCESS_TOKEN"))
    bt, bi, bth = _buffer_names()
    rows = [
        ("YouTube", "✅ подключён" if yt else "❌ нет — напиши «ютуб»"),
        ("Instagram", f"✅ @{bi} (через Buffer)" if bi else f"✅ @{ig.get('username')}" if ig else "✅ из секретов" if ig_env
         else "❌ нет — напиши «инста»"),
        ("Threads", f"✅ @{bth} (через Buffer)" if bth else f"✅ @{th.get('username')}" if th else "❌ нет — напиши «тредс»"),
        ("TikTok", (f"✅ @{bt} (через Buffer)" if bt
                    else f"✅ {tt.get('name') or 'подключён'} (ролик уходит в черновики TikTok)" if tt
                    else "❌ нет — напиши «тикток»")),
        ("Telegram", f"✅ «{ch['title']}»" if ch else "❌ нет — напиши «канал»"),
    ]
    return "Площадки:\n" + "\n".join(f"• {a}: {b}" for a, b in rows)
