# M2 — pip OpenCV 驗證（rigorous-change 工作檔）

## Phase 0 — 需求結晶
**一句話**：證明使用者不必自編 OpenCV——在看不到 `D:\opencv5` 的乾淨 venv 裡，
靠 `pip install opencv-contrib-python` 就能讓 cv_loader 走到第 4 順位載入 pip cv2，
且 SAM2 / CLIPSeg / LaMa / gender 四條 cv2.dnn+onnx 路徑都跑得出結果。

**驗收條件**：
1. 新 venv（`pip install -r requirements.txt`，含 opencv-contrib-python）中，
   未設任何 opencv env、`D:\opencv5` 不在解析路徑 → `cv_loader` 載入的 cv2 來自 site-packages（pip），非 D:\opencv5。
2. 該環境 headless 跑 `load_image + auto_separate` → 找到角色且有 gender label（SAM2+YOLO+WD 三模型過 pip cv2.dnn）。
3. 該環境 clipseg engine + lama session 皆 loaded=True（CLIPSeg + LaMa 路徑過 pip）。
4. requirements.txt 定稿含 `opencv-contrib-python`，版本註記。

**Non-goals**：不改 vendor code；不改 cv_loader（靠既有第 4 順位 fallback）；不動模型下載（M3）。

**未知與假設**：
- pip 有 opencv-contrib-python==5.0.0.93（已查證，與自編同 5.0.0）。假設其 dnn 模組完整支援
  SAM2/CLIPSeg 用到的 op（驗收即為此設計）。
- 假設 cv_loader 未設 env 且 D:\opencv5 不可見時真的 fallback 到 pip import（驗收#1 證）。

## Phase 1 — 勘查

### cv_loader 解析邏輯（vendor/instsam/cv_loader.py，已讀全文）
`_find_cv2_package_parent()` 依序檢查候選 root 底下 `cv2/__init__.py` **是否存在於檔案系統**：
1-2. env `INSTSAM_OPENCV_ROOT` / `CLIPSEARCH_OPENCV_ROOT`（未設則跳過）
3. hardcode `D:\opencv5`（**只要這資料夾實際存在就命中**，與 env 無關）
4. 都沒有 → `import cv2`（pip wheel）

**障礙**：這台機器 `D:\opencv5` 實際存在 → 第 3 順位永遠命中，正常跑不到 pip fallback。
且我**不能刪 D:\opencv5**（其他專案在用），也**不能改 vendor code**（保 byte-identical）。

### 驗證方案（不改檔案、不刪 D:\opencv5）
在隔離 venv 的**測試 process 內** monkeypatch cv_loader 的 `_DEFAULT_OPENCV_ROOT` 指向不存在路徑，
模擬「使用者機器沒有 D:\opencv5」。這是誠實的：它精確重現目標情境（無自編 OpenCV、無 env），
且驗的是「fallback 到 pip cv2 後三條路徑能跑」——正是使用者會遇到的情況。
關鍵：cv_loader 在 `import` 時就執行 `cv2 = load_cv2()`（模組級），故 patch 必須在
**首次 import cv_loader 之前**完成 → 用 importlib 控制載入順序。

### 隔離 venv 需求
- 全新 venv（不繼承現有 site-packages 的任何 opencv）。
- `pip install -r requirements.txt` + `opencv-contrib-python`（先加進 requirements）。
- 模型仍用 M1 bootstrap 的 env 指原 monorepo（M2 不碰模型）。

### 不變量
- 不改 vendor code、不改 cv_loader、不刪 D:\opencv5。
- M1 的 bootstrap env 機制在新 venv 一樣要生效（模型才找得到）。

## Phase 2/3 — 改動
唯一 shipped 改動：`requirements.txt` 加 `opencv-contrib-python>=5.0` + 更新 OpenCV 註解。
驗證用 `docs/_m2_verify.py`（throwaway，不 ship，M4 要 gitignore 或刪）+ `.venv_m2test/`（M4 gitignore）。

## Phase 4 — 驗證結果（全通過）
隔離 venv：`python -m venv .venv_m2test` + `pip install -r requirements.txt`
（裝到 opencv-contrib-python 5.0.0.93、onnxruntime 1.27、numpy 2.5.1、pillow、pytoshop、six）。
- **AC#1 pip cv2 生效**：patch `_DEFAULT_OPENCV_ROOT` 為不存在路徑（模擬無 D:\opencv5）後，
  `cv2.__file__` = `.venv_m2test\Lib\site-packages\cv2\__init__.py`（pip），
  `from D:/opencv5: False`。✅（第一次 patch 寫錯——exec_module 會重跑 body 蓋掉 patch；
  改成 read source→字串替換 root→exec 才成功。）
- **AC#2 SAM2+gender**：headless auto_separate 找到 1 角色、gender=female。✅
- **AC#3 CLIPSeg+LaMa**：clipseg engine True、lama session True。✅
- **迴歸**：同 venv（pip cv2）`pytest studio/` → 20 passed。✅

## Phase 5 — 自審
- §A：`>=5.0` 下限正確（vendor code 依 OpenCV 5 API；pip 有 5.0.0.93）。
- **依賴精簡發現**：vendor 只用 `cv2.dnn`，**無** contrib-only 模組。故 plain `opencv-python`
  理論上也夠。但我實測的是 opencv-contrib-python（嚴格超集），為不 ship 未驗證改動，保留 contrib；
  M4 若要縮小可改 opencv-python 並重驗。
- §C：`_m2_verify.py` + `.venv_m2test/` 是 throwaway，**M4 必須 gitignore/刪，不可 ship**。

## M2 完成。下一步 = M3（模型一鍵下載腳本 + 模型路徑改指本 repo models/）。

