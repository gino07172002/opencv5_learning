# M6 — 手動觸發打包 + 自動上 Release（rigorous-change 工作檔）

## Phase 0 — 需求結晶
**一句話**：加一個 `workflow_dispatch`（手動按鈕）觸發的 GitHub Actions，在 runner 上
下載模型、把 anime-cutout-studio 打包成兩個 zip（**完整版**=全部模型、**標準版**=去掉 clipseg），
自動建立 GitHub Release 並上傳兩個 zip 供人下載。

**驗收條件**：
1. workflow YAML 語法正確（本地 yaml.safe_load 過），且觸發方式是 `workflow_dispatch`（Actions 頁面手動按）。
2. 打包腳本（本地可跑）能產出兩個 zip：full 含全部 11 模型檔、standard 不含 clipseg.onnx/vocab.json/merges.txt
   （本地實測：解開 standard zip 無這 3 檔、full zip 有）。
3. zip 內含可跑的 repo（run.py/studio/vendor/tools/requirements/README/LICENSE/NOTICE/models/），
   **不含** dev 雜物（.venv/__pycache__/.pytest_cache/outputs/docs 的 *.rigor.md/WORKLOG.md/tools_h）。
   本地實測：解開 zip 後 `python run.py` 的 import 能成功（模型就位）。
4. workflow 有建立 Release 並上傳 asset 的權限（`permissions: contents: write`）。

**Non-goals**：不改 download_models.py 的公開行為（打包腳本自己組子集，不動下載腳本）；
不做 exe（之後）；不改任何 studio 功能/模型；不動既有 ci.yml（那是測試 CI，這是 release CI，分開）。

**未知與假設**：
- 假設 runner 磁碟夠放 1.5GB 模型 + 兩個 zip（ubuntu runner 有 14GB+，夠）。
- 假設 GitHub 單檔上限 2GB——full zip（~1.5GB 模型壓縮後更小）過關。
- Release 掛在 monorepo repo `opencv5_learning` 上（非 studio 專屬 repo）→ tag 用 `anime-cutout-studio-vX` 前綴避免混淆。
- 誠實：真正的 Release 建立只能在 GitHub 上實跑才知道；本機驗打包腳本 + workflow 語法。

## Phase 1 — 勘查
- **download_models.py**：只有 `--out-dir`/`--force`，**不支援下子集**（固定跑全 11 JOBS）。
  → 標準版策略：**下載全部 → 複製一份 models 子集（排除 clipseg 3 檔）→ 各自打 zip**，不改下載腳本。
- **clipseg = 3 檔**：clipseg.onnx (545MB)、vocab.json、merges.txt。標準版排除這 3 個。
- **打包該含/該排**：
  - 含：run.py, requirements.txt, README.md, LICENSE, NOTICE, docs/MANUAL.md + docs/manual/*,
    studio/（去 __pycache__ 與 test_*.py? → 保留 test 無妨，體積小）, vendor/, tools/download_models.py, models/。
  - 排：.venv*, __pycache__, .pytest_cache, outputs/, docs/*.rigor.md, WORKLOG.md, tools_h/, dryad.jpg(可留當範例，小)。
- **repo 結構**：git root = D:/opencvTest，studio 在 `anime-cutout-studio/` 子目錄。workflow 放 root `.github/workflows/`。
- **既有 ci.yml**：已有一個測試 workflow。M6 新增獨立 `release.yml`，不動 ci.yml。
- **Release 慣例**：runner 預裝 `gh` CLI，`gh release create <tag> <assets> --title --notes` 是最少依賴做法，
  不引第三方 action。需 `permissions: contents: write` 讓 GITHUB_TOKEN 能建 release。

### 不變量
- 不改 download_models.py 公開行為；不改 studio 功能；不動 ci.yml。
- 打包腳本本地可獨立跑（不只 CI 內），才驗得動。

## Phase 2 — 設計與 Pre-mortem
### 計畫（2 檔）
1. **`tools/make_release.py`**（本地可跑的打包腳本）：
   - 參數 `--models-dir`（預設 repo models/）、`--out-dir`（放 zip）、`--version`。
   - 用 stdlib `zipfile` 打兩個 zip：`anime-cutout-studio-<ver>-full.zip`（含全部 models）、
     `-standard.zip`（models 排除 clipseg.onnx/vocab.json/merges.txt）。
   - 明確的 include allowlist（run.py/requirements/README/LICENSE/NOTICE/studio/vendor/tools/docs MANUAL+manual/models）
     + 明確 exclude（__pycache__/.pytest_cache 等），避免打進雜物。
   - zip 內頂層目錄統一為 `anime-cutout-studio/`（解壓即得資料夾）。
2. **`.github/workflows/release.yml`**（workflow_dispatch）：
   - `permissions: contents: write`；ubuntu-latest；working-directory: anime-cutout-studio。
   - steps: checkout → setup-python → apt libgl1（沿用 ci 的教訓）→ pip install → 
     `python tools/download_models.py` → `python tools/make_release.py --version ${{ inputs.version }}` →
     `gh release create` 上傳兩個 zip。
   - `inputs.version`（手動觸發時填版本，如 v0.1.0）。

### 資料流
version 由 workflow_dispatch input 帶入 → make_release.py 命名 zip → gh release tag。
models/ 由 download 步驟填好 → make_release 讀它組兩個子集。

### Pre-mortem（死因 + 對策）
1. **standard zip 漏排/多排 clipseg 檔**：排錯→標準版仍含 545MB 或缺了必要檔。
   對策：驗收#2 本地解 zip 檢查檔案清單精確。
2. **zip 打進 __pycache__/.venv 雜物**→ 體積爆/含垃圾。對策：allowlist + exclude 明確，驗收#3 解 zip 查。
3. **gh release 權限不足**→ workflow 失敗。對策：`permissions: contents: write` 寫明；誠實標「首跑才知」。
4. **download_models 在 CI 沒 HF token 被 rate-limit**→ 下載慢/失敗。對策：hf_hub_download 匿名可用（M3 驗過），
   慢但可行；記為已知風險。
5. **zip 內模型路徑不對**→ 使用者解壓跑不動。對策：驗收#3 解 zip 後實測 import。

### 測試計畫
- AC#1：yaml.safe_load 驗 release.yml；grep 確認 workflow_dispatch。
- AC#2：本地跑 make_release.py，解兩個 zip 比對模型清單（full 有 clipseg、standard 無）。
- AC#3：解 zip → 該有的檔在、雜物不在 → 用 zip 內容跑 import 冒煙。
- AC#4：grep release.yml 有 permissions: contents: write。
- 誠實限制：Release 實際建立只能 push+手動觸發後在 GitHub 看。

## Phase 3 — 改動
- 新增 `tools/make_release.py`（本地可跑）：allowlist 打包 source + models 子集，出 full/standard 兩 zip。
- 新增 `.github/workflows/release.yml`：workflow_dispatch(version input)、permissions contents:write、
  checkout→setup-python→apt libgl1→pip→download_models→make_release→gh release create 上傳兩 zip。
- `.gitignore` 加 `dist/`（本地打包產物不進版控）。

## Phase 4 — 驗證（全通過，Release 建立除外）
- **AC#1**：yaml.safe_load(utf-8) 過；trigger=workflow_dispatch + version input。✅
- **AC#2**：本地跑 make_release → full 1257MB/59檔（含 clipseg trio）、standard 899MB/56檔（無 clipseg 3 模型檔）。
  解 zip 程式化檢查：full HAS_CLIPSEG True、standard False。✅
- **AC#3**：解 zip 頂層結構乾淨（無 __pycache__/.venv/.pytest_cache/rigor/WORKLOG/tools_h/outputs）；
  在解壓目錄 clean subprocess import studio.backend → IMPORT_OK、MODELS_DIR 指向解壓內的 models/、encoder present。✅
- **AC#4**：permissions contents:write present。✅
- **迴歸**：pytest studio/ 20 passed；make_release.py ast 語法 OK。✅
- **誠實限制**：GitHub Release 實際建立/上傳只能手動觸發後在 GitHub 觀察；本機 Windows 無法代跑 Linux runner。

## Phase 5 — 自審（2 輪）
- 第 1 輪 §B 真 finding：release.yml 把 `${{ inputs.version }}` 直接內插進 run: shell（GitHub Actions
  script injection class；雖只有寫入權者能觸發、屬自傷，仍是已知反模式）→ 改成 env `VERSION` 綁定、shell 用 "$VERSION"。
- 第 2 輪三遍零 finding：subset 邏輯已實測；gh release create 遇重複 tag 會失敗＝正確不覆寫；
  dist/ 已 gitignore；make_release 缺檔 fail-loud；沿用 ci 的 libGL apt。

## M6 完成。push 後在 Actions 頁面手動觸發 "anime-cutout-studio release"、填 version 即產生 Release。
