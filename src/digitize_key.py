"""Rectify a smartphone photo of the universal A4 calibration sheet and extract exact 1:1 mm key contour.

Supports:
  - v2.1.0 universal sheet: 6 ArUco markers (M0..M5, any 4+ visible rectify perspective)
    + automatic ISO/IEC 7810 ID-1 card (85.60 x 53.98 mm) calibration compensating ANY printer scaling!
  - Legacy v0.1.0 sheet: 4 corner ArUco markers (M0..M3) when M4/M5 are absent and --sheet legacy (or fallback).
  - Anti-shadow LAB + edge-guided foreground segmentation so thick keys (2-3 mm) don't bloat due to side shadows.

Usage:
  uv run --with opencv-contrib-python-headless --with numpy python src/digitize_key.py <photo_path> [out_dir]
"""
import argparse
import json
import os
import sys
import cv2
import numpy as np

PAGE_W_MM = 210.0
PAGE_H_MM = 297.0
MARKER_MM = 22.0
PX_PER_MM = 10.0  # 0.10 mm/pixel rectified sheet resolution

# ISO/IEC 7810 ID-1 standard card dimensions (mm)
ISO_CARD_W_MM = 85.60
ISO_CARD_H_MM = 53.98

# v2.1.0 6-marker layout
MARKERS_V2_MM = {
    0: (14.0, 14.0),
    1: (174.0, 14.0),
    2: (174.0, 261.0),
    3: (14.0, 261.0),
    4: (14.0, 137.5),
    5: (174.0, 137.5),
}
CARD_ZONE_V2_MM = (42.0, 51.0, 168.0, 121.0)   # clean white margin avoiding headers
KEY_ZONE_V2_MM = (45.0, 134.0, 165.0, 234.0)   # inside dashed ticks

# Legacy v0.1.0 4-marker layout
MARKERS_V1_MM = {
    0: (16.0, 18.0),
    1: (172.0, 18.0),
    2: (172.0, 257.0),
    3: (16.0, 257.0),
}
KEY_ZONE_V1_MM = (46.0, 52.0, 164.0, 243.0)


def detect_iso_card_scale(rectified: np.ndarray, zone_mm: tuple) -> tuple[float, float, dict]:
    """Detect an ISO ID-1 plastic card (85.60 x 53.98 mm) inside the upper reference slot.

    Returns (scale_x, scale_y, card_debug_info). If no valid card is detected, returns (1.0, 1.0, {}).
    """
    x0 = int(zone_mm[0] * PX_PER_MM)
    y0 = int(zone_mm[1] * PX_PER_MM)
    x1 = int(zone_mm[2] * PX_PER_MM)
    y1 = int(zone_mm[3] * PX_PER_MM)
    roi = rectified[y0:y1, x0:x1]

    # Compute CIE LAB delta against clean white border margin of the ROI
    lab = cv2.cvtColor(roi, cv2.COLOR_BGR2LAB).astype(np.float32)
    border = np.concatenate([lab[:25, :, :].reshape(-1, 3), lab[-25:, :, :].reshape(-1, 3)], axis=0)
    bg_lab = np.percentile(border, 75, axis=0)
    delta_e = np.linalg.norm(lab - bg_lab, axis=2)

    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
    blur = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(blur, 30, 110)

    # Combine color delta (handles matte/colored cards) + tight edges (handles white cards) without bloating boundary
    fg = ((delta_e > 12.0).astype(np.uint8) * 255) | edges
    fg = cv2.morphologyEx(fg, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))

    cnts, _ = cv2.findContours(fg, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    best = None
    best_area = 0.0
    for c in cnts:
        area_mm2 = cv2.contourArea(c) / (PX_PER_MM * PX_PER_MM)
        if not (2400.0 <= area_mm2 <= 8500.0):
            continue
        rect = cv2.minAreaRect(c)
        rw_mm = rect[1][0] / PX_PER_MM
        rh_mm = rect[1][1] / PX_PER_MM
        if min(rw_mm, rh_mm) < 1.0:
            continue
        aspect = max(rw_mm, rh_mm) / min(rw_mm, rh_mm)
        extent = area_mm2 / (rw_mm * rh_mm)
        # Reject empty printed guide frames: check interior fill differs from bare paper
        mask_c = np.zeros(roi.shape[:2], dtype=np.uint8)
        cv2.drawContours(mask_c, [c], -1, 255, -1)
        mask_eroded = cv2.erode(mask_c, np.ones((21, 21), np.uint8))
        interior_n = int(np.count_nonzero(mask_eroded))
        if interior_n < 100:
            continue
        interior_delta = delta_e[mask_eroded > 0]
        interior_gray = gray[mask_eroded > 0]
        filled_frac = float(np.mean((interior_delta > 6.5) | (np.abs(interior_gray.astype(np.float32) - float(np.median(gray[:25, :]))) > 14.0)))
        # ISO ID-1 nominal aspect = 85.60 / 53.98 = 1.5858
        if 1.35 <= aspect <= 1.85 and extent >= 0.78 and filled_frac >= 0.35 and area_mm2 > best_area:
            best_area = area_mm2
            best = (c, rect, rw_mm, rh_mm)

    if best is None:
        return 1.0, 1.0, {"card_detected": False}

    c, rect, rw_mm, rh_mm = best
    angle = rect[2]
    # Determine horizontal vs vertical card dimensions on the page
    box = cv2.boxPoints(rect)
    # Bounding width/height aligned to page axes if card is near-horizontal
    dx_span = float(np.ptp(box[:, 0])) / PX_PER_MM
    dy_span = float(np.ptp(box[:, 1])) / PX_PER_MM

    long_mm = max(rw_mm, rh_mm)
    short_mm = min(rw_mm, rh_mm)
    # print_scale = true_physical_mm / measured_rectified_sheet_mm
    if abs(dx_span - long_mm) < 3.0 and abs(dy_span - short_mm) < 3.0:
        sx = ISO_CARD_W_MM / long_mm
        sy = ISO_CARD_H_MM / short_mm
    else:
        u = (ISO_CARD_W_MM + ISO_CARD_H_MM) / (long_mm + short_mm)
        sx, sy = u, u

    info = {
        "card_detected": True,
        "measured_card_mm": [round(long_mm, 2), round(short_mm, 2)],
        "print_scale_x": round(sx, 5),
        "print_scale_y": round(sy, 5),
        "printer_zoom_pct_x": round(100.0 / sx, 2),
        "printer_zoom_pct_y": round(100.0 / sy, 2),
        "box_pts_roi": box.tolist(),
    }
    return sx, sy, info


def segment_key_anti_shadow(roi: np.ndarray) -> tuple[np.ndarray, list]:
    """Segment metallic key cleanly while rejecting soft cast shadows on white paper."""
    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
    blur = cv2.GaussianBlur(gray, (5, 5), 0)

    # Paper brightness from 5 mm border frame inside the clean key zone
    pad = int(5 * PX_PER_MM)
    border_vals = np.concatenate([
        blur[:pad, :].ravel(),
        blur[-pad:, :].ravel(),
        blur[:, :pad].ravel(),
        blur[:, -pad:].ravel(),
    ])
    paper_luma = float(np.percentile(border_vals, 70))

    # Otsu dark foreground + Sobel sharpness clamp:
    # Real metallic key edges have sharp spatial gradients; cast shadow halos are smooth/low-grad.
    _, th_otsu = cv2.threshold(blur, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    th_otsu = cv2.morphologyEx(th_otsu, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))

    # Strong intensity drop against paper (> 28 luma drop OR strong Canny edge core)
    drop = np.clip(paper_luma - blur.astype(np.float32), 0, 255)
    gx = cv2.Sobel(blur, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(blur, cv2.CV_32F, 0, 1, ksize=3)
    grad = np.hypot(gx, gy)

    # Tight core mask excludes soft 1 mm shadow fringe while preserving thin key teeth
    edges = cv2.Canny(blur, 35, 110)
    strong_core = ((drop > 28.0) | (grad > 22.0)).astype(np.uint8) * 255
    mask = cv2.bitwise_and(th_otsu, cv2.dilate(strong_core | edges, np.ones((3, 3), np.uint8)))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))

    cnts, hier = cv2.findContours(mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    if not cnts:
        raise RuntimeError("No dark object contour detected inside key placement zone.")

    outer_idx = max(range(len(cnts)), key=lambda i: cv2.contourArea(cnts[i]) if hier[0][i][3] == -1 else 0)
    outer_cnt = cnts[outer_idx]
    holes = [cnts[i] for i in range(len(cnts)) if hier[0][i][3] == outer_idx and cv2.contourArea(cnts[i]) > 25]
    return outer_cnt, holes


def extract_key(photo_path: str, out_dir: str, sheet_mode: str = "auto"):
    os.makedirs(out_dir, exist_ok=True)
    img = cv2.imread(photo_path)
    if img is None:
        raise FileNotFoundError(f"Could not read image: {photo_path}")

    aruco_dict = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
    params = cv2.aruco.DetectorParameters()
    params.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    detector = cv2.aruco.ArucoDetector(aruco_dict, params)

    corners, ids, _ = detector.detectMarkers(img)
    if ids is None or len(ids) < 4:
        found = [] if ids is None else sorted(int(x) for x in ids.flatten())
        raise RuntimeError(f"Expected >= 4 ArUco markers, found {found}")

    id_set = {int(x) for x in ids.flatten()}
    if sheet_mode == "auto":
        use_v2 = (4 in id_set) or (5 in id_set)
    else:
        use_v2 = (sheet_mode == "v2")

    marker_map = MARKERS_V2_MM if use_v2 else MARKERS_V1_MM
    key_zone = KEY_ZONE_V2_MM if use_v2 else KEY_ZONE_V1_MM

    src_pts, dst_pts = [], []
    used_ids = set()
    for c_arr, mid_arr in zip(corners, ids.flatten()):
        mid = int(mid_arr)
        if mid not in marker_map:
            continue
        used_ids.add(mid)
        mx, my = marker_map[mid]
        dst_quad = np.array([
            [mx * PX_PER_MM, my * PX_PER_MM],
            [(mx + MARKER_MM) * PX_PER_MM, my * PX_PER_MM],
            [(mx + MARKER_MM) * PX_PER_MM, (my + MARKER_MM) * PX_PER_MM],
            [mx * PX_PER_MM, (my + MARKER_MM) * PX_PER_MM],
        ], dtype=np.float32)
        src_pts.extend(c_arr[0])
        dst_pts.extend(dst_quad)

    if len(used_ids) < 4:
        raise RuntimeError(f"Expected >= 4 valid sheet markers, found {sorted(used_ids)}")

    H, _ = cv2.findHomography(np.array(src_pts, dtype=np.float32), np.array(dst_pts, dtype=np.float32), cv2.RANSAC, 2.0)
    w_out = int(round(PAGE_W_MM * PX_PER_MM))
    h_out = int(round(PAGE_H_MM * PX_PER_MM))
    rectified = cv2.warpPerspective(img, H, (w_out, h_out), flags=cv2.INTER_CUBIC)
    cv2.imwrite(os.path.join(out_dir, "rectified_a4.png"), rectified)

    if use_v2:
        sx, sy, card_info = detect_iso_card_scale(rectified, CARD_ZONE_V2_MM)
    else:
        sx, sy, card_info = 1.0, 1.0, {"card_detected": False}

    # Apply true scale from physical card (or 1.0 if uncalibrated)
    x0, y0, x1, y1 = [int(v * PX_PER_MM) for v in key_zone]
    roi = rectified[y0:y1, x0:x1]
    outer_cnt, holes = segment_key_anti_shadow(roi)

    def scale_pts_mm(cnt):
        pts = cnt.reshape(-1, 2).astype(np.float64) / PX_PER_MM
        pts[:, 0] *= sx
        pts[:, 1] *= sy
        return pts

    scaled_pts = scale_pts_mm(outer_cnt).astype(np.float32)
    rect = cv2.minAreaRect(scaled_pts)
    box_w_mm = min(rect[1])
    box_l_mm = max(rect[1])

    overlay = roi.copy()
    cv2.drawContours(overlay, [outer_cnt], -1, (0, 220, 0), 2)
    for hc in holes:
        cv2.drawContours(overlay, [hc], -1, (0, 140, 255), 2)
    cal_lbl = f"CardScale=({sx:.3f},{sy:.3f})" if card_info.get("card_detected") else "NoCard(A4=100%)"
    cv2.putText(
        overlay,
        f"Key: {box_l_mm:.2f} x {box_w_mm:.2f} mm | {cal_lbl}",
        (18, 35),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.70,
        (220, 40, 40),
        2,
    )
    cv2.imwrite(os.path.join(out_dir, "key_overlay_debug.png"), overlay)

    def to_mm_list(cnt):
        return np.round(scale_pts_mm(cv2.approxPolyDP(cnt, 0.9, True)), 2).tolist()

    data = {
        "sheet_version": "v2.1.0" if use_v2 else "v0.1.0",
        "markers_detected": sorted(used_ids),
        "card_calibration": card_info,
        "px_per_mm": PX_PER_MM,
        "min_area_rect_length_mm": round(float(box_l_mm), 2),
        "min_area_rect_width_mm": round(float(box_w_mm), 2),
        "outer_contour_mm": to_mm_list(outer_cnt),
        "hole_contours_mm": [to_mm_list(h) for h in holes],
    }
    json_path = os.path.join(out_dir, "key_contour_mm.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"EXTRACTED ({data['sheet_version']}): {box_l_mm:.2f} x {box_w_mm:.2f} mm | {cal_lbl} | holes={len(holes)} -> {json_path}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Extract calibrated 1:1 mm key contour from A4 sheet photo.")
    ap.add_argument("photo_path")
    ap.add_argument("out_dir", nargs="?", default=None)
    ap.add_argument("--sheet", choices=["auto", "v1", "v2"], default="auto")
    args = ap.parse_args()
    out = args.out_dir or os.path.join(os.path.dirname(args.photo_path), "digitized")
    extract_key(args.photo_path, out, sheet_mode=args.sheet)
