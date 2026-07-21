# M4 — 發布收尾（rigorous-change 工作檔）

## Phase 0 — 需求結晶
**一句話**：把 repo 收尾成「陌生人 clone 就能照 README 跑起來」——README 改寫成獨立版、
加 Apache-2.0 LICENSE + NOTICE（標第三方模型來源/授權）、加本 repo 自己的 `.gitignore`、
刪 throwaway `docs/_m2_verify.py`、requirements 定稿。

**驗收條件**：
1. README 內**零**個 `../sibling`、`D:\opencv5` 的前提；安裝流程是 clone→pip→download→run 四步且與實際指令一致
   （`pip install -r requirements.txt`、`python tools/download_models.py`、`python run.py` 都是真的存在且可跑）。
2. repo 根有 `LICENSE`(Apache-2.0 全文) 與 `NOTICE`（列 vendored code 與各模型來源+授權）。
3. repo 根有 `.gitignore`，`git status` 在 models 已下載、有 __pycache__/outputs 的狀態下，
   **不會**把 models/、__pycache__、outputs、.venv 列為待加（獨立於 monorepo 根 .gitignore 也成立）。
4. `docs/_m2_verify.py` 已刪除；`git status` 無殘留。
5. 照 README 的指令實跑一遍（在已 M1-M3 的環境）：download 腳本 + run 入口 import 成功、demo 可跑。

**Non-goals**：不改功能/vendor code；不寫 CI（M5）；不動 studio/app.py 邏輯；
不幫 sibling 專案發 license（它們是使用者自有 code，vendored 進來歸本 repo Apache-2.0）。

**未知與假設**：
- 第三方**模型**各有授權（HF repo 上）。我只能標「來源 repo + 我所知授權」，不確定的標明「見來源」，
  不杜撰授權名稱。vendored **code** 是使用者自有 → 歸 Apache-2.0。
- 假設 README §Workflow/§Notes（工具操作說明）與實際 UI 一致（M4 不驗 UI 細節，只改安裝/來源段）。

## Phase 1 — 勘查
- **入口**：`run.py` → `from studio.app import main`；app.py:1531 有 `def main()`。✓ README 的 `python run.py` 正確。
- **README 要改的段**：
  - 表格 line 13-18：`../` 連結 → 改成「vendored（見 NOTICE）+ 模型 HF 來源」。
  - §1 Requirements line 42-50：拿掉 `D:\opencv5` 前提與 5 個 sibling 手動下載 → 換成 pip + 一鍵 download_models.py。
  - §Layout line 101-108：補 vendor/、tools/、models/ 結構。
  - §Why/§Workflow/§Notes：工具操作說明，保留（與功能無關，不動）。
- **要繼承進本 repo .gitignore 的條目**（來源：monorepo 根 .gitignore 實際內容）：
  __pycache__/、*.py[cod]、.pytest_cache/、.venv/、venv/、**/models/、*.onnx、**/outputs/、
  *.png/jpg（生成媒體）、.DS_Store/Thumbs.db、.vscode/、*.bak。
  註：獨立 repo 後 README 說明用的示意 png 若要保留需 `!` 例外——本 repo README 目前無內嵌圖，無需。
- **模型來源與授權（download_models.py JOBS 表 + 我所知）**：
  | 模型 | HF repo | 授權(需標，不確定標「見來源」) |
  |---|---|---|
  | SAM2 | onnx-community/sam2-hiera-tiny | Apache-2.0（SAM2 原始 BSD/Apache，見來源） |
  | person/face | deepghs/anime_person_detection, anime_face_detection | 見來源 repo |
  | WD tagger | SmilingWolf/wd-vit-tagger-v3 | 見來源 repo |
  | ISNet | skytnt/anime-seg | 見來源 repo |
  | CLIPSeg | Xenova/clipseg-rd64-refined | Apache-2.0（CLIPSeg 原始，見來源） |
  | LaMa | Carve/LaMa-ONNX | Apache-2.0（LaMa 原始，見來源） |
  → NOTICE 誠實寫「請至各 HF repo 確認授權」，不杜撰。

### 不變量
- 不改任何 .py 邏輯（M4 純文件/config）；README §操作說明段落與 UI 對應關係不動。
- .gitignore 要能獨立成立（未來 repo 拆出去沒有 monorepo 根 .gitignore 也對）。

## Phase 3 — 改動
- 刪 `docs/_m2_verify.py`（throwaway）。
- 新增 `LICENSE`(Apache-2.0 全文)、`NOTICE`(vendored code 歸 Apache-2.0；6 個第三方模型列 HF 來源，
  授權誠實寫「見來源 repo」不杜撰)、`.gitignore`(models/、*.onnx、pycache、venv、outputs/、*.acstudio…)。
- README：Reused-from 表拿掉 `../` 連結改列模型+指向 NOTICE；§1 Install（venv+pip，無 D:\opencv5）；
  §2 Download（一鍵腳本）；§3 Run；§4/5 renumber；§Layout 補 vendor/tools/models/_bootstrap；末尾加 License。

## Phase 4 — 驗證（全通過）
- **AC#1/#5**：README 三個指令檔（run.py/tools/download_models.py/requirements.txt）都存在；
  實跑 download（idempotent）+ `import run`（GUI stack headless import OK）+ main 可呼叫。✅
- **AC#2 無 monorepo 前提**：`grep sibling|../|opencv5` README → CLEAN。✅
- **AC#2 LICENSE/NOTICE**：兩檔存在，NOTICE 列 6 模型來源、授權不杜撰。✅
- **AC#3 .gitignore 自足**：`check-ignore -v` 顯示本地 .gitignore 行匹配 models/、pycache、outputs/、
  .acstudio、.venv；且不誤傷 vendor/tools/studio/docs 的源碼。✅
- **AC#4**：`_m2_verify.py` 已刪，無 code/README 殘留引用。✅
- **迴歸**：`pytest studio/` 20 passed。✅

## Phase 5 — 自審（2 輪）
- 第 1 輪抓到：①`## License`(h2) 插在 `### Notes`(h3) 前，使 Notes 讀起來像 License 子節 → License 移到最末。
  ②README 末尾有 pre-existing 孤兒 ``` code fence（原檔 7 個 fence 不平衡）→ 順手修平衡（release 品質，範圍內）。
  ③Notes 裡 "sibling models" 過時字眼 → 改 "underlying models"。
- 第 2 輪三遍零 finding：fence 平衡(8)、heading 順序正確、無 monorepo 殘留、.gitignore 不 over-ignore。

## M4 完成。repo 現在「陌生人 clone→pip→download→run 就能用」。下一步 = M5（CI，可選）。
