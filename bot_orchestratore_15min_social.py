#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
================================================================================
IMMOBILIARE GIANCANI — BOT STORIE MATTUTINE FACEBOOK (TUTTI GLI IMMOBILI)
================================================================================
Modalità operativa:
- Avvio ogni mattina alle 08:00 (Europe/Rome).
- Preleva TUTTI gli immobili attivi dal database DarIA (Apps Script / Google Sheets).
- Per ogni immobile genera 1 storia 9:16 (1080x1920) con foto reale dell'immobile,
  descrizione estratta rigorosamente dalla Colonna F, superficie in 'metri quadri'
  per esteso, logo ufficiale e chiusura '— Immobiliare Giancani'.
- Abbina a ciascuna storia una traccia musicale royalty-free scelta a caso da
  musica_sottofondo/ (senza ripetere la precedente) e pubblica su:
    1) Facebook Stories — Pagina Ufficiale Immobiliare Giancani (234931856561526)
    2) Facebook Stories — Antonio Giancani (108297671444008)
- Pubblica 1 immobile ogni 30 minuti fino al completamento di tutti gli immobili
  della giornata (es. 10 immobili -> ~5h, 11 immobili -> ~5h30m), poi si ferma
  fino al mattino successivo alle 08:00.
================================================================================
"""

import ssl
ssl._create_default_https_context = ssl._create_unverified_context

import os
import sys
import io
import re
import json
import time
import wave
import glob
import uuid
import math
import random
import base64
import argparse
import subprocess
import urllib.parse
import urllib.request
from datetime import datetime, timezone, timedelta

import numpy as np
import requests
import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
from PIL import Image, ImageStat

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
for _p in [BASE_DIR, os.path.join(BASE_DIR, "scripts")]:
    if _p and os.path.exists(_p) and _p not in sys.path:
        sys.path.insert(0, _p)


def load_local_env():
    """Carica variabili da .env locale se presente (senza sovrascrivere env esistenti)."""
    env_path = os.path.join(BASE_DIR, ".env")
    if not os.path.exists(env_path):
        return
    try:
        with open(env_path, "r", encoding="utf-8") as f:
            for raw in f:
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k = k.strip()
                v = v.strip().strip('"').strip("'")
                if k and k not in os.environ:
                    os.environ[k] = v
    except Exception:
        pass


load_local_env()

ASSETS_DIR = os.path.join(BASE_DIR, "assets")
MUSICA_DIR = os.path.join(BASE_DIR, "musica_sottofondo")
SCRATCH_DIR = os.path.join(BASE_DIR, "scratch")
os.makedirs(ASSETS_DIR, exist_ok=True)
os.makedirs(SCRATCH_DIR, exist_ok=True)

STATO_MATTINA_FILE = os.path.join(BASE_DIR, "stato_storie_mattina.json")
STORICO_IMMAGINI_FILE = os.path.join(BASE_DIR, "storico_immagini_pubblicate.json")
BUFFER_REPORT_FILE = os.path.join(BASE_DIR, "buffer_report_4ore.json")
CATALOGO_IMMOBILI_CACHE = os.path.join(ASSETS_DIR, "catalogo_immobili_cache.json")

# Credenziali Facebook & Servizi
FB_PAGE_ID = (os.environ.get("FB_PAGE_ID") or "234931856561526").strip()
FB_PAGE_TOKEN = (os.environ.get("FB_PAGE_TOKEN") or "").strip()
FB_ANTONIO_ID = (os.environ.get("FB_ANTONIO_ID") or "108297671444008").strip()
FB_ANTONIO_TOKEN = (os.environ.get("FB_ANTONIO_TOKEN") or "").strip()
IG_ACCOUNT_ID = (os.environ.get("IG_ACCOUNT_ID") or "17841400301393511").strip()

APPS_SCRIPT_URL = (
    os.environ.get("APPS_SCRIPT_URL")
    or "https://script.google.com/macros/s/AKfycby2zYqPhMKSVn-jPoOvL8RS-92j2pjzImn8ll6VWMdVVG1VWuzEnGK5w4CU3Rv89EXYEA/exec"
).strip()

TELEGRAM_BOT_TOKEN = (
    os.environ.get("TELEGRAM_BOT_TOKEN")
    or ""
).strip()
TELEGRAM_CHAT_ID = (os.environ.get("TELEGRAM_CHAT_ID") or "1723292483").strip()
TELEGRAM_CHANNEL_BOT_TOKEN = (
    os.environ.get("TELEGRAM_CHANNEL_BOT_TOKEN")
    or TELEGRAM_BOT_TOKEN
).strip()
TELEGRAM_CHANNEL_ID = (os.environ.get("TELEGRAM_CHANNEL_ID") or "@immobiliaregiancani").strip()

ORA_INIZIO_ROMA = 8
INTERVALLO_STORIA_SECONDI = 1800   # 30 minuti
MIN_INTERVALLO_CRON_SEC = 1200     # Guardia anti-doppio-avvio (20 min)
INTERVALLO_REPORT_SECONDI = 14400  # Report cumulativo ogni 4 ore o a fine ciclo

CHIUSURA_TOKEN = "__CHIUSURA_PORTALI_MONDO__"
CHIUSURA_DIR = os.path.join(ASSETS_DIR, "chiusura_giornaliera")
CHIUSURA_DESCRIZIONI = {
    "01_immobili_nel_mondo.jpg": (
        "I Nostri Immobili in Tutto il Mondo",
        "VISIBILITÀ GLOBALE PER IL TUO IMMOBILE",
        "I nostri immobili in tutto il mondo! Grazie a tecnologia AI, riprese professionali "
        "con drone e marketing globale, garantiamo visibilità internazionale sui portali "
        "leader: www.immobiliaregiancani.it in Italia, Onora Capital in Europa, "
        "PropertyList.es in Spagna, ImmoKV.de in Germania e rete globale Agentiz, "
        "Globimmo e Listanza. Vuoi vendere il tuo immobile all'estero o valorizzarlo "
        "al massimo? Contattaci su WhatsApp al +39 320 1667156 o scrivi a "
        "giancaniimmobiliare@gmail.com. — Immobiliare Giancani"
    ),
    "02_seguici_sui_social_nel_mondo.jpg": (
        "Seguici sui Social — Immobiliare Giancani nel Mondo",
        "SEGUICI SUI NOSTRI CANALI UFFICIALI",
        "Seguici su tutti i canali ufficiali @immobiliaregiancani: Facebook, Instagram, "
        "Telegram, YouTube e TikTok per vedere video tour, riprese con drone, dirette live "
        "e nuove proposte immobiliari ogni giorno! Presenti anche sui portali internazionali "
        "Onora Capital, PropertyList.es, ImmoKV.de, Agentiz, Globimmo e Listanza. "
        "Vuoi vendere o comprare casa? WhatsApp & Tel +39 320 1667156 | "
        "giancaniimmobiliare@gmail.com. — Immobiliare Giancani"
    ),
    "03_immobili_nel_mondo_social.jpg": (
        "I Nostri Immobili in Tutto il Mondo & Social",
        "PORTALI INTERNAZIONALI E CANALI SOCIAL",
        "Massima visibilità globale per ogni immobile! Pubblichiamo sui portali leader "
        "www.immobiliaregiancani.it, Onora Capital (Europa), PropertyList.es (Spagna), "
        "ImmoKV.de (Germania) e rete Agentiz, Globimmo e Listanza, con tecnologia AI, "
        "riprese drone e presenza attiva su Facebook, Instagram, Telegram, YouTube e TikTok "
        "@immobiliaregiancani. Contattaci al +39 320 1667156 o giancaniimmobiliare@gmail.com. "
        "— Immobiliare Giancani"
    ),
    "04_accompagnamento_al_rogito.jpg": (
        "Ti Seguiamo con Amore e Pazienza fino all'Atto",
        "ACCOMPAGNAMENTO COMPLETO FINO AL ROGITO",
        "Dalla prima visita fino alla firma dal notaio siamo al tuo fianco in ogni momento: "
        "consulenza e trattativa trasparente, assistenza burocratica e atto notarile senza stress. "
        "Promozione attiva su tutti i social e portali internazionali. "
        "Contattaci su WhatsApp & Tel +39 320 1667156 o giancaniimmobiliare@gmail.com. "
        "— Immobiliare Giancani"
    ),
    "05_assistenza_documenti_immobile.jpg": (
        "Ti Aiutiamo Noi con i Documenti del Tuo Immobile",
        "GESTIONE COMPLETA DOCUMENTI E PRATICHE",
        "Zero burocrazia e zero stress: ci occupiamo di tutta la documentazione del tuo immobile "
        "tra cui planimetrie catastali, visure ipotecarie, certificazione APE, pratiche urbanistiche, "
        "contratti e rogito. Devi vendere e hai bisogno di aiuto con i documenti? "
        "WhatsApp & Tel +39 320 1667156 | giancaniimmobiliare@gmail.com. "
        "— Immobiliare Giancani"
    ),
    "06_rappresentazioni_ia_video_4k.jpg": (
        "Rappresentazioni IA — Video e Immagini 4K",
        "MARKETING IMMOBILIARE POTENZIATO CON L'IA",
        "Il futuro del marketing immobiliare per la tua casa: foto 4K, virtual staging con "
        "Intelligenza Artificiale, video tour multilingua e riprese drone con diffusione sui "
        "nostri social e sui migliori portali internazionali. Vuoi valorizzare il tuo immobile? "
        "WhatsApp & Tel +39 320 1667156 | giancaniimmobiliare@gmail.com. "
        "— Immobiliare Giancani"
    ),
    "07_cartelloni_pubblicitari_led.jpg": (
        "Cartelloni Pubblicitari e Impianti LED",
        "MASSIMA VISIBILITÀ SUL TERRITORIO",
        "Pubblicità reale sul territorio per vendere più velocemente: cartelloni 6x3 su strada, "
        "pannelli LED, affissioni strategiche, riprese drone 4K, social e portali internazionali. "
        "Vuoi dare massima visibilità al tuo immobile? Contattaci su WhatsApp & Tel +39 320 1667156 "
        "o scrivi a giancaniimmobiliare@gmail.com. — Immobiliare Giancani"
    ),
    "08_video_ai_drone_multilingua.jpg": (
        "Video AI per la Tua Casa — Vendiamo nel Mondo",
        "VIDEO TOUR AI E TRADUZIONE MULTILINGUA",
        "Vendiamo nel mondo con l'Intelligenza Artificiale: tour video AI, drone reels 4K, "
        "Shorts e traduzione automatica multilingua su Facebook, Instagram, Telegram, YouTube, "
        "TikTok e portali internazionali. Vuoi vendere casa con i nostri Video AI? "
        "WhatsApp & Tel +39 320 1667156 | giancaniimmobiliare@gmail.com. — Immobiliare Giancani"
    ),
    "09_consulenza_mutuo_banche.jpg": (
        "Consulenza Mutuo — Migliori Proposte Bancarie",
        "ASSISTENZA FINANZIARIA PER IL TUO MUTUO",
        "Ti aiutiamo a valutare le migliori proposte bancarie per il tuo mutuo: analisi dei "
        "preventivi, confronto tassi fissi e variabili, calcolo rata su misura e supporto "
        "fino alla delibera. Devi richiedere un mutuo per acquistare casa? "
        "WhatsApp & Tel +39 320 1667156 | giancaniimmobiliare@gmail.com. — Immobiliare Giancani"
    ),
    "10_valutazione_e_opportunita.jpg": (
        "Valutazione Gratuita e Migliori Opportunità",
        "STIMA PROFESSIONALE E ANALISI DI MERCATO",
        "Ti aiutiamo nel valutare le migliori opportunità immobiliari con stima gratuita, "
        "analisi comparativa di mercato e consulenza personalizzata per vendere e investire "
        "al meglio in sicurezza. WhatsApp & Tel +39 320 1667156 | "
        "giancaniimmobiliare@gmail.com. — Immobiliare Giancani"
    ),
    "11_migliori_proposte_immobiliari.jpg": (
        "Le Migliori Proposte Immobiliari sul Mercato",
        "VILLE, ATTICI, CASE AL MARE E INVESTIMENTI",
        "Selezione esclusiva delle migliori opportunità sul mercato: ville con piscina, "
        "attici panoramici, case vista mare e investimenti di prestigio visibili su tutti i "
        "nostri social e portali internazionali. Cerchi la casa ideale per te? "
        "WhatsApp & Tel +39 320 1667156 | giancaniimmobiliare@gmail.com. — Immobiliare Giancani"
    ),
}
CHIUSURA_DEFAULT_DESC = (
    "Immobiliare Giancani nel mondo! Tecnologia AI, riprese professionali con drone, "
    "marketing globale sui portali internazionali e presenza attiva su tutti i social "
    "@immobiliaregiancani. Contattaci su WhatsApp al +39 320 1667156 o scrivi a "
    "giancaniimmobiliare@gmail.com. — Immobiliare Giancani"
)

STILI_UNIFICATI = [
    "collage_5foto_editorial",
    "investimento_navy_gold",
    "esigenze_emerald_clean",
    "scheda_diagonale",
    "una_casa_tante_esigenze",
    "cornice_immobile",
    "cb_curved_wave",
    "metroquadro_gradient",
    "professionecasa_sidebar",
    "luxury_glass",
    "arco_architettonico",
    "gabetti_diagonal",
    "minimal_clean",
    "twilight_penthouse",
    "tech_card_modern",
    "mediterranean_coastal",
    "vogue_editorial",
    "diamond_prestige",
    "country_chic_sage",
    "cinematic_hero",
    "split_screen",
    "capellupo_sidebar",
    "editorial",
    "marketing_banner",
    "cam_hero_badge",
    "tempocasa_multiphoto",
    "al_tuo_fianco_passo_dopo_passo",
    "servizi_360",
]
STILI_14 = STILI_UNIFICATI

CONFIG_ORARIO_FILE = os.path.join(BASE_DIR, "config_orario_bot.json")
CONFIG_ORARIO_FEED_URLS = [
    "https://raw.githubusercontent.com/giancaniimmobiliare2-droid/tv-immobiliare-giancani/main/config_orario_bot.json",
    "https://giancaniimmobiliare2-droid.github.io/tv-immobiliare-giancani/config_orario_bot.json",
]


def leggi_config_orario_bot():
    cfg = {"ora_inizio": "08:00", "stile": "auto", "attivo": True}
    loc = carica_json(CONFIG_ORARIO_FILE, {})
    if isinstance(loc, dict) and loc.get("ora_inizio"):
        cfg.update(loc)
    for u in CONFIG_ORARIO_FEED_URLS:
        try:
            r = requests.get(f"{u}?ts={int(time.time())}", timeout=8, verify=False)
            if r.status_code == 200:
                d = r.json()
                if isinstance(d, dict) and d.get("ora_inizio"):
                    cfg.update(d)
                    break
        except Exception:
            pass
    m = re.match(r'^(\d{1,2}):(\d{2})$', str(cfg.get("ora_inizio", "08:00")).strip())
    hh = max(0, min(23, int(m.group(1)))) if m else 8
    mm = max(0, min(59, int(m.group(2)))) if m else 0
    cfg["hh"] = hh
    cfg["mm"] = mm
    cfg["ora_inizio"] = f"{hh:02d}:{mm:02d}"
    return cfg

NON_IMMOBILI_SHEETS = {
    "POST_YOUTUBE", "DIALOGHI_AVAT_TUTTI", "IMPOSTAZIONI_SOCIAL",
    "PUBBLICITA_SCHERMO_CENTRALE", "PROMPT_GEMINI_STUDIO", "BATTUTE_DARIO",
    "CONFIGURAZIONE_TEMPI", "REGIA_IMMOBILE", "RISULTATI_GIORNATA", "FRASI_CALCIO",
    "TEATRINO", "NOZIONI_IMMOBILIARI", "POST_FACEBOOK", "NOTIZIE_SPORT_ATTUALITA",
    "ANALYTICS_SOCIAL", "PALINSESTO_ORARIO", "PUBBLICITA_SPOT", "MUSICA_SOTTOFONDO",
    "DIRETTA_O_DARIA_E_DARIO_INFLUENCER", "DIALOGHI_DUO", "ARCHIVIO_CLIENTI",
    "STORYTELLER_CITTA", "POSE_AVATAR_DARIA", "360", "PIANO_EDITORIALE_2026",
    "DATABASE_IMMOBILI", "APPARTAMENTO_CON_MAGAZZINO_VISTA_MARE",
    "REPORT_48H_BOT", "TEST_AUTH_CHECK_GIANCANI",
}


def now_rome():
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo("Europe/Rome"))
    except Exception:
        return datetime.now(timezone.utc) + timedelta(hours=1)


def log(msg):
    ts = now_rome().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{ts}] {msg}", flush=True)


def find_ffmpeg():
    if os.environ.get("FFMPEG_BIN") and os.path.exists(os.environ.get("FFMPEG_BIN")):
        return os.environ.get("FFMPEG_BIN")
    loc_win = os.path.join(BASE_DIR, "ffmpeg.exe")
    if os.path.exists(loc_win):
        return loc_win
    import shutil
    w = shutil.which("ffmpeg")
    if w:
        return w
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        pass
    return "ffmpeg"


def carica_json(path, default):
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return default
    return default


def salva_json(path, data):
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
    except Exception as e:
        log(f"Avviso salvataggio {os.path.basename(path)}: {e}")


def normalizza_foto_url(u):
    if not u:
        return ""
    s = str(u).strip()
    m = re.search(r'[?&]id=([a-zA-Z0-9_-]+)', s) or re.search(r'/d/([a-zA-Z0-9_-]+)', s)
    if m and ("drive.google.com" in s or "googleusercontent.com" in s):
        return f"https://lh3.googleusercontent.com/d/{m.group(1)}"
    return s


def chiave_univoca_url(u):
    if not u:
        return ""
    s = str(u).strip()
    m = re.search(r'[?&]id=([a-zA-Z0-9_-]+)', s) or re.search(r'/d/([a-zA-Z0-9_-]+)', s)
    if m:
        return f"gdrive_{m.group(1)}"
    return s.split("?")[0].lower()


def normalize_mq(val):
    s = str(val or "120 metri quadri").strip()
    s = re.sub(r'(?i)\b(mq|m²|mq\.|m\^2)\b', 'metri quadri', s).strip()
    if "metri quadri" not in s.lower():
        m = re.search(r'\d+', s)
        return f"{m.group(0)} metri quadri" if m else f"{s} metri quadri"
    return s


def pulisci_testo_colonna_f(raw_text):
    txt = str(raw_text or "").strip()
    if not txt:
        return ""
    txt = re.sub(r'(?i)\b(mq|m²|mq\.|m\^2)\b', 'metri quadri', txt)
    txt = re.sub(r'\s+', ' ', txt).strip()
    if "immobiliare giancani" not in txt.lower():
        txt = f"{txt} — Immobiliare Giancani"
    return txt


def verifica_immagine_valida(url):
    """Scarica e controlla che l'immagine sia valida, leggibile e non nera."""
    try:
        r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, verify=False, timeout=20)
        if r.status_code != 200 or len(r.content) < 5000:
            return False
        img = Image.open(io.BytesIO(r.content)).convert("RGB")
        if img.width < 200 or img.height < 200:
            return False
        stat = ImageStat.Stat(img)
        if sum(stat.mean) / 3.0 < 18:
            return False
        return True
    except Exception:
        return False


def _estrai_foto_immobile_da_righe(sheet_name, rows):
    """Estrae tutte le righe foto valide con testo rigorosamente da Colonna F."""
    if not rows or len(rows) < 2:
        return None

    prezzo = "Trattativa Riservata"
    if len(rows[1]) > 1 and rows[1][1]:
        p_raw = str(rows[1][1]).strip()
        if p_raw and p_raw.lower() != "prezzo_b2" and "prezzo in" not in p_raw.lower():
            prezzo = f"€ {p_raw}" if ("€" not in p_raw and any(c.isdigit() for c in p_raw)) else p_raw

    mq = "120 metri quadri"
    if len(rows[1]) > 2 and rows[1][2]:
        mq = normalize_mq(rows[1][2])

    titolo_base = re.sub(r'\s+', ' ', sheet_name.replace("_", " ")).strip()
    foto_entries = []

    for idx, r in enumerate(rows[1:], start=2):
        if len(r) < 6:
            continue
        col_a = str(r[0] or "").strip()
        col_d = str(r[3] or "").strip() if len(r) > 3 else ""
        col_e = str(r[4] or "").strip().lower() if len(r) > 4 else ""
        col_f = str(r[5] or "").strip()

        if not col_a.startswith("http") or not col_f:
            continue
        if "video" in col_e:
            continue

        row_prezzo = prezzo
        if len(r) > 1 and r[1]:
            pr = str(r[1]).strip()
            if pr and pr.lower() != "prezzo_b2" and "prezzo in" not in pr.lower():
                row_prezzo = f"€ {pr}" if ("€" not in pr and any(c.isdigit() for c in pr)) else pr

        row_mq = normalize_mq(r[2]) if (len(r) > 2 and r[2]) else mq

        foto_entries.append({
            "id": f"{sheet_name}_riga_{idx}",
            "riga": idx,
            "stanza": col_d or f"Ambiente {len(foto_entries) + 1}",
            "fotoUrl": normalizza_foto_url(col_a),
            "prezzo": row_prezzo,
            "mq": row_mq,
            "testoF": pulisci_testo_colonna_f(col_f),
        })

    if not foto_entries:
        return None

    return {
        "nome_foglio": sheet_name,
        "titolo": titolo_base,
        "prezzo": prezzo,
        "mq": mq,
        "foto_entries": foto_entries,
    }


def _sheet_è_immobile_valido(sheet_name, rows_count):
    if not sheet_name or rows_count < 2:
        return False
    up = sheet_name.strip().upper()
    if up in NON_IMMOBILI_SHEETS:
        return False
    if any(tok in up for tok in ("TEST_AUTH", "REPORT_", "BACKUP")):
        return False
    return True


def carica_tutti_immobili_daria():
    """
    Carica TUTTI gli immobili attivi dal database DarIA (Apps Script debug_all_sheets + get_sheet).
    Ritorna una lista di dizionari, uno per immobile, ciascuno con le proprie foto e testi Colonna F.
    """
    immobili = []
    try:
        r_sheets = None
        for tent in range(3):
            try:
                resp = requests.get(
                    f"{APPS_SCRIPT_URL}?action=debug_all_sheets",
                    headers={"User-Agent": "Mozilla/5.0"},
                    verify=False,
                    timeout=45,
                )
                if resp.status_code == 200 and "application/json" in resp.headers.get("content-type", "").lower():
                    r_sheets = resp.json().get("sheets", [])
                    if r_sheets:
                        break
            except Exception as e:
                log(f"⚠️ Tentativo {tent + 1}/3 lettura debug_all_sheets: {e}")
                time.sleep(2)

        if r_sheets:
            for s in r_sheets:
                name = s.get("name", "")
                total_rows = int(s.get("rows", 0) or 0)
                if not _sheet_è_immobile_valido(name, total_rows):
                    continue

                rows = s.get("sample", [])
                if total_rows > len(rows):
                    try:
                        r_imm = requests.get(
                            f"{APPS_SCRIPT_URL}?action=get_sheet&name={urllib.parse.quote(name)}",
                            headers={"User-Agent": "Mozilla/5.0"},
                            verify=False,
                            timeout=30,
                        )
                        if r_imm.status_code == 200 and "application/json" in r_imm.headers.get("content-type", "").lower():
                            full_rows = r_imm.json().get("rows", [])
                            if full_rows:
                                rows = full_rows
                    except Exception as e_get:
                        log(f"ℹ️ Fallback sample per '{name}': {e_get}")

                imm = _estrai_foto_immobile_da_righe(name, rows)
                if imm:
                    immobili.append(imm)
    except Exception as e:
        log(f"⚠️ Errore connessione Apps Script: {e}")

    # Fallback su cache locale se Apps Script non disponibile
    if not immobili and os.path.exists(CATALOGO_IMMOBILI_CACHE):
        try:
            raw_list = carica_json(CATALOGO_IMMOBILI_CACHE, [])
            grouped = {}
            for item in raw_list:
                f_url = normalizza_foto_url(item.get("fotoUrl"))
                t_f = pulisci_testo_colonna_f(item.get("testoF") or item.get("testoDaLeggere") or "")
                if not f_url or not t_f:
                    continue
                key = str(item.get("tabName") or item.get("titolo") or f"riga_{item.get('riga')}").strip()
                if key not in grouped:
                    grouped[key] = {
                        "nome_foglio": key,
                        "titolo": str(item.get("titolo") or key.replace("_", " ")).strip(),
                        "prezzo": str(item.get("prezzo") or "Trattativa Riservata").strip(),
                        "mq": normalize_mq(item.get("mq", "120 metri quadri")),
                        "foto_entries": [],
                    }
                grouped[key]["foto_entries"].append({
                    "id": item.get("id") or f"{key}_{len(grouped[key]['foto_entries']) + 1}",
                    "stanza": item.get("stanza") or "Ambiente",
                    "fotoUrl": f_url,
                    "prezzo": str(item.get("prezzo") or "Trattativa Riservata").strip(),
                    "mq": normalize_mq(item.get("mq", "120 metri quadri")),
                    "testoF": t_f,
                })
            immobili = list(grouped.values())
            log(f"ℹ️ Caricati {len(immobili)} immobili da cache locale.")
        except Exception as e_c:
            log(f"⚠️ Errore lettura cache immobili: {e_c}")

    return immobili


def seleziona_foto_per_immobile(immobile):
    """Seleziona 1 foto valida per l'immobile ruotando ed evitando ripetizioni consecutive."""
    entries = immobile.get("foto_entries", [])
    if not entries:
        return None

    storico_list = carica_json(STORICO_IMMAGINI_FILE, [])
    storico = set(storico_list)

    mai_usate = [e for e in entries if chiave_univoca_url(e["fotoUrl"]) not in storico]
    if not mai_usate:
        chiavi_imm = {chiave_univoca_url(e["fotoUrl"]) for e in entries}
        ultima = storico_list[-1] if storico_list else ""
        storico_list = [k for k in storico_list if k not in chiavi_imm]
        salva_json(STORICO_IMMAGINI_FILE, storico_list)
        mai_usate = [e for e in entries if chiave_univoca_url(e["fotoUrl"]) != ultima] or entries

    random.shuffle(mai_usate)
    for cand in mai_usate:
        if verifica_immagine_valida(cand["fotoUrl"]):
            storico_list.append(chiave_univoca_url(cand["fotoUrl"]))
            salva_json(STORICO_IMMAGINI_FILE, storico_list[-500:])
            return cand

    # Ultimo tentativo su tutte le foto dell'immobile
    for cand in entries:
        if verifica_immagine_valida(cand["fotoUrl"]):
            return cand
    return entries[0]


def genera_musica_fallback_wav(output_wav):
    """Genera 15 secondi di musica allegra royalty-free di emergenza."""
    sr = 44100
    dur = 15.0
    n = int(sr * dur)
    left = np.zeros(n, dtype=np.float32)
    right = np.zeros(n, dtype=np.float32)
    prog = [
        ([261.63, 329.63, 392.00, 523.25], 130.81),
        ([246.94, 293.66, 392.00, 493.88], 98.00),
        ([220.00, 261.63, 329.63, 440.00], 110.00),
        ([220.00, 261.63, 349.23, 440.00], 87.31),
    ]
    beat = 60.0 / 124.0
    chord_dur = dur / len(prog)
    for c_idx, (notes, bass_f) in enumerate(prog):
        c_start = c_idx * chord_dur
        for b in range(int(chord_dur / (beat / 2))):
            t0 = c_start + b * (beat / 2)
            if t0 >= dur:
                break
            si = int(t0 * sr)
            nl = min(int(0.24 * sr), n - si)
            tn = np.linspace(0, nl / sr, nl, endpoint=False)
            decay = np.exp(-10 * tn)
            pitch = notes[b % len(notes)]
            tone = (0.55 * np.sin(2 * np.pi * pitch * tn) + 0.3 * np.sin(4 * np.pi * pitch * tn)) * decay
            if b % 2 == 0:
                tone += 0.45 * np.sin(2 * np.pi * bass_f * tn) * np.exp(-7 * tn)
            pan = 0.35 + 0.3 * (b % 3)
            left[si:si + nl] += tone * (1.0 - pan) * 0.65
            right[si:si + nl] += tone * pan * 0.65

    mval = max(np.max(np.abs(left)), np.max(np.abs(right)), 1e-6)
    left = left * (0.75 / mval)
    right = right * (0.75 / mval)
    with wave.open(output_wav, "w") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        inter = np.empty((n * 2,), dtype=np.int16)
        inter[0::2] = (left * 32767).astype(np.int16)
        inter[1::2] = (right * 32767).astype(np.int16)
        wf.writeframes(inter.tobytes())
    return output_wav


def seleziona_traccia_musica_casuale(stato):
    """Sceglie a caso una traccia MP3 gratuita da musica_sottofondo/ diversa dall'ultima."""
    mp3s = sorted(glob.glob(os.path.join(MUSICA_DIR, "*.mp3")))
    if not mp3s:
        wav_fb = os.path.join(SCRATCH_DIR, f"musica_fb_{uuid.uuid4().hex[:6]}.wav")
        return genera_musica_fallback_wav(wav_fb), "Musica Royalty-Free (Generata)"

    ultima = stato.get("ultima_musica", "")
    scelte = [p for p in mp3s if os.path.basename(p) != ultima] or mp3s
    scelta = random.choice(scelte)
    nome_traccia = os.path.basename(scelta)
    stato["ultima_musica"] = nome_traccia
    return scelta, nome_traccia


def crea_video_storia_con_musica(immobile, foto_entry, stato):
    """
    Genera immagine 1080x1920 con foto immobile + descrizione Colonna F
    e la converte in video storia 15s con traccia musicale gratuita casuale.
    """
    import motore_grafica_storie as mgs

    style_idx = int(stato.get("ultimo_stile_idx", 0))
    cfg_bot = leggi_config_orario_bot()
    stile_env = str(os.environ.get("STILE_FORZATO", "") or cfg_bot.get("stile", "auto")).strip()
    if stile_env and stile_env != "auto" and stile_env in STILI_14:
        chosen_style = stile_env
    else:
        chosen_style = STILI_14[style_idx % len(STILI_14)]
    palette = mgs.get_palette_del_giorno(slot_idx=style_idx)

    media_info = {
        "titolo": immobile["titolo"],
        "prezzo": foto_entry.get("prezzo") or immobile["prezzo"],
        "mq": foto_entry.get("mq") or immobile["mq"],
        "fotoUrl": foto_entry["fotoUrl"],
        "extra_photos": [
            fe.get("fotoUrl")
            for fe in (immobile.get("foto_entries") or [])
            if fe.get("fotoUrl") and fe.get("fotoUrl") != foto_entry.get("fotoUrl")
        ][:4],
        "testoF": foto_entry["testoF"],
        "stanza": foto_entry.get("stanza", ""),
        "isLive": False,
        "story_index": style_idx,
    }

    log(f"🎨 Rendering storia 9:16 | Immobile: '{immobile['titolo']}' | Stanza: '{media_info['stanza']}' | Stile: {chosen_style}")
    story_png = mgs.crea_story_9_16(media_info, style=chosen_style, palette=palette)
    if not story_png or not os.path.exists(story_png):
        raise RuntimeError("Rendering PNG 9:16 fallito in motore_grafica_storie")

    audio_src, nome_musica = seleziona_traccia_musica_casuale(stato)
    log(f"🎵 Musica selezionata casualmente: {nome_musica}")

    ffmpeg_bin = find_ffmpeg()
    out_mp4 = os.path.join(SCRATCH_DIR, f"storia_mattina_{uuid.uuid4().hex[:8]}.mp4")
    cmd = [
        ffmpeg_bin, "-y",
        "-loop", "1", "-i", story_png,
        "-stream_loop", "-1", "-i", audio_src,
        "-filter_complex", "[1:a]afade=t=in:st=0:d=0.5,afade=t=out:st=13.5:d=1.5,volume=0.85[aout]",
        "-map", "0:v",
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
        raise RuntimeError(f"FFmpeg fallito (rc={proc.returncode}): {proc.stderr.decode('utf-8', errors='ignore')[-400:]}")

    stato["ultimo_stile_idx"] = (style_idx + 1) % len(STILI_14)
    return out_mp4, chosen_style, nome_musica


def _load_font_chiusura(size, bold=False):
    from PIL import ImageFont
    cands = [
        r"C:\Windows\Fonts\arialbd.ttf" if bold else r"C:\Windows\Fonts\arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ]
    for c in cands:
        if os.path.exists(c):
            try:
                return ImageFont.truetype(c, size)
            except Exception:
                pass
    return ImageFont.load_default()


def elenca_immagini_chiusura():
    """Restituisce tutte le locandine nella cartella assets/chiusura_giornaliera ordinate."""
    if not os.path.exists(CHIUSURA_DIR):
        return []
    files = []
    for ext in ("*.jpg", "*.jpeg", "*.png"):
        files.extend(glob.glob(os.path.join(CHIUSURA_DIR, ext)))
    return sorted(set(files))


def crea_video_chiusura_mondo(stato):
    """
    Genera la storia finale 9:16 (15s) scegliendo 1 immagine al giorno a rotazione
    dalla cartella assets/chiusura_giornaliera/ così risulta sempre diversa:
    - 0..9.5s: locandina completa pulita e nitida (1080x1920)
    - 9.5..15s: box descrittivo glassmorphism con il testo corrispondente e chiusura brand
    - Audio: traccia musicale royalty-free casuale da musica_sottofondo/
    """
    from PIL import ImageDraw
    import textwrap

    immagini = elenca_immagini_chiusura()
    if not immagini:
        raise FileNotFoundError(f"Nessuna immagine trovata in {CHIUSURA_DIR}")

    idx_c = int(stato.get("indice_chiusura", 0)) % len(immagini)
    img_path = immagini[idx_c]
    nome_file = os.path.basename(img_path)
    stato["indice_chiusura"] = (idx_c + 1) % len(immagini)

    titolo_chiusura, header_box, desc_chiusura = CHIUSURA_DESCRIZIONI.get(
        nome_file,
        ("Immobiliare Giancani nel Mondo", "IMMOBILIARE GIANCANI NEL MONDO", CHIUSURA_DEFAULT_DESC),
    )

    base = Image.open(img_path).convert("RGB").resize((1080, 1920), Image.Resampling.LANCZOS)
    base_png = os.path.join(SCRATCH_DIR, f"chiusura_base_{uuid.uuid4().hex[:6]}.png")
    base.save(base_png, "PNG")

    overlay = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    box_x0, box_y0, box_x1, box_y1 = 44, 1140, 1036, 1790
    draw.rounded_rectangle(
        [box_x0, box_y0, box_x1, box_y1],
        radius=28,
        fill=(10, 22, 42, 232),
        outline=(212, 175, 55, 240),
        width=4,
    )

    f_title = _load_font_chiusura(38, bold=True)
    f_body = _load_font_chiusura(29, bold=False)
    f_brand = _load_font_chiusura(32, bold=True)

    draw.text((540, box_y0 + 52), header_box, font=f_title, fill=(245, 208, 108, 255), anchor="mm")

    corpo = desc_chiusura.replace("— Immobiliare Giancani", "").strip()
    righe = textwrap.wrap(corpo, width=54)[:11]
    y_curr = box_y0 + 108
    for r in righe:
        draw.text((540, y_curr), r, font=f_body, fill=(242, 246, 252, 255), anchor="mm")
        y_curr += 42

    draw.text((540, box_y1 - 46), "— Immobiliare Giancani", font=f_brand, fill=(245, 208, 108, 255), anchor="mm")

    overlay_png = os.path.join(SCRATCH_DIR, f"chiusura_overlay_{uuid.uuid4().hex[:6]}.png")
    overlay.save(overlay_png, "PNG")

    audio_src, nome_musica = seleziona_traccia_musica_casuale(stato)
    log(f"🖼️ Chiusura del giorno ({idx_c + 1}/{len(immagini)}): {nome_file}")
    log(f"🎵 Musica selezionata per chiusura globale: {nome_musica}")

    ffmpeg_bin = find_ffmpeg()
    out_mp4 = os.path.join(SCRATCH_DIR, f"storia_chiusura_mondo_{uuid.uuid4().hex[:8]}.mp4")
    cmd = [
        ffmpeg_bin, "-y",
        "-loop", "1", "-i", base_png,
        "-loop", "1", "-i", overlay_png,
        "-stream_loop", "-1", "-i", audio_src,
        "-filter_complex",
        "[0:v][1:v]overlay=0:0:enable='between(t,9.5,15)'[vout];"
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
        raise RuntimeError(f"FFmpeg chiusura fallito (rc={proc.returncode}): {proc.stderr.decode('utf-8', errors='ignore')[-400:]}")

    return out_mp4, f"chiusura_{nome_file}", nome_musica, titolo_chiusura, desc_chiusura


def pubblica_storia_facebook(page_id, page_token, video_path):
    """Pubblica storia video su Pagina/Profilo Facebook tramite Graph API /video_stories."""
    if not page_id or not page_token:
        return {"success": False, "error": "Token o Page ID mancante"}
    try:
        file_size = os.path.getsize(video_path)
        url_stories = f"https://graph.facebook.com/v21.0/{page_id}/video_stories"

        r_start = requests.post(
            url_stories,
            data={"upload_phase": "start", "access_token": page_token},
            verify=False,
            timeout=30,
        )
        if r_start.status_code != 200:
            return {"success": False, "error": f"Start HTTP {r_start.status_code}: {r_start.text[:250]}"}
        start_data = r_start.json()
        video_id = start_data.get("video_id")
        upload_url = start_data.get("upload_url")
        if not video_id or not upload_url:
            return {"success": False, "error": f"Risposta start incompleta: {start_data}"}

        with open(video_path, "rb") as f_v:
            v_bytes = f_v.read()

        r_up = requests.post(
            upload_url,
            data=v_bytes,
            headers={
                "Authorization": f"OAuth {page_token}",
                "offset": "0",
                "file_size": str(file_size),
                "Content-Type": "application/octet-stream",
            },
            verify=False,
            timeout=120,
        )
        if r_up.status_code != 200:
            return {"success": False, "error": f"Upload HTTP {r_up.status_code}: {r_up.text[:250]}"}

        r_fin = requests.post(
            url_stories,
            data={
                "upload_phase": "finish",
                "video_id": video_id,
                "video_state": "PUBLISHED",
                "access_token": page_token,
            },
            verify=False,
            timeout=30,
        )
        if r_fin.status_code != 200:
            return {"success": False, "error": f"Finish HTTP {r_fin.status_code}: {r_fin.text[:250]}"}

        fin_data = r_fin.json()
        story_id = fin_data.get("post_id") or video_id
        return {
            "success": True,
            "story_id": story_id,
            "link": f"https://www.facebook.com/stories/{page_id}",
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


def pubblica_storia_instagram(video_path):
    """Pubblica storia video su Instagram (@giancani_immobiliare) via Resumable Upload."""
    if not IG_ACCOUNT_ID or not FB_PAGE_TOKEN:
        return {"success": False, "error": "IG_ACCOUNT_ID o FB_PAGE_TOKEN mancante"}
    try:
        r_init = requests.post(
            f"https://graph.facebook.com/v21.0/{IG_ACCOUNT_ID}/media",
            data={
                "media_type": "STORIES",
                "upload_type": "resumable",
                "access_token": FB_PAGE_TOKEN,
            },
            verify=False,
            timeout=30,
        )
        if r_init.status_code != 200:
            return {"success": False, "error": f"Init HTTP {r_init.status_code}: {r_init.text[:250]}"}
        init_data = r_init.json()
        container_id = init_data.get("id")
        upload_uri = init_data.get("uri")
        if not container_id or not upload_uri:
            return {"success": False, "error": f"Risposta init IG incompleta: {init_data}"}

        file_size = os.path.getsize(video_path)
        with open(video_path, "rb") as f_v:
            v_bytes = f_v.read()

        r_up = requests.post(
            upload_uri,
            data=v_bytes,
            headers={
                "Authorization": f"OAuth {FB_PAGE_TOKEN}",
                "offset": "0",
                "file_size": str(file_size),
            },
            verify=False,
            timeout=120,
        )
        if r_up.status_code != 200:
            return {"success": False, "error": f"Upload IG HTTP {r_up.status_code}: {r_up.text[:250]}"}

        for _ in range(15):
            time.sleep(4)
            r_st = requests.get(
                f"https://graph.facebook.com/v21.0/{container_id}",
                params={"fields": "status_code,status", "access_token": FB_PAGE_TOKEN},
                verify=False,
                timeout=15,
            )
            if r_st.status_code == 200:
                st = r_st.json()
                code = st.get("status_code")
                if code == "FINISHED":
                    break
                if code == "ERROR":
                    return {"success": False, "error": f"Processing IG ERROR: {st}"}

        r_pub = requests.post(
            f"https://graph.facebook.com/v21.0/{IG_ACCOUNT_ID}/media_publish",
            data={"creation_id": container_id, "access_token": FB_PAGE_TOKEN},
            verify=False,
            timeout=30,
        )
        if r_pub.status_code != 200:
            return {"success": False, "error": f"Publish IG HTTP {r_pub.status_code}: {r_pub.text[:250]}"}

        story_id = r_pub.json().get("id")
        return {
            "success": True,
            "story_id": story_id,
            "link": "https://www.instagram.com/giancani_immobiliare/",
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


def pubblica_short_youtube(video_path, item_data):
    """Pubblica il video verticale su YouTube Shorts (@immobiliaregiancani761) tramite Data API v3."""
    try:
        from google.oauth2.credentials import Credentials
        from google.auth.transport.requests import Request
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaFileUpload
        import google_auth_httplib2
        import httplib2
    except Exception as e_imp:
        return {"success": False, "error": f"Librerie Google API mancanti: {e_imp}"}

    scopes_yt = [
        "https://www.googleapis.com/auth/youtube.upload",
        "https://www.googleapis.com/auth/youtube",
    ]
    creds = None

    for c_env in (os.environ.get("YOUTUBE_TOKEN_GIANCANI_JSON"), os.environ.get("YOUTUBE_TOKEN_JSON")):
        if c_env and len(c_env.strip()) > 30:
            try:
                c = Credentials.from_authorized_user_info(json.loads(c_env), scopes_yt)
                if c.expired and c.refresh_token:
                    s = requests.Session()
                    s.verify = False
                    s.trust_env = False
                    c.refresh(Request(session=s))
                if c.valid:
                    creds = c
                    break
            except Exception:
                pass

    if not creds:
        for tp in (
            os.path.join(BASE_DIR, "token_youtube_giancani.json"),
            os.path.join(BASE_DIR, "token_youtube.json"),
        ):
            if not os.path.exists(tp):
                continue
            try:
                c = Credentials.from_authorized_user_file(tp, scopes_yt)
                if c.expired and c.refresh_token:
                    s = requests.Session()
                    s.verify = False
                    s.trust_env = False
                    c.refresh(Request(session=s))
                if c.valid:
                    creds = c
                    break
            except Exception:
                pass

    if not creds or not creds.valid:
        return {"success": False, "error": "Token OAuth YouTube non disponibile o non valido"}

    try:
        titolo = str(item_data.get("titolo") or "Immobile Giancani").strip()
        prezzo = str(item_data.get("prezzo") or "").strip()
        mq = str(item_data.get("mq") or "").strip()
        testo_f = pulisci_testo_colonna_f(item_data.get("testoF") or titolo)

        short_title = f"{titolo} | {prezzo} #Shorts" if prezzo else f"{titolo} #Shorts"
        if len(short_title) > 95:
            short_title = f"{titolo[:78]} #Shorts"

        righe_desc = [f"🏡 {titolo.upper()}"]
        if mq:
            righe_desc.append(f"📐 Superficie: {mq}")
        if prezzo:
            righe_desc.append(f"💰 Prezzo: {prezzo}")
        righe_desc.extend([
            "",
            testo_f,
            "",
            "📞 WhatsApp & Tel: +39 320 1667156",
            "🌐 Sito Web: https://www.immobiliaregiancani.it",
            "#Shorts #Stories #ImmobiliareGiancani #Favara #Agrigento #CaseInVendita",
        ])
        description = "\n".join(righe_desc)

        http_client = httplib2.Http(disable_ssl_certificate_validation=True)
        auth_http = google_auth_httplib2.AuthorizedHttp(creds, http=http_client)
        youtube = build("youtube", "v3", http=auth_http)

        body = {
            "snippet": {
                "title": short_title,
                "description": description,
                "tags": ["Immobiliare Giancani", "Favara", "Agrigento", "Case in Vendita", "Shorts", "YouTube Shorts", "Stories"],
                "categoryId": "27",
                "defaultLanguage": "it",
            },
            "status": {
                "privacyStatus": "public",
                "selfDeclaredMadeForKids": False,
            },
        }
        media = MediaFileUpload(video_path, chunksize=-1, resumable=True, mimetype="video/mp4")
        resp = youtube.videos().insert(part="snippet,status", body=body, media_body=media).execute()
        v_id = resp.get("id")
        return {
            "success": True,
            "story_id": v_id,
            "video_id": v_id,
            "url": f"https://youtube.com/shorts/{v_id}",
        }
    except Exception as e:
        err_s = str(e)
        if "quotaExceeded" in err_s:
            return {"success": False, "error": "Quota giornaliera YouTube API esaurita (quotaExceeded)"}
        return {"success": False, "error": err_s[:220]}


def crea_slide_chiusura_png(nome_file, stato):
    """Genera PNG 1080x1920 della locandina di chiusura con box descrittivo per carosello/video."""
    from PIL import ImageDraw
    import textwrap

    immagini = elenca_immagini_chiusura()
    img_path = next((p for p in immagini if os.path.basename(p) == nome_file), immagini[0] if immagini else None)
    if not img_path:
        return None, "Immobiliare Giancani", CHIUSURA_DEFAULT_DESC

    titolo_chiusura, header_box, desc_chiusura = CHIUSURA_DESCRIZIONI.get(
        os.path.basename(img_path),
        ("Immobiliare Giancani nel Mondo", "IMMOBILIARE GIANCANI NEL MONDO", CHIUSURA_DEFAULT_DESC),
    )

    base = Image.open(img_path).convert("RGB").resize((1080, 1920), Image.Resampling.LANCZOS)
    overlay = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    box_x0, box_y0, box_x1, box_y1 = 44, 1140, 1036, 1790
    draw.rounded_rectangle(
        [box_x0, box_y0, box_x1, box_y1],
        radius=28,
        fill=(10, 22, 42, 232),
        outline=(212, 175, 55, 240),
        width=4,
    )
    f_title = _load_font_chiusura(38, bold=True)
    f_body = _load_font_chiusura(29, bold=False)
    f_brand = _load_font_chiusura(32, bold=True)
    draw.text((540, box_y0 + 52), header_box, font=f_title, fill=(245, 208, 108, 255), anchor="mm")
    corpo = desc_chiusura.replace("— Immobiliare Giancani", "").strip()
    righe = textwrap.wrap(corpo, width=54)[:11]
    y_curr = box_y0 + 108
    for r in righe:
        draw.text((540, y_curr), r, font=f_body, fill=(242, 246, 252, 255), anchor="mm")
        y_curr += 42
    draw.text((540, box_y1 - 46), "— Immobiliare Giancani", font=f_brand, fill=(245, 208, 108, 255), anchor="mm")

    comp = Image.alpha_composite(base.convert("RGBA"), overlay).convert("RGB")
    out_png = os.path.join(SCRATCH_DIR, f"slide_chiusura_{uuid.uuid4().hex[:6]}.png")
    comp.save(out_png, "PNG")
    return out_png, titolo_chiusura, desc_chiusura


def crea_video_carosello_telegram(storie_oggi, stato, sec_per_slide=2.8):
    """
    Crea UN SOLO video carosello 9:16 (1080x1920) con tutte le immagini della mattinata
    (immobili + locandina di chiusura) e musica royalty-free casuale.
    """
    import motore_grafica_storie as mgs

    slide_paths = []
    for i, item in enumerate(storie_oggi):
        try:
            stile = str(item.get("stile") or "")
            if stile.startswith("chiusura_"):
                fname = stile.replace("chiusura_", "", 1)
                png_p, _, _ = crea_slide_chiusura_png(fname, stato)
                if png_p and os.path.exists(png_p):
                    slide_paths.append(png_p)
                continue

            if not item.get("fotoUrl"):
                continue
            chosen_style = stile if stile in STILI_14 else STILI_14[i % len(STILI_14)]
            palette = mgs.get_palette_del_giorno(slot_idx=i)
            media_info = {
                "titolo": item.get("titolo", "Immobile Giancani"),
                "prezzo": item.get("prezzo", "Trattativa Riservata"),
                "mq": normalize_mq(item.get("mq", "120 metri quadri")),
                "fotoUrl": item.get("fotoUrl"),
                "testoF": pulisci_testo_colonna_f(item.get("descrizione") or item.get("titolo")),
                "stanza": item.get("stanza", ""),
                "isLive": False,
                "story_index": i,
            }
            png_p = mgs.crea_story_9_16(media_info, style=chosen_style, palette=palette)
            if png_p and os.path.exists(png_p):
                slide_paths.append(png_p)
        except Exception as e_sl:
            log(f"⚠️ Slide carosello {i + 1} saltata: {e_sl}")

    if not slide_paths:
        raise RuntimeError("Nessuna slide valida per creare il video carosello Telegram")

    concat_txt = os.path.join(SCRATCH_DIR, f"tg_concat_{uuid.uuid4().hex[:6]}.txt")
    with open(concat_txt, "w", encoding="utf-8") as cf:
        for sp in slide_paths:
            sp_esc = sp.replace("\\", "/").replace("'", "'\\''")
            cf.write(f"file '{sp_esc}'\n")
            cf.write(f"duration {sec_per_slide}\n")
        last_esc = slide_paths[-1].replace("\\", "/").replace("'", "'\\''")
        cf.write(f"file '{last_esc}'\n")

    durata_tot = len(slide_paths) * sec_per_slide
    fade_out_st = max(1.0, durata_tot - 1.5)
    audio_src, nome_musica = seleziona_traccia_musica_casuale(stato)
    ffmpeg_bin = find_ffmpeg()
    out_mp4 = os.path.join(SCRATCH_DIR, f"carosello_mattina_tg_{uuid.uuid4().hex[:6]}.mp4")

    cmd = [
        ffmpeg_bin, "-y",
        "-f", "concat", "-safe", "0", "-i", concat_txt,
        "-stream_loop", "-1", "-i", audio_src,
        "-filter_complex",
        f"[0:v]scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2,fps=24,format=yuv420p[vout];"
        f"[1:a]afade=t=in:st=0:d=0.6,afade=t=out:st={fade_out_st:.2f}:d=1.5,volume=0.85[aout]",
        "-map", "[vout]",
        "-map", "[aout]",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "26",
        "-c:a", "aac",
        "-b:a", "128k",
        "-t", f"{durata_tot:.2f}",
        "-movflags", "+faststart",
        out_mp4,
    ]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=180)
    if proc.returncode != 0 or not os.path.exists(out_mp4):
        raise RuntimeError(f"FFmpeg carosello TG fallito (rc={proc.returncode}): {proc.stderr.decode('utf-8', errors='ignore')[-400:]}")

    # Compressione di sicurezza se > 45 MB (limite Telegram Bot API 50 MB)
    if os.path.getsize(out_mp4) > 45 * 1024 * 1024:
        out_comp = os.path.join(SCRATCH_DIR, f"carosello_tg_comp_{uuid.uuid4().hex[:6]}.mp4")
        subprocess.run([
            ffmpeg_bin, "-y", "-i", out_mp4,
            "-vf", "scale=720:1280", "-c:v", "libx264", "-crf", "28", "-preset", "veryfast",
            "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", out_comp,
        ], stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=180)
        if os.path.exists(out_comp) and os.path.getsize(out_comp) > 10000:
            out_mp4 = out_comp

    log(f"🎬 Video carosello Telegram pronto: {len(slide_paths)} slide ({durata_tot:.0f}s) | Musica: {nome_musica} | {os.path.getsize(out_mp4)} byte")
    return out_mp4, len(slide_paths), nome_musica


def pubblica_carosello_mattina_telegram(storie_oggi, stato):
    """Invia UN SOLO push video carosello con tutte le immagini della mattinata su @immobiliaregiancani."""
    bot_token_canale = TELEGRAM_CHANNEL_BOT_TOKEN or TELEGRAM_BOT_TOKEN
    if not bot_token_canale or not TELEGRAM_CHANNEL_ID:
        return {"success": False, "error": "TELEGRAM_CHANNEL_BOT_TOKEN o TELEGRAM_CHANNEL_ID mancante"}

    try:
        video_path, num_slide, nome_musica = crea_video_carosello_telegram(storie_oggi, stato)
        num_imm = sum(1 for s in storie_oggi if not str(s.get("stile", "")).startswith("chiusura_"))
        titoli = [f"• {s.get('titolo')} ({s.get('prezzo')})" for s in storie_oggi if not str(s.get("stile", "")).startswith("chiusura_") and s.get("prezzo")]
        anteprima = "\n".join(titoli[:8])
        if len(titoli) > 8:
            anteprima += f"\n• ...e altre {len(titoli) - 8} opportunità!"

        caption = (
            f"🏡 <b>RACCOLTA IMMOBILI DEL GIORNO — {now_rome().strftime('%d/%m/%Y')}</b>\n"
            f"📸 <b>{num_imm} immobili</b> selezionati + vetrina servizi internazionali ({num_slide} schede in carosello)\n\n"
            f"{anteprima}\n\n"
            f"🌐 Tutte le schede e descrizioni: https://www.immobiliaregiancani.it/storie-immobiliari/\n"
            f"🎬 YouTube: https://www.youtube.com/@immobiliaregiancani761/shorts\n"
            f"📞 Info & Visite: +39 320 1667156\n"
            f"— <b>Immobiliare Giancani</b>"
        )
        if len(caption) > 1000:
            caption = caption[:970].rsplit("\n", 1)[0] + "\n— <b>Immobiliare Giancani</b>"

        with open(video_path, "rb") as vf:
            r = requests.post(
                f"https://api.telegram.org/bot{bot_token_canale}/sendVideo",
                data={
                    "chat_id": TELEGRAM_CHANNEL_ID,
                    "caption": caption,
                    "parse_mode": "HTML",
                    "supports_streaming": "true",
                },
                files={"video": (os.path.basename(video_path), vf, "video/mp4")},
                timeout=120,
            )
        if r.status_code == 200 and r.json().get("ok"):
            msg_id = r.json().get("result", {}).get("message_id")
            handle = TELEGRAM_CHANNEL_ID.lstrip("@")
            link = f"https://t.me/{handle}/{msg_id}" if (msg_id and not TELEGRAM_CHANNEL_ID.startswith("-")) else f"https://t.me/{handle}"
            return {"success": True, "message_id": msg_id, "link": link, "slides": num_slide, "musica": nome_musica}
        return {"success": False, "error": f"HTTP {r.status_code}: {r.text[:220]}"}
    except Exception as e:
        return {"success": False, "error": str(e)[:220]}


def invia_report_telegram(buffer, forza=False, completato=False):
    """Invia report cumulativo su Telegram solo a fine giornata o ogni 4 ore (mai spam per singola storia)."""
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        return False
    if not buffer:
        return False

    ora_ts = time.time()
    righe = [
        "📋 <b>RIEPILOGO STORIE MATTUTINE FACEBOOK</b>",
        f"🏡 Immobili pubblicati nel blocco: <b>{len(buffer)}</b>"
        + (" (Completato ✅)\n" if completato else "\n"),
    ]
    for i, ev in enumerate(buffer, start=1):
        riga = (
            f"<b>{i}. [{ev.get('ora')}] {ev.get('titolo')}</b>\n"
            f"   🎨 {ev.get('stile')} | 🎵 {ev.get('musica')}\n"
            f"   📘 Pagina Giancani: <a href=\"{ev.get('link_fb')}\">Apri Storia</a> ({ev.get('status_fb')})\n"
            f"   👤 Antonio Giancani: <a href=\"{ev.get('link_antonio')}\">Apri Storia</a> ({ev.get('status_antonio')})\n"
            f"   📸 Instagram: <a href=\"{ev.get('link_ig', 'https://www.instagram.com/giancani_immobiliare/')}\">@giancani_immobiliare</a> ({ev.get('status_ig', 'N/D')})\n"
            f"   🎬 YouTube: <a href=\"{ev.get('link_yt', 'https://www.youtube.com/@immobiliaregiancani761/shorts')}\">Apri Short</a> ({ev.get('status_yt', 'N/D')})\n"
            + (f"   🧵 Threads: <a href=\"{ev.get('link_th', 'https://www.threads.net/@giancani_immobiliare')}\">@giancani_immobiliare</a> ({ev.get('status_th', 'N/D')})\n" if ev.get("status_th") or ev.get("link_th") else "")
            + f"   📣 Gruppo/Canale TG: <a href=\"{ev.get('link_tg_canale', 'https://t.me/immobiliaregiancani')}\">{TELEGRAM_CHANNEL_ID}</a> ({ev.get('status_tg_canale', 'N/D')})\n"
        )
        if ev.get("descrizione"):
            riga += f"   📝 <i>{ev.get('descrizione')[:260]}...</i>\n"
        righe.append(riga)
    righe.append("— <b>Immobiliare Giancani</b>")
    testo = "\n".join(righe)

    try:
        for start in range(0, len(testo), 3800):
            chunk = testo[start:start + 3800]
            requests.post(
                f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage",
                data={
                    "chat_id": TELEGRAM_CHAT_ID,
                    "text": chunk,
                    "parse_mode": "HTML",
                    "disable_web_page_preview": True,
                },
                timeout=30,
            )
        log("✅ Report cumulativo Telegram inviato.")
        return True
    except Exception as e:
        log(f"⚠️ Errore invio Telegram: {e}")
        return False


def _format_nome_coda(nome_foglio):
    if nome_foglio == CHIUSURA_TOKEN:
        return "Locandina Chiusura Giornaliera (Portali & Social)"
    return re.sub(r'\s+', ' ', str(nome_foglio).replace('_', ' ')).strip()


def aggiorna_feed_sito_web(stato, buf_oggi):
    """
    Pubblica il feed JSON live delle storie di oggi su tv-immobiliare-giancani (GitHub Pages),
    così sia immobiliaregiancani.it sia la pagina 08:40 dell'app Android mostrano in tempo reale
    elenco caricate, esito per canale e non caricate.
    """
    token = (
        os.environ.get("LIVE_GITHUB_TOKEN")
        or os.environ.get("GITHUB_TOKEN_DROID")
        or os.environ.get("GITHUB_TOKEN")
    )
    if not token:
        return False

    repo_web = os.environ.get("WEB_FEED_REPO", "giancaniimmobiliare2-droid/tv-immobiliare-giancani")
    coda = stato.get("coda_immobili", [])
    idx_curr = int(stato.get("indice_corrente", 0))
    non_caricati = [
        {"id": c, "titolo": _format_nome_coda(c), "motivo": "In attesa turno ogni 30 min"}
        for c in coda[idx_curr:]
    ]
    coda_totale = [{"id": c, "titolo": _format_nome_coda(c)} for c in coda]

    storie_arricchite = []
    for item in reversed(buf_oggi[-35:]):
        it_copy = dict(item)
        fb_ok = str(it_copy.get("status_fb", "")).startswith("OK")
        ant_ok = str(it_copy.get("status_antonio", "")).startswith("OK")
        ig_ok = str(it_copy.get("status_ig", "")).startswith("OK")
        yt_ok = str(it_copy.get("status_yt", "")).startswith("OK")
        it_copy["caricato_ok"] = bool(fb_ok or ig_ok or yt_ok or ant_ok)
        it_copy["ha_errori"] = any(
            str(it_copy.get(k, "")).startswith("ERR")
            for k in ("status_fb", "status_antonio", "status_ig", "status_yt", "status_tg_canale")
        )
        storie_arricchite.append(it_copy)

    payload_feed = {
        "brand": "Immobiliare Giancani",
        "data": now_rome().strftime("%Y-%m-%d"),
        "aggiornato": now_rome().strftime("%d/%m/%Y %H:%M"),
        "totale_previsti": len(coda),
        "indice_corrente": idx_curr,
        "completato": bool(stato.get("completato", False)),
        "canali": {
            "facebook": f"https://www.facebook.com/stories/{FB_PAGE_ID}",
            "facebook_antonio": f"https://www.facebook.com/stories/{FB_ANTONIO_ID}",
            "instagram": "https://www.instagram.com/giancani_immobiliare/",
            "youtube": "https://www.youtube.com/@immobiliaregiancani761/shorts",
            "telegram": f"https://t.me/{TELEGRAM_CHANNEL_ID.lstrip('@')}",
            "sito": "https://www.immobiliaregiancani.it/storie-immobiliari/",
        },
        "coda_totale": coda_totale,
        "non_caricati": non_caricati,
        "storie": storie_arricchite,
    }

    try:
        raw_bytes = json.dumps(payload_feed, ensure_ascii=False, indent=2).encode("utf-8")
        b64 = base64.b64encode(raw_bytes).decode("utf-8")
        headers = {
            "Authorization": f"token {token}",
            "Accept": "application/vnd.github.v3+json",
            "User-Agent": "Giancani-Web-Feed",
        }
        url = f"https://api.github.com/repos/{repo_web}/contents/storie_oggi.json"
        rg = requests.get(url, headers=headers, timeout=12, verify=False)
        body = {
            "message": "chore(web): Aggiornato feed live storie per immobiliaregiancani.it [skip ci]",
            "content": b64,
            "branch": "main",
        }
        if rg.status_code == 200:
            body["sha"] = rg.json().get("sha")
        rp = requests.put(url, headers=headers, json=body, timeout=15, verify=False)
        if rp.status_code in (200, 201):
            log("🌐 Feed live storie_oggi.json aggiornato per immobiliaregiancani.it!")
            return True
        log(f"⚠️ Feed sito web HTTP {rp.status_code}: {rp.text[:160]}")
    except Exception as e:
        log(f"⚠️ Errore aggiornamento feed sito web: {e}")
    return False


def sincronizza_stato_su_github_api():
    """Salva i registri su GitHub tramite REST API quando eseguito in GitHub Actions."""
    token = os.environ.get("LIVE_GITHUB_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not token or os.environ.get("GITHUB_ACTIONS") != "true":
        return
    repo = os.environ.get("GITHUB_REPOSITORY", "giancaniimmobiliare2-droid/immobiliare-giancani-automazioni")
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github.v3+json",
        "User-Agent": "Giancani-Morning-Stories",
    }
    for rel_path in ["stato_storie_mattina.json", "storico_immagini_pubblicate.json", "buffer_report_4ore.json"]:
        local_p = os.path.join(BASE_DIR, rel_path)
        if not os.path.exists(local_p):
            continue
        try:
            with open(local_p, "rb") as f_in:
                b64_content = base64.b64encode(f_in.read()).decode("utf-8")
            url_get = f"https://api.github.com/repos/{repo}/contents/{rel_path}"
            r_get = requests.get(url_get, headers=headers, timeout=10, verify=False)
            payload = {
                "message": f"chore(state): aggiornato {rel_path} storie mattutine [skip ci]",
                "content": b64_content,
                "branch": "main",
            }
            if r_get.status_code == 200:
                payload["sha"] = r_get.json().get("sha")
            requests.put(url_get, headers=headers, json=payload, timeout=15, verify=False)
        except Exception as e:
            log(f"⚠️ Sync GitHub API {rel_path}: {e}")


def carica_o_inizializza_stato_oggi(immobili_attivi, force_reset=False):
    oggi_str = now_rome().strftime("%Y-%m-%d")
    stato = carica_json(STATO_MATTINA_FILE, {})
    mappa = {im["nome_foglio"]: im for im in immobili_attivi}

    if force_reset or stato.get("data") != oggi_str or not stato.get("coda_immobili"):
        coda = [im["nome_foglio"] for im in immobili_attivi]
        if elenca_immagini_chiusura():
            coda.append(CHIUSURA_TOKEN)
        stato = {
            "data": oggi_str,
            "coda_immobili": coda,
            "indice_corrente": 0,
            "completato": False,
            "ultimo_invio_ts": 0,
            "ultimo_report_ts": time.time(),
            "ultimo_stile_idx": int(stato.get("ultimo_stile_idx", 0)),
            "indice_chiusura": int(stato.get("indice_chiusura", 0)),
            "ultima_musica": stato.get("ultima_musica", ""),
            "storie_web_oggi": [],
        }
        salva_json(STATO_MATTINA_FILE, stato)
        log(f"🗓️ Nuova coda mattutina ({oggi_str}): {len(coda)} elementi totali (immobili + 1 chiusura giornaliera a rotazione, 1 ogni 30 min).")
    return stato, mappa


def esegui_passo_mattutino(dry_run=False, force_reset=False, respect_schedule=False, test_chiusura=False, test_carosello_tg=False):
    now_it = now_rome()
    oggi_str = now_it.strftime("%Y-%m-%d")

    if test_carosello_tg:
        immobili = carica_tutti_immobili_daria()[:4]
        stato_tmp = {"ultima_musica": ""}
        sample = []
        for idx_s, im in enumerate(immobili):
            fe = im["foto_entries"][0]
            sample.append({
                "titolo": im["titolo"],
                "prezzo": fe.get("prezzo") or im["prezzo"],
                "mq": fe.get("mq") or im["mq"],
                "fotoUrl": fe["fotoUrl"],
                "stile": STILI_14[idx_s % len(STILI_14)],
                "descrizione": fe["testoF"],
            })
        imgs_c = elenca_immagini_chiusura()
        if imgs_c:
            sample.append({"titolo": "Chiusura", "stile": f"chiusura_{os.path.basename(imgs_c[0])}"})
        mp4_p, n_sl, mus = crea_video_carosello_telegram(sample, stato_tmp)
        log(f"🧪 [DRY-RUN CAROSELLO TG] {n_sl} slide -> {mp4_p} ({os.path.getsize(mp4_p)} byte) | Musica: {mus}")
        return "dry_run_ok"

    if test_chiusura:
        stato = carica_json(STATO_MATTINA_FILE, {})
        log("🌍 [TEST CHIUSURA] Generazione storia finale giornaliera...")
        video_mp4, stile_usato, musica_usata, titolo_c, desc_c = crea_video_chiusura_mondo(stato)
        if dry_run:
            log(f"🧪 [DRY-RUN CHIUSURA] {titolo_c} -> {video_mp4} ({os.path.getsize(video_mp4)} byte).")
            log(f"📝 Testo descrittivo: {desc_c}")
            return "dry_run_ok"

    # Controllo automatico slot 10:00 e 19:00 Pubblicita Portali Internazionali
    if respect_schedule and not dry_run:
        try:
            import sys as _sys
            import promo_portali_mondo as _ppm
            _ppm.esegui_promo_portali_mondo(_sys.modules[__name__], dry_run=False, forza=False)
        except Exception as _e_ppm:
            log(f"⚠️ Errore hook Promo Portali 10:00/19:00: {_e_ppm}")

    cfg_bot = leggi_config_orario_bot()
    if respect_schedule:
        if not cfg_bot.get("attivo", True):
            log("⏸️ Bot Grafiche disattivato dalle impostazioni orario.")
            return "disabled"
        now_min = now_it.hour * 60 + now_it.minute
        target_min = int(cfg_bot.get("hh", ORA_INIZIO_ROMA)) * 60 + int(cfg_bot.get("mm", 0))
        if now_min < target_min:
            log(f"⏰ Ora attuale Europe/Rome {now_it.strftime('%H:%M')} (< {cfg_bot['ora_inizio']}). In attesa dell'orario programmato.")
            return "wait_morning"

    stato_raw = carica_json(STATO_MATTINA_FILE, {})
    if not force_reset and stato_raw.get("data") == oggi_str:
        if stato_raw.get("completato"):
            tot = len(stato_raw.get("coda_immobili", []))
            log(f"✅ Tutti gli immobili e la chiusura di oggi ({tot}/{tot}) già pubblicati! Prossimo avvio domani alle 08:00.")
            return "completed"
        if respect_schedule:
            elapsed = time.time() - float(stato_raw.get("ultimo_invio_ts", 0))
            if elapsed < MIN_INTERVALLO_CRON_SEC:
                log(f"⏳ Trascorsi solo {int(elapsed // 60)} min dall'ultima pubblicazione (intervallo 30 min). Salto questo tick.")
                return "wait_interval"

    immobili = carica_tutti_immobili_daria()
    if not immobili:
        log("❌ Nessun immobile disponibile nel database DarIA.")
        return "empty"

    stato, mappa = carica_o_inizializza_stato_oggi(immobili, force_reset=force_reset)
    coda = stato.get("coda_immobili", [])
    idx = int(stato.get("indice_corrente", 0))

    while idx < len(coda) and coda[idx] != CHIUSURA_TOKEN and coda[idx] not in mappa:
        idx += 1

    if idx >= len(coda):
        stato["indice_corrente"] = len(coda)
        stato["completato"] = True
        salva_json(STATO_MATTINA_FILE, stato)
        log(f"✅ Coda immobili di oggi completata ({len(coda)}/{len(coda)}).")
        return "completed"

    nome_foglio = coda[idx]
    descrizione_evento = ""
    if nome_foglio == CHIUSURA_TOKEN:
        video_mp4, stile_usato, musica_usata, titolo_corrente, descrizione_evento = crea_video_chiusura_mondo(stato)
        item_pub = {
            "titolo": titolo_corrente,
            "prezzo": "",
            "mq": "",
            "fotoUrl": f"https://giancaniimmobiliare2-droid.github.io/tv-immobiliare-giancani/chiusura/{stile_usato.replace('chiusura_', '')}" if stile_usato.startswith("chiusura_") else "",
            "testoF": descrizione_evento,
        }
        log(f"🌍 [{idx + 1}/{len(coda)}] Elaborazione chiusura giornaliera '{titolo_corrente}'...")
    else:
        immobile = mappa[nome_foglio]
        titolo_corrente = immobile["titolo"]
        foto_entry = seleziona_foto_per_immobile(immobile)
        if not foto_entry:
            log(f"⚠️ Nessuna foto valida per '{nome_foglio}', passo al successivo.")
            stato["indice_corrente"] = idx + 1
            stato["completato"] = stato["indice_corrente"] >= len(coda)
            salva_json(STATO_MATTINA_FILE, stato)
            return "skipped"

        item_pub = {
            "titolo": titolo_corrente,
            "prezzo": foto_entry.get("prezzo") or immobile["prezzo"],
            "mq": foto_entry.get("mq") or immobile["mq"],
            "fotoUrl": foto_entry.get("fotoUrl") or "",
            "testoF": foto_entry["testoF"],
        }
        log(f"🏡 [{idx + 1}/{len(coda)}] Elaborazione '{titolo_corrente}'...")
        video_mp4, stile_usato, musica_usata = crea_video_storia_con_musica(immobile, foto_entry, stato)

    if dry_run:
        log(f"🧪 [DRY-RUN] Video pronto: {video_mp4} ({os.path.getsize(video_mp4)} byte). Nessuna pubblicazione live inviata.")
        return "dry_run_ok"

    res_fb = pubblica_storia_facebook(FB_PAGE_ID, FB_PAGE_TOKEN, video_mp4)
    log(f"   📘 Pagina Immobiliare Giancani ({FB_PAGE_ID}): {res_fb}")

    res_ant = {"success": False, "error": "Non configurato"}
    if FB_ANTONIO_ID and FB_ANTONIO_TOKEN:
        res_ant = pubblica_storia_facebook(FB_ANTONIO_ID, FB_ANTONIO_TOKEN, video_mp4)
        log(f"   👤 Profilo Antonio Giancani ({FB_ANTONIO_ID}): {res_ant}")

    res_ig = pubblica_storia_instagram(video_mp4)
    log(f"   📸 Instagram Stories (@giancani_immobiliare): {res_ig}")

    res_yt = pubblica_short_youtube(video_mp4, item_pub)
    log(f"   🎬 YouTube Shorts (@immobiliaregiancani761): {res_yt}")

    yt_url = res_yt.get("url") if res_yt.get("success") else None

    stato["indice_corrente"] = idx + 1
    stato["ultimo_invio_ts"] = time.time()
    finito_oggi = stato["indice_corrente"] >= len(coda)
    stato["completato"] = finito_oggi

    entry_pub = {
        "ora": now_it.strftime("%H:%M"),
        "titolo": titolo_corrente,
        "prezzo": item_pub.get("prezzo", ""),
        "mq": item_pub.get("mq", ""),
        "fotoUrl": item_pub.get("fotoUrl", ""),
        "stile": stile_usato,
        "musica": musica_usata,
        "descrizione": item_pub.get("testoF", "") or descrizione_evento,
        "link_fb": res_fb.get("link") or f"https://www.facebook.com/stories/{FB_PAGE_ID}",
        "status_fb": "OK" if res_fb.get("success") else f"ERR: {res_fb.get('error', '')[:60]}",
        "link_antonio": res_ant.get("link") or f"https://www.facebook.com/stories/{FB_ANTONIO_ID}",
        "status_antonio": "OK" if res_ant.get("success") else f"ERR: {res_ant.get('error', '')[:60]}",
        "link_ig": res_ig.get("link") or "https://www.instagram.com/giancani_immobiliare/",
        "status_ig": "OK" if res_ig.get("success") else f"ERR: {res_ig.get('error', '')[:60]}",
        "yt_id": res_yt.get("video_id") or res_yt.get("story_id") or "",
        "link_yt": yt_url or "https://www.youtube.com/@immobiliaregiancani761/shorts",
        "status_yt": "OK" if res_yt.get("success") else f"ERR: {res_yt.get('error', '')[:60]}",
        "link_tg_canale": f"https://t.me/{TELEGRAM_CHANNEL_ID.lstrip('@')}",
        "status_tg_canale": "In attesa carosello finale",
    }

    storie_web = stato.get("storie_web_oggi", [])
    if stato.get("data") == oggi_str:
        storie_web.append(entry_pub)
        stato["storie_web_oggi"] = storie_web[-35:]

    if finito_oggi:
        log(f"🎬 Fine mattinata raggiunta ({len(storie_web)} schede): genero e invio UN SOLO video carosello su Telegram ({TELEGRAM_CHANNEL_ID})...")
        res_tg_can = pubblica_carosello_mattina_telegram(storie_web, stato)
        log(f"   📣 Carosello Telegram ({TELEGRAM_CHANNEL_ID}): {res_tg_can}")
        entry_pub["link_tg_canale"] = res_tg_can.get("link") or f"https://t.me/{TELEGRAM_CHANNEL_ID.lstrip('@')}"
        entry_pub["status_tg_canale"] = "OK (Carosello unico)" if res_tg_can.get("success") else f"ERR: {res_tg_can.get('error', '')[:60]}"
        if storie_web:
            storie_web[-1] = entry_pub

    salva_json(STATO_MATTINA_FILE, stato)

    buf = carica_json(BUFFER_REPORT_FILE, [])
    buf.append(entry_pub)
    salva_json(BUFFER_REPORT_FILE, buf)

    aggiorna_feed_sito_web(stato, storie_web)

    if finito_oggi or (time.time() - float(stato.get("ultimo_report_ts", 0)) >= INTERVALLO_REPORT_SECONDI):
        if invia_report_telegram(buf, completato=finito_oggi):
            salva_json(BUFFER_REPORT_FILE, [])
            stato["ultimo_report_ts"] = time.time()
            salva_json(STATO_MATTINA_FILE, stato)

    sincronizza_stato_su_github_api()

    if finito_oggi:
        log(f"🎉 Completati tutti i {len(coda)} immobili di oggi! — Immobiliare Giancani")
        return "completed"

    log(f"➡️ Pubblicato {idx + 1}/{len(coda)}. Prossimo immobile tra 30 minuti. — Immobiliare Giancani")
    return "published"


def main():
    parser = argparse.ArgumentParser(description="Bot Storie Mattutine Facebook — Immobiliare Giancani")
    parser.add_argument("--once", action="store_true", help="Esegue un singolo step (usato da GitHub Actions cron 30m)")
    parser.add_argument("--daemon", action="store_true", help="Esegue in locale tutto il blocco ogni 30 minuti fino al completamento")
    parser.add_argument("--dry-run", action="store_true", help="Genera foto/video senza pubblicare su Facebook")
    parser.add_argument("--test-chiusura", action="store_true", help="Genera la storia finale chiusura portali mondo")
    parser.add_argument("--promo-portali", action="store_true", help="Esegue la pubblicazione storie Portali Internazionali (10:00 & 19:00)")
    parser.add_argument("--test-promo-portali", action="store_true", help="Test dry-run storia Portali Internazionali")
    parser.add_argument("--forza-promo", action="store_true", help="Forza pubblicazione promo portali anche fuori finestra oraria")
    parser.add_argument("--test-telegram-carosello", action="store_true", help="Genera in dry-run il video carosello unico per Telegram")
    parser.add_argument("--reset", action="store_true", help="Azzera la coda di oggi e riparte dal primo immobile")
    parser.add_argument("--report-now", action="store_true", help="Invia subito il report Telegram pendente")
    args, _ = parser.parse_known_args()

    if args.test_promo_portali or args.promo_portali:
        import promo_portali_mondo as _ppm
        is_forza = bool(args.test_promo_portali or args.forza_promo or os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch")
        _ppm.esegui_promo_portali_mondo(sys.modules[__name__], dry_run=bool(args.test_promo_portali or args.dry_run), forza=is_forza)
        return

    if args.report_now:
        buf = carica_json(BUFFER_REPORT_FILE, [])
        if invia_report_telegram(buf, forza=True):
            salva_json(BUFFER_REPORT_FILE, [])
        return

    is_gh_schedule = os.environ.get("GITHUB_EVENT_NAME") == "schedule"

    if args.daemon:
        log("🤖 Avvio modalità DAEMON locale (1 storia ogni 30 min fino al completamento degli immobili)...")
        while True:
            esito = esegui_passo_mattutino(dry_run=args.dry_run, force_reset=args.reset, respect_schedule=False)
            args.reset = False
            if esito in ("completed", "empty", "dry_run_ok"):
                break
            log(f"⏳ Attesa {INTERVALLO_STORIA_SECONDI} secondi (30 minuti)...")
            time.sleep(INTERVALLO_STORIA_SECONDI)
        return

    esegui_passo_mattutino(
        dry_run=args.dry_run,
        force_reset=args.reset,
        respect_schedule=is_gh_schedule,
        test_chiusura=args.test_chiusura,
        test_carosello_tg=args.test_telegram_carosello,
    )


if __name__ == "__main__":
    main()
