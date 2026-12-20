"""Blender headless: render a turnaround set of views of an OBJ (from dt_mesh.py toobj).

Usage: blender.exe -b --python render_turnaround.py -- <in.obj> <out_dir> <views csv> <width> <height>
Views: front_left, front_right, front, rear, rear_left, rear_right, left, right, high.
Prints one RENDERED line per view. Blender space: front = -Y, left = +X, up = +Z.
"""
import os
import sys

import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
src, out_dir = argv[0], argv[1]
views = [v.strip().lower() for v in argv[2].split(",") if v.strip()]
width, height = int(argv[3]), int(argv[4])

DIRS = {
    "front_left": (0.75, -1.0, 0.42),
    "front_right": (-0.75, -1.0, 0.42),
    "front": (0.0, -1.0, 0.06),
    "rear_left": (0.75, 1.0, 0.42),
    "rear_right": (-0.75, 1.0, 0.42),
    "rear": (0.0, 1.0, 0.06),
    "left": (1.0, 0.0, 0.06),
    "right": (-1.0, 0.0, 0.06),
    "high": (0.55, -0.85, 1.0),
}

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.wm.obj_import(filepath=src, forward_axis="NEGATIVE_Z", up_axis="Y")
objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
if not objs:
    print("RENDER_ERROR no mesh objects in %s" % src)
    sys.exit(2)
pts = []
for o in objs:
    mw = o.matrix_world
    for v in o.data.vertices:
        pts.append(mw @ v.co)
lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
ctr = (lo + hi) * 0.5
size = max(hi.x - lo.x, hi.y - lo.y, hi.z - lo.z, 0.5)

scene = bpy.context.scene
scene.render.engine = "BLENDER_WORKBENCH"
scene.display.shading.light = "STUDIO"
scene.display.shading.color_type = "VERTEX" if any(o.data.color_attributes for o in objs) else "MATERIAL"
scene.display.shading.show_shadows = True
scene.display.shading.show_cavity = True
scene.render.resolution_x = width
scene.render.resolution_y = height
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"

cam_data = bpy.data.cameras.new("turn_cam")
cam_data.type = "ORTHO"
cam_data.clip_start = 0.01
cam_data.clip_end = 200.0
cam = bpy.data.objects.new("turn_cam", cam_data)
scene.collection.objects.link(cam)
scene.camera = cam

stem = os.path.splitext(os.path.basename(src))[0]
os.makedirs(out_dir, exist_ok=True)
for name in views:
    dv = Vector(DIRS[name]).normalized()
    cam.location = ctr + dv * max(12.0, size * 2.5)
    look = (ctr - cam.location).normalized()
    cam.rotation_euler = look.to_track_quat("-Z", "Y").to_euler()
    cam_data.ortho_scale = size * 1.18
    out = os.path.join(out_dir, "%s_%s.png" % (stem, name))
    scene.render.filepath = out
    bpy.ops.render.render(write_still=True)
    print("RENDERED %s" % out)
print("RENDER_DONE %d view(s)" % len(views))
