import os
import random
import re
import subprocess
import time
import uuid

from portali_mondo_data import FEED_XML_UFFICIALI, PORTALI_VETRINA
from portali_palette import PALETTE_PORTALI
from portali_traduzioni import formatta_traduzioni_portale
from promo_portali_render import genera_composito_portale_9_16

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PROMO_FILE = os.path.join(BASE_DIR, "config_promo_portali.json")
STATO_PROMO_FILE = os.path.join(BASE_DIR, "stato_promo_portali.json")


def _normalizza_mq(testo: str) -> str:
    txt = re.sub(r"\bmq\.?\b", "metri quadri", str(testo or ""), flags=re.IGNORECASE)
    txt = re.sub(r"m\s*²", "metri quadri", txt, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", txt).strip()


def leggi_config_promo_portali(carica_json_fn):
    default_cfg = {
        "attivo": True,
        "pubblica_threads": True,
        "orario_mattina": "10:00",
        "orario_sera": "19:00",
        "lingue": ["it", "en", "fr", "de", "es"],
        "promemoria_utente": "",
        "nota_modifica": "",
    }
    raw = carica_json_fn(CONFIG_PROMO_FILE, {})
    if isinstance(raw, dict):
        default_cfg.update(raw)
    return default_cfg


def _parse_hhmm(hhmm: str, default_min: int) -> int:
    m = re.match(r"^\s*(\d{1,2}):(\d{2})\s*$", str(hhmm or ""))
    if not m:
        return default_min
    return int(m.group(1)) * 60 + int(m.group(2))


def determina_slot_corrente(now_it, cfg, stato, oggi_str):
    now_min = now_it.hour * 60 + now_it.minute
    m_min = _parse_hhmm(cfg.get("orario_mattina", "10:00"), 10 * 60)
    s_min = _parse_hhmm(cfg.get("orario_sera", "19:00"), 19 * 60)

    if m_min <= now_min <= m_min + 55 and stato.get("slot_10_data") != oggi_str:
        return "slot_10_data", cfg.get("orario_mattina", "10:00")
    if s_min <= now_min <= s_min + 55 and stato.get("slot_19_data") != oggi_str:
        return "slot_19_data", cfg.get("orario_sera", "19:00")
    return None, None


def _ordina_locandine_priorita_48_nazioni(files: list[str]) -> list[str]:
    nuove = [p for p in files if os.path.basename(p).startswith(("12_", "13_", "14_"))]
    altre = [p for p in files if p not in nuove]
    # Alterna nuove 48-nazioni e locandine pubblicitarie esistenti così le 3 nuove girano subito
    ordered = []
    max_len = max(len(nuove), len(altre))
    for i in range(max_len):
        if i < len(nuove):
            ordered.append(nuove[i])
        if i < len(altre):
            ordered.append(altre[i])
    return ordered or files


def _scegli_immobile_random(immobili: list, stato: dict):
    usati = set(stato.get("immobili_usati", []))
    candidati = [im for im in immobili if im.get("nome_foglio") not in usati and im.get("foto_entries")]
    if not candidati:
        candidati = [im for im in immobili if im.get("foto_entries")] or immobili
        usati = set()
    scelto = random.choice(candidati)
    usati_list = [x for x in stato.get("immobili_usati", []) if x != scelto.get("nome_foglio")]
    usati_list.append(scelto.get("nome_foglio"))
    stato["immobili_usati"] = usati_list[-max(1, len(immobili) - 1):]
    return scelto


def _scarica_foto_locale_immobile(immobile, foto_entry, scratch_dir):
    import motore_grafica_storie as mgs

    media_info = {
        "fotoUrl": (foto_entry or {}).get("fotoUrl") or "",
        "titolo": immobile.get("titolo", ""),
    }
    img = mgs.get_clean_property_photo(media_info, target_size=(520, 360))
    out_jpg = os.path.join(scratch_dir, f"promo_prop_{uuid.uuid4().hex[:6]}.jpg")
    img.save(out_jpg, "JPEG", quality=92)
    return out_jpg


def esegui_promo_portali_mondo(bot_mod, dry_run=False, forza=False):
    now_it = bot_mod.now_rome()
    oggi_str = now_it.strftime("%Y-%m-%d")
    cfg = leggi_config_promo_portali(bot_mod.carica_json)
    stato = bot_mod.carica_json(STATO_PROMO_FILE, {
        "passaggio_idx": 0,
        "locandina_idx": 0,
        "slot_10_data": "",
        "slot_19_data": "",
        "immobili_usati": [],
        "ultimo_esito": "",
    })

    if not forza:
        if not cfg.get("attivo", True):
            bot_mod.log("⏸️ Promo Portali 10:00/19:00 disattivata da configurazione.")
            return "disabled"
        slot_key, slot_label = determina_slot_corrente(now_it, cfg, stato, oggi_str)
        if not slot_key:
            bot_mod.log(
                f"⏰ Promo Portali 10:00/19:00 non in finestra attiva o già pubblicata oggi "
                f"(ora IT {now_it.strftime('%H:%M')}, 10:{stato.get('slot_10_data')}, 19:{stato.get('slot_19_data')})."
            )
            return "wait_slot"
    else:
        slot_key = "slot_10_data" if now_it.hour < 15 else "slot_19_data"
        slot_label = now_it.strftime("%H:%M")

    immobili = bot_mod.carica_tutti_immobili_daria()
    if not immobili:
        bot_mod.log("❌ Nessun immobile disponibile per Promo Portali.")
        return "empty"

    locandine = _ordina_locandine_priorita_48_nazioni(bot_mod.elenca_immagini_chiusura())
    if not locandine:
        bot_mod.log("❌ Nessuna grafica trovata nella cartella assets/chiusura_giornaliera.")
        return "no_graphics"

    pass_idx = int(stato.get("passaggio_idx", 0))
    loc_idx = int(stato.get("locandina_idx", 0))

    immobile = _scegli_immobile_random(immobili, stato)
    foto_entry = bot_mod.seleziona_foto_per_immobile(immobile) or (immobile.get("foto_entries") or [{}])[0]
    col_f_raw = foto_entry.get("testoF") or f"{immobile.get('titolo', 'Immobile Immobiliare Giancani')}."
    col_f_text = _normalizza_mq(col_f_raw)
    if not col_f_text.endswith("— Immobiliare Giancani"):
        col_f_text = f"{col_f_text} — Immobiliare Giancani"

    portale = PORTALI_VETRINA[pass_idx % len(PORTALI_VETRINA)]
    palette = PALETTE_PORTALI[pass_idx % len(PALETTE_PORTALI)]
    traduzioni = formatta_traduzioni_portale(portale["nazione_it"], portale["url"])
    base_graphic = locandine[loc_idx % len(locandine)]
    prop_photo_local = _scarica_foto_locale_immobile(immobile, foto_entry, bot_mod.SCRATCH_DIR)

    base_png = os.path.join(bot_mod.SCRATCH_DIR, f"promo_base_{uuid.uuid4().hex[:6]}.png")
    overlay_png = os.path.join(bot_mod.SCRATCH_DIR, f"promo_ovl_{uuid.uuid4().hex[:6]}.png")
    preview_png = os.path.join(bot_mod.SCRATCH_DIR, f"promo_preview_{uuid.uuid4().hex[:6]}.png")

    genera_composito_portale_9_16(
        base_img_path=base_graphic,
        prop_photo_path=prop_photo_local,
        immobile=immobile,
        col_f_text=col_f_text,
        portale=portale,
        traduzioni=traduzioni,
        palette=palette,
        out_base_png=base_png,
        out_overlay_png=overlay_png,
        out_preview_png=preview_png,
    )

    audio_src, nome_musica = bot_mod.seleziona_traccia_musica_casuale(stato)
    ffmpeg_bin = bot_mod.find_ffmpeg()
    out_mp4 = os.path.join(bot_mod.SCRATCH_DIR, f"promo_portali_{uuid.uuid4().hex[:8]}.mp4")
    cmd = [
        ffmpeg_bin, "-y",
        "-loop", "1", "-i", base_png,
        "-loop", "1", "-i", overlay_png,
        "-stream_loop", "-1", "-i", audio_src,
        "-filter_complex",
        "[0:v][1:v]overlay=0:0:enable='between(t,4.5,15)'[vout];"
        "[2:a]afade=t=in:st=0:d=0.5,afade=t=out:st=13.5:d=1.5,volume=0.85[aout]",
        "-map", "[vout]",
        "-map", "[aout]",
        "-c:v", "libx264",
        "-tune", "stillimage",
        "-preset", "veryfast",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        "-t", "15",
        out_mp4,
    ]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=90)
    if proc.returncode != 0 or not os.path.exists(out_mp4) or os.path.getsize(out_mp4) < 50000:
        raise RuntimeError(f"FFmpeg promo portali fallito (rc={proc.returncode}): {proc.stderr.decode('utf-8', errors='ignore')[-400:]}")

    caption_full = (
        f"🌍 {portale['portale']} ({portale['nazione_it']}) • {immobile.get('titolo', '')}\n\n"
        f"🇮🇹 {traduzioni['it']}\n"
        f"🇬🇧 {traduzioni['en']}\n"
        f"🇫🇷 {traduzioni['fr']}\n"
        f"🇩🇪 {traduzioni['de']}\n"
        f"🇪🇸 {traduzioni['es']}\n\n"
        f"{col_f_text}"
    )

    bot_mod.log(
        f"🌍 [PROMO PORTALI {slot_label}] Passaggio #{pass_idx + 1} | Grafica: {os.path.basename(base_graphic)} | "
        f"Colore: {palette['nome']} | Portale: {portale['portale']} ({portale['nazione_it']}) | "
        f"Immobile random: {immobile.get('titolo')}"
    )

    if dry_run:
        bot_mod.log(f"🧪 [DRY-RUN PROMO] Preview PNG: {preview_png}")
        bot_mod.log(f"🧪 [DRY-RUN PROMO] Video MP4: {out_mp4} ({os.path.getsize(out_mp4)} byte)")
        bot_mod.log(f"📝 Caption:\n{caption_full}")
        return {
            "status": "dry_run_ok",
            "preview_png": preview_png,
            "video_mp4": out_mp4,
            "palette": palette["nome"],
            "portale": portale["portale"],
            "nazione": portale["nazione_it"],
            "immobile": immobile.get("titolo"),
        }

def _carica_preview_su_github_web(preview_png_path: str) -> str:
    import base64
    import io
    import requests
    from PIL import Image

    token = (
        os.environ.get("LIVE_GITHUB_TOKEN")
        or os.environ.get("GITHUB_TOKEN_DROID")
        or os.environ.get("GITHUB_TOKEN")
    )
    if not token or not os.path.exists(preview_png_path):
        return ""
    try:
        buf = io.BytesIO()
        Image.open(preview_png_path).convert("RGB").save(buf, "JPEG", quality=88)
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        repo = os.environ.get("WEB_FEED_REPO", "giancaniimmobiliare2-droid/tv-immobiliare-giancani")
        url = f"https://api.github.com/repos/{repo}/contents/promo_portali_latest.jpg"
        headers = {
            "Authorization": f"token {token}",
            "Accept": "application/vnd.github.v3+json",
            "User-Agent": "Giancani-Promo-Portali",
        }
        rg = requests.get(url, headers=headers, timeout=12, verify=False)
        body = {
            "message": "chore(promo): Aggiorna immagine promo portali per Threads/Social [skip ci]",
            "content": b64,
            "branch": "main",
        }
        if rg.status_code == 200:
            body["sha"] = rg.json().get("sha")
        rp = requests.put(url, headers=headers, json=body, timeout=20, verify=False)
        if rp.status_code in (200, 201):
            return f"https://raw.githubusercontent.com/{repo}/main/promo_portali_latest.jpg?v={int(time.time())}"
    except Exception:
        pass
    return ""


def pubblica_su_threads_promo(caption_full: str, image_url: str, bot_mod) -> dict:
    import json
    import ssl
    import urllib.error
    import urllib.parse
    import urllib.request

    threads_user_id = os.environ.get("THREADS_USER_ID", "27921035330824293").strip() or "27921035330824293"
    # Rinnovo preventivo automatico ogni 15 giorni tramite rinnovo_token_threads.py
    try:
        import rinnovo_token_threads as _rtt
        _r_info = _rtt.rinnova_e_persisti_threads(forza=False)
        if _r_info.get("ok") and _r_info.get("token"):
            os.environ["THREADS_ACCESS_TOKEN"] = _r_info["token"]
    except Exception:
        pass
    threads_token = (os.environ.get("THREADS_ACCESS_TOKEN") or os.environ.get("THREADS_TOKEN") or "").strip()
    if not threads_token:
        return {
            "success": False,
            "url": "https://www.threads.net/@giancani_immobiliare",
            "error": "THREADS_ACCESS_TOKEN mancante (rinnovare su Telegram)",
        }

    # Meta Threads API limita i post a 500 caratteri: manteniamo lingue + link + chiusura brand
    text_th = caption_full.strip()
    if len(text_th) > 485:
        text_th = text_th[:450].rstrip() + "...\n— Immobiliare Giancani"

    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE

    payload = {"text": text_th, "access_token": threads_token}
    if image_url and image_url.startswith("http"):
        payload["media_type"] = "IMAGE"
        payload["image_url"] = image_url
    else:
        payload["media_type"] = "TEXT"

    try:
        c_url = f"https://graph.threads.net/v1.0/{threads_user_id}/threads"
        req = urllib.request.Request(c_url, data=urllib.parse.urlencode(payload).encode("utf-8"), method="POST")
        with urllib.request.urlopen(req, timeout=30, context=ctx) as resp:
            creation_id = json.loads(resp.read().decode("utf-8")).get("id")
        if not creation_id:
            return {"success": False, "url": "https://www.threads.net/@giancani_immobiliare", "error": "creation_id vuoto"}

        time.sleep(4 if payload["media_type"] == "IMAGE" else 2)
        p_url = f"https://graph.threads.net/v1.0/{threads_user_id}/threads_publish"
        p_req = urllib.request.Request(
            p_url,
            data=urllib.parse.urlencode({"creation_id": creation_id, "access_token": threads_token}).encode("utf-8"),
            method="POST",
        )
        with urllib.request.urlopen(p_req, timeout=30, context=ctx) as resp:
            post_id = json.loads(resp.read().decode("utf-8")).get("id")

        permalink = "https://www.threads.net/@giancani_immobiliare"
        try:
            i_url = f"https://graph.threads.net/v1.0/{post_id}?fields=permalink&access_token={threads_token}"
            with urllib.request.urlopen(urllib.request.Request(i_url), timeout=15, context=ctx) as r_i:
                info = json.loads(r_i.read().decode("utf-8"))
                if info.get("permalink"):
                    permalink = info["permalink"]
        except Exception:
            pass
        bot_mod.log(f"   🧵 Threads (@giancani_immobiliare): OK -> {permalink}")
        return {"success": True, "post_id": post_id, "url": permalink}
    except urllib.error.HTTPError as he:
        err_body = he.read().decode("utf-8", errors="ignore")[:180]
        bot_mod.log(f"   ⚠️ Threads HTTP {he.code}: {err_body}")
        return {"success": False, "url": "https://www.threads.net/@giancani_immobiliare", "error": f"HTTP {he.code}: {err_body}"}
    except Exception as e_th:
        bot_mod.log(f"   ⚠️ Threads ERR: {e_th}")
        return {"success": False, "url": "https://www.threads.net/@giancani_immobiliare", "error": str(e_th)}


    res_fb = bot_mod.pubblica_storia_facebook(bot_mod.FB_PAGE_ID, bot_mod.FB_PAGE_TOKEN, out_mp4)
    res_ant = {"success": False, "error": "Non configurato"}
    if bot_mod.FB_ANTONIO_ID and bot_mod.FB_ANTONIO_TOKEN:
        res_ant = bot_mod.pubblica_storia_facebook(bot_mod.FB_ANTONIO_ID, bot_mod.FB_ANTONIO_TOKEN, out_mp4)
    res_ig = bot_mod.pubblica_storia_instagram(out_mp4)
    item_pub = {
        "titolo": f"{immobile.get('titolo', 'Immobile')} • {portale['nazione_it']} ({portale['portale']})",
        "prezzo": immobile.get("prezzo", ""),
        "mq": _normalizza_mq(immobile.get("mq", "")),
        "fotoUrl": foto_entry.get("fotoUrl", ""),
        "testoF": caption_full,
    }
    res_yt = bot_mod.pubblica_short_youtube(out_mp4, item_pub)

    res_th = {"success": False, "url": "https://www.threads.net/@giancani_immobiliare", "error": "Disabilitato"}
    if cfg.get("pubblica_threads", True):
        pub_img_url = _carica_preview_su_github_web(preview_png)
        res_th = pubblica_su_threads_promo(caption_full, pub_img_url, bot_mod)

    stato["passaggio_idx"] = pass_idx + 1
    stato["locandina_idx"] = (loc_idx + 1) % len(locandine)
    stato[slot_key] = oggi_str
    stato["threads_ok"] = bool(res_th.get("success"))
    stato["threads_err"] = "" if res_th.get("success") else str(res_th.get("error", ""))[:120]
    stato["ultimo_esito"] = (
        f"{oggi_str} {now_it.strftime('%H:%M')} • {portale['portale']} ({portale['nazione_it']}) • "
        f"Colore {palette['nome']} • {immobile.get('titolo')} | FB:{res_fb.get('success')} IG:{res_ig.get('success')} YT:{res_yt.get('success')} TH:{res_th.get('success')}"
    )
    bot_mod.salva_json(STATO_PROMO_FILE, stato)
    try:
        import rinnovo_token_threads as _rtt
        _rtt.pubblica_stato_su_tv_pubblico(stato)
    except Exception:
        pass

    entry_pub = {
        "ora": now_it.strftime("%H:%M"),
        "titolo": item_pub["titolo"],
        "prezzo": item_pub["prezzo"],
        "mq": item_pub["mq"],
        "fotoUrl": item_pub["fotoUrl"],
        "stile": f"Portali ({palette['nome']})",
        "musica": nome_musica,
        "descrizione": caption_full,
        "link_fb": res_fb.get("link") or f"https://www.facebook.com/stories/{bot_mod.FB_PAGE_ID}",
        "status_fb": "OK" if res_fb.get("success") else f"ERR: {res_fb.get('error', '')[:60]}",
        "link_antonio": res_ant.get("link") or f"https://www.facebook.com/stories/{bot_mod.FB_ANTONIO_ID}",
        "status_antonio": "OK" if res_ant.get("success") else f"ERR: {res_ant.get('error', '')[:60]}",
        "link_ig": res_ig.get("link") or "https://www.instagram.com/giancani_immobiliare/",
        "status_ig": "OK" if res_ig.get("success") else f"ERR: {res_ig.get('error', '')[:60]}",
        "link_yt": (res_yt.get("url") if res_yt.get("success") else None) or "https://www.youtube.com/@immobiliaregiancani761/shorts",
        "status_yt": "OK" if res_yt.get("success") else f"ERR: {res_yt.get('error', '')[:60]}",
        "link_th": res_th.get("url") or "https://www.threads.net/@giancani_immobiliare",
        "status_th": "OK" if res_th.get("success") else f"ERR: {res_th.get('error', '')[:60]}",
    }
    buf = bot_mod.carica_json(bot_mod.BUFFER_REPORT_FILE, [])
    buf.append(entry_pub)
    bot_mod.salva_json(bot_mod.BUFFER_REPORT_FILE, buf)
    bot_mod.log(f"✅ Pubblicazione Portali 10:00/19:00 completata: {stato['ultimo_esito']}")
    return "published_promo"
