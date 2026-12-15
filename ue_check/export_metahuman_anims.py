"""Export UE5 Mannequin (MetaHuman-compatible body skeleton) animations to FBX for Add Animations.
Copy Engine/../Templates/TemplateResources/High/Characters/Content/Mannequins into a test project's
Content/Characters/, enable PythonScriptPlugin, then run headless:
  UnrealEditor-Cmd.exe <test.uproject> -run=pythonscript -script=export_metahuman_anims.py -nullrhi -unattended
"""
import unreal, os
OUT = r"D:\fbody_3dgs\anims\metahuman"
os.makedirs(OUT, exist_ok=True)
names = ["Unarmed/MM_Idle","Unarmed/Walk/MF_Unarmed_Walk_Fwd","Unarmed/Jog/MF_Unarmed_Jog_Fwd","Unarmed/Jump/MM_Jump","Unarmed/Attack/MM_Attack_01","Unarmed/Attack/MM_Attack_02","Unarmed/Jump/MM_Dash","Death/MM_Death_Front_01"]
for n in names:
    path = "/Game/Characters/Mannequins/Anims/" + n
    a = unreal.load_asset(path)
    if a is None:
        unreal.log_warning("[GSEXP] missing " + path); continue
    t = unreal.AssetExportTask()
    t.object = a; t.filename = os.path.join(OUT, os.path.basename(n) + ".fbx")
    t.automated = True; t.prompt = False; t.replace_identical = True
    t.exporter = unreal.AnimSequenceExporterFBX()
    o = unreal.FbxExportOption(); o.export_morph_targets = False; o.export_preview_mesh = False
    t.options = o
    ok = unreal.Exporter.run_asset_export_task(t)
    unreal.log("[GSEXP] %s -> %s %s frames=%d" % (path, t.filename, ok, unreal.AnimationLibrary.get_num_frames(a)))
