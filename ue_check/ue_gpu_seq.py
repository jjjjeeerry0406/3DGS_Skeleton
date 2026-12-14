"""Runs INSIDE Unreal Editor (ms_3dgs_pbr) -- started by run_ue_gpu.sh.

GPU cost of playing a GS 4D Sequence level (made by run_ue_seq.sh). One CSV-profiler capture per phase
(Saved/Profiling/CSV, columns FrameTime / RenderThreadTime / GPUTime / GPU/<pass>), phase start/end wall
times go to <out_dir>/phases.json so run_ue_gpu.sh can line them up with nvidia-smi samples (VRAM, util).
Phases (each `ticks` editor frames):
  empty   : the splat actor hidden (baseline of the scene + editor)
  static  : the sequence parked on frame 0
  load    : first pass over every frame (frames uploaded to the GPU)
  play30  : the component's own 30 fps loop, all frames resident
  step    : a new frame every tick (frames resident) = worst case switch rate
cfg.json: map, out_dir, cam_label
"""
import json
import os
import sys
import time

import unreal

cfg = json.load(open(sys.argv[-1]))
log = lambda m: unreal.log(f"[ue_gpu] {m}")
cmd = lambda c: unreal.SystemLibrary.execute_console_command(None, c)
os.makedirs(cfg["out_dir"], exist_ok=True)
for c in ("t.MaxFPS 0", "r.VSync 0", "r.GPUCsvStatsEnabled 1", "csv.NamedEvents 0"):
    cmd(c)
les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
les.load_level(cfg["map"])
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
actors = eas.get_all_level_actors()
seq = next(a.get_component_by_class(unreal.GS4DSequenceComponent) for a in actors
           if a.get_component_by_class(unreal.GS4DSequenceComponent))
owner = seq.get_owner()
cam = next(a for a in actors if a.get_actor_label() == cfg["cam_label"])
try:
    les.pilot_level_actor(cam)
except Exception as e:
    log(f"pilot: {e}")
n = seq.get_total_frames()
splat = owner.get_component_by_class(unreal.GaussianSplatComponent)
seq.stop()
seq.go_to_frame(0)

PHASES = [("warmup", 300), ("empty", 600), ("static", 600), ("load", n), ("settle", 120),
          ("play30", 900), ("step", 600)]
REC = {"empty", "static", "load", "play30", "step"}
st = {"p": 0, "t": 0, "k": 0}
marks = {}
counts = {}


def enter(name):
    if name == "empty":
        owner.set_is_temporarily_hidden_in_editor(True)
    if name == "static":
        owner.set_is_temporarily_hidden_in_editor(False)
        seq.go_to_frame(0)
    if name == "play30":
        seq.go_to_frame(0)
        seq.play()
    if name == "step":
        seq.stop()
    if name in REC:
        cmd("csvprofile start")
        marks[name] = {"t0": time.time()}


def leave(name):
    if name in REC:
        cmd("csvprofile stop")
        marks[name]["t1"] = time.time()
        marks[name]["ticks"] = counts.get(name, 0)


def on_tick(dt):
    name, length = PHASES[st["p"]]
    if st["t"] == 0:
        enter(name)
    counts[name] = counts.get(name, 0) + 1
    if name in ("load", "step"):
        seq.go_to_frame(st["k"] % n)
        st["k"] += 1
    st["t"] += 1
    if st["t"] >= length:
        leave(name)
        st["p"] += 1
        st["t"] = 0
        if name == "load":
            st["k"] = 0
        if st["p"] >= len(PHASES):
            seq.stop()
            out = {"frames": n, "splats_frame0": splat.get_splat_count(), "order": [p for p, _ in PHASES if p in REC],
                   "phases": marks}
            json.dump(out, open(os.path.join(cfg["out_dir"], "phases.json"), "w"), indent=1)
            log(json.dumps(out))
            unreal.unregister_slate_post_tick_callback(handle)
            st["quit"] = time.time()
            unreal.register_slate_post_tick_callback(quit_later)


def quit_later(dt):  # let the CSV writer flush the last file
    if time.time() - st["quit"] > 5:
        unreal.SystemLibrary.quit_editor()


handle = unreal.register_slate_post_tick_callback(on_tick)
