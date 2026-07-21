# M1 — vendor code + 切斷 ../ 依賴（rigorous-change 工作檔）

## Phase 0 — 需求結晶

**一句話重述**：把 studio 執行期偷偷依賴的 4 個 sibling 專案的 code（11 檔）
複製進本 repo 的 `vendor/`，並把「找 sibling 路徑」的邏輯集中改成「找本 repo vendor/」，
讓 studio 不再需要 `../anime-instance-sam` 等目錄存在也能 import 成功。

**驗收條件**：
1. 把 `d:\opencvTest\anime-instance-sam`、`clipseg-detect`、`godot-character-demo`
   三個目錄暫時改名（模擬使用者沒有 monorepo），`python run.py` 仍能啟動 GUI 不 ImportError。
2. 改名狀態下，Open 一張圖 → Auto separate 成功跑出角色（走 SAM2 + gender 路徑）。
3. `git diff` 中 backend.py / spinetree_export.py 的 `from instsam.x`、`from clipsegdet.x`、
   `from tools.x` import 語句本身**未改動**（只改 path 註冊邏輯）。
4. vendor/ 下的 11 支檔案與正本 byte-identical（純複製，未改）。

**Non-goals**：
- 不改模型路徑（M3 才做，此階段模型仍指原 monorepo 位置）。
- 不動 pip opencv（M2）。
- 不改 vendor 進來的 code 內容。
- 不改 studio 既有功能行為。

**未知與假設**：
- 假設 vendor 11 檔清單完整（Phase 1 spike 已盤點）。M1 驗收 #1 的「改名 sibling」
  正是為了逼出漏搬的遞移依賴。
- 假設 gender/seg 模型目錄（anime-gender-detect、anime-seg-detect）**不改名**——因為它們
  只提供模型檔不提供 code，M1 只切 code 依賴，模型依賴留 M3。故驗收 #1 只改「有 code」的三個目錄。

## Phase 1 — 勘查（完成）

### 修正 spike 漏網：code 依賴其實是 5 個來源，不是 4 個
原 plan spike 用 grep 漏了 backend.py:397 的 `from genderdet.gender import GenderClassifier`
（在 lazy property 內、pattern 沒涵蓋）。實際 studio 的 **code 依賴 = 4 個 package**：

| vendor package | 搬哪些檔 | 來源目錄 | studio 用到 |
|---|---|---|---|
| instsam | config, cv_loader, detectors, sam, animeseg, __init__ | anime-instance-sam/instsam | sam_config, cv2, YoloDetector, box_contains_center, SamSegmenter, AnimeForeground |
| clipsegdet | config, cv_loader, detector, tokenizer, __init__ | clipseg-detect/clipsegdet | cc(config), ClipSegDetector |
| genderdet | gender, cv_loader, config, __init__ | anime-gender-detect/genderdet | GenderClassifier |
| tools(lama) | lama_flat_inpaint.py | godot-character-demo/tools | run_lama_session, _create_session |

（seg 的 ISNet 只提供**模型**不提供 code，透過 instsam.animeseg 載入，故不需 vendor code。）

### 要改的兩處 path 邏輯（import 語句不動）
- backend.py:26-45 — `_ROOT=parents[2]` 算出 4 sibling 目錄塞 sys.path + 定義模型路徑常數。
- spinetree_export.py:23 — `from instsam.cv_loader import cv2`（依賴 sys.path 已被 backend 設好；
  但若單獨 import spinetree_export 而未先 import backend 會炸 → 故 bootstrap 要獨立可用）。

### 關鍵不變量（M1 不能打破）
- **模型路徑常數仍指原 monorepo**（LAMA_MODEL/GENDER_MODEL/GENDER_TAGS 用 `_ROOT/<sibling>/models`，
  sam_config.DEFAULT_SEG_MODEL、cc.DEFAULT_MODEL 在 vendor config 內仍用各自 `_ROOT`）。
  M1 只切 **code** 依賴，模型依賴 M3 才切。
- import 語句 `from instsam.x`/`from clipsegdet.x`/`from genderdet.x`/`from tools.x` 一字不改。

### 驗收 #1/#2 修正（因模型路徑常數還沒切）
「改名 sibling code 目錄」會同時讓模型路徑失效。故 M1 的乾淨驗法改為：
**在 vendor/ 就位後，把原 monorepo 的 4 個 code 目錄裡的 package 子資料夾（instsam/clipsegdet/
genderdet）+ godot tools 暫時改名**，但**保留 models/ 目錄原位**——這樣 code 只能從 vendor 解析，
模型仍找得到，可完整跑 Auto separate。具體：改名 `anime-instance-sam/instsam`→`instsam_HIDDEN` 等，
models 不動。這樣精準隔離「code 是否還依賴 ../」。

## Phase 2 — 設計與 Pre-mortem

### 改動計畫
1. **建 vendor/**：`vendor/instsam/`（6檔）、`vendor/clipsegdet/`（5檔）、`vendor/genderdet/`
   （4檔）、`vendor/tools/`（lama_flat_inpaint.py + 空 `__init__.py` 讓 `from tools.x` 可 import）。
   純複製，byte-identical。
2. **新增 studio/_bootstrap.py**：計算 `VENDOR = <repo>/vendor` 並 `sys.path.insert(0, VENDOR)`
   （冪等：已在則不重加）；同時 export `MONOREPO_ROOT`（= 原 `_ROOT`，供 backend 模型常數暫用，M3 移除）。
3. **backend.py:26-35 改**：`for p in (...): sys.path.insert` 段換成 `from . import _bootstrap`；
   模型路徑常數改用 `_bootstrap.MONOREPO_ROOT` 算（保留指原 monorepo，行為不變）。
   import 語句 37-41 不動。
4. **spinetree_export.py:23 前加** `from . import _bootstrap`（獨立可 import）。

### tools/ 需不需要 __init__.py？
原 godot-character-demo/tools 是否為 package？→ 需查。`from tools.lama_flat_inpaint import` 要求
`tools` 是可 import 的 package 或 namespace。原本靠 sys.path 有 godot 根、tools 底下有沒有 __init__
決定。Phase 3 開頭先確認，決定 vendor/tools 要不要補 __init__.py。

### 資料流
`import studio.backend` → 觸發 `from . import _bootstrap` → vendor 進 sys.path →
`from instsam import ...` 解析到 vendor/instsam → 模型常數用 MONOREPO_ROOT 指原 models（M1 不變）。

### Pre-mortem（3+ 死因）
1. **vendor 的 package 內部相對 import 壞掉**：instsam 各檔用 `from .cv_loader import cv2`
   （相對 import），只要整個 package 目錄完整複製、`__init__.py` 在，相對 import 不受影響。
   對策：連 `__init__.py` 一起複製，複製後驗證 `import vendor.instsam.sam` 不炸。
2. **兩份 instsam 衝突**：sys.path 同時有 vendor 和（M1 尚未移除的）原 monorepo path？
   →不會，M1 已把 backend 裡的 sibling sys.path.insert 拿掉，只剩 vendor。但若使用者環境曾
   `pip install` 過同名 package 會衝突→本專案無此情況。對策：驗收 #1 改名原目錄，確保只有 vendor 生效。
3. **tools 不是 package 導致 import 失敗**：見上，Phase 3 先確認補 __init__.py。
4. **spinetree_export 單獨被 import（如測試）時 vendor 未註冊**：對策 = 它自己也 `from . import _bootstrap`。

### 測試計畫
- 驗收#3/#4（diff 檢查 + byte-identical）：`git diff` 看 import 未動；`diff` 比對 vendor 與正本。
- 驗收#1/#2（行為）：改名原 code 目錄 → `python run.py` → Open 圖 → Auto separate。
- 迴歸：跑既有 pytest（test_backend_project、test_preview_panel）。

## Phase 4 — 驗證結果（全通過）
- **AC#4 byte-identical**：15 支源檔全部 `diff -q` 相同（tools/__init__.py 為新增空檔）。✅
- **AC#3 import 未改**：`git diff` 對 `from instsam/clipsegdet/genderdet/tools` 零 +/- 行。✅
- **AC#1 code 解耦**：改名 sibling code 目錄（instsam→instsam_HIDDEN 等，models 保留）後
  `import studio.backend` 成功，`sam_config.__file__` 指 `vendor/instsam/config.py`。✅
- **AC#2 行為**：改名狀態下 headless 跑 `Studio().load_image + auto_separate`：
  找到 1 個角色、gender=female；clipseg engine loaded=True；lama session loaded=True。
  四個 vendored engine（SAM2/gender/CLIPSeg/LaMa）全數解析成功。✅
- **迴歸**：改名狀態下 `pytest studio/` → 20 passed。✅
- **env 機制驗證**：`INSTSAM_ENCODER` 由 bootstrap setdefault 指原 monorepo，
  `DEFAULT_SAM_ENCODER` 解析到該路徑且檔案存在；`LAMA_MODEL` 與改前路徑一致。✅
- 已還原所有 HIDDEN 目錄，monorepo 完好。

## Phase 5 — 對抗式自審（1 輪三遍，零 finding）
- §A：`MONOREPO_ROOT`(_bootstrap.parents[1].parent) == 舊 `_ROOT`(backend.parents[2]) == opencvTest，
  模型常數路徑改後與改前逐一相同；`Path` 仍被使用（4 處）未變孤兒。
- §B：兩處 `import _bootstrap` 冪等（sys.path 檢查 + setdefault）；_bootstrap 不 import studio → 無循環。
- §C：移除孤兒 `import sys`；無 debug/註解 code/遺留。
- **已知遺留（非 M1 範圍，記給 M3）**：backend.py:388 LaMa 錯誤訊息字串仍寫
  `../godot-character-demo/tools/download_lama_model.py`（pre-existing，M3 改模型處理時一併更新）。

## M1 完成。下一步 = M2（pip opencv 驗證）。


