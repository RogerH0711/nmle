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
| 劇情背景、校園地圖 | `backgrounds.ipynb`（Colab） |
| 封面 | `cover_restyle.py`；Logo 是 `cover_logo.html` |
| 網站圖示 | `icons.py` |
| BGM | `bgm.py` 生成 → `bgm_listen.py` 試聽頁 → `bgm_loop.py` 切循環點、匯出 |
| 配音：挑參考聲音 | `voice_design.py`（Qwen）、`voice_design_breeze.py`（Breeze）生成候選，`voice_ref_pick.py`（篩選、試念後的挑選頁） |
| 配音：量產前聽一遍 | `voice_cast.py`（五位定案的聲音放在同一頁） |
| 配音：念台詞 | `voice_breeze2.py`（Breeze TTS 2）、`voice_rounds2.sh`（量產）、`voice_say.py`（縮寫、數字的念法） |
| 配音：檢查 | `voice_check.py`（語音辨識）、`voice_prosody.py`（音量、語氣） |
| 配音：給 Roger 挑 | `voice_pick.py`（挑選頁）、`voice_server.py`（本機伺服器），結果存在 `voice_picks.json` |
| 配音：收禮台詞 | `voice_gift_splice.py`（禮物名稱和後半句分開挑再接） |
| 配音：匯出 | `voice_export.py` |
| GPU 速度基準 | `gpu_bench.py`，結果在 `gpu_bench.md` |

## 已被取代，留著參考

有些函式還被現役的腳本 import，所以沒有搬走或刪除。

| 檔案 | 被什麼取代 |
| --- | --- |
| `cover.py` | 10/22 的封面流程，現在用 `cover_restyle.py` |
| `cover_qwen.py`、`cover_colab.py` | 10/25 的舊封面流程（Qwen-Image-Edit）；`cover_qwen.py` 的 ComfyUI 工作流程仍給 `cover_restyle.py`、`portrait_props.py` 用 |
| `voice_breezy.py`、`voice_rounds.sh` | BreezyVoice，音檔已換成 Breeze TTS 2；`voice_breezy.py` 的台詞清單仍在使用 |
| `voice_compare.py` | 比較不同配音設定的試聽頁，選定 Breeze TTS 2 後沒再用 |
