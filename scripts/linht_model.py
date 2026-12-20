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
from mathutils import Matrix

W, H, D = 60.0, 122.0, 28.0  # the body
Z0, Z1 = -H / 2, H / 2  # its bottom and top
FRONT = -D / 2
LCD_W, LCD_H = 36.0, 28.8  # 160 x 128 pixels
LCD_Z = 26.4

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


M_BODY = material("body", (0.030, 0.032, 0.036), 0.62)
M_FRAME = material("frame", (0.022, 0.024, 0.028), 0.53)
M_KEY = material("key", (0.012, 0.012, 0.014), 0.42)
M_RUBBER = material("rubber", (0.010, 0.010, 0.011), 0.78)
M_GLASS = material("glass", (0.004, 0.004, 0.006), 0.16)
M_GROOVE = material("groove", (0.001, 0.001, 0.001), 0.9)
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
        wn.keep_sharp = True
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
    # Adjacent quarters share endpoints on circular and pill shapes.
    return [p for i, p in enumerate(pts) if math.dist(p, pts[i - 1]) > 1e-6]


def slab(name, w, h, r, depth, loc, mat, edge=0.5, n=5, contour=None):
    """that outline, standing out of the front by depth. loc is its middle on the surface"""
    bm = bmesh.new()
    pts = outline(w, h, r, n)
    if contour:
        pts = [contour(x, z) for x, z in pts]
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
    # Separate the end caps so their normals do not shade the shaft.
    for face in bm.faces:
        if len(face.verts) == seg:
            for edge in face.edges:
                edge.smooth = False
    if axis == "X":
        bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(math.radians(90), 3, "Y"))
    return finish(name, bm, mat, loc, smooth=not knurl)


def child(o, parent):
    o.parent = parent
    o.matrix_parent_inverse = parent.matrix_basis.inverted()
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

# C62 proportions from the front and left product views. The battery forms
# the rear third of the case, with a dark parting line under its shoulders.
box("body", (W, D, H), (0, 0, 0), 6.4, M_BODY, seg=8)
box("battery_seal", (58, 12, 107), (0, 10, -6), 5, M_GROOVE)
box("battery", (57, 14, 106), (0, 11, -6), 5.8, M_FRAME)
box("battery_panel", (46, 3, 87), (0, 17, -8), 1.4, M_BODY)
box("clip_hinge", (21, 9, 12), (0, 19, 40), 2, M_KEY)
cylinder("pivot", 1.7, 1.7, 22, (-11, 20, 40), M_METAL, axis="X")
box("clip", (18, 3.6, 76), (0, 24, 11), 1.7, M_KEY).rotation_euler.x = -0.085
box("clip_foot", (17, 4, 5), (0, 20, -25), 1.6, M_KEY)
for x in (-16, 0, 16):
    box("contact", (5, 1, 6), (x, 18, -55), 0.4, M_METAL)

# Continuous inset fascia, with a raised lip around the display.
slab("surround", 53, 105, 5, 1.5, (0, FRONT + 1, -4.5), M_FRAME, 0.45)
slab("seal", 50.8, 102.8, 4, 0.3, (0, FRONT - 0.48, -4.5), M_GROOVE, 0.12)
slab("face", 49.8, 101.8, 3.6, 0.5, (0, FRONT - 0.6, -4.5), M_BODY, 0.32)
slab("plate", 30, 7.3, 1.2, 0.6, (0, FRONT, 52.3), M_KEY, 0.28)
text("name", "LinHT", 5.3, 0, FRONT - 0.65, 52.3, M_WHITE, bold=0.08)
slab("bezel", 45.4, 37, 2.6, 1, (0, FRONT - 1, LCD_Z), M_FRAME, 0.64)
slab("glass", 42.8, 34.5, 1.5, 0.4, (0, FRONT - 1.95, LCD_Z), M_GLASS, 0.25)

lcd_y = FRONT - 2.39
me = bpy.data.meshes.new("LCD")
me.from_pydata([(-LCD_W / 2, lcd_y, LCD_Z - LCD_H / 2), (LCD_W / 2, lcd_y, LCD_Z - LCD_H / 2),
                (LCD_W / 2, lcd_y, LCD_Z + LCD_H / 2), (-LCD_W / 2, lcd_y, LCD_Z + LCD_H / 2)], [], [(0, 1, 2, 3)])
uv = me.uv_layers.new(name="UVMap")
for loop, st in zip(me.loops, ((0, 0), (1, 0), (1, 1), (0, 1))):
    uv.data[loop.index].uv = st
me.materials.append(M_LCD)
col.objects.link(bpy.data.objects.new("LCD", me))

KEY_Y = FRONT - 1.1
PAD_Z = -2.4


def button(name, x, z, w, h, radius, contour=None):
    """The socket stays fixed while the cap and its printing travel."""
    slab("socket_" + name, w + 0.96, h + 0.96, radius + 0.48, 0.22,
         (x, KEY_Y, z), M_GROOVE, 0.12, contour=contour)
    return slab("key_" + name, w, h, radius, 1.55,
                (x, KEY_Y, z), M_KEY, 0.64, contour=contour)


ink = KEY_Y - 1.59
for side, names in ((-1, ("ent", "left")), (1, ("esc", "right"))):
    x = side * 15.3
    for row, name in enumerate(names):
        z = PAD_Z + (4.4 if row == 0 else -4.4)

        # The four function keys follow the rocker on their inboard edges.
        def curve(u, v):
            if side * u < 0:
                u += side * (1.45 - 0.30 * abs(z + v - PAD_Z))
            return u, v

        k = button(name, x, z, 12.7, 6.7, 1.0, curve)
        if row:
            text("label", "P1" if side < 0 else "P2", 4.3, x, ink, z, M_WHITE, k, bold=0.06)
        elif side < 0:
            mark("enter", 7.6, 0.94, x, ink, z, M_GREEN, k)
        else:
            for dx in (-2, 2):
                mark("escape", 3.3, 0.94, x + dx, ink, z, M_RED, k)

slab("rocker_seal", 18.4, 18.4, 9.2, 0.32, (0, KEY_Y, PAD_Z), M_GROOVE, 0.15, n=12)
k = slab("key_dpad", 16.8, 16.8, 8.4, 1.95, (0, KEY_Y, PAD_Z), M_KEY, 1, n=14)
for sign in (-1, 1):
    mark("rocker_mark", 4.3, 0.85, 0, KEY_Y - 1.97, PAD_Z + sign * 6.3, M_WHITE, k)
slab("mic", 1.4, 1.4, 0.7, 0.1, (17, KEY_Y, -12.6), M_GROOVE, 0)
text("mic_label", "MIC", 2.2, 20.6, KEY_Y - 0.05, -12.6, M_GROOVE, bold=0.025)

ROWS = (("1", ".,?"), ("2", "ABC"), ("3", "DEF")), (("4", "GHI"), ("5", "JKL"), ("6", "MNO")), \
       (("7", "PQRS"), ("8", "TUV"), ("9", "WXYZ")), (("*", ""), ("0", "_"), ("#", "FM"))
NAMES = {"*": "star", "#": "hash"}
for r, row in enumerate(ROWS):
    z = -17.5 - 9.9 * r
    for c, (big, small) in enumerate(row):
        x = -15.35 + 15.35 * c
        k = button(NAMES.get(big, big), x, z, 12.1, 5.7, 1.1)
        dx = -2.95 if small else 0
        text(k.name + ".big", big, 4.5 if big != "*" else 7.5, x + dx, ink, z - (1.2 if big == "*" else 0), M_WHITE, k, bold=0.07)
        if small:
            text(k.name + ".small", small, 2.3, x + 2.1, ink, z - 0.2, M_BLUE, k, bold=0.03)
    if r < 3:  # the slots of the speaker between the rows
        slab("slot%d" % r, 28 if r < 2 else 21, 1.25, 0.625, 0.1, (0, KEY_Y, z - 4.95), M_GROOVE, edge=0, n=4)

# Side panels use the same rounded profiles, facing out along X.
def panel(name, side, offset, z, w, h, r, depth, mat, y=-1):
    o = slab(name, w, h, r, depth, (side * (W / 2 + offset), y, z), mat, min(0.45, depth * 0.6))
    o.data.transform(Matrix.Rotation(side * math.pi / 2, 4, "Z"))
    return o


panel("control_well", -1, -0.5, 16, 18, 64, 4, 1, M_GROOVE)
panel("control_trim", -1, 0.45, 16, 16.8, 62.6, 3.6, 0.6, M_FRAME)
for name, z, h in (("ptt", 26, 32), ("side", -5, 15)):
    panel("seat", -1, 1, z, 14.6, h + 2, 4, 0.5, M_GROOVE)
    k = panel("key_" + name, -1, 1.4, z, 13.2, h, 3.5, 1.8, M_RUBBER)
    child(panel("trim", -1, 3.15, z, 11.6, h - 1.6, 3, 0.4,
                M_LENS if name == "ptt" else M_GROOVE), k)
    child(panel("pad", -1, 3.5, z, 10, h - 3.2, 2.3, 0.45, M_KEY), k)
    if name == "ptt":
        child(panel("stripe", -1, 3.92, z, 3, 21, 1.5, 0.35, M_LENS), k)

panel("jack_seal", 1, -0.5, 20, 17, 58, 4, 1, M_GROOVE)
panel("flap", 1, 0.4, 20, 15.6, 56.6, 3.5, 1.5, M_RUBBER)
for z in (-4, 43):
    panel("tab", 1, 1.8, z, 9, 1.4, 0.7, 0.6, M_FRAME)
panel("usb", 1, -0.2, -15, 9.4, 3.6, 1.8, 0.5, M_METAL)
panel("usb_hole", 1, 0.3, -15, 8, 2.4, 1.2, 0.1, M_GROOVE)
for side in (-1, 1):
    panel("grip", side, -0.25, -35, 12, 27, 2, 0.45, M_RUBBER)
    for i in range(12):
        panel("tread", side, 0.18, -46 + i * 2, 10, 0.95, 0.47, 0.42, M_FRAME)

# Antenna strain relief, tapered whip and tip.
for z, height, bottom, top in (
        (-1, 2, 8.6, 8.6), (0.9, 8, 8, 7.9), (8.8, 8, 6, 6),
        (16.7, 21, 5.7, 5.7), (37.6, 15, 5.7, 3.6), (52.5, 14, 3.6, 3.5),
        (66.4, 94, 3, 2.9), (160.3, 14, 3.35, 3)):
    cylinder("antenna", bottom, top, height, (-17, 1, Z1 + z), M_RUBBER, bevel=0.36)

cylinder("knob_base", 8.7, 8, 2.6, (18, 1, Z1 - 0.8), M_FRAME, bevel=0.5)
cylinder("knob", 9.3, 9.1, 8.6, (18, 1, Z1 + 1.6), M_KEY, seg=88, knurl=0.044)
cylinder("knob_cap", 8.7, 8.2, 0.9, (18, 1, Z1 + 10.1), M_FRAME, bevel=0.45)
box("index", (1.3, 5.2, 0.7), (18, -4.6, Z1 + 11), 0.3, M_LENS)
for x in (-4.6, 4.6):
    box("lug", (2.3, 3, 4), (x, 6, Z1 + 1), 0.7, M_FRAME)
box("bridge", (11.5, 3, 2), (0, 6, Z1 + 3), 0.8, M_FRAME)
cylinder("lamp", 3, 3, 0.9, (0, -3, Z1 - 0.1), M_LENS, bevel=0.4)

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
    cam.location = (-155, -360, 85)
    col.objects.link(cam)
    aim = bpy.data.objects.new("aim", None)
    aim.location = (0, 0, 13)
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
