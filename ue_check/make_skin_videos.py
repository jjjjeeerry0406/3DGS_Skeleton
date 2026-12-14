"""mp4 per animation from the vid_<anim>_NNNN.png frames written by ue_skin_test.py.
usage: make_skin_videos.py <out dir> <ffmpeg>"""
import glob
import json
import os
import subprocess
import sys

out, ff = sys.argv[1:3]
rep = json.load(open(os.path.join(out, "report.json")))
for anim, step in rep.get("video_step", {}).items():
    frames = sorted(glob.glob(os.path.join(out, f"vid_{anim}_*.png")))
    if len(frames) < 2:
        continue
    fps = 30.0 / step
    mp4 = os.path.join(out, f"{anim}.mp4")
    subprocess.run([ff, "-y", "-loglevel", "error", "-framerate", f"{fps:.4f}", "-pattern_type", "glob",
                    "-i", os.path.join(out, f"vid_{anim}_*.png"),
                    "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2", "-r", "30", "-pix_fmt", "yuv420p", mp4], check=True)
    print("video", mp4, len(frames), "frames at", round(fps, 2), "fps")
