# Anime Cutout Studio 操作手冊

Anime Cutout Studio 是一套 CPU-only 的互動式去背、角色分離、部件拆分與修補工具。這份手冊使用專案內附的 [`dryad.jpg`](../dryad.jpg) 示範完整流程。

本程式最常用來完成三種工作：

1. 從多人圖片中分離完整角色。
2. 用 CLIPSeg 文字提示新增角色／物件，或把角色拆成可分層的 Parts。
3. 修補遮擋區域，輸出透明 PNG、完整圖片、分層 PSD 或可續編輯專案。

> 本手冊中的按鈕名稱保留程式介面的英文，方便直接對照操作。

## 1. 安裝、下載模型與啟動

需求：Python 3.10 或以上版本。Windows 與 macOS 的標準 Python 安裝程式通常已包含 tkinter；Linux 可能需要另外安裝 `python3-tk`。

在專案根目錄執行：

```bash
python -m venv .venv
```

啟用虛擬環境：

```powershell
# Windows PowerShell
.venv\Scripts\Activate.ps1
```

```bash
# Linux / macOS
source .venv/bin/activate
```

安裝依賴、下載模型並啟動：

```bash
pip install -r requirements.txt
python tools/download_models.py
python run.py
```

模型約 1.7 GB，只需下載一次。已存在的檔案會被略過，因此下載中斷後可以安全地重新執行指令。

## 2. 介面總覽

![完整的 Anime Cutout Studio 主視窗](manual/01-ui-overview.jpg)

介面由以下區域組成：

| 區域 | 用途 |
|---|---|
| 上方第一列 | 開啟圖片／專案、儲存專案、Auto separate、模式切換、彈出 Preview |
| 上方第二列 | Inpaint、筆刷大小、Highlight 顏色、PNG／圖片／PSD 輸出 |
| Layers / workspaces | 在 Main 與獨立角色工作區之間切換 |
| Characters | 頂層角色或物件清單、Subject 名稱與性別 |
| Cut / Split | CLIPSeg 文字切割、框選、Auto set、Parts tree 與提示點管理 |
| 中央 Canvas | 顯示圖片、遮罩、提示點、框選與 Inpaint 塗抹範圍 |
| 右上 Navigator | 縮放、Fit 與快速移動畫面位置 |
| 右下 Preview | 即時顯示真正會輸出的透明去背結果 |
| 底部狀態列 | 顯示目前操作、進度、完成結果或錯誤原因 |

左側面板內容較長時，可以把滑鼠移到左側後使用滾輪捲動。主 Canvas 上的滾輪則用來縮放圖片。

## 3. 先理解 Character、Part 與 Workspace

### Character

`Characters` 清單中的每一筆都是一個頂層分離物件。它可以是人物，也可以是用文字找出的劍、動物或其他物件。

Character 可以透過三種方式建立：

- **Auto separate**：自動找出圖片中的人物。
- **New character from text**：以 CLIPSeg 搜尋整張圖片並建立新 Character。
- **Add character**：建立空白 Character，再用提示點手動切出範圍。

### Part

Part 是 Character 內部的部件，例如 `hair`、`head`、`torso`、`left forearm`。Part 會出現在 `Parts (tree)`，可繼續建立子 Part，最後輸出成 PSD 圖層或 Spine tree。

### Workspace

`Main` 是原始工作區。使用 **Isolate** 可以把選取 Character 移到獨立 Workspace，讓後續切割、筆刷與 Inpaint 不影響 Main。

## 4. 最快的完整角色去背流程

### 4.1 開啟圖片

按 **Open…**，選擇 JPG、JPEG、PNG、BMP 或 WebP 圖片。

![dryad.jpg 已載入完整主視窗](manual/02-image-loaded.jpg)

圖片載入後，Characters 仍是空白。這時可以選擇：

- 按 **Auto separate** 自動找出所有人物。
- 使用 **New character from text** 只找指定角色或物件。
- 在 `Subject` 輸入名稱後按 **Add character**，手動建立角色。

### 4.2 自動分離人物

按 **Auto separate**，等待底部狀態列顯示完成。

![Auto separate 完成後的男女角色與完整介面](manual/03-auto-separated.jpg)

Auto separate 會依序：

1. 偵測圖片中的人物與臉部。
2. 以 SAM2 建立每個人物的遮罩。
3. 以 WD tagger 標示性別。
4. 保持各 Character 的像素互斥，避免兩個角色同時擁有同一個像素。

顯示顏色：

- 藍色：male。
- 粉紅色：female。
- 其他顏色：性別未知或自訂物件。

> **Auto separate 會重建目前 Workspace 的 Characters。** 已經手動修正或拆分 Parts 時，建議先按 **Save project** 再重新執行。

### 4.3 選取、命名與修正性別

必須從 `Characters` 清單選取角色；點 Canvas 不會切換選取的 Character。

- 在 `Subject` 輸入名稱後按 Enter，可重新命名選取角色。
- **Male**／**Female**：手動指定性別。
- **Re-detect**：重新以 WD tagger 判斷目前 Workspace 內角色的性別。
- `Remove`：未選 Part 時，會移除目前 Character。

## 5. 用提示點修正 Character 遮罩

先在 Characters 清單選取角色，並切換到 **Cut** 模式。

![選取 Dryad 並加入正負提示點](manual/04-character-refine.jpg)

| 操作 | 意義 |
|---|---|
| 左鍵點一下 | 綠色正提示點：這裡屬於目前 Target |
| 右鍵點一下 | 紅色負提示點：這裡不屬於目前 Target |
| **Delete point** 後點提示點附近 | 刪除最接近的正／負提示點 |
| Shift + 左鍵或右鍵 | 快速刪除附近提示點 |

每次新增或刪除提示點後，SAM2 都會重新計算 Target。修正時同時觀察右下 Preview；Canvas 上的半透明顏色只是工作遮罩，Preview 才是實際輸出結果。

常見修正方式：

- 鄰近人物的手臂混入：在那隻手臂上加負提示點。
- 自己的腳、頭髮或衣角遺漏：在遺漏處加正提示點。
- 一個提示點讓結果變差：使用 Delete point 移除，不必重新開始。

## 6. 全圖 CLIPSeg：以文字新增 Character／物件

這條流程不需要先執行 Auto separate，也不需要先選 Character。

1. 在 `Text` 輸入英文搜尋提示，例如 `woman`。
2. 按 **New character from text**。
3. CLIPSeg 會搜尋整張圖片，SAM2 再依搜尋範圍建立遮罩。
4. 成功後，結果會加入 Characters、以 Text 作為初始 Subject，並自動被選取。

![以 woman 搜尋整張圖片並建立 Character](manual/05-clipseg-whole-woman.jpg)

可以繼續輸入另一個提示詞，例如 `man`，再次建立頂層 Character。

![以 man 建立第二個頂層 Character](manual/06-clipseg-whole-man.jpg)

全圖文字搜尋適合：

- 只想抓出特定人物，不想先 Auto separate。
- 人物偵測沒有找到的角色。
- 劍、寵物、帽子等非人物物件。

注意事項：

- CLIPSeg 對英文提示通常較穩定。
- 簡短、具體的名詞通常比長句可靠，例如 `woman`、`man`、`hair`、`tree`。
- 新增的物件預設性別為 `?`；人物可用 Male、Female 或 Re-detect 修正。
- 若分數太低，程式會顯示找不到物件；改用同義詞、較大的物件名稱，或使用 Add character 手動建立。

## 7. 手動建立空白 Character

當 Auto separate 與全圖文字搜尋都不適合時：

1. 在 `Subject` 輸入新角色名稱。
2. 按 **Add character**。
3. 新增的 Character 一開始沒有遮罩。
4. 在 Canvas 上對屬於它的區域加入左鍵正提示點。
5. 用右鍵負提示點排除錯誤區域。

**Add character** 與 **New character from text** 不同：前者建立空白角色讓你手動切割；後者會先用 CLIPSeg 搜尋整張圖。

## 8. 在 Character 內用 CLIPSeg 拆 Part

這是另一條文字流程，必須先選 Character。

1. 從 Characters 選取 Character。
2. `Layer name` 輸入輸出節點名稱，例如 `hair`。
3. `Text` 輸入 CLIPSeg 搜尋內容，例如 `hair`。
4. 按 **Cut by text**。

![在 woman 內以 CLIPSeg 切出 hair Part](manual/07-clipseg-part-hair.jpg)

### Layer name 與 Text 的差異

| 欄位 | 用途 |
|---|---|
| `Layer name` | Parts tree、PSD 與 Spine 中使用的節點／圖層名稱 |
| `Text` | CLIPSeg 實際搜尋的內容 |

兩者可以不同。例如 Layer name 使用 `front_hair`，Text 使用 `hair`。

### Target 決定搜尋範圍

- 只選 Character：新 Part 建立在 Character 根層。
- 選取 Parts tree 中的 Part：搜尋限制在該 Part 內，新結果成為它的子 Part。

例如先選 `head`，再切 `face`，Target 會顯示 `Character ▸ head`，face 會巢狀在 head 下方。

### 修正 Part

在 Parts tree 選取 Part 後，Cut 模式的左右鍵提示點會修正該 Part，而不是整個 Character。右下 Preview 也會切換成該 Part。

## 9. + Box、Auto set 與 Solid fill

### + Box

文字搜尋不準確時：

1. 輸入 `Layer name`。
2. 按 **+ Box**。
3. 在 Canvas 按住左鍵拖出方框。
4. SAM2 會在方框提示下建立 Part。

若 Parts tree 已選取父 Part，新 Part 仍會建立在該父節點之下。

### Auto set

選取 Character 或父 Part 後按 **Auto set**，程式會嘗試建立預設部件：

- hips、torso、head、face、hair
- left/right upper arm
- left/right forearm
- left/right thigh
- left/right calf

![Auto set 建立 Parts tree](manual/08-auto-set-parts.jpg)

左右是以觀看者視角的圖片左右位置命名。信心不足的部件會被略過，不會硬切錯誤結果；請改用 **+ Box** 或手動提示點補上。

### Solid fill

**Solid fill (close interior holes)** 預設開啟，用來關閉遮罩內因高光、花紋或陰影造成的小洞。

- 一般實心角色／衣物：保持開啟。
- 透明薄紗、髮絲或刻意保留孔洞：關閉後比較適合。

## 10. Brush 模式直接修改 Part

Brush 是直接編輯 Part mask 的工具，不會重新呼叫 SAM2。

1. 在 Parts tree 選取一個 Part。
2. 切換到 **Brush**。
3. 使用上方 Brush 滑桿調整半徑。
4. 左鍵拖曳：加入遮罩。
5. 右鍵拖曳：擦除遮罩。

Brush 只能編輯選取的 Part。若未選 Part，狀態列會提示先選取 Parts tree 節點。

適合使用 Brush 的情況：

- 只差一小段邊緣。
- SAM2 提示點反覆抓到錯誤物件。
- 需要硬邊界的局部修改。

## 11. Isolate 與 Workspace

選取 Character 後按 **Isolate**，角色與其 Parts tree 會移到獨立 Workspace。

![woman 已移到獨立 Workspace](manual/09-isolated-workspace.jpg)

獨立 Workspace 的特性：

- 與 Main 使用相同 Canvas 尺寸與座標。
- 圖片、Character、Parts 與 Inpaint 編輯彼此獨立。
- Workspace 名稱旁會顯示 `⧉`。
- 按 **Merge back** 可把目前獨立 Workspace 合回 Main。

Isolate 適合在細修單一角色、局部 Inpaint 或避免其他角色干擾 Part 切割前使用。

## 12. Inpaint 修補遮擋區域

Inpaint 使用 LaMa 依周圍像素填補塗抹區域。它是環境脈絡填補，不是完整肢體生成器。

1. 建議先按 **Save project**。
2. 切換到 **Inpaint**。
3. 調整 Brush 大小。
4. 在要替換的區域按住左鍵塗抹；紅色代表 Inpaint mask。
5. 塗錯時按 **Clear paint** 清除全部塗抹，再重畫。
6. 按 **Inpaint fill**，等待底部狀態列顯示完成。

![Inpaint 前的紅色塗抹範圍](manual/10-inpaint-mask.jpg)

![LaMa 完成填補後的結果](manual/11-inpaint-result.jpg)

建議：

- 遮罩跨過現有邊緣並包含一些周圍紋理，通常比只塗空白區有效。
- 適合小到中型遮擋、背景延伸或局部瑕疵。
- 不適合憑空重畫整隻手臂、臉部或大面積服裝。
- 填補結果會寫入目前 Workspace 的工作圖片。
- 原有 Character／Part mask 不會自動跟隨新像素；完成後視需要重新切割或加入提示點。

## 13. 縮放、平移、Navigator 與 Preview

### 主 Canvas

| 操作 | 效果 |
|---|---|
| 滑鼠滾輪 | 以游標位置為中心縮放 |
| 中鍵拖曳 | 平移 Canvas |
| Space + 左鍵拖曳 | 平移 Canvas |
| 右上 `−`／`+` 或滑桿 | 調整縮放倍率 |
| **Fit** | 重設為完整圖片適合視窗 |
| 點擊／拖曳 Navigator | 快速移動到圖片中的指定位置 |

### 右下嵌入式 Preview

- 顯示目前 Character 或 Part 的透明去背結果。
- 拖曳標題列可移動面板。
- 拖曳右下角可調整大小。
- 把 Preview 內容拖到支援的繪圖程式，可輸出緊密裁切 PNG。

### Preview 彈出視窗

按上方 **Preview ↗** 或嵌入式 Preview 的箭頭。

![完整主程式與彈出的 Cutout preview](manual/12-preview-export.jpg)

彈出 Preview 支援：

- 棋盤格、黑、白、灰、洋紅、綠色背景。
- 滾輪縮放。
- 左鍵拖曳平移。
- `−`、`+`、倍率與 **Fit**。

切換不同背景能快速檢查白邊、黑邊、半透明洞與漏切區域。

## 14. 儲存、輸出與繼續編輯

| 按鈕 | 輸出內容 |
|---|---|
| **Save project** | `.acstudio`：全部 Workspaces、各自圖片、Characters、Parts tree、遮罩、正負提示點、名稱、性別與尚未執行的 Inpaint mask |
| **Open project** | 重新開啟 `.acstudio`，回到儲存時的編輯狀態 |
| **Save cutout** | 選取 Part；若未選 Part則輸出選取 Character。格式為緊密裁切透明 PNG |
| **Save image** | 目前 Workspace 的完整圖片，可選 PNG 或 JPEG |
| **Save PSD** | 輸出所有 Workspaces 中可用的 Characters 與 Parts tree 為分層 PSD |

### 拖曳輸出

- 從右下 Preview 拖到繪圖程式：輸出緊密裁切 PNG。
- 從 Characters 或 Parts tree 拖到支援的 Spine 編輯器：輸出 `.spinetree.json`，保留階層、位置與圖片資料。

SpineTree 格式細節請參閱 [SPINETREE_FORMAT.md](SPINETREE_FORMAT.md)。

## 15. 模式與滑鼠操作速查

| 模式／狀態 | 左鍵 | 右鍵 | 拖曳 |
|---|---|---|---|
| Cut + Character | 加正提示點 | 加負提示點 | 無 |
| Cut + Part | 加正提示點 | 加負提示點 | 無 |
| Delete point | 刪除附近提示點 | 刪除附近提示點 | 無 |
| Brush + Part | 加入 Part mask | 擦除 Part mask | 連續筆刷 |
| Inpaint | 加入 Inpaint mask | 無 | 連續塗抹 |
| + Box | 開始方框 | 無 | 建立 SAM2 方框提示 |
| Canvas 導覽 | Space + 拖曳平移 | 無 | 中鍵亦可平移 |

## 16. 常見問題

### Auto separate 沒有找到角色

- 嘗試以 **New character from text** 搜尋 `woman`、`man`、`person` 等詞。
- 或使用 Subject + Add character，再加入正提示點。

### New character from text 找不到物件

- 使用較簡短的英文名詞。
- 改用較大的概念，例如 `woman` 比 `butterfly on her finger` 穩定。
- 物件太小或與背景相似時，改用 Add character 手動建立。

### Cut by text 按下後沒有結果

- 確認已選 Character。
- 若選了父 Part，CLIPSeg 只會搜尋父 Part 範圍。
- 改用 **+ Box**。
- 使用提示點或 Brush 補修。

### 點擊 Canvas 沒有切換角色

Canvas 點擊在 Cut 模式中代表加入提示點，不是選取角色。請從 Characters 清單切換。

### Preview 與 Canvas 看起來不同

Canvas 顯示工作遮罩、提示點與高亮；Preview 顯示透明背景的實際輸出內容。輸出前應以 Preview 為準。

### Inpaint 幾乎沒有變化

- 遮罩可能只有空白區、缺少可延伸的周圍脈絡。
- 把遮罩稍微跨過現有紋理邊緣後再試。
- LaMa 不適合生成完整新肢體。

### 程式在第一次操作時較慢

模型採延遲載入。第一次使用 Auto separate、CLIPSeg 或 Inpaint 時會先載入對應模型；實際時間依 CPU、記憶體與圖片尺寸而不同。工作在背景執行時，請觀察狀態列並等待目前操作完成。

## 17. 已知限制

- 角色互相纏繞時，模型無法永遠正確判斷肢體歸屬；正負提示點仍是必要流程。
- CLIPSeg 對小物件、抽象提示、複雜長句與某些動漫風格可能不穩定。
- Auto set 會保守略過低信心部件，因此不保證每個預設 Part 都存在。
- Inpaint 是脈絡填補，不是姿勢或人體生成模型。
- 全部模型以 CPU 執行，不需要 PyTorch，但大圖片仍可能耗時。

模型來源與第三方授權請參閱 [NOTICE](../NOTICE)。
