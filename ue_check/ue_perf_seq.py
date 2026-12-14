"""Runs INSIDE Unreal Editor (ms_3dgs_pbr) -- started by run_ue_perf.sh.

Opens a level made by run_ue_seq.sh and measures, through the editor's own frame delta:
  static   : the sequence parked on frame 0
  cold     : step to a new frame every tick, first pass (frames not yet resident)
  warm     : the same stepping, later passes (frames resident)
  play30   : the component's own 30 fps loop (Play)
plus the game-thread time of each GoToFrame call. Writes <out_dir>/perf.json and quits.
cfg.json: map, out_dir, cam_label
"""
import json
import os
import statistics
import sys
import time

import unreal

cfg = json.load(open(sys.argv[-1]))
log = lambda m: unreal.log(f"[ue_perf] {m}")
os.makedirs(cfg["out_dir"], exist_ok=True)
try:  # keep the editor running at full rate while it is not the foreground window
    perf = unreal.get_default_object(unreal.EditorPerformanceSettings)
    perf.set_editor_property("throttle_cpu_when_not_foreground", False)
except Exception as e:
    log(f"throttle setting: {e}")
unreal.SystemLibrary.execute_console_command(None, "t.MaxFPS 0")
les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
les.load_level(cfg["map"])
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
actors = eas.get_all_level_actors()
seq = next(a.get_component_by_class(unreal.GS4DSequenceComponent) for a in actors
           if a.get_component_by_class(unreal.GS4DSequenceComponent))
cam = next(a for a in actors if a.get_actor_label() == cfg["cam_label"])
try:
    les.pilot_level_actor(cam)
except Exception as e:
    log(f"pilot: {e}")
n = seq.get_total_frames()
splat = seq.get_owner().get_component_by_class(unreal.GaussianSplatComponent)
log(f"{n} frames, splats {splat.get_splat_count()}, budget {seq.get_editor_property('resident_memory_budget_mb')} MB")

PHASES = [("warmup", 400), ("static", 600), ("cold", n), ("warm", 5 * n), ("play30", 600)]
st = {"p": 0, "t": 0, "k": 0}
res = {p: {"dt": [], "call": []} for p, _ in PHASES}


def on_tick(dt):
    name, length = PHASES[st["p"]]
    res[name]["dt"].append(dt)
    if name in ("cold", "warm"):
        t0 = time.perf_counter()
        seq.go_to_frame(st["k"] % n)
        res[name]["call"].append(time.perf_counter() - t0)
        st["k"] += 1
    st["t"] += 1
    if st["t"] >= length:
        st["p"] += 1
        st["t"] = 0
        if st["p"] < len(PHASES) and PHASES[st["p"]][0] == "play30":
            seq.play()
        if st["p"] >= len(PHASES):
            seq.stop()
            out = {"frames": n, "splats": splat.get_splat_count()}
            for p, _ in PHASES[1:]:
                d = sorted(res[p]["dt"])
                c = sorted(res[p]["call"])
                out[p] = {"ticks": len(d), "dt_ms_median": 1000 * statistics.median(d),
                          "dt_ms_p95": 1000 * d[int(0.95 * (len(d) - 1))], "dt_ms_max": 1000 * d[-1],
                          "fps_median": 1 / statistics.median(d)}
                if c:
                    out[p].update(call_ms_median=1000 * statistics.median(c), call_ms_max=1000 * c[-1])
            json.dump(out, open(os.path.join(cfg["out_dir"], "perf.json"), "w"), indent=1)
            log(json.dumps(out))
            unreal.unregister_slate_post_tick_callback(handle)
            unreal.SystemLibrary.quit_editor()


handle = unreal.register_slate_post_tick_callback(on_tick)
