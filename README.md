# 3DGS_Skeleton：多視角照片 → 3DGS 人物模型 → 自動綁骨 → Unreal 動作

以多視角照片重建人物 3D Gaussian Splatting（3DGS）模型，用 [Make-It-Animatable](https://github.com/jasongzy/Make-It-Animatable)（MIA）自動產生 Mixamo 骨架與每個 Gaussian 的蒙皮權重，最後在 Unreal Engine 5.7 中讓 3DGS 模型隨骨架做動作。

**進度簡報（PDF，144 頁，2026-12-18 版）：[docs/fbody_3dgs_progress.pdf](docs/fbody_3dgs_progress.pdf)**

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
- 阿嬤（21314 SH、21285 PBR，和服）與 child（SH、PBR，洋裝）：腿被衣服遮住，沒有明顯的膝蓋尖刺，修正前後差異很小；剩下的問題是裙擺／和服被左右腿撕開、袖子碎塊，屬於裙擺權重的問題，關節截短解決不了（見下方「裙擺撕裂修正」）。
- 靜止姿勢 PSNR 人物區下降 0.2–0.6 dB（見上表），阿嬤下降最多（0.5–0.6 dB）。

**已匯入 Unreal 的骨架檔要重新匯入才會套用。**

![抬腿高斯錯誤修正前後（ashin，左右各為 SH／PBR）](docs/img/leg_lift_fix.jpg)

修正前後對照影片：[ashin](docs/video/leg_lift_fix_compare.mp4)、[阿嬤與 child](docs/video/leg_lift_fix_grandma_child.mp4)

## 裙擺撕裂修正：下擺權重平滑（2026-12-15）

**現象：** 長裙、和服的人物（阿嬤、child）在跨步、踢腿、跳躍時，下擺被左右腿撕開，大腿和骨盆之間也有裂縫。

**原因：** 每個高斯的權重來自最近的骨頭。下擺離腿骨很遠，左右腿之間、大腿和骨盆之間的權重是硬切開的；腿一張開，相鄰的高斯跟著不同的骨頭走，下擺就被撕開。

**解法：** `gs_blend_export.py` 的 `skirt_harmonic_weights`，匯出時自動執行：

1. 用三個測試姿勢（跨步、踢腿、劈腿）做蒙皮，找出相鄰高斯被拉長超過 1.4 倍、位移超過 1 cm 的「會撕裂」高斯。
2. 往外擴 6 cm，只保留受腿／腳骨影響的高斯（不動上半身）。
3. 在 k=8 的鄰近圖上解 screened Laplace（調和）方程，讓這些高斯的權重在腰、腿、腳之間平滑過渡，保留 2% 原權重讓裙子仍跟著腿動；共做 3 輪，每個高斯保留最大的 4 個權重。
4. 不會撕裂的部分（褲子、裸露的腿）權重不變。

| 參數 | 預設 | 說明 |
|---|---|---|
| `--skirt_smooth` | 1 | 設 0 關閉 |
| `--skirt_keep` | 0.02 | 保留原權重的比例（0 最平滑，但裙下的腿在踢腿時會被拖糊） |
| `--skirt_radius` | 0.06 | 撕裂區域往外擴的範圍（公尺） |

manifest 的 `skirt_weights` 記錄處理範圍、平滑的高斯數與耗時。匯出時間增加 4–60 秒（SH）。

**結果（撕裂率：下半身相鄰高斯被拉長 > 1.6 倍且 > 2 cm 的比例，跨步／踢腿／劈腿）：**

| 模型 | 修正前 | 修正後 |
|---|---|---|
| 21314 SH（和服） | 3.99／6.08／3.74% | 1.54／2.35／1.02% |
| child SH（洋裝） | 3.78／4.82／3.70% | 0.90／1.48／0.55% |
| 21285 SH（和服） | 1.07／1.51／1.01% | 1.29／1.42／0.94% |
| ashin SH（長褲） | 0.02／0.10／0.01% | 0.01／0.02／0.00% |
| 21285 v2 PBR | 19.73／22.92／19.01% | 0.75／2.08／0.54% |
| child PBR | 8.49／8.60／7.56% | 0.89／1.23／0.57% |
| ashin PBR | 0.61／0.54／0.51% | 0.01／0.04／0.02% |

試過但沒採用：體素擴散（只降到 2–2.8%）、左右腿參數化過渡（更差）、全身調和權重（child 的腿和 ashin 的褲子變糊）。踢腿 95° 這類大動作，下擺仍會拉伸，但不再整塊甩出。離線量測工具：`pbr_fix/tear_metric.py`、`pbr_fix/skirt_harmonic.py`（與匯出腳本相同的演算法，純 numpy）。

![裙擺撕裂修正前後（阿嬤 21314 SH）](docs/img/skirt_fix.jpg)

修正前後對照影片：[阿嬤 21314 與 child](docs/video/skirt_fix_compare.mp4)

## PBR 糊與破洞修正：SH 幾何＋MatSpray 材質（2026-12-15）

**現象：** PBR 骨架檔普遍比 SH 糊，身上有黑色斑點，看起來像破洞。

**原因：**

1. MatSpray 自己訓練出的高斯幾何較差（29–41 萬個）：child 洋裝膨脹、有灰白漂浮片，ashin 褲子和頭髮斑駁；同一個人的 SH 模型乾淨很多。
2. MatSpray 的法線有 11–22% 朝內，相鄰法線夾角中位數 20–27°。Unreal 打光是 80% 方向光＋20% 環境光，朝內的高斯只剩環境光，就成了黑洞；法線雜亂則造成明暗斑駁。

**解法：** `pbr_fix/sh2pbr.py` 改用 SH 模型的高斯，只從 MatSpray 拿材質：

- 形狀、不透明度、SH 顏色：SH 模型。
- albedo、roughness、metallic：兩個骨架檔先用骨頭頭端做相似轉換（Umeyama）、再 ICP 20 次對齊，取最近 8 個 MatSpray 高斯（依不透明度／距離² 加權）。對齊誤差中位數 ashin 3.5 mm、child 11 mm、21285 9 mm。
- 法線：每個高斯最短軸方向，翻成背離最近骨頭，再和鄰近 12 個高斯做 2 次加權平滑。修正後朝內 0%，相鄰夾角 7–9°。

```bash
# SH 與 PBR 骨架檔先各用 gs_blend_export.py 匯出（gs_skin.bin + gs_rest.ply）
python pbr_fix/sh2pbr.py <SH 匯出資料夾> <PBR 匯出資料夾> <SH 原始 ply> results_<id>/rig_shpbr/<名稱>.ply
# 把 SH 骨架檔的 .blend 複製成同名 results_<id>/rig_shpbr/<名稱>.blend，拖進 Unreal
```

`gs_blend_export.py` 會優先使用與 .blend 同名的 ply 當來源，所以外掛不用改。新 PBR 的幾何等於 SH 骨架模型，畫質同 SH 骨架模型（人物區 21285 30.03、ashin 30.00、child 33.39 dB）。沒有採用「增加迭代次數重訓」：MatSpray 已訓練 7 萬次，問題在幾何本身，重訓一組約 4.5 小時也不會變乾淨。21314 沒有 MatSpray 模型，所以沒有新 PBR。

![PBR 修正前後（child、ashin、阿嬤 21285）](docs/img/pbr_fix.jpg)

修正前後對照影片：[child、ashin、阿嬤 21285](docs/video/pbr_fix_compare.mp4)

## 2026-12-16～17 更新

- **骨架檔傾斜修正**：`run_pbr_skel.sh` 以 `MIA_UPRIGHT=1` 執行 Make-It-Animatable，只轉水平方向、保留輸入的垂直軸，去掉 13–31° 的身體傾斜（patch：`mia_patch/app_upright.patch`）。
- **SH 方向修正**：`carve_gs.py` 轉座標時 SH 第 1–3 階係數一起旋轉（`gs_grandma/shrot.py`；舊模型用 `fix_sh_existing.py` 補轉，`--no_sh_rotate` 為舊行為）。
- **擷取人物**：`carve_gs.py` 新增 `--strict_ratio`、`--floor_frac`（保留 rembg 漏掉的手臂、去掉腳下地板）；`run_3dgs.sh`、`run_3dgs_pbr.sh` 可用 `CARVE_ARGS` 傳入，例如張開的手被相機環範圍切掉時加 `--radius 0.6`。
- **PBR 訓練輸入**（`run_3dgs_pbr.sh`、`make_rgba_input.py`）：
  - `MASKS_UNDIST`／`MASKS_PHOTO` 指定擷取與訓練輸入的人物遮罩（例如 GVM，`mask_test/run_gvm.py`＋`gvm_clean.py`；去畸變遮罩轉回原始照片用 `pbr_grandma/tools/warp_masks_to_photo.py`）。
  - `RGBA_ARGS=--matte_only`：透明度以遮罩為準，不再把擷取輪廓內部強制不透明（擷取結果夾帶的地板與背景會讓 PBR 模型長出雜點與邊緣光暈）。
  - 建模後自動執行 `pbr_grandma/tools/pbr_render_eval.py`：在 MatSpray 訓練相機算 PSNR 與清晰度（渲染／相片的 Laplacian 能量比，全身與頭部）。
- **時間統計**：`summarize_pbr_run.py` 修正建模跨午夜時子步驟時間為負數。
- `pbr_grandma/tools/hull_filter_pbr.py`：PBR 雜點的事後過濾（多視角遮罩外殼），會讓 PSNR 下降，目前不採用，僅留作比較。
- `mia_work/`：當日的建模串接腳本（`chain_pbr_1217.sh` 等），路徑依本機環境。

## 2026-12-17～18 更新：關節突出、PBR 雜點來源、擷取姿勢

### 關節彎曲時的高斯突出（`joint_eval/`）

用 ashin SH 骨架檔把 21 個關節各沿 4 個方向每 5° 彎一次，計算「長軸 2σ 端點離所有骨頭膠囊超過 2 cm、且比靜止多突出 1 cm 以上」的高斯（`joint_all.py`、`joint_onset.py`、`joint_onset_natural.py`）。

- 截短（`--joint_clamp 2.0`）已解決膝、踝、肘的屈曲：彎到 150° 都沒有突出。
- 剩下的突出從 15–30° 開始：鎖骨聳肩 15–20°、肩外舉（腋下）20–25°、髖外張（胯下）15–30°、手腕 20–25°。
- 根本原因：剩餘突出 94% 是線性混合蒙皮（LBS）把「同時掛在兩個部位」的高斯拉到兩者中間；82% 位在擷取時相貼的腋下、胯下。改權重（只留相鄰骨、銳化、平滑、DQS、切小高斯）都無法兼顧撕裂（`joint_cause.py`、`joint_fix*.py`）。

![各關節彎到幾度開始突出（上半身）](docs/img/joint_onset_upper.jpg)
![各關節彎到幾度開始突出（下半身）](docs/img/joint_onset_lower.jpg)

**Unreal 淡化測試**（只在測試專案，正式專案未改；`ue_fade_test/fade_v2.patch`）：依「各骨頭把高斯帶到的位置與混合位置的差距」淡化不透明度。第一版造成大腿外側破洞與腋下殘點；第二版先清掉手↔腳的跨肢權重、只計算外來部位、硬切，破洞與殘點消失，突出 206 → 約 180。影片：[第一版](docs/video/fade_v1_compare.mp4)、[第二版三段對照](docs/video/fade_v2_compare.mp4)。

### 擷取姿勢：手臂、腿要張開（`joint_eval/joint_onset_people.py`）

四個人的 SH 骨架檔用同一套測試：

| | 阿信 | 鳳小岳 | 蔡瑞雪 | 小孩 |
|---|---|---|---|---|
| 擷取姿勢 | 手臂貼身 | 手臂張開約 25°、雙腳分開 | 手臂微張、寬褲 | T-pose、洋裝 |
| 手臂↔軀幹混合權重 | 9.8% | 1.7% | 6.4% | 3.0% |
| 全部關節突出峰值合計 | 279 | 190 | 115 | 74 |

小孩（T-pose）的肩膀往四個方向彎到 150° 都沒有突出。Unreal 播放 8 個 Mixamo 測試動作（無淡化）：阿信每個動作腰側、腋下有黑色碎點，鳳小岳、蔡瑞雪幾乎乾淨，小孩放下手臂時肩膀與洋裝拉絲。**建議拍攝時手臂張開約 45°（A-pose）、雙腳與肩同寬**，不要讓手臂、大腿貼著身體。

![四人同關節同角度對照](docs/img/joint_people_cmp.jpg)
![四人全動作實測](docs/img/allmo_4people.jpg)

影片：[四人全動作實測](docs/video/allmo_sh_4people.mp4)（錄影腳本 `ue_rec/rec_allmo_tpl.py`、`ue_rec/run_allmo.sh`）

### PBR 雜點來源（`pbr_grandma/tools/floater_trace.py`）

把 GVM 去背遮罩轉到 MatSpray 的訓練視角，逐顆追蹤鳳小岳 PBR 模型的雜點：最終 8.8 萬顆雜點中 97% 落在「訓練透明度不透明、但 GVM 判定為背景」的像素（腳下地板、背景設備、邊緣背景帶）。COLMAP 初始點雲的背景點在訓練中就被刪掉，材質階段也沒有新增雜點。改用 GVM＋`--matte_only` 的訓練輸入後，背景比例 13.9% → 0.0%。

![舊／新訓練輸入](docs/img/rgba_input_ba_feng.jpg)

- `gs_grandma/carve_gs.py`：寫 `camera_tilt.csv` 前先建立輸出資料夾（12/17 用新 TAG 重建時三個模型都因此失敗）。
- `mia_work/chain_pbr_1218.sh`：鳳小岳、蔡瑞雪、小孩的 PBR 重建（GVM＋`--matte_only`，TAG p1218），完成後自動用 `ue_rec/run_pbr1218_rec.sh` 錄新舊對照。

## 影片總覽（`docs/video/`）

| 影片 | 長度 | 內容 |
|---|---|---|
| [ue_skin_demo.mp4](docs/video/ue_skin_demo.mp4) | 34 秒 | 阿嬤 21314 骨架檔在 Unreal Sequencer 跳舞 |
| [ue_skin_ashin_child.mp4](docs/video/ue_skin_ashin_child.mp4) | 24 秒 | ashin、child 同場播放 |
| [ue_add_animations.mp4](docs/video/ue_add_animations.mp4) | 67 秒 | 動作另外匯入（Add Animations）操作 |
| [ue_metahuman_anims.mp4](docs/video/ue_metahuman_anims.mp4) | 82 秒 | MetaHuman 骨架動作操作 |
| [ashin_metahuman_anims.mp4](docs/video/ashin_metahuman_anims.mp4) | 40 秒 | ashin 播放 MetaHuman 動作結果 |
| [mixamo_vs_metahuman.mp4](docs/video/mixamo_vs_metahuman.mp4) | 28 秒 | Mixamo 與 MetaHuman 動作對照 |
| [gs_21314_dance_spin_preview.mp4](docs/video/gs_21314_dance_spin_preview.mp4) | 9 秒 | 21314 骨架檔 Blender 預覽 |
| [mesh_anim_21285_dance.mp4](docs/video/mesh_anim_21285_dance.mp4)、[run](docs/video/mesh_anim_21285_run.mp4) | 4／1 秒 | 21285 網格綁骨動作 |
| [mesh_anim_21314_dance.mp4](docs/video/mesh_anim_21314_dance.mp4)、[run](docs/video/mesh_anim_21314_run.mp4) | 4／1 秒 | 21314 網格綁骨動作 |
| [pbr_relit_21285_run.mp4](docs/video/pbr_relit_21285_run.mp4)、[envmap6](docs/video/pbr_relit_21285_envmap6.mp4)、[envmap12](docs/video/pbr_relit_21285_envmap12.mp4) | 各 3 秒 | 21285 PBR 骨架模型逐幀重打光 |
| [leg_lift_artifact.mp4](docs/video/leg_lift_artifact.mp4) | 16 秒 | 抬腿時高斯被甩出（修正前） |
| [leg_lift_fix_compare.mp4](docs/video/leg_lift_fix_compare.mp4) | 15 秒 | 抬腿修正前後（ashin） |
| [leg_lift_fix_grandma_child.mp4](docs/video/leg_lift_fix_grandma_child.mp4) | 15 秒 | 抬腿修正前後（阿嬤、child） |
| [skirt_fix_compare.mp4](docs/video/skirt_fix_compare.mp4) | 15 秒 | 裙擺撕裂修正前後 |
| [pbr_fix_compare.mp4](docs/video/pbr_fix_compare.mp4) | 23 秒 | PBR 糊與破洞修正前後 |
| [pbr_light_check.mp4](docs/video/pbr_light_check.mp4) | 12 秒 | PBR 打光檢查 |
| [light_orbit_ashin.mp4](docs/video/light_orbit_ashin.mp4)、[child](docs/video/light_orbit_child.mp4)、[g21285](docs/video/light_orbit_g21285.mp4) | 各 12 秒 | 光源繞一圈：SH／SH＋PBR／PBR |
| [sbfeng_sh_anim.mp4](docs/video/sbfeng_sh_anim.mp4) | 8 秒 | 蔡瑞雪、鳳小岳 SH 骨架檔動作 |
| [motion_feng.mp4](docs/video/motion_feng.mp4)、[motion_snowbaby.mp4](docs/video/motion_snowbaby.mp4) | 各 26 秒 | 鳳小岳、蔡瑞雪跑步＋跳舞（正面全身） |
| [motion_feng_leftalign.mp4](docs/video/motion_feng_leftalign.mp4)、[motion_snowbaby_leftalign.mp4](docs/video/motion_snowbaby_leftalign.mp4) | 各 26 秒 | 同上，畫面靠左版本 |
| [fade_v1_compare.mp4](docs/video/fade_v1_compare.mp4) | 24 秒 | 關節淡化第一版前後（Unreal 測試專案） |
| [fade_v2_compare.mp4](docs/video/fade_v2_compare.mp4) | 13 秒 | 淡化：修正前／第一版／第二版 |
| [allmo_sh_4people.mp4](docs/video/allmo_sh_4people.mp4) | 32 秒 | 四人 SH 骨架檔 8 個動作實測（擷取姿勢對照） |
| [pbr1218_feng.mp4](docs/video/pbr1218_feng.mp4) | 12 秒 | 鳳小岳 PBR 骨架檔舊版 vs 2026-12-18 重建（GVM 遮罩＋--matte_only），Unreal 相機繞一圈 |
| [pbr1218_snowbaby.mp4](docs/video/pbr1218_snowbaby.mp4) | 12 秒 | 蔡瑞雪 PBR 骨架檔舊版 vs 2026-12-18 重建（GVM 遮罩＋--matte_only），Unreal 相機繞一圈 |
| [pbr1218_child.mp4](docs/video/pbr1218_child.mp4) | 12 秒 | 小孩 PBR 骨架檔舊版 vs 2026-12-18 重建（GVM 遮罩＋--matte_only），Unreal 相機繞一圈 |
| [contmo_ashin_PBR.mp4](docs/video/contmo_ashin_PBR.mp4) | 32 秒 | 阿信 PBR 骨架檔連續播放 8 個動作（手勢→跳舞轉身→格鬥→地板→待機→踢腿→跑步→走路轉身），Unreal 相機繞一圈 |
| [contmo_ashin_SH.mp4](docs/video/contmo_ashin_SH.mp4) | 32 秒 | 阿信 SH 骨架檔連續播放 8 個動作（手勢→跳舞轉身→格鬥→地板→待機→踢腿→跑步→走路轉身），Unreal 相機繞一圈 |
| [contmo_child_PBR.mp4](docs/video/contmo_child_PBR.mp4) | 32 秒 | 小孩 PBR 骨架檔連續播放 8 個動作（手勢→跳舞轉身→格鬥→地板→待機→踢腿→跑步→走路轉身），Unreal 相機繞一圈 |
| [contmo_child_SH.mp4](docs/video/contmo_child_SH.mp4) | 32 秒 | 小孩 SH 骨架檔連續播放 8 個動作（手勢→跳舞轉身→格鬥→地板→待機→踢腿→跑步→走路轉身），Unreal 相機繞一圈 |
| [contmo_feng_PBR.mp4](docs/video/contmo_feng_PBR.mp4) | 32 秒 | 鳳小岳 PBR 骨架檔連續播放 8 個動作（手勢→跳舞轉身→格鬥→地板→待機→踢腿→跑步→走路轉身），Unreal 相機繞一圈 |
| [contmo_feng_SH.mp4](docs/video/contmo_feng_SH.mp4) | 32 秒 | 鳳小岳 SH 骨架檔連續播放 8 個動作（手勢→跳舞轉身→格鬥→地板→待機→踢腿→跑步→走路轉身），Unreal 相機繞一圈 |
| [contmo_g21285_PBR.mp4](docs/video/contmo_g21285_PBR.mp4) | 32 秒 | 阿嬤 21285 PBR 骨架檔連續播放 8 個動作（手勢→跳舞轉身→格鬥→地板→待機→踢腿→跑步→走路轉身），Unreal 相機繞一圈 |
| [contmo_g21285_SH.mp4](docs/video/contmo_g21285_SH.mp4) | 32 秒 | 阿嬤 21285 SH 骨架檔連續播放 8 個動作（手勢→跳舞轉身→格鬥→地板→待機→踢腿→跑步→走路轉身），Unreal 相機繞一圈 |
| [contmo_g21314_SH.mp4](docs/video/contmo_g21314_SH.mp4) | 32 秒 | 阿嬤 21314 SH 骨架檔連續播放 8 個動作（手勢→跳舞轉身→格鬥→地板→待機→踢腿→跑步→走路轉身），Unreal 相機繞一圈 |
| [contmo_snowbaby_PBR.mp4](docs/video/contmo_snowbaby_PBR.mp4) | 32 秒 | 蔡瑞雪 PBR 骨架檔連續播放 8 個動作（手勢→跳舞轉身→格鬥→地板→待機→踢腿→跑步→走路轉身），Unreal 相機繞一圈 |
| [contmo_snowbaby_SH.mp4](docs/video/contmo_snowbaby_SH.mp4) | 32 秒 | 蔡瑞雪 SH 骨架檔連續播放 8 個動作（手勢→跳舞轉身→格鬥→地板→待機→踢腿→跑步→走路轉身），Unreal 相機繞一圈 |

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
| `pbr_fix/` | 裙擺撕裂量測（`tear_metric.py`）與權重平滑原型（`skirt_harmonic.py`）；SH 幾何＋MatSpray 材質的新 PBR（`sh2pbr.py`、`align_sp.py`） |
| `skel_psnr/` | 骨架模型 PSNR：對齊（`align_skel.py`）與放回場景（`compose.py`），入口 `run_skel_psnr.sh` |
| `report/` | 簡報用的圖表、相機分析、Blender 渲染腳本 |
| `anims/` | Mixamo 動作掃描與縮圖（動作 FBX 本身不附） |
| `joint_eval/` | 關節彎曲突出測試、根本原因分析、淡化離線模擬、四人擷取姿勢對照 |
| `ue_rec/` | Unreal 測試專案的自動錄影腳本（`rec_*_tpl.py`，每次只開一個人）與影片合成（`make_*_video.py`） |
| `ue_fade_test/` | 測試專案外掛的關節淡化第二版修改（`fade_v2.patch`，正式專案未套用） |
| `docs/video/` | 所有成果影片（見「影片總覽」） |
| `docs/fbody_3dgs_progress.pdf` | 開發進度簡報 PDF（含工作紀錄與問題紀錄） |

大型資料（照片、PLY、.blend、FBX）不在版控中；成果影片放在 `docs/video/`。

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
| 裙擺、和服下擺被左右腿撕開 | 測試姿勢找出會撕裂的高斯，權重改成鄰近圖上的調和平滑（`--skirt_smooth 1`，見上方「裙擺撕裂修正」） |
| PBR 骨架檔糊、有黑色破洞 | 與 .blend 同名的 ply 優先當來源；用 `pbr_fix/sh2pbr.py` 產生「SH 幾何＋MatSpray 材質＋幾何法線」的 ply |

## 已知限制

- MIA 只依點雲外形預測關節，不使用顏色。穿和服等看不到腿型時，膝蓋、腳踝位置是依人體先驗推測（21314：腳踝高度約 11~14%，一般約 4~5%；左右大腿長度差 6.5 cm）。
- 裙擺權重平滑後撕裂率降到 0.5–2.4%，但踢腿 95° 這類大動作下擺仍會拉伸；裙擺沒有布料物理擺動。
- 舊的 MatSpray PBR 骨架檔在肩膀、手肘附近有深色碎片（原因是法線朝內）；改用 `sh2pbr.py` 的新 PBR 後沒有出現。21314 沒有 MatSpray 模型，還沒有新 PBR。
