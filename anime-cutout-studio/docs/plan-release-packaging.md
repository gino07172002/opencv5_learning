# Plan — anime-cutout-studio 獨立可發布 GitHub repo

> 依 `rigorous-plan` 產出。這份檔同時是規劃工作檔與後續執行的憲法。
> 每個 milestone 用 `rigorous-change` 執行、`rigorous-verify` 驗收。

---

## Phase 0 — 需求與成功樣貌

### 完整需求
把 `d:\opencvTest\anime-cutout-studio`（目前掛在 monorepo 底下、伸手依賴 4 個
sibling 專案的子模組）解耦成一個**獨立、可 clone、可發布到 GitHub 給陌生人下載
就能跑**的工具 repo。

**使用者**：GitHub 上想用這個 anime 去背/inpaint 工具的人（非本專案作者，沒有 monorepo）。
**解決的問題**：現在別人 clone 單一資料夾會因為 `../anime-instance-sam` 等 import 直接爆掉。

### 最終驗收 demo 腳本（北極星）
在一台**乾淨的機器**（沒有 `D:\opencv5`、沒有 monorepo）上：
1. `git clone <repo>` && `cd anime-cutout-studio`
2. `python -m venv .venv && .venv\Scripts\activate`
3. `pip install -r requirements.txt`（含 pip 版 opencv，不需自編）
4. `python tools/download_models.py`（一鍵拉齊所有模型到 `models/`）
5. `python run.py` → GUI 開起來
6. Open 一張雙人 anime 圖 → Auto separate → 看到藍/粉 instance 疊圖 → 選一個角色
   左右鍵修正 → Save cutout 匯出透明 PNG。
7. Inpaint mode 塗一塊 → Inpaint fill → LaMa 補完。

全程無任何 `../` 或 `D:\opencv5` 依賴。

### 約束
- Windows 為主要目標平台（tkinter + 現有 code 都在 Windows 驗過）；Linux/mac 盡量相容但不保證。
- CPU-only、onnxruntime / cv2.dnn，執行期無 PyTorch（維持現狀）。
- 模型約 1.7GB，**不進 git**，走下載腳本（HF public repos，`hf_hub_download`）。
- 不改動原 sibling 專案（它們是正本，本 repo 是 vendor 副本）。

### Non-goals
- 不做 PyPI 發套件（方案 C 已否決）。
- 不重寫 segmentation/inpaint 模型或演算法。
- 不保證 GPU 加速。
- 不做安裝器 GUI / exe 打包（未來可加，這輪只到「clone + pip + run」）。
- 不動 spinetree / godot 匯出鏈的既有行為。

### 未知與假設（已於 Phase 1 引爆，見下）
- 假設 vendor 範圍有界 → **已驗證：11 檔 ~1382 行，依賴收斂乾淨**。
- 假設 pip opencv 能取代自編 OpenCV 5 → cv_loader 已內建 fallback，需 M2 實測。
- 假設模型可公開自動下載 → **已驗證：全部 HF public + hf_hub_download**。

---

## Phase 1 — 勘查與風險引爆（已完成）

### Vendor 範圍（精確盤點，spike 已跑）
studio 實際 import 的 sibling code，遞移依賴已追完，**收斂且有界**：

| 來源 | 檔案 | 行數 | studio 用到什麼 |
|---|---|---|---|
| anime-instance-sam/instsam | config.py | 40 | `config as sam_config` |
| | cv_loader.py | 61 | `cv2`（OpenCV 載入，含 pip fallback） |
| | detectors.py | 101 | `YoloDetector, box_contains_center` |
| | sam.py | 137 | `SamSegmenter` |
| | animeseg.py | 43 | `AnimeForeground` |
| clipseg-detect/clipsegdet | config.py | 18 | `config as cc` |
| | cv_loader.py | 69 | (detector 內部用) |
| | detector.py | 332 | `ClipSegDetector` |
| | tokenizer.py | 146 | (detector 內部用) |
| | __init__.py | 8 | package |
| godot-character-demo/tools | lama_flat_inpaint.py | 427 | `run_lama_session, _create_session` |
| **合計** | **11 檔** | **~1382** | |

依賴關係（已驗證無隱藏爆炸）：
- `instsam` 5 支只互相依賴，都經 `.cv_loader` 碰 cv2，無其他 sibling 牽連。
- `clipsegdet` 自足：detector → cv_loader + tokenizer。
- `lama_flat_inpaint.py` 單檔，只依賴 PIL/cv2/onnxruntime。

### import 現況（要切斷的接縫）
- [backend.py:26-45](../studio/backend.py) — `sys.path.insert` 塞 4 個 `../` 目錄後 import。
- [backend.py:384,1310](../studio/backend.py) — `from tools.lama_flat_inpaint import ...`
- [backend.py:411-412](../studio/backend.py) — `from clipsegdet import ...`（lazy）
- [spinetree_export.py:23](../studio/spinetree_export.py) — `from instsam.cv_loader import cv2`

### 模型清單與來源（下載腳本要涵蓋）
全部 `huggingface_hub.hf_hub_download`，public repos。現成腳本可複用 JOBS 表：
- instsam: sam2_encoder/decoder.onnx (148M) — anime-instance-sam/tools/download_models.py
- gender: person_detect/face_detect/wd_tagger.onnx + wd_tags.csv (416M) — anime-gender-detect/tools/download_models.py
- seg: isnetis.onnx (168M, matte 精修，可選) — anime-seg-detect/tools/download_model.py
- clipseg: clipseg.onnx + tokenizer 檔 (801M) — clipseg-detect/tools/download_model.py
- lama: lama_fp32.onnx (199M) — godot-character-demo/tools/download_lama_model.py

### 風險清單
| 風險 | 不成立會怎樣 | 狀態 |
|---|---|---|
| vendor 範圍失控 | 致命（搬不完） | ✅ 已證有界 1382 行 |
| pip opencv 缺功能（dnn/某些 op） | 致命（跑不動） | ⚠️ M2 實測，降級方案：文件標注需自編 |
| 模型無法公開下載 | 致命 | ✅ 全 HF public |
| vendor 後路徑/config 寫死指到 `../` | 繞得過 | M1 處理 |
| tkinter 在乾淨環境缺（某些 Python） | 繞得過 | 文件標注 |

**GATE 1 通過**：致命風險皆已引爆，無「應該可以吧」殘留（pip opencv 留 M2 實測 + 降級方案）。

---

## Phase 2 — 方案設計（ADR）

### 決策 #1：vendor 的目錄結構
**背景**：要把 3 個來源的 code 搬進來且不破壞 `from instsam.x`、`from clipsegdet.x`、
`from tools.x` 這些 import 語句（改越少越不易出錯）。
**選項 A**：原樣搬套件目錄到 repo 根 `vendor/`，執行期把 `vendor/` 加進 sys.path。
  import 語句完全不動。
**選項 B**：把 code 攤平重寫成 `studio/` 底下的內部模組，改掉所有 import。
**比較**：A 改動最小、與正本 diff 最小、日後同步正本容易；壞處是保留一層 sys.path 魔法。
  B 最乾淨但要改 backend/spinetree 的多處 import，且與正本分叉大、難同步。
**決定**：A。
**理由**：這是「發布打包」不是「重構」，行為零變化優先；vendor code 是別人的正本副本，
  攤平重寫等於接手維護，違反 non-goal。
**後果**：repo 內保留一小段 `sys.path.insert(vendor)` 的 bootstrap；接受之。
  回頭重審條件：若之後要發 PyPI（目前 non-goal）再攤平。

### 決策 #2：sys.path bootstrap 放哪
**背景**：原本 backend.py 自己 insert `../` 路徑。vendor 後要改指 `vendor/`。
**選項 A**：改 backend.py 的 `_ROOT` 邏輯，指到本 repo 的 `vendor/`。
**選項 B**：新增 `studio/_bootstrap.py`，集中處理 vendor path，backend/spinetree 都 import 它。
**決定**：B。
**理由**：目前有兩個檔各自碰 sibling（backend + spinetree_export），集中一處避免重複與漂移。
**後果**：多一支小檔；兩處 import 改成 `from . import _bootstrap`。可逆。

### 決策 #3：OpenCV 取得方式
**背景**：cv_loader 解析順序 env → `D:\opencv5` → pip `import cv2`。
**選項 A**：requirements 加 `opencv-contrib-python`，靠 cv_loader 第 4 順位 fallback。
**選項 B**：改寫 cv_loader 預設就走 pip。
**決定**：A（不改 vendor code，requirements 加 opencv-contrib-python）。
**理由**：零改 vendor；fallback 已存在。需要 contrib 版是因為部分 sibling 可能用到 extra module（M2 驗）。
**後果**：若乾淨環境仍有缺 op → 降級：README 標注可設 env 指自編 OpenCV。

### 決策 #4：模型下載腳本
**背景**：5 個來源各有 download 腳本，都 hf_hub_download。
**選項 A**：新寫 `tools/download_models.py`，內含合併的 JOBS 表（repo_id, src, dst），一次拉齊。
**選項 B**：複製 5 支腳本分別呼叫。
**決定**：A（單一合併腳本）。
**理由**：一鍵體驗（demo 腳本第 4 步），使用者不需知道 5 個來源。
**後果**：JOBS 表要與正本同步；在腳本註明來源出處。

**資料模型/接口紙上推演**：demo 腳本 7 步逐一對照——所有操作用到的
`instsam.*` / `clipsegdet.*` / `tools.lama_*` 符號，都在上表 vendor 清單內，
路徑改指 `vendor/` 後可解析。✅

**GATE 2 通過**。

---

## Phase 3 — 增量拆解

### M1 — Walking skeleton：vendor code + 本機能跑（切斷 ../ 依賴）
**範圍**：建 `vendor/instsam`、`vendor/clipsegdet`、`vendor/tools` 複製 11 檔；
新增 `studio/_bootstrap.py` 把 `vendor/` 加 sys.path；改 backend.py 與 spinetree_export.py
的 path 邏輯改用 bootstrap（import 語句本身不動）。**模型仍暫時沿用 monorepo 的**（此階段只驗解耦）。
**驗收**：在本機把 `D:\opencvTest\anime-instance-sam` 等**暫時改名**（模擬缺 sibling），
`python run.py` 仍能開 GUI、Open 圖、Auto separate 成功 → 證明 code 不再依賴 `../`。
**依賴**：無。
**風險**：漏搬某個遞移依賴 → 改名 sibling 後 import 才會現形（正是此驗收設計目的）。

### M2 — pip OpenCV 驗證（切斷 D:\opencv5）
**範圍**：requirements.txt 加 `opencv-contrib-python`；在**未設 CLIPSEARCH/INSTSAM env、
且 `D:\opencv5` 不可見**的環境（新 venv，臨時把 env var 清掉）跑完整 demo。
**驗收**：cv_loader 走到第 4 順位 pip cv2，SAM2 encode + CLIPSeg + LaMa 三條 dnn/onnx 路徑
都成功跑出結果（跑 demo 第 6、7 步）。若某 op 缺 → 記錄並啟動降級文件方案。
**依賴**：M1。
**風險**：pip opencv 與自編版行為差異（此 milestone 的存在理由）。

### M3 — 一鍵模型下載腳本
**範圍**：寫 `tools/download_models.py`（決策 #4 合併 JOBS 表），拉齊 5 來源模型到本 repo `models/`。
backend 的模型路徑常數改指本 repo `models/`（目前指 `../godot/models` 等）。
**驗收**：刪掉本 repo `models/` 後，`python tools/download_models.py` 跑完，
`models/` 出現所有 .onnx，接著 `python run.py` 完整 demo 跑通。
**依賴**：M1。
**風險**：HF repo 名/檔名與正本 JOBS 表抄錯 → 下載 404（驗收會抓到）。

### M4 — 發布收尾（README + LICENSE + .gitignore + requirements 定稿）
**範圍**：改寫 README 成獨立版（拿掉所有 `../` 前提，新增 clone→pip→download→run 流程）；
加 `.gitignore`（models/*.onnx、outputs/、__pycache__）；加 LICENSE（**Apache-2.0**，使用者已定）；
requirements.txt 定稿含 huggingface_hub、opencv-contrib-python。
**驗收**：一個**沒讀過此專案的人**照 README 走能跑起來（自審：逐行對照 demo 腳本無斷點）。
**依賴**：M1-M3。
**風險**：README 殘留 monorepo 假設。

### M5（可選）— CI：GitHub Actions 冒煙測試
**範圍**：workflow 在 CI 上 pip install + 跑現有 pytest（test_backend_project、test_preview_panel）
+ import 冒煙（能 `import studio.backend` 不炸）。模型太大不在 CI 下載，只驗非模型路徑。
**驗收**：push 後 Actions 綠燈。
**依賴**：M1-M4。
**風險**：CI 無 tkinter/display → 測試需挑不開 GUI 的部分（現有 pytest 應已是 headless）。

**GATE 3 通過**：M1 是端到端 walking skeleton（切斷最關鍵的 `../` 依賴並實跑）；
每個驗收都是可演示行為；無超規格 milestone。

---

## Phase 4 — Pre-mortem（死因與對策）

1. **整合炸點：vendor 漏搬遞移依賴** → M1 驗收特意「改名 sibling 目錄」逼出隱藏 import，
   在第一個 milestone 就引爆而非最後。
2. **依賴卡死：pip opencv 缺 dnn op 或行為不同** → 獨立成 M2 提前驗；降級方案（env 指自編 OpenCV）
   已寫進決策 #3 後果。
3. **範圍爆炸：「順便把 sibling 也 release 一下」/「順便攤平重寫成乾淨套件」** → 寫進 Non-goals
   與決策 #1；vendor 只搬不改。
4. **最樂觀預估：M3 模型路徑常數散落多處沒改乾淨** → M3 驗收用「刪 models/ 重下載再跑」
   強制走真實路徑，抓漏改的常數。
5. **授權地雷：vendor 進來的 code 是別人正本，且模型有各自 license** → M4 要處理 LICENSE，
   下載腳本註明各模型來源與其授權，避免發布侵權。

**GATE 4 通過**（5 死因各有對策）。

---

## Phase 5 — 執行協定

1. 每個 milestone 用 `rigorous-change` 執行，驗收用 `rigorous-verify`。
2. Milestone 結束三件事：①照驗收演示並記錄證據；②回顧計畫、必要時寫修訂補記；③寫 worklog。
3. 偏離計畫 → 先改本計畫檔（附補記）再繼續。
4. 本計畫檔位置：`anime-cutout-studio/docs/plan-release-packaging.md`。
5. **開工前開 WORKLOG.md**（此專案將成長期任務）。

### 修訂補記
（無）
