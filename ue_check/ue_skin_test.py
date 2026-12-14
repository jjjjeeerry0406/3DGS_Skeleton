"""Runs INSIDE Unreal Editor (MyProject3) -- started by run_ue_skin_test.sh.

Tests the GaussianSplatting plugin's skeleton support:
  1. import a MIA 3DGS rig .blend (UGaussianSplatBlendFactory -> skin asset, splats, rig FBX)
  2. place an AGaussianSplatSkinnedActor, log the skin component's binding status
  3. screenshots of the default and the other animations at several times (front + side)
  4. one shot with the bone display on (splats should sit on the bones)
  5. a Level Sequence with a Skeletal Animation track on the actor, scrubbed in Sequencer
cfg.json: blend, dest, out_dir, level
"""
import json
import math
import os
import sys
import time

import unreal

cfg = json.load(open(sys.argv[-1]))
OUT = cfg["out_dir"]
os.makedirs(OUT, exist_ok=True)
report = {"cfg": cfg, "events": []}


def log(m):
    unreal.log(f"[ue_skin] {m}")
    report["events"].append(m)


def save_report():
    json.dump(report, open(os.path.join(OUT, "report.json"), "w"), indent=1, default=str)


cmd = lambda c: unreal.SystemLibrary.execute_console_command(None, c)
les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
tools = unreal.AssetToolsHelpers.get_asset_tools()

les.new_level(cfg["level"])

# ---- 1. import -------------------------------------------------------------------------------
t0 = time.time()
task = unreal.AssetImportTask()
task.set_editor_property("filename", cfg["blend"])
task.set_editor_property("destination_path", cfg["dest"])
task.set_editor_property("automated", True)
task.set_editor_property("replace_existing", True)
task.set_editor_property("save", False)
tools.import_asset_tasks([task])
objs = list(task.get_objects())
skin = next((o for o in objs if isinstance(o, unreal.GaussianSplatSkinAsset)), None)
report["import_seconds"] = round(time.time() - t0, 2)
log(f"import objects: {[o.get_path_name() for o in objs]} ({report['import_seconds']} s)")
if skin is None:
    log("FAIL: no GaussianSplatSkinAsset")
    save_report()
    unreal.SystemLibrary.quit_editor()

W, H = 960, 1080
state = {"phase": "wait_rig", "tick": 0, "i": 0, "busy": False, "t_rig": time.time()}
ctx = {}
shots = []


def setup_scene():
    actor = eas.spawn_actor_from_class(unreal.GaussianSplatSkinnedActor, unreal.Vector(0, 0, 0), unreal.Rotator(0, 0, 0))
    actor.set_skin_asset(skin)
    ctx["actor"] = actor
    ctx["skel"] = actor.get_editor_property("skeleton_component")
    ctx["skin_comp"] = actor.get_editor_property("skin_component")
    ctx["cam"] = eas.spawn_actor_from_class(unreal.CameraActor, unreal.Vector(-400, 0, 100), unreal.Rotator(0, 0, 0))
    anims = list(skin.get_editor_property("animations"))
    default = skin.get_editor_property("default_animation")
    report["animations"] = [a.get_name() for a in anims]
    report["default_animation"] = default.get_name() if default else None
    report["skeletal_mesh"] = skin.get_editor_property("skeletal_mesh").get_path_name()
    capture = skin.get_editor_property("capture_pose")
    report["capture_pose"] = capture.get_name() if capture else None
    ordered = ([default] if default else []) + [a for a in anims if a != default and a != capture]
    face = face_azimuth()
    ctx["face"] = face
    report["face_azimuth"] = face
    # placed state (not playing): must be the image-modeling result
    for k in range(8):
        shots.append(("capture", None, 0.0, face + 45 * k))
    for a in ordered:
        length = a.get_play_length()
        for frac in (0.0, 0.25, 0.5, 0.75):
            for az in (face, face + 90):
                shots.append(("anim", a, frac * length, az))
    if ordered:
        shots.append(("bones", ordered[0], 0.25 * ordered[0].get_play_length(), face))
        ctx["seq_anim"] = ordered[0]
        # continuous clip for the demo video: every VIDEO_STEP-th 30 fps frame of each animation
        for a in ordered:
            n = int(a.get_play_length() * 30)
            step = max(1, n // 90)
            for k in range(0, n, step):
                shots.append(("vid", a, k / 30.0, face))
        report["video_step"] = {a.get_name(): max(1, int(a.get_play_length() * 30) // 90) for a in ordered}


def face_azimuth():
    """Camera azimuth (frame_camera convention) that looks at the character's front, from the arm bones."""
    skel = ctx["skel"]
    names = [str(skel.get_bone_name(i)) for i in range(skel.get_num_bones())]
    left = next((n for n in names if n.lower().endswith("leftarm")), None)
    right = next((n for n in names if n.lower().endswith("rightarm")), None)
    if not left or not right:
        log(f"face: arm bones not found in {names[:6]}...")
        return 0.0
    L, R = skel.get_socket_location(left), skel.get_socket_location(right)
    rx, ry = R.x - L.x, R.y - L.y
    fx, fy = ry, -rx            # forward = (R - L) x Z
    az = math.degrees(math.atan2(-fy, -fx))
    log(f"face: L={L} R={R} forward=({fx:.1f},{fy:.1f}) camera az {az:.0f}")
    return az


def frame_camera(az):
    # one framing for every shot (from the first pose) so poses and video frames line up
    if "frame" not in ctx:
        origin, extent, radius = unreal.SystemLibrary.get_component_bounds(ctx["skel"])
        if radius < 1:
            origin, extent, radius = unreal.Vector(0, 0, 90), unreal.Vector(50, 50, 90), 100
        ctx["frame"] = (origin, max(extent.z, 60) * 3.2)
        report["frame"] = [origin.x, origin.y, origin.z, ctx["frame"][1]]
    origin, dist = ctx["frame"]
    a = math.radians(az)
    loc = unreal.Vector(origin.x - dist * math.cos(a), origin.y - dist * math.sin(a), origin.z + 0.1 * dist)
    rot = unreal.MathLibrary.find_look_at_rotation(loc, origin)
    ctx["cam"].set_actor_location_and_rotation(loc, rot, False, False)


def apply_shot(kind, anim, t, az):
    actor, skel = ctx["actor"], ctx["skel"]
    if kind == "capture":
        actor.set_editor_property("show_bones", False)
        actor.set_editor_property("animation", None)
        actor.set_editor_property("play_animation", False)
        actor.apply_skin_asset()
        frame_camera(az)
        return
    actor.set_editor_property("show_bones", kind == "bones")
    actor.set_editor_property("play_animation", False)
    actor.apply_skin_asset()
    skel.set_animation_mode(unreal.AnimationMode.ANIMATION_SINGLE_NODE)
    skel.set_animation(anim)
    skel.set_position(t, False)
    skel.stop()
    frame_camera(az)


def build_sequence():
    anim = ctx["seq_anim"]
    seq = tools.create_asset("LS_SkinTest", cfg["dest"], unreal.LevelSequence, unreal.LevelSequenceFactoryNew())
    fps = 30
    frames = max(2, int(round(anim.get_play_length() * fps)))
    seq.set_display_rate(unreal.FrameRate(fps, 1))
    seq.set_playback_start(0)
    seq.set_playback_end(frames)
    binding = seq.add_possessable(ctx["actor"])
    track = binding.add_track(unreal.MovieSceneSkeletalAnimationTrack)
    section = track.add_section()
    section.set_range(0, frames)
    params = section.get_editor_property("params")
    params.set_editor_property("animation", anim)
    section.set_editor_property("params", params)
    unreal.LevelSequenceEditorBlueprintLibrary.open_level_sequence(seq)
    ctx["seq_frames"] = frames
    log(f"sequence: {seq.get_path_name()} {frames} frames of {anim.get_name()}")
    return [("seq", None, f, 0) for f in (0, frames // 4, frames // 2, (3 * frames) // 4)]


def status():
    try:
        return ctx["skin_comp"].get_editor_property("status")
    except Exception as e:
        return f"(status unavailable: {e})"


SETTLE, SAVE = 20, 30


def on_tick(dt):
    s = state
    if s["busy"]:
        return
    s["tick"] += 1
    if s["phase"] == "wait_rig":
        if skin.get_editor_property("skeletal_mesh"):
            report["rig_seconds"] = round(time.time() - s["t_rig"], 2)
            log(f"rig imported after {report['rig_seconds']} s")
            setup_scene()
            s["phase"], s["tick"] = "bind", 0
        elif s["tick"] > 3000:
            log("FAIL: rig FBX never imported (skin.skeletal_mesh empty)")
            finish()
        return
    if s["phase"] == "bind":
        if s["tick"] >= 120:
            report["status"] = status()
            log(f"skin status: {report['status']}")
            s["phase"], s["tick"] = "set", 0
        return
    if s["i"] >= len(shots):
        if not ctx.get("seq_done") and ctx.get("seq_anim"):
            ctx["seq_done"] = True
            shots.extend(build_sequence())
            ctx["actor"].set_editor_property("show_bones", False)
            return
        if s["tick"] >= SAVE:
            report["status_end"] = status()
            log(f"done; status {report['status_end']}")
            finish()
        return
    kind, anim, t, az = shots[s["i"]]
    if s["phase"] == "set":
        if kind == "seq":
            unreal.LevelSequenceEditorBlueprintLibrary.set_current_time(int(t))
            frame_camera(ctx.get("face", 0.0))
        else:
            apply_shot(kind, anim, t, az)
        s["phase"], s["tick"] = "shoot", 0
    elif s["phase"] == "shoot" and s["tick"] >= SETTLE:
        if kind == "seq":
            name = f"seq_f{int(t):03d}"
        elif kind == "vid":
            name = f"vid_{anim.get_name()}_{int(round(t * 30)):04d}"
        elif kind == "capture":
            name = f"capture_az{int(az) % 360:03d}"
        else:
            name = f"{kind}_{anim.get_name()}_t{t:05.2f}_az{int(az) % 360:03d}"
        fn = os.path.join(OUT, name + ".png").replace("\\", "/")
        s["phase"], s["tick"] = "wait", 0
        s["busy"] = True
        try:
            unreal.AutomationLibrary.take_high_res_screenshot(W, H, fn, ctx["cam"])
        finally:
            s["busy"] = False
        report.setdefault("shots", []).append(name)
        log(f"shot {name}")
    elif s["phase"] == "wait" and s["tick"] >= SAVE:
        s["i"] += 1
        s["phase"], s["tick"] = "set", 0


def finish():
    save_report()
    unreal.unregister_slate_post_tick_callback(handle)
    state["quit"] = time.time()
    unreal.register_slate_post_tick_callback(quit_later)


def quit_later(dt):
    if time.time() - state["quit"] > 3:
        unreal.SystemLibrary.quit_editor()


handle = unreal.register_slate_post_tick_callback(on_tick)
