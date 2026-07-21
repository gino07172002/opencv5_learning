# M5 — GitHub Actions 冒煙 CI（rigorous-change 工作檔）

## Phase 0 — 需求結晶
**一句話**：加一個 GitHub Actions workflow，push/PR 時在乾淨 runner 上 `pip install -r requirements.txt`
→ import 冒煙（`import studio.backend` 不炸）→ 跑現有 pytest，全部**不需要下載 1.7GB 模型**。

**驗收條件**：
1. workflow YAML 語法正確（可被 GitHub Actions parse；本地用 python yaml.safe_load 驗）。
2. job 的每個 step 只依賴「無需模型」的路徑——實測證明：models 目錄不存在時 import 冒煙 + pytest 全過
   （已在 Phase 1 驗：hide models → 20 passed + import OK）。
3. workflow 正確處理「專案在 git root 的 `anime-cutout-studio/` 子目錄」——所有 python 指令在該子目錄執行。
4. workflow 只在 `anime-cutout-studio/**` 變動時觸發（paths filter），不被 monorepo 其他改動誤觸發。

**Non-goals**：不下載模型、不跑需要 GUI/DISPLAY 的測試、不跑完整 demo（那需要模型）；
不改任何 .py；不加 lint/coverage/matrix 以外的花俏東西（最小冒煙）。

**未知與假設**：
- 假設 pip `opencv-contrib-python` 在 Linux runner 可裝可 import（跨平台 wheel，合理；但**我無法在本機驗 Linux**，
  這是誠實的殘留風險——workflow 首次實跑在 GitHub 上才知道，屬 CI 本質）。
- 假設 GitHub runner 預設有 tkinter？→ 不需要，backend/preview_panel 不 import tkinter（Phase 1 已驗）。
  故不測 app.py（它 import tkinter）。

## Phase 1 — 勘查（完成）
- **現有測試不碰模型/GUI**：test_backend_project.py 用 `FakeClipSeg` mock；只 import `studio.backend`、
  `studio.preview_panel`；兩者皆**不 import tkinter**、模型 lazy load（import 不觸發）。
- **實測（模擬 CI 無模型）**：`mv models models_HIDDEN` 後 → `import studio.backend` OK、`pytest studio/` 20 passed。→ CI 可行。
- **結構**：git root = `D:/opencvTest`；專案在 `anime-cutout-studio/` 子目錄。workflow 需 `working-directory: anime-cutout-studio`。
- **無既有 .github/workflows**（新建）。
- **慣例**：無既有 CI 可參照 → 用 GitHub Actions 標準 setup-python + pip cache 慣例。

### 不變量
- workflow 不能依賴 models/（CI 不下載）；不能依賴 DISPLAY/tkinter。
- 所有 python step 在 `anime-cutout-studio/` 下跑（否則找不到 studio 套件與 requirements）。

## Phase 2 — 設計與 Pre-mortem
### 計畫
單一檔 `.github/workflows/ci.yml`（放 git root 的 .github）：
- trigger：push + pull_request，`paths: anime-cutout-studio/**`。
- job（ubuntu-latest）：checkout → setup-python(3.12) → `pip install -r requirements.txt`
  → import 冒煙 `python -c "import studio.backend, studio.preview_panel"`
  → `python -m pytest studio/ -q`。全部 `working-directory: anime-cutout-studio`。

### Pre-mortem（死因 + 對策）
1. **子目錄路徑錯**：忘了 working-directory → 找不到 requirements/studio。對策：job 層設 `defaults.run.working-directory`。
2. **Linux 裝不了 opencv-contrib-python 或缺系統庫**（如 libGL）→ import cv2 炸。對策：pip wheel 通常自帶；
   若炸，備援是 apt install libgl1（先不加，保持最小；首跑失敗再補——寫進已知風險）。
3. **YAML 縮排/語法錯**→ workflow 根本不跑。對策：本地 `yaml.safe_load` 驗語法（驗收#1）。
4. **paths filter 寫錯**→ 永不觸發或每次觸發。對策：驗收#4 檢查 filter 字串正確。

### 測試計畫
- AC#1：本地 python yaml.safe_load 解析 ci.yml 成功。
- AC#2：已於 Phase 1 實測（hide models → 20 passed + import OK）。
- AC#3/#4：靜態檢查 YAML 內容（working-directory、paths）正確。
- 真正的 CI 綠燈只能 push 後在 GitHub 觀察（誠實：本地無法完全代跑 Actions runner）。

## Phase 3 — 改動
新增 `.github/workflows/ci.yml`（放 git root）：push/PR + paths filter；ubuntu-latest；
defaults working-directory=anime-cutout-studio；steps = checkout → setup-python(3.12,pip cache)
→ apt libgl1+libglib2.0-0 → pip install -r requirements.txt → import 冒煙 → pytest。

## Phase 4 — 驗證
- **AC#1 YAML 語法**：`yaml.safe_load` 解析成功，job/steps/paths 結構正確。✅
- **AC#2 無需模型**：本地隱藏 models 跑 workflow 的兩個 run step（import 冒煙 + pytest）→ import PASS、20 passed。✅
- **AC#3 子目錄**：`defaults.run.working-directory=anime-cutout-studio`；cache-dependency-path 用 root 相對路徑。✅
- **AC#4 paths filter**：push/PR paths = [anime-cutout-studio/**, .github/workflows/ci.yml]，正確。✅
- **限制（誠實）**：GitHub runner 上的真實綠燈只能 push 後觀察；本機是 Windows，Linux apt/libGL 那段無法本地代跑。

## Phase 5 — 自審（2 輪）
- 第 1 輪抓到 §B 真 finding：pip `opencv-contrib-python`(full) 在 headless Linux runner import cv2 會缺
  `libGL.so.1` 而炸。查證：code **零** cv2 GUI 呼叫（純 dnn/影像 op）。修：workflow 加 apt libgl1+libglib2.0-0
  step（不動 requirements.txt，因桌面使用者有 libGL、換 headless wheel 是未驗證改動）。
- 第 2 輪三遍零 finding：step 順序正確（apt 在 pip 前）；`on:`→PyYAML True 是 PyYAML 1.1 quirk，
  GitHub 正常解析 bare on（保持慣例不 quote）；apt 在 working-directory 下無害（apt 不看 cwd）；
  comment 解釋 libGL 為何需要（符合註解紀律）。

## M5 完成。全部 milestone（M1-M5）完成。push 後於 GitHub Actions 觀察首次綠燈。
