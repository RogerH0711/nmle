# 美術與聲音的生成工具

這裡的腳本用來做 `data/` 裡的立繪、背景、封面、BGM、配音，網站執行時用不到。做法、試過的方向和 Roger 的回饋在 `docs/design.md`「美術與內容」，角色的 tag 與定稿參數在 `characters.md`。

- 大多要用 GPU，在家裡 Windows（3070）上跑；每支腳本開頭的註解寫了要用哪個 Python 環境和指令。
- 候選圖、候選音檔放在 `art/bakeoff/`，不進 repo。Roger 定案後才覆蓋 `data/` 的檔案。

## 現役

| 用途 | 檔案 |
| --- | --- |
| 角色立繪（基本、表情、去背） | `portraits.ipynb`（Colab） |
| 服裝立繪 | `outfits.py` |
| 去背後處理、重新去背 | `defringe.py`、`recut.py` |
| 立繪局部修改 | `portrait_props.py`（道具）、`recolor.py`（顏緋的顏色） |
| 劇情背景 | `backgrounds.ipynb`（Colab） |
| 校園地圖 | `campus/`：用程式蓋一座 3D 校園，同一座校園拍成電腦版和手機版。`plan.py`（道路、步道、球場、種樹）、`scene.py`（建築、車）、`people.py`（人）、`render.py`（算圖）、`publish.py`（換進網站） |
| 封面 | `cover_restyle.py`；Logo 是 `cover_logo.html` |
| 標誌與網站圖示 | `logo.mjs`（原圖）、`icons.py`（縮成各種大小） |
| BGM | `bgm.py` 生成 → `bgm_listen.py` 試聽頁 → `bgm_loop.py` 切循環點、匯出 |
| 配音：抽參考聲音 | `voice_design.py`（聲音描述；Qwen 生成）、`voice_design_breeze.py`（Breeze 生成）→ `voice_ref_accent.py`（篩捲舌、台灣讀音、念錯率）→ `voice_denoise.py`（參考聲音有雜訊時先降噪） |
| 配音：挑聲音、量產前聽一遍 | `voice_cast.py`、`voice_cast3.py`、`voice_cast4.py`（一頁聽完，分別是第二、三、四輪）；`voice_ref_pick.py` 是 12/23 的挑選頁，音高等函式仍在使用 |
| 配音：念台詞 | `voice_line.py`（Breeze TTS 2，整句一次念完、一批 32 個版本）、`voice_say.py`（縮寫、數字、同音換字）、`voice_tempo.py`（只把英文念快一點） |
| 配音：檢查、挑最好的一次、補停頓 | `voice_line_pick.py`，用到 `voice_check.py`（語音辨識）、`voice_phone.py`（逐字的聲調、停頓、捲舌）、`voice_tw.py`（台灣讀音表）；`voice_hush.py`（停頓、句尾的雜音改成安靜）；`voice_prosody.py`（音量、語氣） |
| 配音：給 Roger 挑 | `voice_pick.py`（挑選頁）、`voice_server.py`（本機伺服器），結果存在 `voice_picks.json` |
| 配音：整位念完的總覽頁 | `voice_full.py`（每句放挑好的那次，勾「要改」；`--fixed` 只放改過的） |
| 配音：收禮台詞 | `voice_line.py` 整句念，`voice_gift_line.py`（顏緋，每種禮物挑一次的試聽頁）、`voice_gift_all.py`（其他四位）；`voice_gift_splice.py` 是 11/19 名稱和後半句分開挑再接的舊做法 |
| 配音：上線後重念，新舊對照 | `voice_fix.py` |
| 配音：匯出 | `voice_export.py` |
| GPU 速度基準 | `gpu_bench.py`，結果在 `gpu_bench.md` |

## 已被取代，留著參考

有些函式還被現役的腳本 import，所以沒有搬走或刪除。

| 檔案 | 被什麼取代 |
| --- | --- |
| `cover.py` | 10/22 的封面流程，現在用 `cover_restyle.py` |
| `cover_qwen.py`、`cover_colab.py` | 10/25 的舊封面流程（Qwen-Image-Edit）；`cover_qwen.py` 的 ComfyUI 工作流程仍給 `cover_restyle.py`、`portrait_props.py` 用 |
| `voice_breeze2.py`、`voice_rounds2.sh` | 分段念再接，接縫聽得出來（12/24），改用 `voice_line.py`；顏緋已上線的音檔是它念的，收禮台詞和一些函式仍在使用 |
| `voice_breezy.py`、`voice_rounds.sh` | BreezyVoice，音檔已換成 Breeze TTS 2；`voice_breezy.py` 的台詞清單仍在使用 |
| `voice_compare.py` | 比較不同配音設定的試聽頁，選定 Breeze TTS 2 後沒再用 |
