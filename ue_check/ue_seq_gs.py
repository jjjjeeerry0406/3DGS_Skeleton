"""Runs INSIDE Unreal Editor (ms_3dgs_pbr, GaussianSplatting plugin) -- started by run_ue_seq.sh.

Imports a numbered series of 3DGS(-PBR) .ply frames, builds a level with one Gaussian Splat actor whose
"GS 4D Sequence" component plays them in a loop (auto-play on Play-In-Editor, click the model to pause /
resume), lights it with a 600 lux Directional Light + sky, saves the level, then checks a few frames by
stepping the sequence and taking screenshots, and quits.

cfg.json: frames [win paths], name, out_dir, fps, quat [x,y,z,w], center, height, az (camera azimuth, deg),
check [frame indices], width, height_px.
"""
import json
import math
import os
import sys

import unreal

cfg = json.load(open(sys.argv[-1]))
DST = f"/Game/fbody_seq/{cfg['name']}"
log = lambda m: unreal.log(f"[ue_seq] {m}")
os.makedirs(cfg["out_dir"], exist_ok=True)


def setp(obj, names, value):
    """Set the first property name that exists (Python drops the b prefix of bools in some versions)."""
    for n in names:
        try:
            obj.set_editor_property(n, value)
            return n
        except Exception:
            continue
    raise RuntimeError(f"none of {names} on {obj}")


# ---- import every frame ----
tasks = []
for i, f in enumerate(cfg["frames"]):
    t = unreal.AssetImportTask()
    t.filename = f
    t.destination_path = DST
    t.destination_name = f"frame_{i:03d}"
    t.automated = True
    t.replace_existing = True
    t.save = True
    t.factory = unreal.GaussianSplatAssetFactory()
    tasks.append(t)
unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks(tasks)
assets = [unreal.load_asset(f"{DST}/frame_{i:03d}") for i in range(len(cfg["frames"]))]
log(f"imported {sum(a is not None for a in assets)} / {len(assets)} frames")

# ---- level ----
les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
les.new_level(f"{DST}/Map_{cfg['name']}")
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
actor = eas.spawn_actor_from_object(assets[0], unreal.Vector(0, 0, 0))
actor.set_actor_label(f"GS_{cfg['name']}")
q = cfg["quat"]
actor.set_actor_rotation(unreal.Quat(q[0], q[1], q[2], q[3]).rotator(), False)
splat = actor.get_component_by_class(unreal.GaussianSplatComponent)
splat.set_render_mode(unreal.GaussianRenderMode.PBR)

# GS 4D Sequence component, added the way the Details panel's "+ Add" does (so it is saved with the level)
sds = unreal.get_engine_subsystem(unreal.SubobjectDataSubsystem)
root = sds.k2_gather_subobject_data_for_instance(actor)[0]
params = unreal.AddNewSubobjectParams(parent_handle=root, new_class=unreal.GS4DSequenceComponent,
                                      blueprint_context=None)
handle, why = sds.add_new_subobject(params)
seq = unreal.SubobjectDataBlueprintFunctionLibrary.get_object(unreal.SubobjectDataBlueprintFunctionLibrary.get_data(handle))
if seq is None:
    raise RuntimeError(f"could not add GS4DSequenceComponent: {why}")
seq.set_editor_property("frames", assets)
seq.set_editor_property("frame_rate", float(cfg["fps"]))
setp(seq, ["loop", "b_loop"], True)
setp(seq, ["auto_play", "b_auto_play"], True)
try:
    setp(actor, ["enable_click_to_play", "b_enable_click_to_play"], True)
    actor.set_editor_property("collision_box_extent", unreal.Vector(80, 80, cfg["height"] * 0.55))
except Exception as e:  # optional
    log(f"click-to-play not set: {e}")
log(f"sequence: {seq.get_total_frames()} frames @ {cfg['fps']} fps, loop, auto-play")

light = eas.spawn_actor_from_class(unreal.DirectionalLight, unreal.Vector(0, 0, 500))
light.light_component.set_intensity(600.0)
eas.spawn_actor_from_class(unreal.SkyAtmosphere, unreal.Vector(0, 0, 0))
sky = eas.spawn_actor_from_class(unreal.SkyLight, unreal.Vector(0, 0, 300))
sky.light_component.set_editor_property("real_time_capture", True)

cam = eas.spawn_actor_from_class(unreal.CameraActor, unreal.Vector(0, 0, 0))
cam.set_actor_label("Cam_front")
cc = cam.camera_component
cc.set_editor_property("constrain_aspect_ratio", False)
W, H = cfg["width"], cfg["height_px"]
hfov = 35.0
cc.set_editor_property("field_of_view", hfov)
vfov = 2 * math.degrees(math.atan(math.tan(math.radians(hfov / 2)) * H / W))
center = unreal.Vector(*cfg["center"])
dist = cfg["height"] * 0.62 / math.tan(math.radians(vfov / 2))
a = math.radians(cfg["az"])
loc = unreal.Vector(center.x + dist * math.cos(a), center.y + dist * math.sin(a), center.z + 0.15 * dist)
rot = unreal.MathLibrary.find_look_at_rotation(loc, center)
cam.set_actor_location_and_rotation(loc, rot, False, False)
light.set_actor_rotation(unreal.Rotator(roll=0, pitch=-40, yaw=rot.yaw + 35), False)
# the Play-In-Editor view starts at the first PlayerStart: put one where the camera is
ps = eas.spawn_actor_from_class(unreal.PlayerStart, loc)
ps.set_actor_rotation(unreal.Rotator(roll=0, pitch=0, yaw=rot.yaw), False)
les.save_current_level()
log(f"saved level {DST}/Map_{cfg['name']}")

# ---- check: step the sequence and screenshot ----
state = {"tick": 0, "i": 0, "phase": "warmup", "busy": False}
WARMUP, SETTLE, SAVE = 400, 20, 30
checks = cfg["check"]


def on_tick(dt):
    s = state
    if s["busy"]:
        return
    s["tick"] += 1
    if s["phase"] == "warmup":
        if s["tick"] >= WARMUP:
            s["phase"], s["tick"] = "set", 0
        return
    if s["i"] >= len(checks):
        if s["tick"] >= SAVE:
            seq.go_to_frame(0)
            log("done")
            unreal.unregister_slate_post_tick_callback(handle_tick)
            unreal.SystemLibrary.quit_editor()
        return
    k = checks[s["i"]]
    if s["phase"] == "set":
        seq.go_to_frame(k)
        s["phase"], s["tick"] = "shoot", 0
    elif s["phase"] == "shoot" and s["tick"] >= SETTLE:
        fn = os.path.join(cfg["out_dir"], f"seq_{k:03d}.png").replace("\\", "/")
        s["phase"], s["tick"] = "wait", 0
        s["busy"] = True
        try:
            unreal.AutomationLibrary.take_high_res_screenshot(W, H, fn, cam)
        finally:
            s["busy"] = False
        log(f"frame {k} (component reports {seq.get_current_frame()}) -> {fn}")
    elif s["phase"] == "wait" and s["tick"] >= SAVE:
        s["i"] += 1
        s["phase"], s["tick"] = "set", 0


handle_tick = unreal.register_slate_post_tick_callback(on_tick)
