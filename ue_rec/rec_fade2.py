"""2026-12-17 fade test: ashin SH + PBR side by side, kick -> arm_gesture -> MM_Jump; every 2nd frame recorded twice in
one session, 3 passes: 'before' (no fade), 'v1' (fade all bones 4 cm smooth = first Unreal test), 'v2' (limb-clean weights +
foreign-only spread 2.5 cm + hard cut)."""
import json, os, unreal
BLENDS = {"sh": r"D:\fbody_3dgs\results_ashin\rig_3dgs\ashin_gs_multi.blend",
          "pbr": r"D:\fbody_3dgs\results_ashin\rig_pbr\ashin_pbr_multi.blend"}
DEST = "/Game/FadeRec"
FBX = [r"D:\fbody_3dgs\anims\more\kick_3ad27f04.fbx", r"D:\fbody_3dgs\anims\more\arm_gesture_9e089656.fbx",
       r"D:\fbody_3dgs\anims\metahuman\MM_Jump.fbx"]
PREFIX = ["kick", "arm_gesture", "MM_Jump"]
SHOTS = r"D:\fbody_3dgs\ue_rm_test\work\fade_video2\frames"
OUT = r"D:\fbody_3dgs\ue_rm_test\work\fade_video2\rec.json"
os.makedirs(SHOTS, exist_ok=True)
def log(m): unreal.log("[GSREC] " + str(m))
# editor throttles to ~3 ticks/s when its window is not in the foreground -> set the CDO + console vars (as rec_motion_tpl.py)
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
skins = {}
for k, path in BLENDS.items():
    task = unreal.AssetImportTask()
    for a, v in (("filename", path), ("destination_path", DEST + "/" + k), ("automated", True), ("replace_existing", True), ("save", False)):
        task.set_editor_property(a, v)
    tools.import_asset_tasks([task])
    skins[k] = next(o for o in task.get_objects() if isinstance(o, unreal.GaussianSplatSkinAsset))
st = {"phase": "rig", "t": 0, "added": [], "k": 0, "w": 0}
res = {}

def build():
    seq = tools.create_asset("FadeRec_Seq", DEST, unreal.LevelSequence, unreal.LevelSequenceFactoryNew())
    seq.set_display_rate(unreal.FrameRate(30, 1))
    actors = {}
    total = 0
    for i, (k, skin) in enumerate(skins.items()):
        anims = {a.get_name(): a for a in skin.get_editor_property("animations")}
        chosen = [next(a for n, a in anims.items() if n.startswith(p)) for p in PREFIX]
        actor = eas.spawn_actor_from_class(unreal.GaussianSplatSkinnedActor, unreal.Vector(-90 + 180 * i, 0, 100), unreal.Rotator(0, 0, 0))
        actor.set_skin_asset(skin); actor.set_actor_label("ashin_" + k)
        actors[k] = actor
        tr = seq.add_possessable(actor).add_track(unreal.MovieSceneSkeletalAnimationTrack)
        t = 0
        for a in chosen:
            n = int(round(a.get_play_length() * 30))
            s = tr.add_section(); s.set_range(t, t + n)
            p = s.get_editor_property("params"); p.set_editor_property("animation", a); s.set_editor_property("params", p)
            t += n
        total = max(total, t)
        res.setdefault("anims", {})[k] = [(a.get_name(), int(round(a.get_play_length() * 30))) for a in chosen]
    seq.set_playback_start(0); seq.set_playback_end(total)
    LSE.open_level_sequence(seq)
    st.update({"actors": actors, "total": total, "phase": "shots"})
    res["frames"] = total
    log(f"sequence {total} frames {res['anims']}")

import math
CAM = (130.0, 460.0, math.degrees(math.atan2(-460.0, -130.0)))
def cam():
    ps = [a.get_component_by_class(unreal.SkeletalMeshComponent).get_socket_location("Hips") for a in st["actors"].values()]
    c = unreal.Vector(sum(p.x for p in ps) / 2, sum(p.y for p in ps) / 2, 95)
    # side-front view, both models in frame (they stand 180 cm apart along Y)
    unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).set_level_viewport_camera_info(
        unreal.Vector(c.x + CAM[0], c.y + CAM[1], c.z + 10), unreal.Rotator(roll=0, pitch=-2, yaw=CAM[2]))

def tick(dt):
    if st["phase"] == "adding":
        return
    st["t"] += 1
    if st["phase"] == "rig":
        if all(s.get_editor_property("skeletal_mesh") for s in skins.values()):
            st["phase"] = "adding"
            for k, s in skins.items():
                err = L.add_animations_to_skin(s, FBX)
                log(f"add animations {k}: '{err}'")
            st["phase"], st["t"] = "anims", 0
    elif st["phase"] == "anims":
        if all(len(s.get_editor_property("animations")) >= 1 + len(FBX) for s in skins.values()) and st["t"] > 30:
            st["phase"] = "build"; build()
        elif st["t"] > 30000:
            st["phase"] = "done"; log("FAIL anims")
    elif st["phase"] == "shots":
        st["w"] += 1
        if not st.get("started") and st["w"] < 300:
            if st["w"] == 2: LSE.set_current_time(0)
            return
        if st["w"] >= 300 and st["k"] == 0 and not st.get("started"):
            st["started"] = True; st["w"] = 1
        if st["w"] == 1:
            ps = st.get("pass", "before")
            cfg = {"before": (False, 4.0, False, False, False), "v1": (True, 4.0, False, False, False), "v2": (True, 2.5, True, True, True)}[ps]
            for a in st["actors"].values():
                c = a.get_component_by_class(unreal.GaussianSplatSkinComponent)
                for k, v in zip(("fade_stretched_splats", "fade_width_cm", "fade_foreign_only", "fade_hard_cut", "clean_limb_weights"), cfg):
                    c.set_editor_property(k, v)
            LSE.set_current_time(st["k"])
        elif st["w"] == 15:
            cam()
        elif st["w"] == 40:
            unreal.AutomationLibrary.take_high_res_screenshot(1280, 720, SHOTS + "\\%s_f%04d.png" % (st.get("pass", "before"), st["k"]))
        elif st["w"] == 58:
            st["k"] += 2; st["w"] = 0
            if st["k"] >= st["total"]:
                nxt = {"before": "v1", "v1": "v2"}.get(st.get("pass", "before"))
                if nxt:
                    log("PASS %s done" % st.get("pass", "before")); st["pass"] = nxt; st["k"] = 0
                else:
                    st["phase"] = "done"; json.dump(res, open(OUT, "w"), indent=0); log("SHOTS DONE")
                    open(SHOTS + "\\..\\done.txt", "w").write("ok")
                    unreal.SystemLibrary.quit_editor()
h = unreal.register_slate_post_tick_callback(tick)
