# SPDX-License-Identifier: GPL-3.0-or-later
"""
The LinHT for the web demo, modelled in Blender: the housing of a Retevis C62
with its display, keypad, antenna and knob. Units are millimetres, the front
looks to -Y, Z is up.

    blender -b --factory-startup --python scripts/linht_model.py -- web/assets/linht.glb [preview.png]

What the page looks for by name: the mesh LCD (the lit part of the display,
with UVs from 0 to 1) and every object whose name begins with key_ (it can be
pressed, its legend is its child).
"""
import math
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

W, H, D = 60.0, 136.0, 34.0  # the body
Z0, Z1 = -70.0, 66.0  # its bottom and top
FRONT = -D / 2
LCD_W, LCD_H = 36.0, 28.8  # 160 x 128 pixels
LCD_Z = 31.6

args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
out = args[0] if args else "linht.glb"
preview = args[1] if len(args) > 1 else None

for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)
scene = bpy.context.scene
col = scene.collection


# ---- materials ---------------------------------------------------------------

def material(name, rgb, rough, metal=0.0, glow=0.0, two_sided=False):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    p.inputs["Base Color"].default_value = (*rgb, 1)
    p.inputs["Roughness"].default_value = rough
    p.inputs["Metallic"].default_value = metal
    if glow:
        p.inputs["Emission Color"].default_value = (*rgb, 1)
        p.inputs["Emission Strength"].default_value = glow
    m.use_backface_culling = not two_sided
    return m


M_BODY = material("body", (0.016, 0.016, 0.018), 0.60)
M_FRAME = material("frame", (0.016, 0.016, 0.018), 0.48)
M_KEY = material("key", (0.012, 0.012, 0.014), 0.42)
M_RUBBER = material("rubber", (0.010, 0.010, 0.011), 0.78)
M_GLASS = material("glass", (0.004, 0.004, 0.006), 0.16)
M_GROOVE = material("groove", (0.004, 0.004, 0.004), 0.9)
M_METAL = material("metal", (0.55, 0.56, 0.58), 0.32, metal=1.0)
M_WHITE = material("legend_white", (0.92, 0.94, 0.96), 0.5, glow=0.55, two_sided=True)
M_BLUE = material("legend_blue", (0.05, 0.42, 1.0), 0.5, glow=0.9, two_sided=True)
M_GREEN = material("legend_green", (0.04, 0.85, 0.42), 0.4, glow=1.0, two_sided=True)
M_RED = material("legend_red", (1.0, 0.06, 0.05), 0.4, glow=1.0, two_sided=True)
M_LENS = material("lens", (0.75, 0.78, 0.80), 0.25)
M_LCD = material("LCD", (0.02, 0.05, 0.12), 0.2, glow=1.0)


# ---- shapes ------------------------------------------------------------------

def finish(name, bm, mat, loc=(0, 0, 0), smooth=True):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    if smooth:
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    o = bpy.data.objects.new(name, me)
    o.location = loc
    col.objects.link(o)
    if smooth:  # flat faces stay flat, only the rounded edges are smooth
        wn = o.modifiers.new("normals", "WEIGHTED_NORMAL")
        wn.keep_sharp = False
        wn.weight = 100
    return o


def box(name, size, loc, bevel, mat, seg=4):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    if bevel > 0:
        bmesh.ops.bevel(bm, geom=bm.edges[:], offset=bevel, segments=seg, profile=0.5, affect="EDGES")
    return finish(name, bm, mat, loc)


def outline(w, h, r, n=8):
    """a rectangle with round corners in X and Z, r = half the smaller side makes a pill or a disc"""
    r = min(r, w / 2, h / 2)
    pts = []
    for cx, cz, a0 in ((w / 2 - r, h / 2 - r, 0), (-w / 2 + r, h / 2 - r, 90), (-w / 2 + r, -h / 2 + r, 180), (w / 2 - r, -h / 2 + r, 270)):
        for i in range(n + 1):
            a = math.radians(a0 + 90 * i / n)
            pts.append((cx + r * math.cos(a), cz + r * math.sin(a)))
    return pts


def slab(name, w, h, r, depth, loc, mat, edge=0.5, n=8):
    """that outline, standing out of the front by depth. loc is its middle on the surface"""
    bm = bmesh.new()
    pts = outline(w, h, r, n)
    back = [bm.verts.new((x, 0, z)) for x, z in pts]
    front = [bm.verts.new((x, -depth, z)) for x, z in pts]
    bm.faces.new(front)
    m = len(pts)
    for i in range(m):
        bm.faces.new((back[i], back[(i + 1) % m], front[(i + 1) % m], front[i]))
    bm.edges.ensure_lookup_table()
    if edge > 0:
        ring = [e for e in bm.edges if all(abs(v.co.y + depth) < 1e-6 for v in e.verts)]
        bmesh.ops.bevel(bm, geom=ring, offset=min(edge, depth * 0.9), segments=3, profile=0.5, affect="EDGES")
        # a narrow flat rim around the face, so that the face itself is shaded flat
        cap = max(bm.faces, key=lambda f: len(f.verts))
        bmesh.ops.inset_region(bm, faces=[cap], thickness=0.06, depth=0)
    return finish(name, bm, mat, loc)


def cylinder(name, r0, r1, depth, loc, mat, seg=48, bevel=0.0, axis="Z", knurl=0.0):
    """along Z from loc upwards (r0 at the bottom), or along X"""
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r0, radius2=r1, depth=depth)
    bmesh.ops.translate(bm, verts=bm.verts, vec=(0, 0, depth / 2))
    if knurl:
        bm.verts.ensure_lookup_table()
        for v in bm.verts:
            a = math.atan2(v.co.y, v.co.x)
            if round(a / (2 * math.pi / seg)) % 2:
                v.co.x *= 1 - knurl
                v.co.y *= 1 - knurl
    if bevel > 0:
        top = [e for e in bm.edges if all(abs(v.co.z - depth) < 1e-6 for v in e.verts)]
        bmesh.ops.bevel(bm, geom=top, offset=bevel, segments=3, profile=0.5, affect="EDGES")
    if axis == "X":
        bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(math.radians(90), 3, "Y"))
    return finish(name, bm, mat, loc, smooth=not knurl)


def child(o, parent):
    o.parent = parent
    o.matrix_parent_inverse = Matrix.Translation(-Vector(parent.location))
    return o


def text(name, body, size, x, y, z, mat, parent=None, bold=0.0, align="CENTER"):
    """flat letters on the front, their middle at x, z"""
    cu = bpy.data.curves.new(name + ".curve", "FONT")
    cu.body = body
    cu.size = size
    cu.align_x = align
    cu.align_y = "CENTER"
    cu.offset = bold
    cu.resolution_u = 3
    tmp = bpy.data.objects.new(name + ".tmp", cu)
    col.objects.link(tmp)
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    me = bpy.data.meshes.new_from_object(tmp.evaluated_get(dg))
    bpy.data.objects.remove(tmp, do_unlink=True)
    bpy.data.curves.remove(cu)
    me.name = name
    me.transform(Matrix.Translation((x, y, z)) @ Matrix.Rotation(math.radians(90), 4, "X"))
    me.materials.clear()
    me.materials.append(mat)
    o = bpy.data.objects.new(name, me)
    col.objects.link(o)
    return child(o, parent) if parent else o


def mark(name, w, h, x, y, z, mat, parent):
    """a small bar of light on a key"""
    return child(slab(name, w, h, h / 2, 0.12, (x, y, z), mat, edge=0, n=5), parent)


# ---- the body ----------------------------------------------------------------

box("body", (W, D, H), (0, 0, (Z0 + Z1) / 2), 6.5, M_BODY, seg=6)
box("battery", (54, 7, 104), (0, D / 2 + 1.5, -8), 3.0, M_FRAME)
box("clip", (20, 3.2, 74), (0, D / 2 + 6.2, 12), 1.4, M_KEY)
box("clip_hinge", (24, 6, 12), (0, D / 2 + 4.6, 46), 2.2, M_KEY)

# the front: a plate with the name, the display, the keys
slab("plate", 32, 8.5, 2.4, 0.7, (0, FRONT, 57.5), M_GLASS, edge=0.35)
text("name", "LinHT", 4.2, 0, FRONT - 0.74, 57.4, M_WHITE, bold=0.02)
slab("bezel", 52, 43, 5.5, 1.3, (0, FRONT, 31), M_FRAME, edge=0.9)
slab("glass", 47.5, 38.5, 3.6, 1.75, (0, FRONT, 31), M_GLASS, edge=0.3)

lcd_y = FRONT - 1.78
me = bpy.data.meshes.new("LCD")
me.from_pydata([(-LCD_W / 2, lcd_y, LCD_Z - LCD_H / 2), (LCD_W / 2, lcd_y, LCD_Z - LCD_H / 2),
                (LCD_W / 2, lcd_y, LCD_Z + LCD_H / 2), (-LCD_W / 2, lcd_y, LCD_Z + LCD_H / 2)], [], [(0, 1, 2, 3)])
uv = me.uv_layers.new(name="UVMap")
for loop, st in zip(me.loops, ((0, 0), (1, 0), (1, 1), (0, 1))):
    uv.data[loop.index].uv = st
me.materials.append(M_LCD)
col.objects.link(bpy.data.objects.new("LCD", me))

KEY_Y = FRONT
k = slab("key_ent", 15.5, 8, 2.6, 1.5, (-20.5, KEY_Y, 1.8), M_KEY)
mark("key_ent.bar", 8.5, 1.5, -20.5, KEY_Y - 1.5, 1.8, M_GREEN, k)
k = slab("key_esc", 15.5, 8, 2.6, 1.5, (20.5, KEY_Y, 1.8), M_KEY)
mark("key_esc.bar1", 3.6, 1.5, 18.2, KEY_Y - 1.5, 1.8, M_RED, k)
mark("key_esc.bar2", 3.6, 1.5, 22.8, KEY_Y - 1.5, 1.8, M_RED, k)
k = slab("key_left", 15.5, 8.5, 2.6, 1.5, (-20.5, KEY_Y, -9.2), M_KEY)
text("key_left.legend", "P1", 4.6, -20.5, KEY_Y - 1.52, -9.2, M_WHITE, k, bold=0.06)
k = slab("key_right", 15.5, 8.5, 2.6, 1.5, (20.5, KEY_Y, -9.2), M_KEY)
text("key_right.legend", "P2", 4.6, 20.5, KEY_Y - 1.52, -9.2, M_WHITE, k, bold=0.06)
k = slab("key_dpad", 23, 23, 11.5, 1.7, (0, KEY_Y, -3.7), M_KEY, edge=0.8, n=14)
mark("key_dpad.up", 5.2, 1.3, 0, KEY_Y - 1.7, 3.6, M_WHITE, k)
mark("key_dpad.down", 5.2, 1.3, 0, KEY_Y - 1.7, -11.0, M_WHITE, k)

ROWS = (("1", ".,?"), ("2", "ABC"), ("3", "DEF")), (("4", "GHI"), ("5", "JKL"), ("6", "MNO")), \
       (("7", "PQRS"), ("8", "TUV"), ("9", "WXYZ")), (("*", ""), ("0", "_"), ("#", "FM"))
NAMES = {"*": "star", "#": "hash"}
for r, row in enumerate(ROWS):
    z = -24.0 - 11.0 * r
    for c, (big, small) in enumerate(row):
        x = -18.6 + 18.6 * c
        k = slab("key_" + NAMES.get(big, big), 15.6, 7.6, 2.4, 1.4, (x, KEY_Y, z), M_KEY)
        dx = -3.6 if small else 0
        text(k.name + ".big", big, 5.6 if big != "*" else 7.5, x + dx, KEY_Y - 1.42, z - (1.2 if big == "*" else 0), M_WHITE, k, bold=0.07)
        if small:
            text(k.name + ".small", small, 2.7, x + 3.2, KEY_Y - 1.42, z - 0.2, M_BLUE, k, bold=0.03)
    if r < 3:  # the slots of the speaker between the rows
        slab("slot%d" % r, 30, 1.1, 0.55, 0.1, (-4 + 4 * r, FRONT, z - 5.5), M_GROOVE, edge=0, n=4)

# the sides: PTT and the button below it on the left, the jack and USB-C on the right
k = box("key_ptt", (3.2, 12.5, 31), (-W / 2 - 0.5, -1, 33), 1.2, M_RUBBER)
for i in range(5):
    child(box("key_ptt.rib%d" % i, (0.9, 10, 1.3), (-W / 2 - 2.1, -1, 23 + 5 * i), 0.3, M_RUBBER, seg=2), k)
box("key_side", (3.0, 11, 11), (-W / 2 - 0.4, -1, 9), 1.2, M_RUBBER)
box("flap", (2.4, 14, 24), (W / 2 + 0.2, -1, 34), 1.0, M_RUBBER)
box("usb", (1.2, 9.4, 3.6), (W / 2 - 0.1, -1, -14), 1.5, M_METAL, seg=3)
box("usb_hole", (1.3, 7.8, 2.0), (W / 2 + 0.05, -1, -14), 0.9, M_GROOVE, seg=3)

# the top: antenna, knob, the lens of the lamp, the status LED
cylinder("antenna_base", 8.2, 7.6, 7, (-17, 2, Z1 - 0.5), M_KEY, bevel=0.8)
cylinder("antenna", 6.2, 4.3, 82, (-17, 2, Z1 + 6), M_RUBBER, bevel=2.2)
cylinder("knob_base", 9.2, 9.2, 2.2, (17, 2, Z1 - 0.5), M_FRAME, bevel=0.5)
cylinder("knob", 8.4, 8.0, 12.5, (17, 2, Z1 + 1.5), M_KEY, seg=44, knurl=0.045)
cylinder("knob_cap", 7.4, 7.0, 0.8, (17, 2, Z1 + 14.0), M_FRAME, bevel=0.5)
cylinder("lamp", 3.0, 3.0, 0.8, (0, 3, Z1 - 0.1), M_LENS, bevel=0.5)
slab("led", 7, 2.6, 1.3, 0.35, (6, FRONT, 63.2), M_LENS, edge=0.25, n=5)

bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", export_apply=True, export_yup=True,
                          export_cameras=False, export_lights=False)
print("wrote", out, "with", len(bpy.data.objects), "objects")

if preview:
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 24
    scene.cycles.device = "CPU"
    scene.render.resolution_x, scene.render.resolution_y = 700, 900
    scene.render.filepath = preview
    world = bpy.data.worlds.new("w")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.5, 0.5, 0.55, 1)
    scene.world = world
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    cam.data.lens = 85
    cam.location = (-150, -330, 90)
    col.objects.link(cam)
    aim = bpy.data.objects.new("aim", None)
    aim.location = (0, 0, 28)
    col.objects.link(aim)
    cam.constraints.new("TRACK_TO").target = aim
    scene.camera = cam
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "AREA"))
    sun.data.energy = 600000
    sun.data.size = 200
    sun.location = (-250, -300, 300)
    col.objects.link(sun)
    sun.constraints.new("TRACK_TO").target = aim
    bpy.ops.render.render(write_still=True)
