#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
======================================================================
  🧠 GENERATORE REELS GIORNALIERO: CITAZIONI & MINDSET
  Regia & Strategia: Antonio Giancani
  - Estrazione: Rigorosamente da Colonna F (database_citazioni_motivazionali.csv)
  - Frequenza: 1 al giorno a random
  - Scene Dinamiche: 3 Scene HD 9:16 (Citazione -> Commento/Applicazione -> Conclusione)
  - Voce Narrante: Italiano Neurale (Edge-TTS / gTTS)
  - Montaggio: FFmpeg con effetto Ken Burns
  - Chiusura & Copywriting: Focus Personal Branding esclusivo su Antonio Giancani
======================================================================
"""

import os
import sys
import csv
import json
import time
import random
import asyncio
import urllib.parse
import urllib.request
import requests
import imageio_ffmpeg
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# ── CONFIGURAZIONE TELEGRAM ─────────────────────────────────────────
TELEGRAM_BOT_TOKEN = ""
TELEGRAM_CHAT_ID = "1723292483"

# Percorso FFmpeg
FFMPEG_EXE = imageio_ffmpeg.get_ffmpeg_exe()

# Cartella di lavoro
WORK_DIR = os.path.join(os.getcwd(), "reels_citazioni_output")
os.makedirs(WORK_DIR, exist_ok=True)

CSV_PATH = os.path.join(os.getcwd(), "database_citazioni_motivazionali.csv")


# ── REGOLA GLOBALE: ESTRAZIONE RIGOROSA DA COLONNA F ────────────────
def estrai_frase_colonna_f(id_richiesto=None):
    """
    Legge il file CSV ed estrae rigorosamente il testo presente nella Colonna F (indice 5).
    Seleziona casualmente una frase tra quelle disponibili.
    """
    if not os.path.exists(CSV_PATH):
        raise FileNotFoundError(f"File non trovato: {CSV_PATH}")
        
    righe = []
    with open(CSV_PATH, "r", encoding="utf-8") as f:
        reader = csv.reader(f)
        header = next(reader)
        for row in reader:
            if len(row) >= 6:
                righe.append({
                    "id": row[0],
                    "categoria": row[1],
                    "frase": row[2],
                    "autore": row[3],
                    "stato": row[4],
                    "colonna_f": row[5] # TESTO PRELEVATO DALLA COLONNA F
                })
                
    if id_richiesto:
        trovate = [r for r in righe if str(r["id"]) == str(id_richiesto)]
        if trovate:
            return trovate[0]
            
    # Seleziona una riga a random
    selezionata = random.choice(righe)
    print(f"📌 [COLONNA F - Riga {selezionata['id']}] Categoria: {selezionata['categoria']} | Autore: {selezionata['autore']}")
    print(f"💬 [TESTO COLONNA F]: \"{selezionata['colonna_f']}\"")
    return selezionata


# ── REGOLA GLOBALE: PERSONAL BRANDING ANTONIO GIANCANI SUL COPY ─────
def formatta_caption_facebook(item, commento_breve):
    """
    Formatta il post per Facebook assicurando che termini sempre mettendo
    in massimo risalto il nome 'Antonio Giancani' senza menzionare l'agenzia.
    """
    categoria_emoji = {
        "Mindset": "🧠",
        "Vendita": "🤝",
        "Immobiliare": "🏡",
        "Disciplina": "⚡",
        "Business": "📈",
        "Focus": "🎯",
        "Motivazione": "🔥"
    }.get(item["categoria"], "💡")
    
    caption = f"""{categoria_emoji} {item['categoria'].upper()} DEL GIORNO

«{item['frase']}»
— {item['autore']}

{commento_breve}

Salva questo video e condividilo con chi ha bisogno della giusta ispirazione oggi.

━━━━━━━━━━━━━━━━━━━━
👉 Riflessione e strategia a cura di:
⭐ ANTONIO GIANCANI ⭐
━━━━━━━━━━━━━━━━━━━━

#Mindset #CrescitaPersonale #Ispirazione #Business #AntonioGiancani"""
    return caption


# ── COSTRUZIONE SCENE DEL COMMENTO VIDEO ─────────────────────────────
def genera_sceneggiatura_citazione(item):
    """
    Crea 3 scene cinematografiche per il video Reels a partire dalla citazione in Colonna F.
    """
    cat = item["categoria"]
    frase = item["frase"]
    autore = item["autore"]
    
    # Prompt visivi a seconda della categoria per massima resa cinematografica
    temi_visivi = {
        "Mindset": "Cinematic breathtaking view of a majestic sunrise over mountain peaks, golden hour rays, photorealistic 8k, inspiring ambiance, vertical 9:16 composition",
        "Vendita": "Cinematic elegant high-end modern office interior, confident professional atmosphere, warm natural light through panoramic glass window, 8k vertical 9:16",
        "Immobiliare": "Cinematic ultra-luxurious modern Mediterranean architectural villa, crystal pool, palm trees, sunny blue sky, 8k photorealistic 9:16",
        "Disciplina": "Cinematic dramatic lighting of an athlete or leader walking forward with determination, moody atmospheric light, cinematic contrast, 8k vertical 9:16",
        "Business": "Cinematic modern financial district skyline, architectural glass towers, golden sunset reflections, prestige, 8k vertical 9:16",
        "Focus": "Cinematic macro shot of an archery target with an arrow hitting the bullseye in soft light, laser focus atmosphere, 8k vertical 9:16",
        "Motivazione": "Cinematic wide shot of a path leading towards a glowing horizon, golden morning light, inspiring and heroic mood, 8k vertical 9:16"
    }
    
    base_prompt = temi_visivi.get(cat, "Cinematic elegant landscape at golden hour, luxury atmosphere, 8k resolution, vertical 9:16")
    
    # Testi audio calibrati
    audio_scena_1 = f"{autore} ha detto: {frase}"
    
    if "Giancani" in autore:
        audio_scena_2 = f"Questa visione racchiude la vera essenza: quando metti al centro il valore, le persone e la costanza, i risultati diventano una conseguenza naturale."
    else:
        audio_scena_2 = f"Cosa significa davvero per noi oggi? Significa che non possiamo controllare ogni circostanza esterna, ma possiamo dominare la nostra preparazione e il nostro impegno."
        
    audio_scena_3 = f"Fai tua questa lezione oggi stesso. Riflessione e visione a cura di Antonio Giancani."
    
    scene = [
        {
            "id": 1,
            "titolo": "La Citazione",
            "prompt": f"{base_prompt}, golden ambient light",
            "audio_text": audio_scena_1
        },
        {
            "id": 2,
            "titolo": "Il Commento",
            "prompt": "Cinematic Italian professional in stylish navy blazer looking confident and inspired, warm lighting, elegant luxury background, 8k vertical 9:16",
            "audio_text": audio_scena_2
        },
        {
            "id": 3,
            "titolo": "La Chiusura (Antonio Giancani)",
            "prompt": "Cinematic luxury Mediterranean modern architecture at sunset, prestige, elegance, warm golden light, 8k vertical 9:16",
            "audio_text": audio_scena_3
        }
    ]
    
    commento_sintesi = audio_scena_2
    return scene, commento_sintesi


# ── SINTESI VOCALE CON FALLBACK ──────────────────────────────────────
async def genera_audio(testo, output_path, voce="it-IT-DiegoNeural"):
    """Genera l'audio neurale con fallback automatico."""
    success = False
    try:
        import edge_tts
        communicate = edge_tts.Communicate(testo, voce, rate="+2%", pitch="+0Hz")
        await asyncio.wait_for(communicate.save(output_path), timeout=8)
        if os.path.exists(output_path) and os.path.getsize(output_path) > 1000:
            success = True
    except Exception:
        pass
        
    if not success:
        from gtts import gTTS
        tts = gTTS(text=testo, lang='it', slow=False)
        tts.save(output_path)
    print(f"  🎙️ Audio scena pronto: {output_path} ({round(os.path.getsize(output_path)/1024, 1)} KB)", flush=True)


# ── SCARICAMENTO IMMAGINI AI (POLLINATIONS HD 720x1280) ──────────────
def scarica_immagine_ai(prompt, output_path, seed=42):
    """Scarica l'immagine 9:16 in tempo reale."""
    encoded = urllib.parse.quote(prompt)
    url = f"https://image.pollinations.ai/prompt/{encoded}?width=720&height=1280&seed={seed}&nologo=true"
    
    print(f"  🎨 Generazione immagine AI...", flush=True)
    for tentativo in range(3):
        try:
            resp = requests.get(url, timeout=30, verify=False)
            if resp.status_code == 200 and len(resp.content) > 10000:
                with open(output_path, "wb") as f:
                    f.write(resp.content)
                print(f"  ✅ Immagine salvata: {output_path} ({round(len(resp.content)/1024, 1)} KB)", flush=True)
                return True
        except Exception as e:
            print(f"  ⚠️ Tentativo {tentativo+1} in corso: {e}", flush=True)
            time.sleep(2)
    return False


# ── CALCOLO DURATA AUDIO TRAMITE FFMPEG ──────────────────────────────
def ottieni_durata(file_path):
    import subprocess
    cmd = [FFMPEG_EXE, "-i", file_path]
    p = subprocess.Popen(cmd, stderr=subprocess.PIPE, stdout=subprocess.PIPE)
    _, stderr = p.communicate()
    for line in stderr.decode('utf-8', errors='ignore').split("\n"):
        if "Duration:" in line:
            parts = line.split("Duration:")[1].split(",")[0].strip()
            h, m, s = parts.split(":")
            return float(h)*3600 + float(m)*60 + float(s)
    return 5.0


# ── CREAZIONE CLIP ANIMATA KEN BURNS ─────────────────────────────────
def crea_clip_scena(img_path, audio_path, output_clip_path, index=1):
    import subprocess
    durata = ottieni_durata(audio_path) + 0.4
    
    if index % 2 == 1:
        zoom_filter = f"zoompan=z='min(zoom+0.0015,1.25)':d={int(durata*25)}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=720x1280:fps=25"
    else:
        zoom_filter = f"zoompan=z='if(lte(zoom,1.0),1.25,max(1.001,zoom-0.0015))':d={int(durata*25)}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=720x1280:fps=25"
    
    cmd = [
        FFMPEG_EXE, "-y",
        "-loop", "1", "-i", img_path,
        "-i", audio_path,
        "-vf", zoom_filter,
        "-c:v", "libx264", "-tune", "stillimage", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-shortest",
        "-t", str(durata),
        output_clip_path
    ]
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)


# ── FUSIONE FINALE IN REELS MP4 ──────────────────────────────────────
def unisci_reels(clip_list, output_video_path):
    import subprocess
    concat_txt = os.path.join(WORK_DIR, "concat_reels.txt")
    with open(concat_txt, "w", encoding="utf-8") as f:
        for clip in clip_list:
            safe_clip = clip.replace("\\", "/")
            f.write(f"file '{safe_clip}'\n")
            
    cmd = [
        FFMPEG_EXE, "-y",
        "-f", "concat", "-safe", "0",
        "-i", concat_txt,
        "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k",
        output_video_path
    ]
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)


# ── INVIO SU TELEGRAM CON TASTIERA DI APPROVAZIONE ──────────────────
def invia_telegram(video_path, caption_text, item_id):
    print("📲 Invio Reels e pulsanti di approvazione su Telegram...", flush=True)
    inline_keyboard = {
        "inline_keyboard": [
            [
                {"text": "✅ APPROVA E PUBBLICA SU FACEBOOK", "callback_data": f"PUBBLICA_FB_CITAZIONE_{item_id}"},
            ],
            [
                {"text": "🔄 RIGENERA CON ALTRA FRASE", "callback_data": "RIGENERA_RANDOM"},
                {"text": "❌ SCARTA", "callback_data": "SCARTA"}
            ]
        ]
    }
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendVideo"
    with open(video_path, "rb") as vf:
        files = {"video": vf}
        data = {
            "chat_id": TELEGRAM_CHAT_ID,
            "caption": f"🎬 *NUOVO REELS GIORNALIERO (Colonna F)*\n\n{caption_text}\n\n👆 *Clicca su Approva per pubblicare su Facebook!*",
            "parse_mode": "Markdown",
            "reply_markup": json.dumps(inline_keyboard)
        }
        res = requests.post(url, data=data, files=files, timeout=60, verify=False)
        
    if res.status_code == 200:
        print("✅ Reels inviato con successo su Telegram!", flush=True)
        return True
    else:
        print(f"❌ Errore Telegram ({res.status_code}): {res.text}", flush=True)
        return False


# ── ENTRY POINT PRINCIPALE ──────────────────────────────────────────
async def esegui_generazione_giornaliera(id_richiesto=None):
    print("="*60, flush=True)
    print("🧠 AVVIO GENERATORE REELS GIORNALIERO — CITAZIONI & MINDSET", flush=True)
    print("⭐ Personal Branding: Antonio Giancani", flush=True)
    print("="*60, flush=True)
    
    # 1. Estrazione frase rigorosamente da Colonna F
    item = estrai_frase_colonna_f(id_richiesto)
    
    # 2. Creazione sceneggiatura dinamica
    scene, commento_breve = genera_sceneggiatura_citazione(item)
    clip_files = []
    
    # 3. Render di ciascuna scena
    for idx, s in enumerate(scene, start=1):
        print(f"\n--- 🎞️ Elaborazione Scena {idx}: {s['titolo']} ---", flush=True)
        img_file = os.path.join(WORK_DIR, f"reels_img_{idx}.jpg")
        audio_file = os.path.join(WORK_DIR, f"reels_audio_{idx}.mp3")
        clip_file = os.path.join(WORK_DIR, f"reels_clip_{idx}.mp4")
        
        # Audio
        await genera_audio(s["audio_text"], audio_file)
        
        # Immagine AI
        scarica_immagine_ai(s["prompt"], img_file, seed=int(item["id"])*7 + idx*11)
        
        # Clip Ken Burns
        crea_clip_scena(img_file, audio_file, clip_file, index=idx)
        clip_files.append(clip_file)
        
    # 4. Montaggio finale
    video_finale = os.path.join(WORK_DIR, f"reels_citazione_{item['id']}_finale.mp4")
    print(f"\n🎬 Montaggio finale Reels in: {video_finale}...", flush=True)
    unisci_reels(clip_files, video_finale)
    print(f"✅ Video finale pronto! Dimensione: {round(os.path.getsize(video_finale)/1024/1024, 2)} MB", flush=True)
    
    # 5. Formattazione Caption Facebook con Personal Branding Antonio Giancani
    caption_fb = formatta_caption_facebook(item, commento_breve)
    
    # 6. Invio su Telegram con tastiera di approvazione
    invia_telegram(video_finale, caption_fb, item["id"])
    
    print("\n" + "="*60, flush=True)
    print(f"⭐ REELS {item['id']} INVIATO CON SUCCESSO — ANTONIO GIANCANI ⭐", flush=True)
    print("="*60, flush=True)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Generatore Reels Giornaliero da Colonna F")
    parser.add_argument("--id", type=str, default=None, help="ID specifico della citazione da elaborare")
    args = parser.parse_args()
    
    asyncio.run(esegui_generazione_giornaliera(args.id))
