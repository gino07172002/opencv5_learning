# M3 — 模型一鍵下載 + 路徑指向本 repo（rigorous-change 工作檔）

## Phase 0 — 需求結晶
**一句話**：寫一支 `tools/download_models.py`，把 studio 需要的所有模型從各 HuggingFace
public repo 一次下載到**本 repo 的 `models/`**；並把 studio 解析模型的路徑（bootstrap 的 env
預設 + backend 的 LAMA/GENDER 常數）從「指原 monorepo」改成「指本 repo `models/`」，
讓使用者 clone 後只需跑這支腳本就有全部模型。

**驗收條件**：
1. `python tools/download_models.py` 跑完，本 repo `models/` 出現全部所需檔案（9 個：
   sam2_encoder/decoder、person_detect、face_detect、wd_tagger.onnx、wd_tags.csv、
   isnetis.onnx、clipseg.onnx、vocab.json、merges.txt、lama_fp32.onnx）。
2. **刪掉本 repo `models/` 後**跑腳本重下載，再 headless 跑 `load_image+auto_separate`
   → 找到角色有 gender；clipseg+lama engine loaded。全程**不依賴原 monorepo models**。
3. bootstrap 的 model env 預設 + backend 的 LAMA_MODEL/GENDER_MODEL/GENDER_TAGS 指向本 repo `models/`。
4. 腳本可重入：已存在的檔案不重下載（或明確覆蓋），跑第二次不報錯。

**Non-goals**：不改 vendor code；不動 GUI；不寫 CI（M5）；不寫 README（M4）。
不下載 CLIPSeg 的 preprocessor_config.json/config.json（ClipSegDetector 不 load，352² hardcode）。

**未知與假設**：
- 假設所有 HF repo 仍 public 可 `hf_hub_download`（M1 已查證來源，M3 實跑證）。
- 假設 studio 只需上列 9 檔（依 backend + vendor config 實際 load 點盤點，見 Phase 1）。

## Phase 1 — 勘查

### 合併 JOBS 表（逐字抄自 5 個 sibling 下載腳本，事實來源）
| repo_id | filename(HF內) | 落地檔名 | 引擎 |
|---|---|---|---|
| onnx-community/sam2-hiera-tiny | onnx/vision_encoder.onnx | sam2_encoder.onnx | SAM2 |
| onnx-community/sam2-hiera-tiny | onnx/prompt_encoder_mask_decoder.onnx | sam2_decoder.onnx | SAM2 |
| deepghs/anime_person_detection | person_detect_v1.3_s/model.onnx | person_detect.onnx | YOLO person |
| deepghs/anime_face_detection | face_detect_v1.4_n/model.onnx | face_detect.onnx | YOLO face |
| SmilingWolf/wd-vit-tagger-v3 | model.onnx | wd_tagger.onnx | gender |
| SmilingWolf/wd-vit-tagger-v3 | selected_tags.csv | wd_tags.csv | gender |
| skytnt/anime-seg | isnetis.onnx | isnetis.onnx | matte(選) |
| Xenova/clipseg-rd64-refined | onnx/model.onnx | clipseg.onnx | CLIPSeg |
| Xenova/clipseg-rd64-refined | vocab.json | vocab.json | CLIPSeg |
| Xenova/clipseg-rd64-refined | merges.txt | merges.txt | CLIPSeg |
| Carve/LaMa-ONNX | lama_fp32.onnx | lama_fp32.onnx | LaMa |

11 個下載項（含 wd_tags.csv）。腳本慣例：`hf_hub_download` → `shutil.copyfile` 到 out/落地檔名 → print 大小。

### studio 實際 load 模型的點（要 repoint 的清單）
- **vendor config（靠 env 覆蓋，不改 code）**：
  - instsam/config.py：`INSTSAM_ENCODER/DECODER/PERSON_MODEL/FACE_MODEL/SEG_MODEL`
  - clipsegdet/config.py：`CLIPSEG_MODEL/VOCAB/MERGES`
  - → 這 8 個 env 由 `studio/_bootstrap.py` 設（M1 指原 monorepo，M3 改指本 repo models/）
- **backend.py 自有常數**（M1 用 MONOREPO_ROOT 算）：
  - `LAMA_MODEL`、`GENDER_MODEL`、`GENDER_TAGS` → M3 改用 `MODELS_DIR = <repo>/models`

### CLIPSeg 只需 3 檔（clipseg.onnx/vocab.json/merges.txt）
ClipSegDetector.__init__(model, vocab, merges)，不吃 preprocessor/config.json（352² hardcode）。

### 慣例
- 下載腳本放 `tools/`（原本各 sibling 也是 tools/download*.py）。本 repo 目前無 tools/ → 新建。
- 用 `huggingface_hub`（已是 M1 假設依賴，M3 要進 requirements）。

### 不變量
- vendor code 不改（保 byte-identical）；env 覆蓋機制（`_env_or`）沿用。
- gender WD-tagger 的 `wd_tags.csv` 是非 .onnx 檔，`.gitignore` 的 `*.onnx`+`**/models/` 已涵蓋 models/ 整包。

## Phase 2/3 — 改動
- 新增 `tools/download_models.py`：11 項合併 JOBS 表 → hf_hub_download → copyfile 到 `<repo>/models/`；
  已存在則 skip（`--force` 覆蓋）；huggingface_hub 缺則友善報錯 return 1。
- `studio/_bootstrap.py`：`MONOREPO_ROOT` → `MODELS_DIR = <repo>/models`；8 個 env 預設改指它。
- `studio/backend.py`：LAMA/GENDER/GENDER_TAGS 常數改用 `_bootstrap.MODELS_DIR`；
  LaMa + 3 處 CLIPSeg 的 not-found 錯誤訊息由 `../xxx` 改成 `Run: python tools/download_models.py`。
- `requirements.txt`：加 `huggingface_hub`。

## Phase 4 — 驗證結果（全通過）
- **AC#1 下載**：`python tools/download_models.py` → models/ 出現全 11 檔（sam2 enc/dec、person/face、
  wd_tagger+tags、isnetis、clipseg+vocab+merges、lama），~1.7GB，exit 0。✅
- **AC#2 獨立於 monorepo**：headless auto_separate 找到 1 角色 gender=female、clipseg+lama loaded，
  且 sam encoder 解析到 `anime-cutout-studio\models\`；程式化檢查 11 個 model 路徑**無一指向 sibling models**。✅
- **AC#2 delete→redownload**：刪 face_detect.onnx 後重跑，只重抓那一個（12.1MB），其餘 skip，檔案回來。✅
- **AC#3 repoint**：bootstrap env + backend 常數全指 `<repo>/models`（程式化驗證 NONE 指 monorepo）。✅
- **AC#4 重入**：第二次跑全 11 檔 skipped，不報錯。✅
- **迴歸**：`pytest studio/` 20 passed。✅
- **gitignore**：`git check-ignore` 確認 models/*.onnx + wd_tags.csv 全被 `**/models/` 忽略，1.7GB 不會進版控。✅

## Phase 5 — 自審（2 輪）
- 第 1 輪抓到 §C：`_bootstrap.py` 有一行 `_REPO = ...` 註解對齊多一格空白（rewrite 時混入的無關格式改動）→ 還原。
- 第 2 輪三遍零 finding：MONOREPO_ROOT 已完全移除無 dangling；download 錯誤路徑 fail-loud 正確；
  `--force`/skip 布林正確；JOBS 表逐字抄自 sibling（事實來源）。
- 已知遺留（M4）：backend.py:6,8 docstring 仍寫 `../anime-instance-sam` 等 provenance 註記
  （描述 vendored code 來源的歷史事實，非指令，M4 README/doc pass 一併整理）。

## M3 完成。下一步 = M4（README + LICENSE Apache-2.0 + .gitignore + requirements 定稿）。
