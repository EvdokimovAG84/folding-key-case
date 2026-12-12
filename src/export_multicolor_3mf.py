"""Build watertight multi-part / two-filament 3MF packages for v4.3.0.

Subtracts `handle_left_text.stl` from `handle_left_base.stl` via Manifold CSG so
`handle_left_body.stl` and `handle_left_text.stl` form exact zero-overlap
complements flush at Z = 0.00..0.40 mm (exact 2 bottom layers @ 0.20 mm), then
packages spec-compliant `.3mf` assemblies with `<basematerials>` and
`<components>` so Bambu Studio / OrcaSlicer / PrusaSlicer keep all text letters
grouped with `Handle_Left` for one-click two-filament assignment.
"""
import os
import zipfile
import numpy as np
import trimesh
from lxml import etree

VERSION = "v4.3.0_2026-12-12"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RDIR = os.path.join(ROOT, "releases", VERSION)

NS_CORE = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
NSMAP = {None: NS_CORE}


def manifold_cut(base_mesh: trimesh.Trimesh, cutter_mesh: trimesh.Trimesh) -> trimesh.Trimesh:
    """Subtract text cutter extruded slightly below Z=0 for zero coplanar Z-fighting."""
    ext_cutter = cutter_mesh.copy()
    # Stretch bottom vertices at Z <= 0.05 down by 0.10 mm to avoid coplanar face tangency on bed Z=0
    verts = ext_cutter.vertices.copy()
    verts[verts[:, 2] < 0.05, 2] -= 0.10
    ext_cutter.vertices = verts
    ext_cutter.fix_normals()
    out = trimesh.boolean.difference([base_mesh, ext_cutter], engine="manifold", check_volume=True)
    return out


def _add_mesh_object(resources, obj_id: int, name: str, mesh: trimesh.Trimesh, pid: int = 1, pindex: int = 0):
    obj = etree.SubElement(
        resources,
        f"{{{NS_CORE}}}object",
        id=str(obj_id),
        name=name,
        type="model",
        pid=str(pid),
        pindex=str(pindex),
    )
    m_el = etree.SubElement(obj, f"{{{NS_CORE}}}mesh")
    v_el = etree.SubElement(m_el, f"{{{NS_CORE}}}vertices")
    for x, y, z in mesh.vertices:
        etree.SubElement(v_el, f"{{{NS_CORE}}}vertex", x=f"{x:.6f}", y=f"{y:.6f}", z=f"{z:.6f}")
    t_el = etree.SubElement(m_el, f"{{{NS_CORE}}}triangles")
    for v1, v2, v3 in mesh.faces:
        etree.SubElement(t_el, f"{{{NS_CORE}}}triangle", v1=str(int(v1)), v2=str(int(v2)), v3=str(int(v3)))
    return obj


def write_3mf(out_path: str, items: list[dict]):
    """Write a clean multi-object / multi-material 3MF archive.

    Each item in `items`:
      - {"name": str, "parts": [(sub_name, trimesh.Trimesh, pindex), ...], "tx": (dx, dy, dz)}
    """
    root = etree.Element(f"{{{NS_CORE}}}model", unit="millimeter", nsmap=NSMAP)
    root.set("{http://www.w3.org/XML/1998/namespace}lang", "en-US")
    resources = etree.SubElement(root, f"{{{NS_CORE}}}resources")

    # Base materials palette: 0=Dark Slate (Filament 1), 1=White (Filament 2), 2=Pixel Coral (Optional accent)
    bm = etree.SubElement(resources, f"{{{NS_CORE}}}basematerials", id="1")
    etree.SubElement(bm, f"{{{NS_CORE}}}base", name="Handle_Slate", displaycolor="#47575CFF")
    etree.SubElement(bm, f"{{{NS_CORE}}}base", name="Inlay_White", displaycolor="#FFFFFFFF")
    etree.SubElement(bm, f"{{{NS_CORE}}}base", name="Sleeve_Coral", displaycolor="#E87052FF")

    build = etree.SubElement(root, f"{{{NS_CORE}}}build")
    next_id = 2

    for item in items:
        dx, dy, dz = item.get("tx", (0.0, 0.0, 0.0))
        parts = item["parts"]
        if len(parts) == 1:
            sub_name, mesh, pindex = parts[0]
            oid = next_id
            next_id += 1
            _add_mesh_object(resources, oid, sub_name, mesh, pid=1, pindex=pindex)
        else:
            child_ids = []
            for sub_name, mesh, pindex in parts:
                cid = next_id
                next_id += 1
                _add_mesh_object(resources, cid, sub_name, mesh, pid=1, pindex=pindex)
                child_ids.append(cid)
            oid = next_id
            next_id += 1
            parent_obj = etree.SubElement(resources, f"{{{NS_CORE}}}object", id=str(oid), name=item["name"], type="model")
            comps = etree.SubElement(parent_obj, f"{{{NS_CORE}}}components")
            for cid in child_ids:
                etree.SubElement(comps, f"{{{NS_CORE}}}component", objectid=str(cid))

        tx_str = f"1 0 0 0 1 0 0 0 1 {dx:.6f} {dy:.6f} {dz:.6f}"
        etree.SubElement(build, f"{{{NS_CORE}}}item", objectid=str(oid), transform=tx_str)

    model_xml = etree.tostring(root, xml_declaration=True, encoding="utf-8", pretty_print=False)
    content_types = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">\n'
        '  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>\n'
        '  <Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>\n'
        '</Types>\n'
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">\n'
        '  <Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>\n'
        '</Relationships>\n'
    )
    with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("3D/3dmodel.model", model_xml)


def main():
    base = trimesh.load(os.path.join(RDIR, "handle_left_base.stl"), force="mesh")
    text = trimesh.load(os.path.join(RDIR, "handle_left_text.stl"), force="mesh")
    hr = trimesh.load(os.path.join(RDIR, "handle_right.stl"), force="mesh")
    gb = trimesh.load(os.path.join(RDIR, "grip_bottom.stl"), force="mesh")
    gt = trimesh.load(os.path.join(RDIR, "grip_top.stl"), force="mesh")

    body = manifold_cut(base, text)
    body.export(os.path.join(RDIR, "handle_left_body.stl"))

    # Verify CSG subtraction accuracy and zero residual interference
    ov_mesh = trimesh.boolean.intersection([body, text], engine="manifold")
    ov_vol = ov_mesh.volume if (ov_mesh is not None and not ov_mesh.is_empty) else 0.0
    diff_vol = abs((base.volume - body.volume) - text.volume)
    print(f"CSG verify: body_wt={body.is_watertight}, text_wt={text.is_watertight}, overlap={ov_vol:.4f} mm3, inlay_delta={diff_vol:.4f} mm3")
    print(f"handle_left_body: vol={body.volume/1000:.2f} cm3 (~{body.volume/1000*1.27:.2f} g), bounds={body.bounds.round(2).tolist()}")
    print(f"handle_left_text: vol={text.volume/1000:.2f} cm3 (~{text.volume/1000*1.27:.2f} g), bounds={text.bounds.round(2).tolist()}")

    for nm, m in [("handle_right", hr), ("grip_bottom", gb), ("grip_top", gt)]:
        print(f"{nm:16s}: watertight={m.is_watertight}, vol={m.volume/1000:.2f} cm3 (~{m.volume/1000*1.27:.2f} g), bounds={m.bounds.round(2).tolist()}")

    # Clean up intermediate uncut STL
    base_stl = os.path.join(RDIR, "handle_left_base.stl")
    if os.path.exists(base_stl):
        os.remove(base_stl)

    # Export individual multi-color 3MF + individual part 3MFs
    write_3mf(
        os.path.join(RDIR, "handle_left_multicolor.3mf"),
        [{"name": "Handle_Left_TwoFilament", "parts": [("Handle_Left_Body", body, 0), ("Handle_Left_Text", text, 1)], "tx": (-body.bounds[0][0], -body.bounds[0][1], 0.0)}],
    )
    write_3mf(os.path.join(RDIR, "handle_right.3mf"), [{"name": "Handle_Right", "parts": [("Handle_Right", hr, 0)], "tx": (-hr.bounds[0][0], -hr.bounds[0][1], 0.0)}])
    write_3mf(os.path.join(RDIR, "grip_bottom.3mf"), [{"name": "Grip_Bottom", "parts": [("Grip_Bottom", gb, 2)], "tx": (-gb.bounds[0][0], -gb.bounds[0][1], 0.0)}])
    write_3mf(os.path.join(RDIR, "grip_top.3mf"), [{"name": "Grip_Top", "parts": [("Grip_Top", gt, 2)], "tx": (-gt.bounds[0][0], -gt.bounds[0][1], 0.0)}])

    # Export full print plate with cleanly spaced parts on Z = 0
    x = 0.0
    plate_items = []
    for name, parts, ref_mesh in [
        ("Handle_Left_TwoFilament", [("Handle_Left_Body", body, 0), ("Handle_Left_Text", text, 1)], body),
        ("Handle_Right", [("Handle_Right", hr, 0)], hr),
        ("Grip_Bottom", [("Grip_Bottom", gb, 2)], gb),
        ("Grip_Top", [("Grip_Top", gt, 2)], gt),
    ]:
        b = ref_mesh.bounds
        plate_items.append({"name": name, "parts": parts, "tx": (x - b[0][0], -b[0][1], -b[0][2])})
        x += (b[1][0] - b[0][0]) + 8.0

    plate_path = os.path.join(RDIR, "folding_key_case_print_plate.3mf")
    write_3mf(plate_path, plate_items)
    # Sanity-reload combined 3MF with trimesh to confirm spec compatibility
    loaded = trimesh.load(plate_path)
    print(f"Exported multi-filament 3MFs OK! Reloaded plate geometries: {list(loaded.geometry.keys())}")


if __name__ == "__main__":
    main()
