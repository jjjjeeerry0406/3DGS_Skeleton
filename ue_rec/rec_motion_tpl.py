"""2026-12-17 motion (from rec_orbit5_tpl v3): run_standard + dance_groove, front view, full body, light fixed. v2 12:15: slot-major shots, only the shot actor ticks (skinning hidden PBR actors every tick made it 3 fps); run x3.
orbit5 (v3 11:45: camera orbits the person 360 deg with the light fixed, full body framed; v2: only the shot actor visible, short waits, imports saved): snowbaby / feng / child_r30 (new PBR) + ashin / 21285 re-record (upright SH + hybrid).
Light-orbit video: ashin / 21285 / child x (SH, SH+PBR hybrid, MatSpray PBR), plugin defaults. Plugin-default check (2026-12-16 auto CaptureIlluminance + Auto->PBR for hybrid): nothing is set on the components.
A = ashin SH+PBR hybrid, S = ashin SH only.
A = ashin SH-geometry PBR, HybridSHDetail 1 (default: albedo from SH colour)
B = ashin SH-geometry PBR, HybridSHDetail 0 (albedo = MatSpray only)
C = ashin old MatSpray PBR (MatSpray geometry), HybridSHDetail 1
Frames 0..ROT-1: capture pose, directional light yaw turns 360 deg. Then kick with the light fixed."""
import json, os, math, unreal
TAG = "orbit5"
PROBE = TAG.startswith("probe")
R = r"D:\fbody_3dgs"
SLOTS = {"snowbaby_SH": R + r"\results_snowbaby\rig_3dgs\snowbaby_gs_dance_spin.blend",
         "snowbaby_HY": R + r"\results_snowbaby\rig_shpbr\snowbaby_shpbr.blend",
         "snowbaby_PBR": R + r"\results_snowbaby\rig_pbr\snowbaby_pbr_dance_spin.blend",
         "feng_SH": R + r"\results_feng\rig_3dgs\feng_gs_dance_spin.blend",
         "feng_HY": R + r"\results_feng\rig_shpbr\feng_shpbr.blend",
         "feng_PBR": R + r"\results_feng\rig_pbr\feng_pbr_dance_spin.blend",
         "child_SH": R + r"\results_child\rig_3dgs_r30\child_r30_gs_multi.blend",
         "child_HY": R + r"\results_child\rig_shpbr_r30\child_r30_shpbr_multi.blend",
         "child_PBR": R + r"\results_child_r30\rig_pbr\child_r30_pbr_dance_spin.blend",
         "ashin_SH": R + r"\results_ashin\rig_3dgs\ashin_gs_multi.blend",
         "ashin_HY": R + r"\results_ashin\rig_shpbr\ashin_shpbr_multi.blend",
         "ashin_PBR": R + r"\results_ashin\rig_pbr\ashin_pbr_multi.blend",
         "g21285_SH": R + r"\results_21285\rig_3dgs\grandma_21285_gs.blend",
         "g21285_HY": R + r"\results_21285\rig_shpbr\grandma_21285_shpbr.blend",
         "g21285_PBR": R + r"\results_21285\rig_pbr_export_test\pbr_input.blend"}
PERSON = "@PERSON@"
SLOTS = {k: v for k, v in SLOTS.items() if k.startswith(PERSON + "_")}   # one person per editor session
SLOTS = {k: v for k, v in SLOTS.items() if k.endswith(("_SH",))}   # 2026-12-17 12:20: MatSpray PBR not recorded for now (user)
DETAIL = {k: 1.0 for k in SLOTS}
ORIGIN = {k: 1500.0 * i for i, k in enumerate(SLOTS)}
CAMSCALE = 0.55; CAMZ = 95
ROT = 180; PITCH = -35.0; FIXED_YAW = 60.0
DEST = "/Game/Motion_" + TAG + "_" + PERSON
FBX = [R + r"\anims\run_standard.fbx", R + r"\anims\dance_groove_21214aff.fbx"]
MOTIONS = ["run_standard", "dance_groove"]
REPEAT = [3, 1]
SHOTS = R + r"\ue_rm_test\work\motion_" + TAG
os.makedirs(SHOTS, exist_ok=True)
def log(m): unreal.log("[GSREC] " + str(m))
# 2026-12-17: editor throttles to ~3 ticks/s when its window is not in the foreground -> recording stalls.
# EditorPerformanceSettings is not exposed as a Python class: set it on the CDO and via console vars.
try:
    cdo = unreal.find_object(None, "/Script/UnrealEd.Default__EditorPerformanceSettings")
    cdo.set_editor_property("bThrottleCPUWhenNotForeground", False)
    log("background CPU throttle disabled: %s" % cdo.get_editor_property("bThrottleCPUWhenNotForeground"))
except Exception as e:
    log("throttle setting failed: %s" % e)
for c in ("t.IdleWhenNotForeground 0", "Slate.bAllowThrottling 0"):
    unreal.SystemLibrary.execute_console_command(None, c)
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
tools = unreal.AssetToolsHelpers.get_asset_tools()
L = unreal.GaussianSplatRootMotionLibrary
LSE = unreal.LevelSequenceEditorBlueprintLibrary
skins = {}; cache = {}
for p, path in SLOTS.items():
    if path in cache: skins[p] = cache[path]; continue
    task = unreal.AssetImportTask()
    for a, v in (("filename", path), ("destination_path", f"{DEST}/{p}"), ("automated", True), ("replace_existing", True), ("save", True)):
        task.set_editor_property(a, v)
    tools.import_asset_tasks([task])
    skins[p] = cache[path] = next(o for o in task.get_objects() if isinstance(o, unreal.GaussianSplatSkinAsset))
UNIQUE = list(dict.fromkeys(skins.values()))
lights = [a for a in eas.get_all_level_actors() if isinstance(a, unreal.DirectionalLight)]
light = lights[0] if lights else eas.spawn_actor_from_class(unreal.DirectionalLight, unreal.Vector(0, 0, 500), unreal.Rotator(0, 0, 0))
log(f"lights {len(lights)} intensity {light.light_component.get_editor_property('intensity')}")
st = {"phase": "rig", "t": 0, "k": 0, "w": 0, "slot": 0}
ORDER = list(SLOTS)
def set_light(k):
    yaw = FIXED_YAW   # v3: light fixed in the world, the camera orbits the person
    light.set_actor_rotation(unreal.Rotator(roll=0, pitch=PITCH, yaw=yaw), False)
def build():
    seq = tools.create_asset("PBRLight_Seq", DEST, unreal.LevelSequence, unreal.LevelSequenceFactoryNew())
    seq.set_display_rate(unreal.FrameRate(30, 1))
    actors = {}; total = 0; segs = []
    for p, skin in skins.items():
        anims = {a.get_name(): a for a in skin.get_editor_property("animations")}
        chosen = [next(a for n, a in anims.items() if n.startswith(x)) for x in MOTIONS]
        actor = eas.spawn_actor_from_class(unreal.GaussianSplatSkinnedActor, unreal.Vector(ORIGIN[p], 0, 100), unreal.Rotator(0, 0, 0))
        actor.set_skin_asset(skin); actor.set_actor_label(p)
        for c in actor.get_components_by_class(unreal.GaussianSplatComponent):
            log(f"{p} comp {c.get_name()} mode {c.get_editor_property('render_mode')} detail {c.get_editor_property('hybrid_sh_detail')}")
        actor.set_is_temporarily_hidden_in_editor(True)
        actors[p] = actor
        tr = seq.add_possessable(actor).add_track(unreal.MovieSceneSkeletalAnimationTrack)
        t = 0; segs = []
        for mi, a in enumerate(chosen):
            n = int(round(a.get_play_length() * 30)); segs.append(t)
            for _ in range(REPEAT[mi]):   # the run cycle is only ~0.7 s: play it 3 times
                s = tr.add_section(); s.set_range(t, t + n)
                pr = s.get_editor_property("params"); pr.set_editor_property("animation", a); s.set_editor_property("params", pr)
                t += n
        total = max(total, t)
    seq.set_playback_start(0); seq.set_playback_end(total)
    LSE.open_level_sequence(seq)
    ks = list(range(total))
    st.update({"actors": actors, "total": total, "ks": ks, "phase": "shots"})
    open(SHOTS + "\\meta_%s.json" % PERSON, "w").write(json.dumps({"total": total, "segs": segs, "motions": MOTIONS}))
    log(f"sequence {total} frames, shots {len(ks)}")
CAM = (130.0, 460.0, math.degrees(math.atan2(-460.0, -130.0)))
CAMDIST = 230.0   # cm: full body (child 1.46 m .. feng 1.96 m) inside the 16:9 frame's vertical FOV
CAMZ0 = {}
def cam(p, k):
    v = st["actors"][p].get_component_by_class(unreal.SkeletalMeshComponent).get_socket_location("Hips")
    z = CAMZ0.setdefault(p, v.z)                                            # constant height: no bobbing with the motion
    a = math.atan2(CAM[1], CAM[0])                                          # front (+y side), follows the hips in x/y
    x, y = v.x + CAMDIST * math.cos(a), v.y + CAMDIST * math.sin(a)
    unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).set_level_viewport_camera_info(
        unreal.Vector(x, y, z), unreal.Rotator(roll=0, pitch=0, yaw=math.degrees(math.atan2(v.y - y, v.x - x))))
def tick(dt):
    if st["phase"] in ("adding", "done", "build"): return
    st["t"] += 1
    if st["phase"] == "rig":
        if all(s.get_editor_property("skeletal_mesh") for s in UNIQUE):
            st["phase"] = "adding"
            for s in UNIQUE: log(f"add animations: '{L.add_animations_to_skin(s, FBX)}'")
            st["phase"], st["t"] = "anims", 0
    elif st["phase"] == "anims":
        if all(len(s.get_editor_property("animations")) >= 1 + len(FBX) for s in UNIQUE) and st["t"] > 30:
            st["phase"] = "build"
            try: build()
            except Exception as e: st["phase"] = "done"; log("FAIL build " + repr(e))
        elif st["t"] > 30000:
            st["phase"] = "done"; log("FAIL anims")
    elif st["phase"] == "shots":
        st["w"] += 1
        if not st.get("started"):
            if st["w"] == 2: LSE.set_current_time(0)
            if st["w"] >= 90: st["started"] = True; st["w"] = 0
            return
        w = st["w"]; p = ORDER[st["slot"]]; k = st["ks"][st["k"]]
        if w == 1:
            if st["k"] == 0:
                for q, a in st["actors"].items(): a.set_is_temporarily_hidden_in_editor(q != p)
                set_light(k)
            LSE.set_current_time(k)
        if w == 20: cam(p, k)                       # v3 12:20: same waits as rec_sbfeng.py (pose + socket settle)
        elif w == 45: unreal.AutomationLibrary.take_high_res_screenshot(1280, 720, SHOTS + "\\%s_f%04d.png" % (p, k))
        elif w == 65:
            st["w"] = 0; st["k"] += 1
            if st["k"] >= len(st["ks"]):
                st["k"] = 0; st["slot"] += 1; log("slot done " + p)
                if st["slot"] >= len(ORDER):
                    st["phase"] = "done"; log("SHOTS DONE " + TAG)
                    open(SHOTS + "\\done_%s.txt" % PERSON, "w").write(str(len(st["ks"])))
                    unreal.SystemLibrary.quit_editor()
h = unreal.register_slate_post_tick_callback(tick)
