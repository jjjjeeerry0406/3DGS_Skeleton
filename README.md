# 3DGS_Skeleton：多視角照片 → 3DGS 人物模型 → 自動綁骨 → Unreal 動作

以多視角照片重建人物 3D Gaussian Splatting（3DGS）模型，用 [Make-It-Animatable](https://github.com/jasongzy/Make-It-Animatable)（MIA）自動產生 Mixamo 骨架與每個 Gaussian 的蒙皮權重，最後在 Unreal Engine 5.7 中讓 3DGS 模型隨骨架做動作。

## Unreal Viewer

Unreal 端使用的是 **[UE_PBR_VIEWER](https://github.com/jjjjeeerry0406/UE_PBR_VIEWER)**（GaussianSplatting 外掛，UE 5.7，`ms_3dgs_pbr` 專案）的修改版本，本專案新增的功能已推送到該 repo：

- `.blend` 3DGS 骨架檔直接拖進 Content Browser 匯入（背景呼叫 Blender 執行 `gs_blend_export.py`）
- `Gaussian Splat Skinned Actor`：CPU LBS 蒙皮，每幀原地更新 GPU splat buffer
- 匯入後初始狀態 = 影像建模的原始姿勢，不附加動作；動作在 Sequencer 中編輯
- 使用方式見 UE_PBR_VIEWER README 第 11 節

本 repo 的 [ue_export/gs_blend_export.py](ue_export/gs_blend_export.py) 是外掛 `Resources/Blender/gs_blend_export.py` 的副本，方便單獨在 Blender 中測試。

## Unreal 操作畫面

![Unreal 中 3DGS 骨架檔從建模姿勢開始，在 Sequencer 播放跳舞動作](docs/img/ue_skin_demo.gif)

在 [UE_PBR_VIEWER](https://github.com/jjjjeeerry0406/UE_PBR_VIEWER)（UE 5.7）中：`.blend` 骨架檔匯入後拖進場景，初始為照片建模的 A-pose；在 Sequencer 的骨架上加動畫軌道放入跳舞動作。完整錄影（34 秒）：[docs/video/ue_skin_demo.mp4](docs/video/ue_skin_demo.mp4)

### ashin、child 同場播放

![Unreal 中 ashin 與 child 兩個 3DGS 骨架檔在 Sequencer 同時播放跳舞動作](docs/img/ue_skin_ashin_child.gif)

ashin（外套＋長褲）與 child（洋裝，T-pose）兩個 3DGS（SH）骨架檔放在同一場景，各自在 Sequencer 的骨架上加動畫軌道播放跳舞動作。完整錄影（24 秒）：[docs/video/ue_skin_ashin_child.mp4](docs/video/ue_skin_ashin_child.mp4)

### 動作另外匯入（Add Animations，2026-12-15）

`.blend` 骨架檔匯入時只產生 3DGS＋骨架；動作之後在 Content Browser 右鍵 SkinAsset → **Add Animations...** 選 FBX 加入（可多選、可累積），由 `ue_export/gs_anim_import.py` 依骨頭名稱重定向到該人物的骨架。

![匯入骨架檔 → Add Animations → Sequencer 播放 kick → dance_turn](docs/img/ue_add_animations.gif)

完整操作影片（67 秒，含字幕）：[docs/video/ue_add_animations.mp4](docs/video/ue_add_animations.mp4)

### MetaHuman 骨架動作

MetaHuman 身體骨架與 UE5 Manny 相同（pelvis、spine_01~05、upperarm_l…），休息姿勢是 A-pose。`gs_anim_import.py` 會自動辨識 UE/MetaHuman 骨頭名稱並對照到 Mixamo 名稱，再把來源 A-pose 逐骨頭校正成 T-pose 後重定向；Mixamo 動作不受影響。

![ashin 3DGS 播放 MetaHuman（UE5 Manny）動作：Walk → Jog → Attack → Jump](docs/img/ue_metahuman_anims.gif)

完整操作影片（82 秒，含字幕）：[docs/video/ue_metahuman_anims.mp4](docs/video/ue_metahuman_anims.mp4)

| 檢查 | 結果 |
|---|---|
| 來源骨架 vs 重定向後骨架（待機、走路、攻擊，正面＋側面） | 逐幀重疊 |
| UE 匯入後骨頭縮放 / 骨長誤差 | 1.0 / < 0.0001 cm |
| 測試動作（`ue_check/export_metahuman_anims.py` 從引擎內建 Mannequin 匯出） | Idle、Walk、Jog、Jump、Attack 01/02、Dash、Death |

> 影片中的右鍵選單、檔案對話框、Sequencer 選單為插入的截圖（Windows 錄影只錄主視窗）；等待段落加速。

### 根位移：每段動作接續或回到原點（2026-12-15）

帶根位移的動作（走路、慢跑、Dash）預設每段從自己的起點開始。Sequencer 對動畫段落按右鍵 → **Root Motion Position** 可逐段設定：**Continue From Previous Clip**（從上一段結束的水平位置接續）或 **Start At Own Position**（回到原點）；移動段落後按 **Update Root Motion Positions** 重算。ashin 4 個 MetaHuman 動作實測：第 2、4 段接續、第 3 段回原點 → 交界跳動 0／1230／0 cm。

PBR 骨架檔也能用同一流程換動作（ashin PBR 40.8 萬個高斯、22／22 根骨頭綁定，法線跟著骨頭旋轉）：

![ashin PBR：第 30 幀走路、第 75 幀慢跑（接續，約 10 m 外）、第 120 幀攻擊（回到原點）](docs/img/ue_pbr_root_motion.jpg)

## 3DGS＋骨架複合圖（21314）

![3DGS 模型與骨架四視角疊合](docs/img/skeleton_overlay_21314.jpg)

正面、側面、背面、上方四個視角；點為 MIA 預測的關節，線為匯出到 Unreal 的骨頭，22 個關節誤差 ≤ 1.5 cm。由 `ue_check/skel_overlay.py` 產生：

```
python ue_check/skel_overlay.py <gs_blend_export 輸出資料夾> <out.png> [joints.glb | normed.ply mia_joints.npy mia_joint_names.txt]
```

對齊前（左腳趾偏約 30 cm）：[docs/img/skeleton_overlay_21314_before.jpg](docs/img/skeleton_overlay_21314_before.jpg)

## 更多人物：ashin、child（2026-12-14）

同一套流程（`run_3dgs.sh` → `run_mia.sh --gs` → `gs_blend_export.py`）套用到另外兩組人物：

| 人物 | 建模時間（3DGS SH） | PSNR 平均（人物區域） | 人物高斯數 | 骨架檔生成 | 平均一幀（1/30 秒） |
|---|---|---|---|---|---|
| 21314（和服） | 20.7 分 | 31.1 dB（31.7 dB） | 44,690 | 24 秒 | 約 9.4 秒 |
| ashin（外套＋長褲） | 21.2 分 | 30.9 dB（30.3 dB） | 25,750 | 23 秒 | 約 9.6 秒 |
| child（洋裝，T-pose） | 21.9 分 | 31.1 dB（33.7 dB） | 8,958 | 36 秒 | 約 10.0 秒 |

平均一幀 ＝（3DGS（SH）建模＋骨架檔生成）÷（跳舞動作 4.5 秒 × 30 幀）。各次紀錄在 `gs_grandma/ashin_run/`、`gs_grandma/child_run/`。

| ashin | child |
|---|---|
| ![ashin 3DGS＋骨架](docs/img/skeleton_overlay_ashin.jpg) | ![child 3DGS＋骨架](docs/img/skeleton_overlay_child.jpg) |

非 21314 的資料用環境變數指定照片與名稱，並以相機環半徑（1.17 m）換算實際尺寸：

```
SRC=/mnt/d/fbody_3dgs/data_ashin/jpg NAME=ashin RING_M=1.17 ./run_3dgs.sh ashin
```

複合圖可直接用 MIA 的 `joints.glb`（點雲與關節同一個座標系，對齊誤差 0.0 cm）：

```
OV_TITLE=ashin python ue_check/skel_overlay.py <ue_export 資料夾> <out.png> <joints.glb>
```

PBR 骨架檔（MatSpray 結果綁骨，保留 albedo/roughness/metallic/法線）：`run_pbr_skel.sh <名稱> <pbr_grandma/<id> 資料夾>`；Unreal 換動作已實測（ashin）。

## 骨架模型 PSNR（2026-12-15）

骨架檔用 Unreal 匯入的同一支腳本匯出擷取姿勢（`gs_blend_export.py`）→ 依索引對齊回原模型座標（`skel_psnr/align_skel.py`）→ 放回場景取代人物高斯（`skel_psnr/compose.py`）→ 用訓練照片算 PSNR（解析度 1/2）。入口：`run_skel_psnr.sh <項目…>`。

| 模型 | 原 3DGS（全圖／人物區） | 骨架檔，未截短 | 骨架檔，關節截短（目前預設） | 截短高斯數 |
|---|---|---|---|---|
| 21285 SH | 30.66／30.67 dB | 30.65／30.65 dB | 30.43／30.03 dB | 1,799 |
| 21314 SH | 31.14／31.71 dB | 31.12／31.67 dB | 30.96／31.20 dB | 1,323 |
| ashin SH | 30.86／30.29 dB | 30.85／30.24 dB | 30.75／30.00 dB | 630 |
| child SH | 31.08／33.70 dB | 31.08／33.69 dB | 31.02／33.39 dB | 539 |
| 21285 v2／ashin／child PBR | — | 與 PBR 原檔逐張相同（差 0.00 dB） | 差 ≤ 0.01 dB（SH 渲染器比對） | 12,312／6,193／4,351 |

未截短時加上骨架不會讓畫質變差（差 ≤ 0.02 dB）；關節截短會讓靜止姿勢人物區下降 0.2–0.6 dB，換來動作時不再出現尖刺。PBR 的絕對畫質以 MatSpray 評估為準（21285 v2 27.01、ashin 25.96、child 24.77 dB）。21285 原本只匯出 SH 0 階（27.73 dB），`gs_blend_export.py` 改為也在同層 `3dgs/` 資料夾找 SH 原檔後為 30.65 dB。

## 抬腿高斯錯誤修正：關節截短（2026-12-15）

**現象：** 抬腿、踢腿、跳躍時，膝蓋與胯下附近的高斯被拉長甩出成尖刺（PBR 更明顯）。

**原因：** 3DGS 在大腿、小腿上有許多沿著腿擺放的長條高斯（ashin：2,626 個長度 > 2 cm、長寬比 > 3），延伸跨過膝蓋／髖關節。關節彎曲時，越過關節的那一段仍跟著原本的骨頭轉，就被甩出去。離線重現時改成每個高斯只跟一根骨頭（剛性蒙皮）也一樣出現，所以不是權重混合的問題；直接刪掉這些高斯尖刺會消失，但褲子會破洞。

**解法：** `gs_blend_export.py` 的 `clamp_joint_splats`：主要骨頭是四肢骨（UpLeg、Leg、Foot、Arm、ForeArm）的高斯，沿骨頭方向 k·σ 的範圍限制在「骨頭起點 − 邊界」到「下一個關節 ＋ 邊界」內；超出時只縮短沿骨頭方向的長度（共變異數乘上 P = I + (f−1)ddᵀ 後重新分解成縮放與四元數），中心、顏色、不透明度不變。

| 參數 | 預設 | 說明 |
|---|---|---|
| `--joint_clamp` | 2.0 | k（σ 倍數）；設 0 關閉 |
| `--joint_clamp_margin` | 0.02 | 關節前後邊界（公尺） |

每根骨頭的截短數記在 manifest 的 `joint_clamp`。參數比較（ashin SH 離線抬腿）：k 2.5／1 cm 最乾淨但靜止姿勢變動大（人物區 29.47 dB）；k 2.0／2 cm 尖刺消失、膝蓋略糊（採用）；k 1.5／2 cm、k 2.0／4 cm 仍留小尖刺。

**結果（Unreal 實測，踢腿 → 跑步 → 跳躍）：**

- ashin（長褲，腿型清楚）：SH 膝蓋、胯下的尖刺消失；PBR 腿部碎片減少，肩膀、手肘附近仍有少量深色碎片。
- 阿嬤（21314 SH、21285 PBR，和服）與 child（SH、PBR，洋裝）：腿被衣服遮住，沒有明顯的膝蓋尖刺，修正前後差異很小；剩下的問題是裙擺／和服被左右腿撕開、袖子碎塊，屬於裙擺權重的問題，關節截短解決不了。
- 靜止姿勢 PSNR 人物區下降 0.2–0.6 dB（見上表），阿嬤下降最多（0.5–0.6 dB）。

**已匯入 Unreal 的骨架檔要重新匯入才會套用。**

![抬腿高斯錯誤修正前後（ashin，左右各為 SH／PBR）](docs/img/leg_lift_fix.jpg)

修正前後對照影片：[ashin](docs/video/leg_lift_fix_compare.mp4)、[阿嬤與 child](docs/video/leg_lift_fix_grandma_child.mp4)

## 流程

```
多視角照片 (約 70 張)
  │ run_3dgs.sh <id>          COLMAP + rembg 遮罩 + FastGS 訓練 → 人物 3DGS (SH)
  ▼
grandma_<id>_gs.ply (直立, 腳在 y=0)
  │ run_mia.sh --gs           Make-It-Animatable 預測關節、權重、姿勢
  ▼
<name>.blend + rest_lbs.ply (T-pose) + normed.ply + joints.glb
  │ 拖進 Unreal (UE_PBR_VIEWER)  → gs_blend_export.py：rest = 建模姿勢、關節對齊、0_rest_pose
  ▼
Unreal Sequencer 編輯動作
```

選用分支：

- `run_3dgs_pbr.sh`：MatSpray 3DGS-PBR（可重打光，hybrid = SH + albedo/roughness/metallic）
- `run_rig_pbr.sh` + `rig_pbr/`：PBR 模型綁骨後逐幀擺姿勢、重打光，`bake_frames_ue.py` 輸出給 Unreal 4D 序列
- `run_ue_seq.sh` / `run_ue_perf.sh` / `run_ue_gpu.sh`：Unreal 4D 序列播放與效能量測

## 目錄

| 路徑 | 內容 |
|---|---|
| `run_*.sh` | 各步驟的入口腳本（每個檔頭有用法說明） |
| `gs_grandma/` | 3DGS 建模：遮罩、人物裁切與直立、渲染、統計；`*_run/` 為各次建模的時間與 PSNR 紀錄 |
| `pbr_grandma/` | MatSpray 3DGS-PBR 輸入準備與結果統計 |
| `mia_patch/` | 放進 Make-It-Animatable 專案的無 UI 執行腳本 `run_headless.py` 與環境建置紀錄 |
| `rig_pbr/` | PBR 模型綁骨與逐幀姿勢（Step 1~7） |
| `ue_check/` | 在 Unreal 內執行的檢查 / 效能 / 蒙皮測試腳本；`skel_overlay.py` 產生 3DGS + 骨架疊圖；`add_anims.py` 批次加 Mixamo 動作；`export_metahuman_anims.py` 匯出 MetaHuman 測試動作 |
| `ue_export/` | `.blend` → PLY + FBX + 權重的 Blender 匯出腳本（`gs_blend_export.py`）；Add Animations 動作重定向（`gs_anim_import.py`，支援 Mixamo 與 UE/MetaHuman 骨架） |
| `skel_psnr/` | 骨架模型 PSNR：對齊（`align_skel.py`）與放回場景（`compose.py`），入口 `run_skel_psnr.sh` |
| `report/` | 簡報用的圖表、相機分析、Blender 渲染腳本 |
| `anims/` | Mixamo 動作掃描與縮圖（動作 FBX 本身不附） |

大型資料（照片、PLY、.blend、FBX、影片）不在版控中。

## 環境

- WSL2 Ubuntu 22.04、CUDA GPU
- COLMAP、FastGS（3DGS 訓練）、rembg
- Make-It-Animatable（conda env `mia`，Python 3.11；子模組 `3dgs-render-blender-addon`）
- Blender 4.2 以上（.blend 讀取與匯出）
- Unreal Engine 5.7 + [UE_PBR_VIEWER](https://github.com/jjjjeeerry0406/UE_PBR_VIEWER)

## 骨架匯出重點（gs_blend_export.py）

| 問題 | 解法 |
|---|---|
| MIA 的 `.blend` 開啟後帶有動作，不是建模姿勢 | 把骨架 rest pose 設為建模（capture）姿勢，splat 用原始建模結果，所有動作重新 key 以保持世界空間骨骼運動 |
| UE 匯入 FBX 時以 time 0 的姿勢重新綁定（rebind），造成動作變形 | 加入排序最前面的靜止動作 `0_rest_pose`，讓 time 0 = bind pose |
| 部分骨頭（例如 LeftToeBase）偏離 MIA 預測關節約 30 cm | 建模姿勢的骨頭頭端對齊 `joints.glb` 的關節點，保留骨頭扭轉；對齊後誤差 ≤ 1.5 cm |
| 重新 key 動作太慢（3 分 21 秒） | 以解析方式直接計算 matrix_basis 並批次寫入 fcurve（21 秒） |
| 抬腿時跨過關節的長條高斯被甩出成尖刺 | 四肢骨上的高斯沿骨頭方向截短到關節前後 2 cm 內（`--joint_clamp 2.0`，見上方「抬腿高斯錯誤修正」） |

## 已知限制

- MIA 只依點雲外形預測關節，不使用顏色。穿和服等看不到腿型時，膝蓋、腳踝位置是依人體先驗推測（21314：腳踝高度約 11~14%，一般約 4~5%；左右大腿長度差 6.5 cm）。
- 裙擺的左右腿權重是硬切分，大步動作時裙擺會被撕開。
- PBR 骨架檔在大動作時肩膀、手肘附近仍有少量深色碎片（關節截短後減少，原因待查）。
