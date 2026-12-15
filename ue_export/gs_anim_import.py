"""
Add animations (Mixamo-style FBX) to a 3DGS rig imported with gs_blend_export.py.

Run by the GaussianSplatting editor plugin ("Add Animations..." on a Gaussian Splat skin asset):
  blender.exe -b <rig_capture.blend> --factory-startup --python gs_anim_import.py --
              --out <dir> --mia-rest <rest_mia.json> [--in-place 1] --anim <a.fbx> [--anim <b.fbx> ...]

rig_capture.blend holds the rig's armature (rest = captured pose) and every animation added so
far. Each FBX is retargeted onto it by bone name (mixamorig:Hips == Hips == mixamorig1:Hips):
  - rotations: the source bone's world rotation relative to the source T-pose, applied to the
    rig bone's rotation in MIA's T-pose (rest_mia.json); both skeletons are first turned to face
    the same way (hips left-right axis);
  - hips position: the source hips displacement scaled by the hips-height ratio (horizontal part
    dropped with --in-place 1); other joints keep the rig's own bone lengths.
The new actions are saved back into rig_capture.blend (each keeps its source frame rate in the
"gs_fps" property), and every new action is written to its own <action>.fbx (armature + that
action, timeline = action range, scene fps = the action's fps). Unreal imports those as
animations only, onto the existing Skeleton.
"""
import bpy, sys, os, json
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gs_blend_export as gx  # noqa: E402

log = lambda *a: print("[gs_anim_import]", *a, flush=True)


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    out = {"out": None, "mia_rest": None, "in_place": "0", "anim": []}
    i = 0
    while i < len(argv):
        k = argv[i].lstrip("-").replace("-", "_")
        if k in out and i + 1 < len(argv):
            if k == "anim":
                out["anim"].append(argv[i + 1])
            else:
                out[k] = argv[i + 1]
            i += 2
        else:
            i += 1
    if not out["out"] or not out["mia_rest"] or not out["anim"]:
        raise SystemExit("usage: -- --out <dir> --mia-rest <json> --anim <fbx> [--anim <fbx> ...]")
    return out


def norm(name):
    return name.split(":")[-1].lower()


# Unreal Mannequin / MetaHuman body skeleton -> Mixamo names (UE5: spine_01..05, UE4: spine_01..03)
UE_MAP = {"pelvis": "hips", "spine_01": "spine", "neck_01": "neck", "head": "head"}
for _s, _S in (("l", "left"), ("r", "right")):
    UE_MAP.update({f"clavicle_{_s}": f"{_S}shoulder", f"upperarm_{_s}": f"{_S}arm",
                   f"lowerarm_{_s}": f"{_S}forearm", f"hand_{_s}": f"{_S}hand",
                   f"thigh_{_s}": f"{_S}upleg", f"calf_{_s}": f"{_S}leg",
                   f"foot_{_s}": f"{_S}foot", f"ball_{_s}": f"{_S}toebase"})


def source_names(src):
    """normalised Mixamo-style name -> source bone name (Mixamo names, or the UE/MetaHuman map)."""
    names = {norm(b.name): b.name for b in src.data.bones}
    if "hips" in names:
        return names, False
    out = {}
    for b in src.data.bones:
        k = UE_MAP.get(b.name.lower())
        if k:
            out[k] = b.name
    low = {b.name.lower(): b.name for b in src.data.bones}
    if "spine_05" in low:                       # UE5 Manny / MetaHuman
        out["spine1"], out["spine2"] = low["spine_03"], low["spine_05"]
    elif "spine_03" in low:                     # UE4 Mannequin
        out["spine1"], out["spine2"] = low["spine_02"], low["spine_03"]
    return out, True


def shortest_arc(a, b):
    a = a / np.linalg.norm(a); b = b / np.linalg.norm(b)
    v = np.cross(a, b); c = float(np.dot(a, b))
    if np.linalg.norm(v) < 1e-9:
        return np.eye(3) if c > 0 else -np.eye(3)
    K = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + K + K @ K * (1.0 / (1.0 + c))


def rot3(m):
    return np.array(m.to_3x3().normalized(), dtype=np.float64)


def facing_frame(heads):
    """Right-handed frame: x = hips left-right (horizontal), z = world up."""
    x = heads["leftupleg"] - heads["rightupleg"]
    x[2] = 0.0
    x /= np.linalg.norm(x)
    z = np.array([0.0, 0.0, 1.0])
    return np.stack([x, np.cross(z, x), z], 1)


def retarget(arm, mia, src, act, in_place):
    scene = bpy.context.scene
    tbones = list(arm.data.bones)
    tnames = {norm(b.name): b.name for b in tbones}
    snames, mapped = source_names(src)
    missing = [tnames[k] for k in tnames if k not in snames]
    if missing:
        raise SystemExit(f"source skeleton lacks bones {missing}")
    # reference rests
    R0 = {b.name: np.array(mia["bones"][b.name]["matrix"])[:3, :3] for b in tbones}
    h0 = {b.name: np.array(mia["bones"][b.name]["matrix"])[:3, 3] for b in tbones}
    for n in R0:
        u, _, vt = np.linalg.svd(R0[n]); R0[n] = u @ vt
    hc = {b.name: np.array(arm.matrix_world @ b.head_local) for b in tbones}       # captured rest
    s_rest = {k: src.matrix_world @ src.data.bones[v].matrix_local for k, v in snames.items()}
    s_rest_R = {k: rot3(m) for k, m in s_rest.items()}
    s_rest_h = {k: np.array(m.translation) for k, m in s_rest.items()}
    t_heads = {norm(n): h0[n] for n in h0}
    A = facing_frame(t_heads) @ facing_frame(s_rest_h).T                           # source world -> target world
    k_t = t_heads["hips"][2] - min(v[2] for v in t_heads.values())
    k_s = s_rest_h["hips"][2] - min(s_rest_h[k][2] for k in tnames)
    scale = k_t / k_s if k_s > 1e-6 else 1.0
    # Source rest not a T-pose (e.g. Mannequin / MetaHuman A-pose): turn each source rest bone so
    # its direction (head -> mapped child head) matches the MIA T-pose direction; leaf bones
    # (hands, head, toes) inherit the parent's correction.
    tchild = {}
    for b in tbones:
        for c in b.children:
            if norm(c.name) in snames:
                tchild.setdefault(b.name, c.name)
    corr = {}
    for b in sorted(tbones, key=lambda b: 0 if b.parent is None else len(b.parent_recursive)):
        k = norm(b.name)
        if b.name in tchild:
            kc = norm(tchild[b.name])
            corr[k] = shortest_arc(s_rest_h[kc] - s_rest_h[k], A.T @ (h0[tchild[b.name]] - h0[b.name]))
        else:
            corr[k] = corr.get(norm(b.parent.name), np.eye(3)) if b.parent else np.eye(3)
    worst = max(np.degrees(np.arccos(np.clip((np.trace(C) - 1) / 2, -1, 1))) for C in corr.values())
    if mapped or worst > 15.0:
        s_rest_R = {k: corr[k] @ s_rest_R[k] for k in corr}
        log(f"source rest is not a T-pose (max {worst:.0f} deg, {'UE/MetaHuman names' if mapped else 'Mixamo names'}): rest corrected to MIA T-pose")
    arm_scale = float(np.mean(np.array(arm.matrix_world.to_scale())))
    depth = lambda b: 0 if b.parent is None else 1 + depth(b.parent)
    order = sorted(tbones, key=depth)
    offs = {}
    for b in order:
        if b.parent is not None:
            p = b.parent.name
            d0 = h0[b.name] - h0[p]
            L = np.linalg.norm(hc[b.name] - hc[p])
            n0 = np.linalg.norm(d0)
            offs[b.name] = R0[p].T @ (d0 / n0 * L if n0 > 1e-9 else d0)
    f0, f1 = int(round(act.frame_range[0])), int(round(act.frame_range[1]))
    gx.set_action(src, act)
    frames = []
    hips_s = snames["hips"]
    for f in range(f0, f1 + 1):
        scene.frame_set(f)
        W = {}
        for b in order:
            pb = src.pose.bones[snames[norm(b.name)]]
            Ms = src.matrix_world @ pb.matrix
            D = A @ (rot3(Ms) @ s_rest_R[norm(b.name)].T) @ A.T
            R = D @ R0[b.name]
            if b.parent is None:
                hs = np.array((src.matrix_world @ src.pose.bones[hips_s].matrix).translation)
                d = A @ (hs - s_rest_h["hips"]) * scale
                if in_place:
                    d[0] = d[1] = 0.0
                h = h0[b.name] + d
            else:
                Rp, hp = W[b.parent.name]
                h = hp + Rp @ offs[b.name]
            W[b.name] = (R, h)
        mats = {}
        for n, (R, h) in W.items():
            M = Matrix.Identity(4)
            Rs = R * arm_scale          # world bone matrices carry the armature object's scale
            for r in range(3):
                for c in range(3):
                    M[r][c] = Rs[r, c]
                M[r][3] = h[r]
            mats[n] = M
        frames.append(mats)
    return f0, frames, scale


def main():
    args = parse_args()
    out_dir = args["out"]
    os.makedirs(out_dir, exist_ok=True)
    rig_blend = bpy.data.filepath
    with open(args["mia_rest"], encoding="utf-8") as f:
        mia = json.load(f)
    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    if arm.animation_data is None:
        arm.animation_data_create()
    in_place = args["in_place"] not in ("0", "", "false", "False")
    scene = bpy.context.scene
    rig_fps, rig_fps_base = scene.render.fps, scene.render.fps_base
    added = []
    for path in args["anim"]:
        name = os.path.splitext(os.path.basename(path))[0]
        before_objs, before_acts = set(bpy.data.objects), set(bpy.data.actions)
        bpy.ops.import_scene.fbx(filepath=path, automatic_bone_orientation=False)
        new_objs = [o for o in bpy.data.objects if o not in before_objs]
        src = next((o for o in new_objs if o.type == "ARMATURE"), None)
        act = src.animation_data.action if src is not None and src.animation_data else None
        if act is None:
            for o in new_objs:
                bpy.data.objects.remove(o, do_unlink=True)
            raise SystemExit(f"no armature animation in {path}")
        src_fps = scene.render.fps / scene.render.fps_base          # the FBX importer sets the file's rate
        f0, frames, scale = retarget(arm, mia, src, act, in_place)
        for o in new_objs:
            bpy.data.objects.remove(o, do_unlink=True)
        for a in list(bpy.data.actions):
            if a not in before_acts:
                bpy.data.actions.remove(a)
        gx.rekey_actions(arm, [(name, f0, frames)])
        bpy.data.actions[name].use_fake_user = True
        bpy.data.actions[name]["gs_fps"] = float(src_fps)
        scene.render.fps, scene.render.fps_base = rig_fps, rig_fps_base
        log(f"added '{name}': frames {f0}-{f0 + len(frames) - 1} @ {src_fps:g} fps, hips scale {scale:.3f}, in place {in_place}")
        added.append(name)
    for a in bpy.data.actions:
        a.use_fake_user = True
    gx.set_action(arm, None)
    bpy.ops.wm.save_as_mainfile(filepath=rig_blend, compress=True)
    log(f"saved {rig_blend}: actions {[a.name for a in bpy.data.actions]}")
    # One FBX per new action, written exactly like the rig itself (gs_blend_export.export_fbx):
    # stacks "0_rest_pose" (sorted first, so FBX time 0 == bind pose; otherwise Unreal rebinds the
    # skeleton to that frame's pose and the animation no longer matches the splats) + the action,
    # exported with no active action and an identity pose. Scene fps = the action's own rate.
    files = []
    for name in added:
        bpy.ops.wm.open_mainfile(filepath=rig_blend)
        scene = bpy.context.scene
        arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
        act = bpy.data.actions[name]
        fps = float(act.get("gs_fps", rig_fps / rig_fps_base))
        f0, f1 = int(round(act.frame_range[0])), int(round(act.frame_range[1]))
        if arm.animation_data:
            gx.set_action(arm, None)
        for a in list(bpy.data.actions):
            if a.name != name:
                bpy.data.actions.remove(a)
        gx.add_rest_action(arm)
        gx.set_action(arm, None)
        for pb in arm.pose.bones:
            pb.rotation_mode = "QUATERNION"
            pb.location = (0, 0, 0); pb.rotation_quaternion = (1, 0, 0, 0); pb.scale = (1, 1, 1)
        scene.render.fps, scene.render.fps_base = int(round(fps)), 1.0
        scene.frame_set(0)
        bpy.context.view_layer.update()
        sub = os.path.join(out_dir, name)
        os.makedirs(sub, exist_ok=True)
        gx.export_fbx(sub, arm)
        fbx = os.path.join(sub, name + ".fbx")
        if os.path.exists(fbx):
            os.remove(fbx)
        os.rename(os.path.join(sub, "rig.fbx"), fbx)
        files.append({"action": name, "fbx": name + "/" + name + ".fbx", "start": f0, "end": f1, "fps": fps})
        log(f"wrote {fbx}: stacks ['0_rest_pose', '{name}'], frames {f0}-{f1} @ {fps:g} fps")
    with open(os.path.join(out_dir, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump({"version": 3, "kind": "animations", "rig_blend": rig_blend, "added": added,
                   "files": files}, f, ensure_ascii=False, indent=1)
    log("DONE")


if __name__ == "__main__":
    try:
        main()
    except SystemExit as e:
        if e.code not in (None, 0):
            print("[gs_anim_import] ERROR:", e.code, flush=True)
            sys.stdout.flush()
            os._exit(2)
        raise
    except Exception:
        import traceback
        traceback.print_exc()
        sys.stdout.flush()
        os._exit(3)
