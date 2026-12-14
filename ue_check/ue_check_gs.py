"""Runs INSIDE Unreal Editor (ms_3dgs_pbr project, GaussianSplatting plugin) -- started by run_ue_check.sh.

Imports one 3DGS(-PBR) .ply, puts it upright in a new empty level with a Directional Light (600 lux = the
plugin's capture illuminance, so PBR albedo shows at its captured brightness), then takes orbit screenshots
in PBR mode and SH mode and quits the editor.

    UnrealEditor.exe <project> -ExecCmds="py ue_check_gs.py <cfg.json>"   (-ExecutePythonScript would quit right after the script)

cfg.json (written by run_ue_check.sh): ply, name, out_dir, quat [x,y,z,w] (rotates the model's up to +Z),
center [x,y,z] / height (cm, after rotation), views, width, height_px.
"""
import json
import math
import os
import sys

import unreal

cfg = json.load(open(sys.argv[-1]))
DST = "/Game/fbody_check"
log = lambda m: unreal.log(f"[ue_check] {m}")
os.makedirs(cfg["out_dir"], exist_ok=True)

# ---- import ----
task = unreal.AssetImportTask()
task.filename = cfg["ply"]
task.destination_path = DST
task.destination_name = cfg["name"]
task.automated = True
task.replace_existing = True
task.save = True
task.factory = unreal.GaussianSplatAssetFactory()
unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
asset = unreal.load_asset(f"{DST}/{cfg['name']}")
log(f"imported {asset}")

# ---- scene ----
unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).new_level(f"{DST}/Map_{cfg['name']}")
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
actor = eas.spawn_actor_from_object(asset, unreal.Vector(0, 0, 0))
q = cfg["quat"]
actor.set_actor_rotation(unreal.Quat(q[0], q[1], q[2], q[3]).rotator(), False)
comp = actor.get_component_by_class(unreal.GaussianSplatComponent)
log(f"splats {comp.get_splat_count()}")

light = eas.spawn_actor_from_class(unreal.DirectionalLight, unreal.Vector(0, 0, 500))
light.light_component.set_intensity(600.0)
cam = eas.spawn_actor_from_class(unreal.CameraActor, unreal.Vector(0, 0, 0))
cc = cam.camera_component
cc.set_editor_property("constrain_aspect_ratio", False)
W, H = cfg["width"], cfg["height_px"]
hfov = 35.0
cc.set_editor_property("field_of_view", hfov)
vfov = 2 * math.degrees(math.atan(math.tan(math.radians(hfov / 2)) * H / W))
center = unreal.Vector(*cfg["center"])
dist = cfg["height"] * 0.58 / math.tan(math.radians(vfov / 2))

shots = []
for mode in ("PBR", "SH"):
    for i in range(cfg["views"]):
        shots.append((mode, i, 360.0 * i / cfg["views"]))


def place(az):
    a = math.radians(az)
    loc = unreal.Vector(center.x + dist * math.cos(a), center.y + dist * math.sin(a), center.z + 0.15 * dist)
    rot = unreal.MathLibrary.find_look_at_rotation(loc, center)
    cam.set_actor_location_and_rotation(loc, rot, False, False)
    # light from the camera side, 40 deg up and 35 deg to the left, so every view is lit
    light.set_actor_rotation(unreal.Rotator(roll=0, pitch=-40, yaw=rot.yaw + 35), False)


state = {"tick": 0, "i": 0, "phase": "warmup", "busy": False}
WARMUP, SETTLE, SAVE = 400, 20, 30


def on_tick(dt):
    s = state
    if s["busy"]:   # take_high_res_screenshot can pump Slate (e.g. during shader compiles) and re-enter here
        return
    s["tick"] += 1
    if s["phase"] == "warmup":
        if s["tick"] >= WARMUP:
            s["phase"], s["tick"] = "set", 0
        return
    if s["i"] >= len(shots):
        if s["tick"] >= SAVE:
            log("done")
            unreal.unregister_slate_post_tick_callback(handle)
            unreal.SystemLibrary.quit_editor()
        return
    mode, i, az = shots[s["i"]]
    if s["phase"] == "set":
        comp.set_render_mode(getattr(unreal.GaussianRenderMode, mode))
        place(az)
        s["phase"], s["tick"] = "shoot", 0
    elif s["phase"] == "shoot" and s["tick"] >= SETTLE:
        fn = os.path.join(cfg["out_dir"], f"{mode.lower()}_{i:02d}.png").replace("\\", "/")
        s["phase"], s["tick"] = "wait", 0   # before the call: it can pump Slate and re-enter this callback
        s["busy"] = True
        try:
            unreal.AutomationLibrary.take_high_res_screenshot(W, H, fn, cam)
        finally:
            s["busy"] = False
        log(f"shot {fn}")
    elif s["phase"] == "wait" and s["tick"] >= SAVE:
        s["i"] += 1
        s["phase"], s["tick"] = "set", 0


handle = unreal.register_slate_post_tick_callback(on_tick)
