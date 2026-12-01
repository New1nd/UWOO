"""Export both public facade OBJ8 collections from UWOO-public-facade.blend.

Blender 3.6+ background: blender -b UWOO-public-facade.blend -P export-public-facade.py -- OUTPUT_PACKAGE
"""
from pathlib import Path
import math
import sys
import bpy

def to_obj(v):
    return (v.x, v.z, -v.y)

def export_group(group, destination):
    destination.parent.mkdir(exist_ok=True, parents=True)
    records, indices, blocks = [], [], []
    keys = {}
    graph = bpy.context.evaluated_depsgraph_get()
    for obj in sorted((o for o in group.objects if o.type == "MESH"), key=lambda o: (bool(o.get("draped")), o["blend"], o.name)):
        evaluated = obj.evaluated_get(graph)
        mesh = evaluated.to_mesh()
        mesh.calc_loop_triangles()
        if hasattr(mesh, "calc_normals_split"):
            mesh.calc_normals_split()
        transform = evaluated.matrix_world
        if transform.to_3x3().determinant() <= 0:
            raise ValueError(f"{obj.name}: apply negative scale before exporting")
        normal_matrix = transform.to_3x3().inverted().transposed()
        uv = mesh.uv_layers.active.data
        start = len(indices)
        for tri in mesh.loop_triangles:
            for loop_index in reversed(tri.loops):
                loop = mesh.loops[loop_index]
                co = transform @ mesh.vertices[loop.vertex_index].co
                normal = (normal_matrix @ loop.normal).normalized()
                values = (*to_obj(co), *to_obj(normal), *uv[loop_index].uv)
                value = tuple(round(v, 7) for v in values)
                if not all(math.isfinite(v) for v in value):
                    raise ValueError(f"Nonfinite vertex in {obj.name}")
                if value not in keys:
                    keys[value] = len(records)
                    records.append(value)
                indices.append(keys[value])
        state = (bool(obj.get("draped")), int(obj["blend"]))
        if blocks and blocks[-1][0] == state:
            previous_start = blocks[-1][1]
            blocks[-1] = (state, previous_start, len(indices)-previous_start)
        else:
            blocks.append((state, start, len(indices)-start))
        evaluated.to_mesh_clear()
    lines = ["I", "800", "OBJ", "", "TEXTURE "+group["texture"]]
    if group.get("draped_texture"):
        lines.append("TEXTURE_DRAPED "+group["draped_texture"])
        lines.append("ATTR_layer_group_draped taxiways 2")
    if group.get("lit"):
        lines.append("TEXTURE_LIT "+group["lit"])
    lines.append(f"POINT_COUNTS {len(records)} 0 0 {len(indices)}")
    lines.extend("VT "+" ".join(f"{n:.7f}" for n in rec) for rec in records)
    for off in range(0,len(indices),10):
        chunk=indices[off:off+10]
        if len(chunk)==10:
            lines.append("IDX10 "+" ".join(map(str,chunk)))
        else:
            lines.extend(f"IDX {n}" for n in chunk)
    lines.extend(group["attrs"].splitlines())
    prior = 0
    is_draped = False
    for (draped, blend), start, count in blocks:
        if draped != is_draped:
            lines.append("ATTR_draped" if draped else "ATTR_no_draped")
            is_draped = draped
        if blend != prior:
            lines.append("ATTR_blend" if blend else "ATTR_no_blend")
        lines.append(f"TRIS {start} {count}")
        prior = blend
    for obj in sorted((o for o in group.objects if o.type=="EMPTY"),key=lambda o:o.name):
        pos = to_obj(obj.matrix_world.translation)
        lines.append("LIGHT_PARAM "+obj["kind"]+" "+" ".join(f"{v:.6f}" for v in pos)+" "+obj["parameters"])
    destination.write_text("\n".join(lines)+"\n", encoding="ascii", newline="\n")
    print(f"{destination}: {len(indices)//3} triangles, {len(records)} vertices")

if __name__ == "__main__":
    if "--" not in sys.argv:
        raise SystemExit("Pass -- OUTPUT_PACKAGE after the script name")
    out = Path(sys.argv[sys.argv.index("--")+1])
    groups = [g for g in bpy.data.collections if g.get("obj8_export")]
    expected = {"uwoo_v6/terminal_shell.obj", "objects/UWOO/terminal_night.obj"}
    if len(groups) != 2 or {g["obj8_export"] for g in groups} != expected:
        raise RuntimeError("Open UWOO-public-facade.blend before running this script.")
    for group in groups:
        export_group(group,out/group["obj8_export"])
