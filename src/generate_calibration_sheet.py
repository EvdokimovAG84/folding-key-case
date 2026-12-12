"""Generate a universal self-calibrating A4 photogrammetry sheet (PDF + PNG).

Version v2.1.0 — immune to printer scaling ("Fit to page"), non-square aspect ratio,
partial corner occlusion, and harsh shadows:
  1. 6 ArUco DICT_4X4_50 fiducial markers (M0..M5, 22.0 mm): any 4+ visible markers rectify perspective.
  2. Dedicated horizontal ISO/IEC 7810 ID-1 plastic card slot (85.60 x 53.98 mm) above the key zone:
     allows digitize_key.py to measure true print_scale_x and print_scale_y directly from any
     standard bank/discount/transit card even if the printer scaled A4 to 80-95%.
  3. Clean large white key placement zone (124 x 104 mm) below the card with 5 mm / 10 mm perimeter ticks.
"""
import os
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS_DIR = os.path.join(ROOT, "docs")

PAGE_W_MM = 210.0
PAGE_H_MM = 297.0
MARKER_MM = 22.0

# 6 ArUco fiducial markers (top-left coordinates in mm from top-left of A4)
MARKERS_TOP_MM = {
    0: (14.0, 14.0),     # Top-Left
    1: (174.0, 14.0),    # Top-Right
    2: (174.0, 261.0),   # Bottom-Right
    3: (14.0, 261.0),    # Bottom-Left
    4: (14.0, 137.5),    # Mid-Left
    5: (174.0, 137.5),   # Mid-Right
}

# ISO/IEC 7810 ID-1 standard card slot (85.60 x 53.98 mm), horizontally centered
CARD_W_MM = 85.60
CARD_H_MM = 53.98
CARD_X0_MM = (PAGE_W_MM - CARD_W_MM) / 2.0  # 62.20 mm
CARD_Y0_MM = 59.0                           # 59.00 .. 112.98 mm (ample white margin above & below)

# Clean white key zone (124 x 104 mm), centered below the card
KEY_X0_MM = 43.0
KEY_X1_MM = 167.0
KEY_Y0_MM = 132.0
KEY_Y1_MM = 236.0


def register_fonts():
    font_reg = r"C:\Windows\Fonts\arial.ttf"
    font_bold = r"C:\Windows\Fonts\arialbd.ttf"
    if os.path.exists(font_reg) and os.path.exists(font_bold):
        pdfmetrics.registerFont(TTFont("ArialCyr", font_reg))
        pdfmetrics.registerFont(TTFont("ArialCyrBold", font_bold))
        return "ArialCyr", "ArialCyrBold"
    return "Helvetica", "Helvetica-Bold"


def get_aruco_bits(marker_id: int) -> np.ndarray:
    aruco_dict = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
    return cv2.aruco.generateImageMarker(aruco_dict, marker_id, 6)


def draw_vector_aruco(c: canvas.Canvas, marker_id: int, x_mm: float, y_top_mm: float, size_mm: float):
    bits = get_aruco_bits(marker_id)
    n = bits.shape[0]
    cell = size_mm / n
    c.saveState()
    c.setStrokeColorRGB(0, 0, 0)
    c.setFillColorRGB(0, 0, 0)
    for r in range(n):
        for col in range(n):
            if bits[r, col] == 0:
                rx = (x_mm + col * cell) * mm
                ry_bot = (PAGE_H_MM - (y_top_mm + (r + 1) * cell)) * mm
                c.rect(rx, ry_bot, cell * mm + 0.15, cell * mm + 0.15, stroke=0, fill=1)
    c.restoreState()


def draw_scale_bar_h(c: canvas.Canvas, x0_mm: float, y_top_mm: float, total_mm: float, font_reg: str):
    seg_mm = 10.0
    h_mm = 2.8
    y_bot_pt = (PAGE_H_MM - (y_top_mm + h_mm)) * mm
    steps = int(round(total_mm / seg_mm))
    c.saveState()
    c.setLineWidth(0.5)
    c.setStrokeColorRGB(0.15, 0.15, 0.15)
    for i in range(steps):
        c.setFillColorRGB(0.1, 0.1, 0.1) if i % 2 == 0 else c.setFillColorRGB(1, 1, 1)
        c.rect((x0_mm + i * seg_mm) * mm, y_bot_pt, seg_mm * mm, h_mm * mm, stroke=1, fill=1)
    c.setFillColorRGB(0.20, 0.22, 0.28)
    c.setFont(font_reg, 7.5)
    c.drawCentredString((x0_mm + total_mm / 2.0) * mm, (PAGE_H_MM - (y_top_mm + h_mm + 3.5)) * mm, "Контрольная линейка 100 мм (при печати 100%)")
    c.restoreState()


def build_pdf(pdf_path: str):
    os.makedirs(os.path.dirname(pdf_path), exist_ok=True)
    font_reg, font_bold = register_fonts()
    c = canvas.Canvas(pdf_path, pagesize=A4)
    c.setTitle("Универсальный калибровочный лист A4 (ISO карта + ArUco v2.1)")

    # Outer registration frame
    c.saveState()
    c.setStrokeColorRGB(0.84, 0.87, 0.92)
    c.setLineWidth(0.5)
    c.rect(10 * mm, 10 * mm, 190 * mm, 277 * mm, stroke=1, fill=0)
    c.restoreState()

    # 6 ArUco markers
    for mid, (mx, my_top) in MARKERS_TOP_MM.items():
        draw_vector_aruco(c, mid, mx, my_top, MARKER_MM)
        c.saveState()
        c.setFont(font_reg, 6.5)
        c.setFillColorRGB(0.45, 0.45, 0.45)
        lbl_y = PAGE_H_MM - (my_top - 2.0 if my_top < 200 else my_top + MARKER_MM + 3.0)
        c.drawString(mx * mm, lbl_y * mm, f"M{mid}")
        c.restoreState()

    # Header (comfortably clear between M0 and M1)
    c.saveState()
    c.setFillColorRGB(0.10, 0.12, 0.18)
    c.setFont(font_bold, 10.5)
    c.drawCentredString(105 * mm, (PAGE_H_MM - 18.5) * mm, "КАЛИБРОВОЧНЫЙ ЛИСТ А4 (АВТО-МАСШТАБ)")
    c.setFont(font_reg, 8.0)
    c.setFillColorRGB(0.28, 0.32, 0.40)
    c.drawCentredString(105 * mm, (PAGE_H_MM - 24.0) * mm, "Положи ЛЮБУЮ банковскую/скидочную карту в блок 1 и ключ в белое окно 2")
    c.restoreState()

    draw_scale_bar_h(c, 55.0, 29.0, 100.0, font_reg)

    # --- Zone 1: Plastic Card Reference Slot (85.60 x 53.98 mm) ---
    c.saveState()
    c.setFont(font_bold, 8.5)
    c.setFillColorRGB(0.15, 0.30, 0.55)
    c.drawCentredString(105 * mm, (PAGE_H_MM - 47.5) * mm, "1. ЭТАЛОН РАЗМЕРА — ЛЮБАЯ ПЛАСТИКОВАЯ КАРТА (85.60 × 53.98 мм)")
    c.setStrokeColorRGB(0.45, 0.62, 0.85)
    c.setDash(4, 3)
    c.setLineWidth(0.9)
    c.roundRect(
        CARD_X0_MM * mm,
        (PAGE_H_MM - (CARD_Y0_MM + CARD_H_MM)) * mm,
        CARD_W_MM * mm,
        CARD_H_MM * mm,
        3.18 * mm,
        stroke=1,
        fill=0,
    )
    c.setDash()
    c.setFont(font_reg, 7.8)
    c.setFillColorRGB(0.55, 0.60, 0.68)
    c.drawCentredString(105 * mm, (PAGE_H_MM - (CARD_Y0_MM + CARD_H_MM / 2.0 - 2.0)) * mm, "Положи карту ровно внутрь рамки")
    c.drawCentredString(105 * mm, (PAGE_H_MM - (CARD_Y0_MM + CARD_H_MM / 2.0 + 3.5)) * mm, "(компенсирует любое сжатие принтера)")
    c.restoreState()

    # --- Zone 2: Key Placement Box (124 x 104 mm) with outer 5/10 mm ticks ---
    c.saveState()
    c.setFont(font_bold, 8.5)
    c.setFillColorRGB(0.15, 0.30, 0.55)
    c.drawCentredString(105 * mm, (PAGE_H_MM - (KEY_Y0_MM - 3.5)) * mm, "2. ЗОНА ПРЕДМЕТА / КЛЮЧА (чистое белое поле без теней)")
    c.setStrokeColorRGB(0.60, 0.72, 0.86)
    c.setDash(4, 3)
    c.setLineWidth(0.8)
    c.rect(KEY_X0_MM * mm, (PAGE_H_MM - KEY_Y1_MM) * mm, (KEY_X1_MM - KEY_X0_MM) * mm, (KEY_Y1_MM - KEY_Y0_MM) * mm, stroke=1, fill=0)

    # Outer perimeter ticks (5 mm minor, 10 mm major) pointing OUTWARD from key box
    c.setDash()
    c.setStrokeColorRGB(0.45, 0.50, 0.58)
    c.setLineWidth(0.4)
    for dx in range(0, int(KEY_X1_MM - KEY_X0_MM) + 1, 5):
        tlen = 2.5 if dx % 10 == 0 else 1.4
        px = (KEY_X0_MM + dx) * mm
        c.line(px, (PAGE_H_MM - KEY_Y1_MM) * mm, px, (PAGE_H_MM - KEY_Y1_MM - tlen) * mm)
    for dy in range(0, int(KEY_Y1_MM - KEY_Y0_MM) + 1, 5):
        tlen = 2.5 if dy % 10 == 0 else 1.4
        py = (PAGE_H_MM - (KEY_Y0_MM + dy)) * mm
        c.line(KEY_X0_MM * mm, py, (KEY_X0_MM - tlen) * mm, py)
        c.line(KEY_X1_MM * mm, py, (KEY_X1_MM + tlen) * mm, py)
    c.restoreState()

    # Instructions footer
    c.saveState()
    c.setFillColorRGB(0.22, 0.25, 0.32)
    c.setFont(font_bold, 8.2)
    c.drawCentredString(105 * mm, (PAGE_H_MM - 245.5) * mm, "КАК ПОЛУЧИТЬ ТОЧНОСТЬ 0.1 ММ ПРИ ЛЮБЫХ УСЛОВИЯХ:")
    c.setFont(font_reg, 7.8)
    c.drawCentredString(105 * mm, (PAGE_H_MM - 250.5) * mm, "1. Печатай КАК УДОБНО (масштаб 100% или любой другой — карта в пункте 1 сама откалибрует размер).")
    c.drawCentredString(105 * mm, (PAGE_H_MM - 255.0) * mm, "2. Снимай сверху с ~40–50 см (лучше с 2x зумом) при рассеянном свете без резкой боковой тени.")
    c.drawCentredString(105 * mm, (PAGE_H_MM - 259.5) * mm, "3. В кадре видны карта, ключ и минимум 4 чёрных квадрата M0..M5. Толщину укажи отдельно (или 2-е фото сбоку).")
    c.setFont(font_reg, 7.0)
    c.setFillColorRGB(0.50, 0.55, 0.62)
    c.drawCentredString(105 * mm, (PAGE_H_MM - 275.0) * mm, "folding-key-case calibration v2.1.0 | 6x ArUco (22 mm) + ISO ID-1 Card (85.60 x 53.98 mm) | A4 210x297 mm")
    c.restoreState()

    c.showPage()
    c.save()


def render_preview_png(png_path: str):
    dpi = 300
    px_per_mm = dpi / 25.4
    w_px = int(round(PAGE_W_MM * px_per_mm))
    h_px = int(round(PAGE_H_MM * px_per_mm))

    img = np.full((h_px, w_px, 3), 255, dtype=np.uint8)
    cv2.rectangle(img, (int(10 * px_per_mm), int(10 * px_per_mm)), (int(200 * px_per_mm), int(287 * px_per_mm)), (235, 225, 215), 2)

    for mid, (mx, my_top) in MARKERS_TOP_MM.items():
        bits = get_aruco_bits(mid)
        n = bits.shape[0]
        cell = MARKER_MM / n
        for r in range(n):
            for col in range(n):
                if bits[r, col] == 0:
                    x0 = int(round((mx + col * cell) * px_per_mm))
                    y0 = int(round((my_top + r * cell) * px_per_mm))
                    x1 = int(round((mx + (col + 1) * cell) * px_per_mm))
                    y1 = int(round((my_top + (r + 1) * cell) * px_per_mm))
                    img[y0:y1, x0:x1] = (0, 0, 0)

    # 100 mm bar
    for i in range(10):
        x0 = int(round((55 + i * 10) * px_per_mm))
        x1 = int(round((55 + (i + 1) * 10) * px_per_mm))
        y0, y1 = int(round(29.0 * px_per_mm)), int(round(31.8 * px_per_mm))
        cv2.rectangle(img, (x0, y0), (x1, y1), (25, 25, 25), -1 if i % 2 == 0 else 2)

    # Card & Key zones
    cv2.rectangle(
        img,
        (int(CARD_X0_MM * px_per_mm), int(CARD_Y0_MM * px_per_mm)),
        (int((CARD_X0_MM + CARD_W_MM) * px_per_mm), int((CARD_Y0_MM + CARD_H_MM) * px_per_mm)),
        (215, 160, 115),
        3,
    )
    cv2.rectangle(
        img,
        (int(KEY_X0_MM * px_per_mm), int(KEY_Y0_MM * px_per_mm)),
        (int(KEY_X1_MM * px_per_mm), int(KEY_Y1_MM * px_per_mm)),
        (220, 185, 155),
        3,
    )

    pil_img = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
    draw = ImageDraw.Draw(pil_img)
    f_bold = ImageFont.truetype(r"C:\Windows\Fonts\arialbd.ttf", int(10.5 * dpi / 72.0))
    f_sub = ImageFont.truetype(r"C:\Windows\Fonts\arialbd.ttf", int(8.5 * dpi / 72.0))
    f_reg = ImageFont.truetype(r"C:\Windows\Fonts\arial.ttf", int(8.0 * dpi / 72.0))
    f_small = ImageFont.truetype(r"C:\Windows\Fonts\arial.ttf", int(7.3 * dpi / 72.0))

    draw.text((105 * px_per_mm, 17.5 * px_per_mm), "КАЛИБРОВОЧНЫЙ ЛИСТ А4 (АВТО-МАСШТАБ)", fill=(25, 30, 45), font=f_bold, anchor="mm")
    draw.text((105 * px_per_mm, 23.5 * px_per_mm), "Положи ЛЮБУЮ банковскую/скидочную карту в блок 1 и ключ в белое окно 2", fill=(70, 80, 100), font=f_reg, anchor="mm")
    draw.text((105 * px_per_mm, 35.5 * px_per_mm), "Контрольная линейка 100 мм (при печати 100%)", fill=(50, 55, 70), font=f_small, anchor="mm")

    draw.text((105 * px_per_mm, 47.0 * px_per_mm), "1. ЭТАЛОН РАЗМЕРА — ЛЮБАЯ ПЛАСТИКОВАЯ КАРТА (85.60 × 53.98 мм)", fill=(38, 76, 140), font=f_sub, anchor="mm")
    draw.text((105 * px_per_mm, (CARD_Y0_MM + CARD_H_MM / 2.0 - 2.0) * px_per_mm), "Положи карту ровно внутрь рамки", fill=(140, 152, 172), font=f_reg, anchor="mm")
    draw.text((105 * px_per_mm, (CARD_Y0_MM + CARD_H_MM / 2.0 + 3.5) * px_per_mm), "(компенсирует любое сжатие принтера)", fill=(140, 152, 172), font=f_reg, anchor="mm")

    draw.text((105 * px_per_mm, (KEY_Y0_MM - 3.5) * px_per_mm), "2. ЗОНА ПРЕДМЕТА / КЛЮЧА (чистое белое поле без теней)", fill=(38, 76, 140), font=f_sub, anchor="mm")

    draw.text((105 * px_per_mm, 245 * px_per_mm), "КАК ПОЛУЧИТЬ ТОЧНОСТЬ 0.1 ММ ПРИ ЛЮБЫХ УСЛОВИЯХ:", fill=(55, 62, 80), font=f_sub, anchor="mm")
    draw.text((105 * px_per_mm, 250 * px_per_mm), "1. Печатай КАК УДОБНО — пластиковая карта в блоке 1 сама откалибрует реальный масштаб.", fill=(65, 70, 85), font=f_small, anchor="mm")
    draw.text((105 * px_per_mm, 254.5 * px_per_mm), "2. Снимай сверху с ~40–50 см (лучше 2x зум) при мягком свете, видны карта + ключ + 4+ квадрата.", fill=(65, 70, 85), font=f_small, anchor="mm")
    draw.text((105 * px_per_mm, 259 * px_per_mm), "3. Толщину ключа укажи отдельно в мм (или пришли 2-е фото сбоку).", fill=(65, 70, 85), font=f_small, anchor="mm")

    pil_img.save(png_path, dpi=(dpi, dpi))


if __name__ == "__main__":
    pdf_out = os.path.join(DOCS_DIR, "key_calibration_a4.pdf")
    png_out = os.path.join(DOCS_DIR, "key_calibration_a4.png")
    build_pdf(pdf_out)
    render_preview_png(png_out)
    print("GENERATED:", pdf_out, os.path.getsize(pdf_out))
    print("GENERATED:", png_out, os.path.getsize(png_out))
