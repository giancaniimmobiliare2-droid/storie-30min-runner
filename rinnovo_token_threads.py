import base64
import json
import os
import ssl
import time
import urllib.error
import urllib.request

from nacl import encoding, public

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ENV_PATH = os.path.join(BASE_DIR, ".env")
STATO_PROMO_FILE = os.path.join(BASE_DIR, "stato_promo_portali.json")
DEFAULT_THREADS_USER_ID = "27921035330824293"
DEFAULT_REPO = "giancaniimmobiliare2-droid/immobiliare-giancani-automazioni"
REFRESH_INTERVAL_SEC = 15 * 86400  # Rinnovo preventivo ogni 15 giorni (validità 60 giorni)


def _ssl_ctx():
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


def _read_env_dict():
    env = {}
    if os.path.exists(ENV_PATH):
        for line in open(ENV_PATH, encoding="utf-8"):
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.strip().split("=", 1)
                env[k.strip()] = v.strip()
    return env


def _upsert_env(updates: dict):
    if not os.path.exists(ENV_PATH):
        return False
    lines = open(ENV_PATH, encoding="utf-8").read().splitlines()
    seen = set()
    new_lines = []
    for ln in lines:
        stripped = ln.strip()
        if "=" in ln and not stripped.startswith("#"):
            k = ln.split("=", 1)[0].strip()
            if k in updates:
                new_lines.append(f"{k}={updates[k]}")
                seen.add(k)
                continue
        new_lines.append(ln)
    for k, v in updates.items():
        if k not in seen:
            new_lines.append(f"{k}={v}")
    with open(ENV_PATH, "w", encoding="utf-8") as f:
        f.write("\n".join(new_lines) + "\n")
    return True


def _encrypt_gh_secret(public_key_b64: str, secret_value: str) -> str:
    pub_key = public.PublicKey(public_key_b64.encode("utf-8"), encoding.Base64Encoder())
    sealed_box = public.SealedBox(pub_key)
    encrypted = sealed_box.encrypt(secret_value.encode("utf-8"))
    return base64.b64encode(encrypted).decode("utf-8")


def salva_secret_github(secret_name: str, secret_value: str, repo: str = DEFAULT_REPO) -> bool:
    env = _read_env_dict()
    gh_tok = (
        os.environ.get("LIVE_GITHUB_TOKEN")
        or os.environ.get("GITHUB_TOKEN_DROID")
        or os.environ.get("GITHUB_TOKEN")
        or env.get("GITHUB_TOKEN_DROID")
        or ""
    ).strip()
    if not gh_tok or not secret_value:
        return False

    headers = {
        "Authorization": f"Bearer {gh_tok}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "giancani-threads-renewer",
        "Content-Type": "application/json",
    }
    pk_req = urllib.request.Request(f"https://api.github.com/repos/{repo}/actions/secrets/public-key", headers=headers)
    pk_data = json.loads(urllib.request.urlopen(pk_req, timeout=20).read().decode("utf-8"))
    enc = _encrypt_gh_secret(pk_data["key"], secret_value)
    put_req = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/actions/secrets/{secret_name}",
        data=json.dumps({"encrypted_value": enc, "key_id": pk_data["key_id"]}).encode("utf-8"),
        headers=headers,
        method="PUT",
    )
    with urllib.request.urlopen(put_req, timeout=20) as resp:
        return resp.status in (201, 204)


def verifica_token_threads(token: str) -> dict:
    url = f"https://graph.threads.net/v1.0/me?fields=id,username,name&access_token={token}"
    raw = urllib.request.urlopen(url, timeout=15, context=_ssl_ctx()).read().decode("utf-8")
    return json.loads(raw)


def rinnova_token_threads(token: str) -> dict:
    url = f"https://graph.threads.net/refresh_access_token?grant_type=th_refresh_token&access_token={token}"
    raw = urllib.request.urlopen(url, timeout=20, context=_ssl_ctx()).read().decode("utf-8")
    return json.loads(raw)


def _carica_stato():
    if os.path.exists(STATO_PROMO_FILE):
        try:
            return json.load(open(STATO_PROMO_FILE, encoding="utf-8"))
        except Exception:
            pass
    return {}


def _salva_stato(stato: dict):
    with open(STATO_PROMO_FILE, "w", encoding="utf-8") as f:
        json.dump(stato, f, ensure_ascii=False, indent=2)
    try:
        pubblica_stato_su_tv_pubblico(stato)
    except Exception:
        pass


def pubblica_stato_su_tv_pubblico(stato: dict, repo_pub: str = "giancaniimmobiliare2-droid/tv-immobiliare-giancani") -> bool:
    env = _read_env_dict()
    gh_tok = (
        os.environ.get("LIVE_GITHUB_TOKEN")
        or os.environ.get("GITHUB_TOKEN_DROID")
        or os.environ.get("GITHUB_TOKEN")
        or env.get("GITHUB_TOKEN_DROID")
        or ""
    ).strip()
    if not gh_tok:
        return False
    safe_st = {k: v for k, v in stato.items() if k != "token"}
    b64 = base64.b64encode(json.dumps(safe_st, ensure_ascii=False, indent=2).encode("utf-8")).decode("ascii")
    headers = {
        "Authorization": f"Bearer {gh_tok}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "giancani-threads-status",
        "Content-Type": "application/json",
    }
    url = f"https://api.github.com/repos/{repo_pub}/contents/stato_promo_portali.json"
    body = {"message": "chore(status): aggiorna stato pubblico Portali & Threads [skip ci]", "content": b64, "branch": "main"}
    try:
        rg = urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=12)
        body["sha"] = json.loads(rg.read().decode("utf-8")).get("sha")
    except Exception:
        pass
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), headers=headers, method="PUT")
    with urllib.request.urlopen(req, timeout=15) as resp:
        return resp.status in (200, 201)


def rinnova_e_persisti_threads(token_override: str = "", forza: bool = True) -> dict:
    env = _read_env_dict()
    tok = (
        token_override
        or os.environ.get("THREADS_ACCESS_TOKEN")
        or os.environ.get("THREADS_TOKEN")
        or env.get("THREADS_ACCESS_TOKEN")
        or env.get("THREADS_TOKEN")
        or ""
    ).strip()
    if not tok:
        return {"ok": False, "error": "THREADS_ACCESS_TOKEN mancante"}

    stato = _carica_stato()
    last_ts = float(stato.get("threads_last_refresh_ts", 0) or 0)
    if not forza and (time.time() - last_ts) < REFRESH_INTERVAL_SEC:
        return {"ok": True, "skipped": True, "token": tok}

    me = verifica_token_threads(tok)
    ref = rinnova_token_threads(tok)
    nuovo_tok = ref.get("access_token") or tok
    expires_sec = int(ref.get("expires_in") or 5184000)
    giorni = round(expires_sec / 86400)
    uid = str(me.get("id") or os.environ.get("THREADS_USER_ID") or DEFAULT_THREADS_USER_ID)

    os.environ["THREADS_ACCESS_TOKEN"] = nuovo_tok
    os.environ["THREADS_USER_ID"] = uid
    _upsert_env({"THREADS_ACCESS_TOKEN": nuovo_tok, "THREADS_USER_ID": uid})

    gh_tok_ok = False
    gh_uid_ok = False
    try:
        gh_tok_ok = salva_secret_github("THREADS_ACCESS_TOKEN", nuovo_tok)
        gh_uid_ok = salva_secret_github("THREADS_USER_ID", uid)
    except Exception:
        pass

    stato["threads_ok"] = True
    stato["threads_err"] = ""
    stato["threads_username"] = me.get("username", "giancani_immobiliare")
    stato["threads_last_refresh_ts"] = time.time()
    stato["threads_scadenza_giorni"] = giorni
    _salva_stato(stato)

    return {
        "ok": True,
        "id": uid,
        "username": me.get("username"),
        "expires_days": giorni,
        "gh_secret_token_ok": gh_tok_ok,
        "gh_secret_uid_ok": gh_uid_ok,
        "token": nuovo_tok,
    }


if __name__ == "__main__":
    res = rinnova_e_persisti_threads(forza=True)
    safe = {k: v for k, v in res.items() if k != "token"}
    print("THREADS_RENEW_RESULT:", json.dumps(safe, ensure_ascii=False))
    if not res.get("ok"):
        raise SystemExit(1)
