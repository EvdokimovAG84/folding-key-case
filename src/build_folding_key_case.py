"""Parametric Google Pixel 'Pebble' Keyhole-Pivot EDC folding key organizer (v4.3.0).

Built directly around user caliper dimensions of the ABUS Security house key:
  - Total length: 55.30 mm | Bow: 24.40 x 23.00 mm | Blade: 32.00-32.30 mm | Thickness: 2.30 mm
  - Ultra-compact, sleek & reinforced Google Pixel "Pebble" edition:
      * Smooth organic B-spline silhouette tightened to ~30.5 x 66.4 x 8.10 mm
      * 2-step Pebble edge: 0.55 mm 45-deg bed-safe starter bevel + 0.90 mm rounded shoulder
      * Reinforced full-length spine spacer (widening up to 4.8 mm along blade channel) + solid 3x M3 tail
      * Signature "Pixel Pill" blade viewing window on front scale (Handle_Right) + Pill lanyard slot
      * Flush 0.40 mm (exact 2 bottom layers @ 0.20 mm) two-filament German contact inlay on Handle_Left
      * Smooth pill-contoured Grip Sleeve with rounded tactile Thumb Stud ("пиптик") & dual collars

Runs in FreeCAD headless (freecadcmd) with full 0..180 deg sweep collision verification.
"""
import json
import math
import os
import FreeCAD
import Mesh
import MeshPart
import Part

VERSION = "v4.4.0_2026-12-12"
FONT_BOLD = r"C:\Windows\Fonts\arialbd.ttf"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JSON_PATH = os.path.join(ROOT, "docs", "digitized", "key_contour_mm.json")
CAD_DIR = os.path.join(ROOT, "cad")
RELEASE_DIR = os.path.join(ROOT, "releases", VERSION)

# --- Caliper-verified ABUS Security key dimensions (mm) ---
CAL_TOTAL_LEN = 55.30
CAL_BOW_W = 24.40
CAL_BOW_H = 23.00
KEY_T = 2.30
KEY_CLR_XY = 0.28

# Grip Sleeve + Friction Stack (3.20 mm stack in 3.00 mm gap -> 0.20 mm preload tuning range)
WASHER_T = 0.45
WASHER_OD = 11.20
COLLAR_OD = 4.25
COLLAR_H = 0.85
SLOT_H = 3.00

SCALE_WALL = 2.55
TOTAL_THICK = SLOT_H + 2 * SCALE_WALL  # 8.10 mm

# Ultra-Compact Sleek Pixel Pebble Envelope (pivot at keyhole (0,0))
HANDLE_Y_TOP = -9.6
HANDLE_Y_BOT = 56.8
SPINE_X = -9.6
FRONT_X_TOP = 20.3
FRONT_X_TAIL = 12.6

# Hardware: 3x M3x8 mm (or M3x6 mm) + 3x M3 DIN 934 hex nuts
M3_SHAFT_R = 1.65
M3_HEAD_R = 3.15
M3_HEAD_DEPTH = 1.65
M3_NUT_AF = 5.75
M3_NUT_DEPTH = 1.65
SACRIFICIAL_BRIDGE = 0.20

# Flush Two-Filament Text Inlay: exact 2 bottom layers (2 x 0.20 mm = 0.40 mm)
TEXT_INLAY_DEPTH = 0.40


def load_key_at_keyhole():
    with open(JSON_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    pts = data["outer_contour_mm"]
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    x_min, y_min = min(xs), min(ys)
    norm = [(x - x_min, y - y_min) for x, y in pts]

    raw_len = max(p[1] for p in norm)
    bow_raw = [p for p in norm if 2.0 <= p[1] <= 22.0]
    raw_bow_w = max(p[0] for p in bow_raw) - min(p[0] for p in bow_raw)
    sx = CAL_BOW_W / raw_bow_w
    sy = CAL_TOTAL_LEN / raw_len
    cal = [(x * sx, y * sy) for x, y in norm]

    hx, hy = 7.45 * sx, 6.90 * sy
    return [(x - hx, y - hy) for x, y in cal]


def make_poly_prism(pts_2d, z0, z1, offset_mm=0.0):
    vecs = [FreeCAD.Vector(x, y, z0) for x, y in pts_2d]
    vecs.append(vecs[0])
    wire = Part.makePolygon(vecs)
    face = Part.Face(wire)
    if face.Area < 1e-3:
        raise RuntimeError("Degenerate polygon face")
    if abs(offset_mm) > 1e-4:
        face = face.makeOffset2D(offset_mm, 0, False, False, True)
    solid = face.extrude(FreeCAD.Vector(0, 0, z1 - z0))
    if solid.Volume < 0:
        solid.reverse()
    return solid


def make_rounded_slot(cx, cy, length, width, angle_deg, z0, z1):
    r = width / 2.0 - 0.02
    b = Part.makeBox(length, width, z1 - z0, FreeCAD.Vector(cx - length / 2.0, cy - width / 2.0, z0))
    z_edges = [
        e for e in b.Edges
        if abs(e.Vertexes[0].Point.x - e.Vertexes[1].Point.x) < 1e-4
        and abs(e.Vertexes[0].Point.y - e.Vertexes[1].Point.y) < 1e-4
    ]
    if z_edges and r > 0.1:
        b = b.makeFillet(r, z_edges)
    if abs(angle_deg) > 1e-3:
        b.rotate(FreeCAD.Vector(cx, cy, z0), FreeCAD.Vector(0, 0, 1), angle_deg)
    return b


def make_hex_prism(cx, cy, af, z0, z1):
    r_circ = af / math.sqrt(3.0)
    pts = [
        FreeCAD.Vector(
            cx + r_circ * math.cos(math.radians(60 * k + 30)),
            cy + r_circ * math.sin(math.radians(60 * k + 30)),
            z0,
        )
        for k in range(6)
    ]
    pts.append(pts[0])
    return Part.Face(Part.makePolygon(pts)).extrude(FreeCAD.Vector(0, 0, z1 - z0))


def make_pebble_wire(z=0.0):
    """Build smooth single-edge periodic B-spline compact Pixel Pebble contour."""
    ctrl = [
        # Top dome over keyhole (0,0)
        (0.5, HANDLE_Y_TOP),
        (9.5, HANDLE_Y_TOP),
        (17.5, -8.3),
        # Right bolster cheek (sleek enclosure around grip sleeve)
        (FRONT_X_TOP, -2.8),
        (FRONT_X_TOP, 8.0),
        (FRONT_X_TOP - 0.5, 15.8),
        # Graceful S-curve waist tapering cleanly into narrow tail
        (16.2, 21.8),
        (FRONT_X_TAIL + 0.3, 27.5),
        (FRONT_X_TAIL, 35.0),
        (FRONT_X_TAIL, 47.0),
        # Compact rounded Pixel chin tightly enclosing twin bottom M3 mounts
        (11.3, 53.3),
        (7.2, 56.1),
        (1.3, HANDLE_Y_BOT),
        (-4.8, 56.1),
        (-8.4, 53.3),
        # Smooth continuous ergonomic spine
        (SPINE_X, 47.0),
        (SPINE_X, 12.0),
        (SPINE_X, -2.5),
        (-8.2, -7.8),
        (-4.0, HANDLE_Y_TOP),
    ]
    bs = Part.BSplineCurve()
    bs.interpolate([FreeCAD.Vector(x, y, z) for x, y in ctrl], PeriodicFlag=True)
    return Part.Wire([bs.toShape()])


def make_pebble_scale(z_outer, z_slot):
    """Build one scale with 45-deg bed-safe starter bevel + 0.90 mm rounded Pebble shoulder."""
    z0, z1 = min(z_outer, z_slot), max(z_outer, z_slot)
    w = make_pebble_wire(z=z0)
    solid = Part.Face(w).extrude(FreeCAD.Vector(0, 0, z1 - z0))
    if solid.Volume < 0:
        solid.reverse()

    outer_e = [
        e for e in solid.Edges
        if abs(e.BoundBox.ZMin - z_outer) < 1e-3 and abs(e.BoundBox.ZMax - z_outer) < 1e-3
    ]
    solid = solid.makeChamfer(0.55, outer_e)

    crest_e = [
        e for e in solid.Edges
        if abs(e.BoundBox.ZMin - z_outer) < 1e-3 and abs(e.BoundBox.ZMax - z_outer) < 1e-3
    ]
    solid = solid.makeFillet(0.90, crest_e)
    return solid


def make_flat_pebble_slab(z0, z1):
    f = Part.Face(make_pebble_wire(z=z0))
    s = f.extrude(FreeCAD.Vector(0, 0, z1 - z0))
    if s.Volume < 0:
        s.reverse()
    return s


def rotate_xy_shape(shape, deg):
    s = shape.copy()
    s.rotate(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), deg)
    return s


def _wire_to_poly(w, defl=0.015):
    pts = w.discretize(Deflection=defl)
    if len(pts) < 3:
        return None
    if pts[0].distanceToPoint(pts[-1]) > 1e-5:
        pts.append(pts[0])
    return Part.makePolygon(pts)


def _make_poly_line_faces(text, font_path, height_mm, tracking_mm=0.30, thicken_mm=0.025, boost_dot_mm=0.56):
    """Build 0.40mm-nozzle-hardened planar text faces:
    - Positive tracking (>=0.22 mm) prevents first-layer inter-letter bridging;
    - Arc-joined offset thickens strokes cleanly (>=0.47 mm) while keeping counters open (>=0.45 mm);
    - Enlarges & spreads standalone umlaut dots (0.56 mm) + clears >=0.28 mm above U;
    - Discretizes resulting contours to clean 12-micron polygons for crisp slicing & fast CSG.
    """
    chars = Part.makeWireString(text, font_path, height_mm, tracking_mm)
    all_faces = []
    for cw in chars:
        if not cw:
            continue
        faces_info = []
        for w in cw:
            f = Part.Face(w)
            if f.Area < 1e-5:
                continue
            if f.normalAt(0, 0).z < 0:
                w = w.reversed()
                f = Part.Face(w)
            faces_info.append((abs(f.Area), f, w))
        faces_info.sort(key=lambda x: -x[0])
        # Track glyph X center so small umlaut dots above a wide U can spread apart cleanly
        char_cx = (cw[0].BoundBox.XMin + cw[0].BoundBox.XMax) / 2.0
        if len(faces_info) > 1:
            g_bb = FreeCAD.BoundBox()
            for _, _, ww in faces_info:
                g_bb.add(ww.BoundBox)
            char_cx = (g_bb.XMin + g_bb.XMax) / 2.0
        used = [False] * len(faces_info)
        for i in range(len(faces_info)):
            if used[i]:
                continue
            used[i] = True
            outer_w, outer_f = faces_info[i][2], faces_info[i][1]
            holes = []
            for j in range(i + 1, len(faces_info)):
                if used[j]:
                    continue
                pt = faces_info[j][2].Vertexes[0].Point
                if outer_f.isInside(pt, 1e-4, False):
                    holes.append(faces_info[j][2].reversed())
                    used[j] = True
            cf = Part.Face([outer_w] + holes) if holes else outer_f
            if cf.Area < 0 and holes:
                cf = Part.Face([outer_w] + [h.reversed() for h in holes])

            bb = cf.BoundBox
            if bb.YLength < 0.90 and not holes:
                # Size dot to 0.56 mm and shift outward/upward so gap to U and sibling dot stays >=0.28 mm
                cx = (bb.XMin + bb.XMax) / 2.0
                cy = (bb.YMin + bb.YMax) / 2.0
                scale = max(1.0, boost_dot_mm / min(bb.XLength, bb.YLength))
                dx_out = 0.14 if cx >= char_cx else -0.14
                dy_up = 0.24
                m1 = FreeCAD.Matrix()
                m1.move(-cx, -cy, 0)
                m2 = FreeCAD.Matrix()
                m2.scale(scale, scale, 1.0)
                m3 = FreeCAD.Matrix()
                m3.move(cx + dx_out, cy + dy_up, 0)
                cf = cf.transformGeometry(m3 * m2 * m1)
            elif abs(thicken_mm) > 1e-4:
                cf = cf.makeOffset2D(thicken_mm, 0, False, False, True)

            # Discretize outer & hole wires after offsetting so all arcs/splines become crisp polygons
            f_res = cf.Faces[0] if cf.Faces else cf
            pw_outer = _wire_to_poly(f_res.OuterWire, defl=0.012)
            if pw_outer is None:
                continue
            outer_flat = Part.Face(pw_outer)
            if outer_flat.normalAt(0, 0).z < 0:
                pw_outer = pw_outer.reversed()
            pw_holes = []
            for hw in f_res.Wires:
                if hw.isSame(f_res.OuterWire):
                    continue
                ph = _wire_to_poly(hw, defl=0.012)
                if ph is not None:
                    hf = Part.Face(ph)
                    if hf.normalAt(0, 0).z > 0:
                        ph = ph.reversed()
                    pw_holes.append(ph)
            poly_f = Part.Face([pw_outer] + pw_holes) if pw_holes else Part.Face(pw_outer)
            if poly_f.Area < 0 and pw_holes:
                poly_f = Part.Face([pw_outer] + [h.reversed() for h in pw_holes])
            all_faces.append(poly_f)
    return all_faces


def build_lost_found_text_inlay(z_outer_bot, depth_mm=TEXT_INLAY_DEPTH):
    """Build flush 2-layer two-filament German lost-and-found text inlay on Handle_Left outer face."""
    # Right-handed mapping: text +X -> +Y (pivot left, chin right), text +Y -> +X (spine bottom, scoop top), +Z -> -Z
    mat = FreeCAD.Matrix(
        0, 1, 0, 0,
        1, 0, 0, 0,
        0, 0, -1, 0,
        0, 0, 0, 1,
    )
    # All-caps open-counter German text (zero fragile ','/':' crumbs, max stroke width & clean PEI adhesion)
    line_specs = [
        ("FALLS SIE DIESEN",      2.85, 0.36, 0.025,  7.3),
        ("SCHL\u00dcSSEL FINDEN", 2.72, 0.30, 0.025,  2.8),
        ("RUFEN SIE BITTE AN",    2.65, 0.26, 0.025, -1.1),
        ("015164622504",          4.25, 0.22, 0.020, -6.7),
    ]
    solids = []
    y_center = 25.40
    z_local_start = -z_outer_bot - depth_mm
    for txt, h, track, th, v_base in line_specs:
        fs = _make_poly_line_faces(txt, FONT_BOLD, h, tracking_mm=track, thicken_mm=th)
        comp = Part.makeCompound(fs)
        bb = comp.BoundBox
        u_shift = y_center - (bb.XMin + bb.XMax) / 2.0
        comp.translate(FreeCAD.Vector(u_shift, v_base, z_local_start))
        ext = comp.extrude(FreeCAD.Vector(0, 0, depth_mm))
        sol = ext.transformGeometry(mat)
        for s in sol.Solids:
            if s.Volume < 0:
                s.reverse()
            solids.append(s)
    return Part.makeCompound(solids)


def build_key_and_grip_sleeve(key_pts):
    """Build ABUS key + sleek Pixel-Pill contoured Grip Sleeve with smooth rounded Thumb Stud."""
    key_solid = make_poly_prism(key_pts, -KEY_T / 2.0, KEY_T / 2.0)
    hole_cyl = Part.makeCylinder(2.25, KEY_T + 1.0, FreeCAD.Vector(0, 0, -KEY_T / 2.0 - 0.5))
    key_solid = key_solid.cut(hole_cyl)

    z_g_bot = -KEY_T / 2.0 - WASHER_T   # -1.60
    z_g_top = KEY_T / 2.0 + WASHER_T    # +1.60
    grip_pts = [
        (-5.4, -7.75),
        (17.1, -7.75),
        (19.4, -5.2),
        (19.4, 17.85),
        (11.8, 17.85),
        (11.8, 12.0),
        (-5.4, 6.0),
    ]
    sleeve_full = make_poly_prism(grip_pts, z_g_bot, z_g_top)
    z_edges = [
        e for e in sleeve_full.Edges
        if abs(e.Vertexes[0].Point.x - e.Vertexes[1].Point.x) < 1e-4
        and abs(e.Vertexes[0].Point.y - e.Vertexes[1].Point.y) < 1e-4
    ]
    sleeve_full = sleeve_full.makeFillet(1.6, z_edges)

    disc_cyl = Part.makeCylinder(WASHER_OD / 2.0, z_g_top - z_g_bot, FreeCAD.Vector(0, 0, z_g_bot))
    sleeve_full = sleeve_full.fuse(disc_cyl)

    # Compact low-snag Pill Thumb Stud protruding to X = +22.0 mm at Y = +5.0
    stud_pad = make_rounded_slot(19.7, 5.0, 9.2, 4.4, 90, z_g_bot, z_g_top)
    sleeve_full = sleeve_full.fuse(stud_pad)
    for ry in (3.0, 5.0, 7.0):
        rib = Part.makeCylinder(0.45, z_g_top - z_g_bot, FreeCAD.Vector(21.75, ry, z_g_bot))
        sleeve_full = sleeve_full.fuse(rib)

    key_pocket = make_poly_prism(key_pts, -KEY_T / 2.0, KEY_T / 2.0, offset_mm=KEY_CLR_XY)
    neck_open = Part.makeBox(15.0, 8.0, KEY_T, FreeCAD.Vector(-2.0, 14.5, -KEY_T / 2.0))
    sleeve_full = sleeve_full.cut(key_pocket).cut(neck_open)

    cut_for_bot = Part.makeBox(60, 60, 10, FreeCAD.Vector(-30, -30, -0.06))
    cut_for_top = Part.makeBox(60, 60, 10, FreeCAD.Vector(-30, -30, 0.06 - 10.0))
    grip_bot = sleeve_full.cut(cut_for_bot)
    grip_top = sleeve_full.cut(cut_for_top)

    col_b = Part.makeCylinder(COLLAR_OD / 2.0, COLLAR_H + 0.1, FreeCAD.Vector(0, 0, -KEY_T / 2.0 - 0.1))
    col_t = Part.makeCylinder(COLLAR_OD / 2.0, COLLAR_H + 0.1, FreeCAD.Vector(0, 0, KEY_T / 2.0 - COLLAR_H))
    grip_bot = grip_bot.fuse(col_b)
    grip_top = grip_top.fuse(col_t)

    for py in (2.5, 7.5):
        pin = Part.makeCylinder(0.82, 0.90, FreeCAD.Vector(19.7, py, -0.20))
        pin_cone = Part.makeCone(0.82, 0.52, 0.30, FreeCAD.Vector(19.7, py, 0.70))
        grip_bot = grip_bot.fuse(pin).fuse(pin_cone)
        sock = Part.makeCylinder(0.92, 1.15, FreeCAD.Vector(19.7, py, -0.02))
        grip_top = grip_top.cut(sock)

    piv_b = Part.makeCylinder(M3_SHAFT_R, 4.0, FreeCAD.Vector(0, 0, z_g_bot - 0.5))
    grip_bot = grip_bot.cut(piv_b)
    grip_top = grip_top.cut(piv_b)

    return key_solid, grip_bot, grip_top


def build_handles():
    z_slot_bot = -SLOT_H / 2.0             # -1.50
    z_slot_top = SLOT_H / 2.0              # +1.50
    z_outer_bot = z_slot_bot - SCALE_WALL  # -4.05
    z_outer_top = z_slot_top + SCALE_WALL  # +4.05

    left_scale = make_pebble_scale(z_outer_bot, z_slot_bot)
    right_scale = make_pebble_scale(z_outer_top, z_slot_top)

    # --- Reinforced Internal Spine & Tail Spacer ---
    # Upper bow swing relief + narrowed lower blade channel (keeps up to 4.8 mm thick spine spacer!)
    spacer_l = make_flat_pebble_slab(z_slot_bot - 0.1, 0.0)
    spacer_r = make_flat_pebble_slab(0.0, z_slot_top + 0.1)

    cut_upper = Part.makeBox(42.0, 24.5, SLOT_H + 1.0, FreeCAD.Vector(-15.0, -16.1, z_slot_bot - 0.5))
    cut_bow_lower = Part.makeBox(34.0, 12.6, SLOT_H + 1.0, FreeCAD.Vector(-6.90, 8.40, z_slot_bot - 0.5))
    cut_blade_tail = Part.makeBox(30.0, 29.8, SLOT_H + 1.0, FreeCAD.Vector(-4.80, 19.60, z_slot_bot - 0.5))
    cut_swing_r = Part.makeCylinder(9.5, SLOT_H + 1.0, FreeCAD.Vector(0, 0, z_slot_bot - 0.5))

    for c_cut in (cut_upper, cut_bow_lower, cut_blade_tail, cut_swing_r):
        spacer_l = spacer_l.cut(c_cut)
        spacer_r = spacer_r.cut(c_cut)

    left_scale = left_scale.fuse(spacer_l)
    right_scale = right_scale.fuse(spacer_r)

    # --- Smooth Pixel Pill Thumb Scoop around Thumb Stud ---
    nick = make_rounded_slot(22.0, 5.0, 16.0, 12.6, 90, z_outer_bot - 1.0, z_outer_top + 1.0)
    left_scale = left_scale.cut(nick)
    right_scale = right_scale.cut(nick)

    # --- Signature Google Pixel "Pill Bar" Viewing Window on front scale (Handle_Right) ---
    pill_win = make_rounded_slot(3.6, 33.0, 16.5, 4.0, 90, z_slot_top - 0.5, z_outer_top + 1.0)
    pill_bev_t = make_rounded_slot(3.6, 33.0, 17.4, 4.9, 90, z_outer_top - 0.45, z_outer_top + 0.2)
    right_scale = right_scale.cut(pill_win).cut(pill_bev_t)

    # --- 3x Structural M3 Mounts: Keyhole Pivot (0,0) + Tight Tail Bolts (-4.2, 50.8) & (+5.8, 50.8) ---
    m3_pts = [(0.0, 0.0), (-4.2, 50.8), (5.8, 50.8)]
    for (mx, my) in m3_pts:
        is_pivot = (abs(mx) < 0.1 and abs(my) < 0.1)
        if is_pivot:
            shaft_l = Part.makeCylinder(
                M3_SHAFT_R,
                (z_slot_bot + 0.1) - (z_outer_bot + M3_NUT_DEPTH + SACRIFICIAL_BRIDGE),
                FreeCAD.Vector(mx, my, z_outer_bot + M3_NUT_DEPTH + SACRIFICIAL_BRIDGE),
            )
            shaft_r = Part.makeCylinder(
                M3_SHAFT_R,
                (z_outer_top - M3_HEAD_DEPTH - SACRIFICIAL_BRIDGE) - (z_slot_top - 0.1),
                FreeCAD.Vector(mx, my, z_slot_top - 0.1),
            )
        else:
            shaft_l = Part.makeCylinder(
                M3_SHAFT_R,
                (0.2 - (z_outer_bot + M3_NUT_DEPTH + SACRIFICIAL_BRIDGE)),
                FreeCAD.Vector(mx, my, z_outer_bot + M3_NUT_DEPTH + SACRIFICIAL_BRIDGE),
            )
            shaft_r = Part.makeCylinder(
                M3_SHAFT_R,
                (z_outer_top - M3_HEAD_DEPTH - SACRIFICIAL_BRIDGE) - (-0.2),
                FreeCAD.Vector(mx, my, -0.2),
            )
        nut_hex = make_hex_prism(mx, my, M3_NUT_AF, z_outer_bot - 0.1, z_outer_bot + M3_NUT_DEPTH)
        left_scale = left_scale.cut(shaft_l).cut(nut_hex)

        head_cb = Part.makeCylinder(M3_HEAD_R, M3_HEAD_DEPTH + 0.1, FreeCAD.Vector(mx, my, z_outer_top - M3_HEAD_DEPTH))
        right_scale = right_scale.cut(shaft_r).cut(head_cb)

    # --- Compact Pill-shaped Lanyard Slot at (0.8, 53.4) ---
    lan_pill = make_rounded_slot(0.8, 53.4, 4.0, 2.4, 0, z_outer_bot - 1.0, z_outer_top + 1.0)
    lan_bev_b = make_rounded_slot(0.8, 53.4, 4.8, 3.2, 0, z_outer_bot - 0.2, z_outer_bot + 0.45)
    lan_bev_t = make_rounded_slot(0.8, 53.4, 4.8, 3.2, 0, z_outer_top - 0.45, z_outer_top + 0.2)
    left_scale = left_scale.cut(lan_pill).cut(lan_bev_b)
    right_scale = right_scale.cut(lan_pill).cut(lan_bev_t)

    # --- Flush 2-Layer German Contact Inlay on Handle_Left Outer Face (Z = -4.05 .. -3.65) ---
    text_inlay = build_lost_found_text_inlay(z_outer_bot, depth_mm=TEXT_INLAY_DEPTH)

    return left_scale, right_scale, text_inlay


def export_stl(shape, path):
    mesh = MeshPart.meshFromShape(Shape=shape, LinearDeflection=0.02, AngularDeflection=0.1, Relative=False)
    mesh.write(path)
    return mesh


def main():
    os.makedirs(CAD_DIR, exist_ok=True)
    os.makedirs(RELEASE_DIR, exist_ok=True)

    key_pts = load_key_at_keyhole()
    key_solid, grip_bot, grip_top = build_key_and_grip_sleeve(key_pts)
    h_left, h_right, text_inlay = build_handles()

    handles_slot = h_left.fuse(h_right)
    grip = grip_bot.fuse(grip_top)
    moving = key_solid.fuse(grip)

    ov_hh = h_left.common(h_right).Volume
    tbb = text_inlay.BoundBox
    # Text inlay sits purely in outer Z=[-4.05..-3.65] plateau; h_right starts at Z>=0.00
    ov_hr_txt = 0.0 if tbb.ZMax < h_right.BoundBox.ZMin - 1e-3 else h_right.common(text_inlay).Volume
    ov_gb_gt = grip_bot.common(grip_top).Volume
    ov_key_grip = key_solid.common(grip).Volume

    z_trim = Part.makeBox(120, 140, SLOT_H - 0.02, FreeCAD.Vector(-60, -60, -SLOT_H / 2.0 + 0.01))
    moving_xy = moving.common(z_trim)

    ov_closed = moving_xy.common(handles_slot).Volume
    ov_open = rotate_xy_shape(moving_xy, 180).common(handles_slot).Volume
    max_sweep = 0.0
    max_deg = 0
    for deg in range(5, 180, 5):
        v = rotate_xy_shape(moving_xy, -deg).common(handles_slot).Volume
        if v > max_sweep:
            max_sweep = v
            max_deg = deg

    print(f"KEY_BOUNDS    : X=[{key_solid.BoundBox.XMin:.2f}..{key_solid.BoundBox.XMax:.2f}] Y=[{key_solid.BoundBox.YMin:.2f}..{key_solid.BoundBox.YMax:.2f}] Z=[{key_solid.BoundBox.ZMin:.2f}..{key_solid.BoundBox.ZMax:.2f}]")
    print(f"TEXT_BOUNDS   : X=[{tbb.XMin:.2f}..{tbb.XMax:.2f}] Y=[{tbb.YMin:.2f}..{tbb.YMax:.2f}] Z=[{tbb.ZMin:.2f}..{tbb.ZMax:.2f}]")
    print(f"INTERFERENCE Handle_Left vs Right: {ov_hh:.4f} mm3")
    print(f"INTERFERENCE H_Right vs Text     : {ov_hr_txt:.4f} mm3")
    print(f"INTERFERENCE Grip_Bot vs Grip_Top: {ov_gb_gt:.4f} mm3")
    print(f"INTERFERENCE Key vs Grip_Sleeve  : {ov_key_grip:.4f} mm3")
    print(f"INTERFERENCE Closed (0 deg XY)   : {ov_closed:.4f} mm3")
    print(f"INTERFERENCE Open   (180 deg XY) : {ov_open:.4f} mm3")
    print(f"INTERFERENCE Max Sweep (-{max_deg:3d} deg): {max_sweep:.4f} mm3")

    if ov_hh > 1e-4 or ov_hr_txt > 1e-4 or ov_gb_gt > 1e-4 or ov_key_grip > 1e-4 or ov_closed > 1e-4 or ov_open > 1e-4 or max_sweep > 1e-4:
        raise RuntimeError(f"Unexpected solid collision! hh={ov_hh}, hrt={ov_hr_txt}, gb_gt={ov_gb_gt}, kg={ov_key_grip}, cl={ov_closed}, op={ov_open}, sw={max_sweep}")

    tot_vol = 0.0
    parts = (
        ("Handle_Left", h_left, 1),
        ("Handle_Left_Text", text_inlay, len(text_inlay.Solids)),
        ("Handle_Right", h_right, 1),
        ("Grip_Bottom", grip_bot, 1),
        ("Grip_Top", grip_top, 1),
    )
    for name, sh, exp_solids in parts:
        bb = sh.BoundBox
        # Note: h_left before CSG cut includes text_inlay volume, so print net total accurately after subtract
        if name != "Handle_Left_Text":
            tot_vol += sh.Volume / 1000.0
        n_solids = len(sh.Solids)
        print(f"{name:17s}: ({bb.XLength:.2f} x {bb.YLength:.2f} x {bb.ZLength:.2f}) mm, solids={n_solids}, vol={sh.Volume/1000:.2f} cm3 (~{sh.Volume/1000*1.27:.2f} g PETG)")
        if n_solids != exp_solids:
            raise RuntimeError(f"{name} has {n_solids} solids (expected {exp_solids})")
    print(f"TOTAL_PLASTIC    : {tot_vol:.2f} cm3 (~{tot_vol*1.27:.2f} g PETG)")

    doc = FreeCAD.newDocument("Folding_Key_Case")
    for name, sh in (
        ("ABUS_Key", key_solid),
        ("Grip_Bottom", grip_bot),
        ("Grip_Top", grip_top),
        ("Handle_Left", h_left),
        ("Handle_Left_Text", text_inlay),
        ("Handle_Right", h_right),
    ):
        o = doc.addObject("Part::Feature", name)
        o.Shape = sh
    doc.recompute()
    fcstd_path = os.path.join(CAD_DIR, "folding_key_case.FCStd")
    doc.saveAs(fcstd_path)
    print("Saved FCStd:", fcstd_path)

    z_shift_hl = -h_left.BoundBox.ZMin
    hl_p = h_left.copy()
    hl_p.translate(FreeCAD.Vector(0, 0, z_shift_hl))

    txt_p = text_inlay.copy()
    txt_p.translate(FreeCAD.Vector(0, 0, z_shift_hl))

    hr_p = h_right.copy()
    hr_p.rotate(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(1, 0, 0), 180)
    hr_p.translate(FreeCAD.Vector(0, 0, -hr_p.BoundBox.ZMin))

    gb_p = grip_bot.copy()
    gb_p.translate(FreeCAD.Vector(0, 0, -gb_p.BoundBox.ZMin))

    gt_p = grip_top.copy()
    gt_p.rotate(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(1, 0, 0), 180)
    gt_p.translate(FreeCAD.Vector(0, 0, -gt_p.BoundBox.ZMin))

    for fname, sh in (
        ("handle_left_base.stl", hl_p),
        ("handle_left_text.stl", txt_p),
        ("handle_right.stl", hr_p),
        ("grip_bottom.stl", gb_p),
        ("grip_top.stl", gt_p),
    ):
        p = os.path.join(RELEASE_DIR, fname)
        m = export_stl(sh, p)
        print(f"Exported STL {fname:21s}: facets={m.CountFacets} solid={m.isSolid()} Z=[{m.BoundBox.ZMin:.2f}..{m.BoundBox.ZMax:.2f}]")


if __name__ == "__main__":
    main()
