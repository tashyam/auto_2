import os
import json
import time
import subprocess

username = os.environ["KAGGLE_USERNAME"]
slug = f"{username}/auto-3d-blender-render"

with open("work/scene_plan.json", "r") as f:
    scene_plan = json.load(f)

os.makedirs("kaggle_build", exist_ok=True)

meta = {
    "id": slug,
    "title": "Auto 3D Blender Render",
    "code_file": "render_job.py",
    "language": "python",
    "kernel_type": "script",
    "is_private": True,
    "enable_gpu": True,
    "enable_internet": True,
}
with open("kaggle_build/kernel-metadata.json", "w") as f:
    json.dump(meta, f, indent=2)

plan_json_escaped = json.dumps(scene_plan)
render_script = f'''
import os, json, subprocess

# 1. Install headless Blender 4.2
if not os.path.exists("/tmp/blender/blender"):
    print("Downloading Blender 4.2...")
    subprocess.run("wget -q --timeout=60 https://download.blender.org/release/Blender4.2/blender-4.2.0-linux-x64.tar.xz -O /tmp/blender.tar.xz", shell=True, check=True)
    print("Extracting Blender...")
    subprocess.run("mkdir -p /tmp/blender && tar -xf /tmp/blender.tar.xz -C /tmp/blender --strip-components=1", shell=True, check=True)

scene_plan = json.loads({repr(plan_json_escaped)})
with open("/tmp/scene_plan.json", "w") as f:
    json.dump(scene_plan, f)

# 2. Fast headless Cycles CUDA script
bpy_code = """
import bpy, json, math

with open("/tmp/scene_plan.json") as f:
    plan = json.load(f)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

scene.render.engine = 'CYCLES'
scene.cycles.device = 'GPU'
scene.cycles.samples = 8
scene.cycles.use_denoising = False
scene.cycles.max_bounces = 2
scene.cycles.diffuse_bounces = 1
scene.cycles.glossy_bounces = 1

prefs = bpy.context.preferences.addons['cycles'].preferences
prefs.compute_device_type = 'CUDA'
prefs.get_devices()
cuda_found = False
for dev in prefs.devices:
    if dev.type == 'CUDA':
        dev.use = True
        cuda_found = True
        print("Enabled CUDA device:", dev.name)
if not cuda_found:
    print("WARNING: No CUDA GPU detected, rendering on CPU!")

# Fast vertical test settings
fps = 12
scene.render.resolution_x = 540
scene.render.resolution_y = 960
scene.render.fps = fps
total_frames = max(12, int(plan["total_duration_sec"] * fps))
scene.frame_start = 1
scene.frame_end = total_frames
print(f"Rendering {{total_frames}} frames at 540x960...")

# Dark moody world lighting
world = bpy.data.worlds.new("World")
scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes.get("Background")
if bg:
    bg.inputs[0].default_value = (0.02, 0.025, 0.04, 1)
    bg.inputs[1].default_value = 0.6

# Reflective dark floor
bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 0, 0))
floor = bpy.context.active_object
mat_floor = bpy.data.materials.new("DarkFloor")
mat_floor.use_nodes = True
bsdf = mat_floor.node_tree.nodes["Principled BSDF"]
bsdf.inputs["Base Color"].default_value = (0.03, 0.03, 0.04, 1)
bsdf.inputs["Roughness"].default_value = 0.25
floor.data.materials.append(mat_floor)

# Hero monoliths
for i in range(5):
    angle = i * (2 * math.pi / 5)
    bpy.ops.mesh.primitive_cube_add(size=1.2, location=(math.cos(angle)*3.5, math.sin(angle)*3.5, 1.5))
    obj = bpy.context.active_object
    obj.scale = (0.6, 0.6, 2.5 + (i % 2))
    obj.data.materials.append(mat_floor)

# Warm key + cool rim lighting
bpy.ops.object.light_add(type='AREA', location=(4, -4, 6))
key = bpy.context.active_object
key.data.energy = 800
key.data.color = (1.0, 0.85, 0.65)
key.rotation_euler = (math.radians(45), 0, math.radians(45))

bpy.ops.object.light_add(type='AREA', location=(-5, 4, 4))
rim = bpy.context.active_object
rim.data.energy = 600
rim.data.color = (0.3, 0.6, 1.0)
rim.rotation_euler = (math.radians(60), 0, math.radians(-130))

# Smooth animated camera
bpy.ops.object.camera_add(location=(0, -9.5, 2.8))
cam = bpy.context.active_object
cam.rotation_euler = (math.radians(75), 0, 0)
scene.camera = cam

cam.keyframe_insert(data_path="location", frame=1)
cam.keyframe_insert(data_path="rotation_euler", frame=1)
cam.location = (2.8, -4.5, 2.2)
cam.rotation_euler = (math.radians(78), 0, math.radians(24))
cam.keyframe_insert(data_path="location", frame=total_frames)
cam.keyframe_insert(data_path="rotation_euler", frame=total_frames)

# Output MP4
scene.render.image_settings.file_format = 'FFMPEG'
scene.render.ffmpeg.format = 'MPEG4'
scene.render.ffmpeg.codec = 'H264'
scene.render.filepath = '/kaggle/working/rendered.mp4'

bpy.ops.render.render(animation=True)
"""
with open("/tmp/build_scene.py", "w") as f:
    f.write(bpy_code)

print("Starting Blender render...")
subprocess.run("/tmp/blender/blender -b -P /tmp/build_scene.py", shell=True, check=True)
print("Render complete: /kaggle/working/rendered.mp4")
'''
with open("kaggle_build/render_job.py", "w") as f:
    f.write(render_script)

print("Pushing job to Kaggle GPU...")
subprocess.run(["kaggle", "kernels", "push", "-p", "kaggle_build"], check=True)

# Poll up to 35 minutes (70 * 30s)
finished = False
for attempt in range(70):
    time.sleep(30)
    status_out = subprocess.check_output(["kaggle", "kernels", "status", slug]).decode()
    print(f"[{attempt+1}] Status: {status_out.strip()}")
    if "complete" in status_out.lower():
        finished = True
        break
    if "error" in status_out.lower() or "cancel" in status_out.lower():
        raise RuntimeError(f"Kaggle render failed: {status_out}")

if not finished:
    raise TimeoutError("Kaggle job did not finish within 35 minutes.")

os.makedirs("work/kaggle_out", exist_ok=True)
subprocess.run(["kaggle", "kernels", "output", slug, "-p", "work/kaggle_out"], check=True)

out_files = os.listdir("work/kaggle_out")
print("Downloaded files from Kaggle:", out_files)
if "rendered.mp4" not in out_files:
    raise FileNotFoundError(f"rendered.mp4 not found in Kaggle output! Found: {out_files}")

print("Downloaded rendered.mp4 from Kaggle.")
