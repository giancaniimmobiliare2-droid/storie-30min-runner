import os
import re
import textwrap
from PIL import Image, ImageDraw, ImageFont, ImageOps


def _load_font(size: int, bold: bool = False):
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        r"C:\Windows\Fonts\arialbd.ttf" if bold else r"C:\Windows\Fonts\arial.ttf",
        "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf",
        "arialbd.ttf" if bold else "arial.ttf",
    ]
    for path in candidates:
        try:
            if os.path.exists(path) or not os.path.isabs(path):
                return ImageFont.truetype(path, size)
        except Exception:
            pass
    return ImageFont.load_default()


def _normalizza_mq(testo: str) -> str:
    txt = str(testo or "")
    txt = re.sub(r"\bmq\.?\b", "metri quadri", txt, flags=re.IGNORECASE)
    txt = re.sub(r"m\s*²", "metri quadri", txt, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", txt).strip()


def _draw_rounded_image(base_img: Image.Image, photo_path: str, box: tuple, border_color: tuple):
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    prop = Image.open(photo_path).convert("RGB")
    prop = ImageOps.fit(prop, (w, h), method=Image.Resampling.LANCZOS)
    mask = Image.new("L", (w, h), 0)
    mdraw = ImageDraw.Draw(mask)
    mdraw.rounded_rectangle([0, 0, w - 1, h - 1], radius=22, fill=255)
    base_rgba = base_img.convert("RGBA")
    framed = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    framed.paste(prop.convert("RGBA"), (0, 0), mask)
    base_rgba.alpha_composite(framed, (x0, y0))
    bdraw = ImageDraw.Draw(base_rgba)
    bdraw.rounded_rectangle([x0, y0, x1 - 1, y1 - 1], radius=22, outline=border_color, width=5)
    return base_rgba.convert("RGB")


def genera_composito_portale_9_16(
    base_img_path: str,
    prop_photo_path: str | None,
    immobile: dict,
    col_f_text: str,
    portale: dict,
    traduzioni: dict,
    palette: dict,
    out_base_png: str,
    out_overlay_png: str,
    out_preview_png: str | None = None,
):
    W, H = 1080, 1920
    base = Image.open(base_img_path).convert("RGB")
    base = ImageOps.fit(base, (W, H), method=Image.Resampling.LANCZOS)

    base_rgba = base.convert("RGBA")
    top_draw = ImageDraw.Draw(base_rgba)
    # Top pill with rotating palette color showing Portal + Nation (no emoji tofu!)
    f_top = _load_font(28, bold=True)
    f_sub = _load_font(23, bold=True)
    pill_txt = f"{portale.get('portale', 'Portale')}  •  {portale.get('nazione_it', 'Mondo')}"
    top_draw.rounded_rectangle([32, 24, 1048, 118], radius=24, fill=palette["pill_bg"], outline=palette["accent"], width=4)
    top_draw.text((540, 54), pill_txt[:52], font=f_top, fill=palette.get("pill_fg", (255, 255, 255, 255)), anchor="mm")
    url_short = str(portale.get("url", "")).replace("https://", "").rstrip("/")
    top_draw.text((540, 94), url_short[:56], font=f_sub, fill=palette["accent"], anchor="mm")
    base = base_rgba.convert("RGB")

    # Property real photo card placed below the agency logo zone so logo stays 100% visible
    if prop_photo_path and os.path.exists(prop_photo_path):
        try:
            base = _draw_rounded_image(base, prop_photo_path, (650, 415, 1046, 695), palette["accent"])
            b_rgba = base.convert("RGBA")
            bdraw = ImageDraw.Draw(b_rgba)
            bdraw.rounded_rectangle([650, 650, 1046, 695], radius=12, fill=(10, 18, 34, 226))
            prezzo_txt = str(immobile.get("prezzo") or "").strip()
            max_tit = 28 if not prezzo_txt else max(12, 29 - len(prezzo_txt))
            tit_short = str(immobile.get("titolo") or "Immobile Reale").strip()[:max_tit]
            lbl_prop = f"{tit_short}  {prezzo_txt}".strip()
            bdraw.text((848, 672), lbl_prop, font=_load_font(20, bold=True), fill=palette["accent"], anchor="mm")
            base = b_rgba.convert("RGB")
        except Exception:
            pass

    base.save(out_base_png, "PNG")

    # Overlay card (bottom section, rotating color palette, 5 languages + Colonna F)
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    bx0, by0, bx1, by1 = 28, 860, 1052, 1886
    draw.rounded_rectangle([bx0, by0, bx1, by1], radius=30, fill=palette["bg"], outline=palette["border"], width=5)

    # Link pill inside card
    draw.rounded_rectangle([bx0 + 24, by0 + 20, bx1 - 24, by0 + 88], radius=18, fill=palette["pill_bg"], outline=palette["accent"], width=3)
    draw.text((540, by0 + 54), f"{portale.get('nazione_it', '').upper()}  •  {url_short[:44]}", font=_load_font(26, bold=True), fill=palette.get("pill_fg", (255, 255, 255, 255)), anchor="mm")

    f_lang_it = _load_font(25, bold=True)
    f_lang = _load_font(22, bold=False)
    f_col_f_hdr = _load_font(26, bold=True)
    f_col_f = _load_font(24, bold=False)
    f_brand = _load_font(32, bold=True)

    y_cur = by0 + 112
    txt_col = palette.get("text", (245, 248, 255, 255))

    # 1. Italiano + 4 translations (EN, FR, DE, ES)
    lang_rows = [
        ("IT", traduzioni.get("it", ""), f_lang_it, palette["accent"], 62),
        ("EN", traduzioni.get("en", ""), f_lang, txt_col, 68),
        ("FR", traduzioni.get("fr", ""), f_lang, txt_col, 68),
        ("DE", traduzioni.get("de", ""), f_lang, txt_col, 68),
        ("ES", traduzioni.get("es", ""), f_lang, txt_col, 68),
    ]
    for code, txt, fnt, col, wrap_w in lang_rows:
        lines = textwrap.wrap(f"[{code}] {txt}", width=wrap_w)[:2]
        for ln in lines:
            draw.text((bx0 + 30, y_cur), ln, font=fnt, fill=col)
            y_cur += 31
        y_cur += 6

    # Separator
    draw.line([(bx0 + 30, y_cur + 8), (bx1 - 30, y_cur + 8)], fill=palette["accent"], width=2)
    y_cur += 24

    # Random real property from Sheet + Colonna F description (no duplicate 'metri quadri')
    tit_imm = _normalizza_mq(immobile.get("titolo") or "Immobile Immobiliare Giancani")
    prezzo_imm = str(immobile.get("prezzo") or "").strip()
    mq_imm = _normalizza_mq(immobile.get("mq") or "")
    header_imm = f"IMMOBILE: {tit_imm}"
    if prezzo_imm:
        header_imm += f" • {prezzo_imm}"
    if mq_imm:
        mq_clean = mq_imm if "metri quadri" in mq_imm.lower() else f"{mq_imm} metri quadri"
        if mq_clean.lower() not in header_imm.lower():
            header_imm += f" • {mq_clean}"
    for ln in textwrap.wrap(header_imm, width=54)[:2]:
        draw.text((bx0 + 30, y_cur), ln, font=f_col_f_hdr, fill=palette["accent"])
        y_cur += 34

    y_cur += 6
    clean_f = _normalizza_mq(col_f_text)
    clean_f = clean_f.replace("— Immobiliare Giancani", "").strip()
    max_bottom = by1 - 80
    for ln in textwrap.wrap(clean_f, width=58):
        if y_cur + 32 > max_bottom:
            break
        draw.text((bx0 + 30, y_cur), ln, font=f_col_f, fill=txt_col)
        y_cur += 32

    # Mandatory branding close
    draw.text((540, by1 - 40), "— Immobiliare Giancani", font=f_brand, fill=palette["accent"], anchor="mm")
    overlay.save(out_overlay_png, "PNG")

    if out_preview_png:
        combined = base.convert("RGBA")
        combined.alpha_composite(overlay)
        combined.convert("RGB").save(out_preview_png, "PNG")
