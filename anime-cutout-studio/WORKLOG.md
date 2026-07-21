# WORKLOG — anime-cutout-studio 獨立發布

計畫：[docs/plan-release-packaging.md](docs/plan-release-packaging.md)
里程碑：M1 vendor 解耦 → M2 pip opencv → M3 模型一鍵下載 → M4 README/LICENSE(Apache-2.0) → M5 CI(選)

---

## 2026-07-21 — M1 完成（vendor code + 切斷 ../ code 依賴）

**做到哪**：
- 建 `vendor/{instsam,clipsegdet,genderdet,tools}`，複製 16 檔（15 源檔 byte-identical + tools/__init__.py 新增空檔）。
- 新增 `studio/_bootstrap.py`：把 `vendor/` 加 sys.path；用 `setdefault` 把 vendored config 的模型路徑
  env（INSTSAM_*、CLIPSEG_*）指回原 monorepo models/（M1 不切模型，M3 才切）。
- `backend.py`：移除 `../` sys.path 註冊段 → 改 `from . import _bootstrap`；模型常數改用 `MONOREPO_ROOT`；
  移除孤兒 `import sys`。import 語句 `from instsam.x` 等一字未動。
- `spinetree_export.py`：加 `from . import _bootstrap` 讓它獨立可 import。
- 走完 rigorous-change 六 phase，工作檔 [docs/m1-vendor.rigor.md](docs/m1-vendor.rigor.md)。

**驗證證據**：改名 3 個 sibling code 目錄 + lama 檔（models 保留）後 → `import studio.backend` 成功走 vendor；
headless `auto_separate` 找到 1 角色 gender=female、clipseg/lama engine 皆 loaded；`pytest studio/` 20 passed。已還原 HIDDEN。

**踩坑 / 學到**：
- plan 的 spike 漏掉第 4 個 code 依賴 `genderdet`（backend.py:397 lazy import）。已補進 vendor。
- vendored `config.py` 用 `__file__` 相對算 `MODELS_DIR`，複製後會指向不存在的 `vendor/models`。
  靠 bootstrap 設 env（config 內建 `_env_or` 出口）解回原位，**未改 vendored code**（保 byte-identical）。

**下一步 = M2**：requirements 加 `opencv-contrib-python`，在清掉 `D:\opencv5` 與 OpenCV env 的新 venv
跑完整 demo，驗 cv_loader 第 4 順位 pip cv2 能撐 SAM2/CLIPSeg/LaMa 三條 dnn/onnx 路徑。

**環境**：Windows；Python 有 pip cv2？未確認（M2 要查）。目前跑的是 `D:\opencv5` 自編版。
git 尚未 commit（等使用者指示）。

---

## 2026-07-21 — M2 完成（pip OpenCV 驗證，切斷 D:\opencv5 依賴）

**做到哪**：
- requirements.txt 加 `opencv-contrib-python>=5.0` + 更新 OpenCV 註解（唯一 shipped 改動）。
- 建隔離 venv 實測：pip 有 opencv-contrib-python **5.0.0.93**（與自編同 5.0.0，API 相容）。
- 工作檔 [docs/m2-pip-opencv.rigor.md](docs/m2-pip-opencv.rigor.md)。

**驗證證據**（隔離 venv，patch 掉 D:\opencv5）：cv2 載自 venv pip site-packages（非 D:\opencv5）；
headless auto_separate 找到 1 角色 gender=female；clipseg+lama engine 皆 True；`pytest studio/` 20 passed。
→ **使用者不必自編 OpenCV**，最後一個致命風險解除。

**踩坑 / 學到**：
- cv_loader 第 3 順位 hardcode 檢查 `D:\opencv5` 是否**存在於檔案系統**（與 env 無關），
  只要那資料夾在就永遠遮蔽 pip。驗證得 patch `_DEFAULT_OPENCV_ROOT`（不刪 D:\opencv5、不改 vendor）。
- patch 第一版錯：`exec_module` 重跑 body 蓋掉 patch → 改成 read source→字串替換→exec 才對。
- vendor 只用 `cv2.dnn`，無 contrib-only 模組 → 未來可縮成 plain opencv-python（需重驗）；本輪保留已驗證的 contrib。

**清理**：throwaway `.venv_m2test/`（297M）已刪；`docs/_m2_verify.py` 保留當證據，**M4 需 gitignore/刪，不可 ship**。

**下一步 = M3**：寫 `tools/download_models.py`（合併 5 來源 HF JOBS 表）拉模型到本 repo `models/`；
backend 模型路徑 + bootstrap env 改指本 repo `models/`（目前指原 monorepo）。驗收：刪 models/ → 跑腳本 → 完整 demo。

**環境**：Windows, Python 3.13.14；pip opencv-contrib-python 5.0.0.93 確認可用。git 尚未 commit。

---

## 2026-07-21 — M1+M2 已 commit+push；M3 完成（模型一鍵下載 + 路徑指本 repo）

**commit**：`f4b3bca` (M1+M2) 已 push 到 origin/main。

**M3 做到哪**：
- 新增 `tools/download_models.py`：11 項合併 JOBS 表（5 來源 HF public repo），下載到 `<repo>/models/`，
  已存在 skip / `--force` 覆蓋 / huggingface_hub 缺則友善報錯。
- `_bootstrap.py`：`MONOREPO_ROOT` → `MODELS_DIR = <repo>/models`，8 env 改指它。
- `backend.py`：LAMA/GENDER/GENDER_TAGS 常數改用 MODELS_DIR；LaMa + 3 CLIPSeg not-found 訊息改成 `Run: python tools/download_models.py`。
- `requirements.txt`：加 huggingface_hub。
- 工作檔 [docs/m3-download-models.rigor.md](docs/m3-download-models.rigor.md)。

**驗證證據**：下載全 11 檔 ~1.7GB exit 0；headless demo 讀 `<repo>/models` 跑出角色+gender+clipseg+lama；
程式化驗證 11 個 model 路徑無一指向 sibling；刪 face_detect 重跑只補那一個；重入全 skip；`pytest studio/` 20 passed；
`git check-ignore` 確認 models/ 被 `**/models/` 忽略不進版控。

**踩坑**：自審抓到 `_bootstrap.py` 一行註解對齊多一格空白（無關格式改動）→ 還原。

**現況**：M1✅ M2✅ M3✅。studio 現在**完全不依賴原 monorepo**（code+opencv+模型全部自足）。
M3 改動尚未 commit。

**下一步 = M4**：README 改寫成獨立版（clone→pip→download→run，拿掉 ../ 前提）；加 LICENSE（Apache-2.0）；
本 repo 自己的 `.gitignore`（目前靠 monorepo 根 .gitignore，獨立 repo 後要有自己的）；requirements 定稿。
注意：`docs/_m2_verify.py` 是 throwaway 要決定刪或 gitignore；README 別再提 sibling 專案為前提。

**環境**：Windows, Python 3.13.14；HF 模型已下載在 `<repo>/models/`（1.7GB，gitignored）。

---

## 2026-07-21 — M3 已 commit+push；M4 完成（發布收尾）

**commit**：`20d6f4c` (M3) 已 push origin/main。

**M4 做到哪**：
- 刪 throwaway `docs/_m2_verify.py`。
- 新增 `LICENSE`(Apache-2.0)、`NOTICE`(vendored code + 6 個第三方模型 HF 來源，授權誠實寫「見來源」)、
  `.gitignore`(本 repo 自足：models/、*.onnx、pycache、venv、outputs/、*.acstudio)。
- README 改寫：拿掉全部 `../sibling` + `D:\opencv5` 前提，改成 §1 Install(venv+pip) → §2 Download(一鍵) →
  §3 Run；§Layout 補 vendor/tools/models；末尾加 License 段。
- 工作檔 [docs/m4-release-polish.rigor.md](docs/m4-release-polish.rigor.md)。

**驗證**：README 三指令檔都存在且實跑 OK（download idempotent、import run headless OK）；
grep README 無 sibling/../opencv5；.gitignore `check-ignore` 確認擋 models/pycache/outputs 且不誤傷源碼；
`pytest studio/` 20 passed。

**踩坑（自審抓到）**：License(h2) 原插在 Notes(h3) 前→移到最末；README 末尾 pre-existing 孤兒 ``` fence→修平衡；
Notes 裡 "sibling models"→"underlying models"。

**現況**：M1✅ M2✅ M3✅ M4✅。**repo 已達「陌生人 clone→pip→download→run 就能用」**。M4 尚未 commit。

**下一步 = M5（可選）**：GitHub Actions 冒煙測試（pip install + pytest + import 冒煙；模型太大不在 CI 下載）。
若不做 CI，release packaging 主線到 M4 即完成，可直接開 GitHub repo 發布。

**環境**：Windows, Python 3.13.14；pip opencv-contrib-python 5.0.0.93；模型在 `<repo>/models/`（gitignored）。

---

## 2026-07-21 — M4 已 commit+push；M5 完成（CI 冒煙，全計畫收尾）

**commit**：`fd6accd` (M4) 已 push origin/main。

**M5 做到哪**：
- 新增 `.github/workflows/ci.yml`（放 git **root** `D:/opencvTest/.github`，非 studio 子目錄）：
  push/PR + `paths: anime-cutout-studio/**`；ubuntu-latest；`working-directory: anime-cutout-studio`；
  steps = checkout → setup-python(3.12) → **apt libgl1+libglib2.0-0** → pip install → import 冒煙 → pytest。
- 工作檔 [docs/m5-ci.rigor.md](docs/m5-ci.rigor.md)。

**驗證**：YAML `safe_load` 解析 OK；本地隱藏 models 跑 workflow 的 run steps → import 冒煙 PASS + 20 passed
（證明 CI 不需模型）；paths/working-directory 靜態檢查正確。

**踩坑（自審抓到的真 finding）**：pip opencv-contrib-python(full) 在 headless Linux runner import cv2 會缺
`libGL.so.1` 而炸；code 零 cv2 GUI 呼叫 → workflow 加 apt libgl1 修掉（不動 requirements.txt）。

**誠實限制**：本機 Windows，GitHub Actions 真實綠燈只能 push 後在 GitHub 觀察；Linux/libGL 那段無法本地代跑。

**現況**：**M1✅ M2✅ M3✅ M4✅ M5✅ — 全計畫完成。** repo 可 clone→pip→download→run，且有 CI 冒煙。
M5 尚未 commit。push 後去 GitHub Actions 看首次 run 結果，若 libGL/其他環境問題再補（已預留備援思路在 rigor 檔）。

**環境**：Windows, Python 3.13.14；pip opencv-contrib-python 5.0.0.93。
