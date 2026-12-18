"""2026-12-18 pbr1218: old MatSpray PBR vs new p1218 PBR (GVM + --matte_only), camera orbits 360 deg in the capture pose (from rec_orbit5_tpl).
2026-12-17 orbit5 (v3 11:45: camera orbits the person 360 deg with the light fixed, full body framed; v2: only the shot actor visible, short waits, imports saved): snowbaby / feng / child_r30 (new PBR) + ashin / 21285 re-record (upright SH + hybrid).
Light-orbit video: ashin / 21285 / child x (SH, SH+PBR hybrid, MatSpray PBR), plugin defaults. Plugin-default check (2026-12-16 auto CaptureIlluminance + Auto->PBR for hybrid): nothing is set on the components.
A = ashin SH+PBR hybrid, S = ashin SH only.
A = ashin SH-geometry PBR, HybridSHDetail 1 (default: albedo from SH colour)
B = ashin SH-geometry PBR, HybridSHDetail 0 (albedo = MatSpray only)
C = ashin old MatSpray PBR (MatSpray geometry), HybridSHDetail 1
Frames 0..ROT-1: capture pose, directional light yaw turns 360 deg. Then kick with the light fixed."""
import json, os, math, unreal
TAG = "pbr1218"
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
SLOTS = {"feng_OLD": R + r"\results_feng\rig_pbr\feng_pbr_dance_spin.blend",
         "feng_NEW": R + r"\results_feng_p1218\rig_pbr\feng_p1218_pbr_dance_spin.blend",
         "snowbaby_OLD": R + r"\results_snowbaby\rig_pbr\snowbaby_pbr_dance_spin.blend",
         "snowbaby_NEW": R + r"\results_snowbaby_p1218\rig_pbr\snowbaby_p1218_pbr_dance_spin.blend",
         "child_OLD": R + r"\results_child_r30\rig_pbr\child_r30_pbr_dance_spin.blend",
         "child_NEW": R + r"\results_child_p1218\rig_pbr\child_p1218_pbr_dance_spin.blend"}
SLOTS = {k: v for k, v in SLOTS.items() if k.startswith(PERSON + "_") and os.path.exists(v)}   # one person per editor session
DETAIL = {k: 1.0 for k in SLOTS}
ORIGIN = {k: 1500.0 * i for i, k in enumerate(SLOTS)}
CAMSCALE = 0.55; CAMZ = 95
ROT = 180; PITCH = -35.0; FIXED_YAW = 60.0
DEST = "/Game/PBRLight_" + TAG + "_" + PERSON
FBX = [R + r"\anims\more\kick_3ad27f04.fbx"]
SHOTS = R + r"\ue_rm_test\work\pbr_light_" + TAG
os.makedirs(SHOTS, exist_ok=True)
def log(m): unreal.log("[GSREC] " + str(m))
# 2026-12-17 fix (rec_motion_tpl.py): editor throttles when not in the foreground -> set CDO + console vars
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
    actors = {}; total = ROT
    for p, skin in skins.items():
        anims = {a.get_name(): a for a in skin.get_editor_property("animations")}
        kick = next(a for n, a in anims.items() if n.startswith("kick"))
        actor = eas.spawn_actor_from_class(unreal.GaussianSplatSkinnedActor, unreal.Vector(ORIGIN[p], 0, 100), unreal.Rotator(0, 0, 0))
        actor.set_skin_asset(skin); actor.set_actor_label(p)
        for c in actor.get_components_by_class(unreal.GaussianSplatComponent):
            log(f"{p} comp {c.get_name()} mode {c.get_editor_property('render_mode')} detail {c.get_editor_property('hybrid_sh_detail')}")
        actor.set_is_temporarily_hidden_in_editor(True)
        actors[p] = actor
        tr = seq.add_possessable(actor).add_track(unreal.MovieSceneSkeletalAnimationTrack)
        n = int(round(kick.get_play_length() * 30))
        s = tr.add_section(); s.set_range(ROT, ROT + n)
        pr = s.get_editor_property("params"); pr.set_editor_property("animation", kick); s.set_editor_property("params", pr)
        total = max(total, ROT + n)
    seq.set_playback_start(0); seq.set_playback_end(total)
    LSE.open_level_sequence(seq)
    ks = [0, 45, 90, 135] if PROBE else list(range(ROT))
    st.update({"actors": actors, "total": total, "ks": ks, "phase": "shots"})
    open(SHOTS + "\\meta.json", "w").write(json.dumps({"rot": ROT, "total": total, "ks": ks}))
    log(f"sequence {total} frames, shots {len(ks)}")
CAM = (130.0, 460.0, math.degrees(math.atan2(-460.0, -130.0)))
CAMDIST = 230.0   # cm: full body (child 1.46 m .. feng 1.96 m) inside the 16:9 frame's vertical FOV
def cam(p, k):
    v = st["actors"][p].get_component_by_class(unreal.SkeletalMeshComponent).get_socket_location("Hips")
    a = math.atan2(CAM[1], CAM[0]) + math.radians(k * 360.0 / ROT)      # start in front (+y side), turn 360 deg
    x, y = v.x + CAMDIST * math.cos(a), v.y + CAMDIST * math.sin(a)
    unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).set_level_viewport_camera_info(
        unreal.Vector(x, y, v.z), unreal.Rotator(roll=0, pitch=0, yaw=math.degrees(math.atan2(v.y - y, v.x - x))))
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
            if st["slot"] == 0: LSE.set_current_time(k); set_light(k)
            for q, a in st["actors"].items(): a.set_is_temporarily_hidden_in_editor(q != p)   # only the shot's actor is drawn
        if w == 4: cam(p, k)
        elif w == 14: unreal.AutomationLibrary.take_high_res_screenshot(1280, 720, SHOTS + "\\%s_f%04d.png" % (p, k))
        elif w == 20:
            st["w"] = 0; st["slot"] += 1
            if st["slot"] >= len(ORDER):
                st["slot"] = 0; st["k"] += 1
                if st["k"] >= len(st["ks"]):
                    st["phase"] = "done"; log("SHOTS DONE " + TAG)
                    open(SHOTS + "\\done_%s.txt" % PERSON, "w").write(str(len(st["ks"])))
                    unreal.SystemLibrary.quit_editor()
h = unreal.register_slate_post_tick_callback(tick)
