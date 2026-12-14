# 交接：Make-It-Animatable × grandma 測試（2026-12-10，從 Windows 端 Claude Code 轉來）

請以繁體中文（台灣用語）回覆使用者。

## 目標
1. 在本機 WSL Ubuntu-22.04 建立並執行 https://github.com/jasongzy/Make-It-Animatable
2. 用 grandma 資料測試
3. 確認輸出是 3DGS 還是其他格式

## 已確認的結論（不需重查）
- **本專案不做「照片→3D 重建」**，它是自動綁骨架（auto-rigging）：輸入既有 3D 角色，輸出可動畫的模型。
- 輸出格式（見 `app.py:603-612`）：
  - 輸入網格（glb/obj/fbx…）→ 綁骨＋動畫的 **`.fbx`**，外加 `.glb` 預覽（joints/bw/rest 等）
  - 輸入 3DGS（只收 `.ply`，`is_gs=True`）→ **`.blend`**（需 `util/3dgs-render-blender-addon` 開啟）＋ `rest_lbs.ply`（T-pose 的 3DGS）
- 輸出目錄 = 輸入檔旁邊、以輸入檔名命名的資料夾 → 先把輸入複製到工作目錄再跑，別寫進原始資料夾。
- 若輸入旁有同名 `.ply`，`prepare_input` 會優先讀 `.ply`。

## grandma 資料
- 位置：`/mnt/d/fbody_3dgs/data_grandma/grandma/`（原 zip：`/mnt/d/fbody_3dgs/grandma.zip`）
- 24 組姿勢（21285…21317），每組：
  - `Data/jpg/`：約 70 張多視角照片
  - `Data/Model/Model.obj` + `Model.mtl` + `Model.jpg`：已用攝影測量重建好的貼圖網格（約 6.2 萬頂點／12.3 萬面，座標看起來是公分級，例如 -77, 5, -51）
  - `snapshots/<id>.png`：預覽圖
- 21285 預覽：穿和服的長者、一手抬起（非 T-pose），**左下有一塊飄浮碎片**，建議先移除小連通元件再輸入。
- 測試策略：拿 `Model.obj` 當網格輸入（照片無法直接進本專案）。要 3DGS 版需另用 COLMAP + 3DGS 訓練出 `.ply` 再用 `--gs`。

## WSL 環境現況
- 專案：`~/fbody_3dgs/Make-It-Animatable`（已 `--recursive` clone，子模組 auto_rig_pro / 3dgs-render-blender-addon 已就緒）
- `util/FBX2glTF`（Linux v0.9.7）已下載並 chmod +x
- conda env：`~/miniconda3/envs/mia`（Python 3.11）
- **依賴已裝齊並驗證**（2026-12-10）：torch 2.1.2+cu121（CUDA 可用）、bpy 4.3.0、pytorch3d 0.7.7、torch-cluster 1.6.3、trimesh 5.2.4、huggingface_hub 2.6.0
- 注意：pip 裝到 **gradio 6.33.0**（requirements 只寫 >=5.25），專案依 gradio 5 撰寫；若 import app 或 gr.Success / gr.Info 報錯，執行 `~/miniconda3/envs/mia/bin/pip install "gradio~=5.25"`
- GPU：RTX 4090 24GB，WSL 內 nvidia-smi 正常；RAM 47GB

## 尚未完成的步驟
1. （已完成）依賴驗證：`python -c "import torch, bpy, pytorch3d, torch_cluster; print(torch.cuda.is_available())"`
2. 下載權重與資料（在 repo 根目錄，用 mia env 的 `hf`）：
   ```bash
   hf download jasongzy/Make-It-Animatable --include 'output/best/new/**' --local-dir .
   hf download jasongzy/Make-It-Animatable --include 'data/**' --local-dir .
   hf download jasongzy/Mixamo --repo-type dataset --include 'bones*.fbx' 'animation/**' --local-dir data/Mixamo
   ```
   （Mixamo dataset 可能需要 `hf auth login` 並在 HF 頁面同意條款）
3. 準備輸入：例如 `mkdir -p ~/fbody_3dgs/mia_work/21285 && cp /mnt/d/fbody_3dgs/data_grandma/grandma/21285/Data/Model/Model.* ~/fbody_3dgs/mia_work/21285/`，視需要移除飄浮碎片（trimesh `split` 保留最大元件，注意保留貼圖 UV）。
4. 執行（不開 Gradio，主執行緒直接跑 `_pipeline`，避免子執行緒走 os.system 分支）：
   ```bash
   cd ~/fbody_3dgs/Make-It-Animatable
   ~/miniconda3/envs/mia/bin/python run_headless.py --input ~/fbody_3dgs/mia_work/21285/Model.obj
   # 靜態 T-pose：加 --no-anim；腿/手貼近身體可試 --normal
   ```
5. 檢查輸出（`~/fbody_3dgs/mia_work/21285/Model/`）：`Model.fbx`、`Model.glb`、`rest.glb`、`bw.glb`、`joints.glb` 等，向使用者回報格式與品質，必要時複製回 `/mnt/d/fbody_3dgs/` 方便 Windows 檢視。

## 已知風險
- 和服下襬包住雙腿 → 腿部骨架／權重可能不準
- 非 T-pose → 需 `reset_to_rest=True`（run_headless.py 預設開）

## 進度更新（2026-12-10，WSL 端）
- 專案已移到 `~/fbody_3dgs/Make-It-Animatable`；權重、data、Mixamo（bones*.fbx、animation/）已下載
- `run_headless.py` 已修正可在 gradio 6.33 下執行（補 Gradio 元件佔位、LocalContext 設 None）；結束時 bpy 會 segfault，但輸出已完整寫出
- 網格綁骨：`~/fbody_3dgs/mia_work/21285/grandma_21285/`（.fbx 已驗證）
- 照片 → 3DGS：`~/fbody_3dgs/gs_grandma/`（colmap_21285.sh → train_21285.sh；carve_gs.py 摳人＋轉正）
- 3DGS 綁骨：`~/fbody_3dgs/mia_work/21285_gs/grandma_21285_gs/`
- 報告分析腳本與圖：`~/fbody_3dgs/report/`；成果副本：`D:\fbody_3dgs\results_21285`
