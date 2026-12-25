# 已經上線的台詞重念後，新舊放在一起給 Roger 選（12/25：顏緋四句，檢查出念錯的字）
#
#   ~/code/breeze-tts/.venv/bin/python art/voice_line.py fei B_s1 --keys fei-wrong-003.m … --takes 8 --batch 32 --tag fix    # WSL
#   .venv-tts/Scripts/python.exe -X utf8 art/voice_line_pick.py fei line-B_s1-fix
#   .venv-tts/Scripts/python.exe -X utf8 art/voice_fix.py    # 寫 breezy/fei-fix.html，用 voice_server.py 開
# 放在另一個資料夾（--tag fix），沒選之前 voice_export.py 不會拿去蓋掉線上的。
# 存在 voice_picks.json：{'fei': {'line2': {語音 key: {'take': 'now'（維持現在的）或 'line-B_s1-fix:第幾次', 'note': …}}}}，voice_export.py 會直接匯出選了新的那幾句
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from voice_cast import SCRIPT, STYLE, button, esc  # noqa: E402
from voice_design import NAMES  # noqa: E402
from voice_export import AUDIO, BREEZY, save_mp3  # noqa: E402
from voice_line_pick import clean, render  # noqa: E402

CID, CFG = 'fei', 'line-B_s1-fix'
# {語音 key: (情境, 現在哪裡不對, 列第幾次)}。都是全對的，再挑要改的那個字音高最準、整體音高和語速接近線上版的（量過 8 次）
FIX = {
    'fei-wrong-003.m': ('答錯・叫學弟的那版', '「笨」幾乎聽不到', (1, 4)),
    'fei-wrong-013': ('答錯', '「早期發現」的「期」念成一聲，台灣念二聲', (8, 5)),
    'fei-story-1-05': ('劇情第 2 幕', '「東西」的「西」像輕聲，台灣念一聲', (4, 7)),
    'fei-start-003': ('打招呼', '最後的「寫」聽起來像「些」', (2, 4)),
}


def main():
    out = BREEZY / f'{CID}-fix'
    out.mkdir(exist_ok=True)
    body = []
    for key, (title, wrong, takes) in FIX.items():
        now = out / f'{key}-now.mp3'
        now.write_bytes((AUDIO / 'voice' / f'{key}.mp3').read_bytes())
        cells, options = [button(f'{out.name}/{now.name}', '1', f'{title}・現在的', '現在的')], [('now', '維持現在的')]
        for n, k in enumerate(takes, 1):
            wav, t = render(CID, CFG, k, key)
            if not clean(t):
                raise SystemExit(f'{key} 第 {k} 次不是全對')
            save_mp3(wav, out / f'{key}_t{k}.mp3')
            cells.append(button(f'{out.name}/{key}_t{k}.mp3', '1', f'{title}・新的 {n}', f'新的 {n}'))
            options.append((f'{CFG}:{k}', f'用新的 {n}'))
        body.append(f'<section><h2>{title}<span class="status"></span></h2><p>{esc(t["raw"])}</p><p class="dim">現在的：{esc(wrong)}</p>'
                    f'<div class="grid head" style="grid-template-columns:1fr"><button class="all" data-col="1">▶ {len(cells)} 個連著聽</button></div>'
                    f'<div class="grid" style="grid-template-columns:repeat({len(cells)},1fr)">{"".join(cells)}</div>'
                    f'<div class="pick" data-cid="{CID}" data-cfg="line2" data-key="{key}">'
                    + ''.join(f'<label><input type="radio" name="{key}" value="{v}"> {t}</label>' for v, t in options)
                    + '<input type="text" placeholder="備註（例如：哪裡不對）"></div></section>')
    page = BREEZY / f'{CID}-fix.html'
    page.write_text('\n'.join([
        f'<!doctype html><html lang="zh-Hant"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>{NAMES[CID]}：{len(FIX)} 句要不要換</title>',
        f'<style>{STYLE}</style><body data-unit="句"><div class="bar"><b>{NAMES[CID]}：{len(FIX)} 句要不要換</b><span id="count" class="status"></span><div id="now"></div><audio id="player" controls></audio></div>',
        '<p>這幾句已經在網站上，電腦檢查出有字念得不對，所以重念了。每句選「維持現在的」或新的，會自動存檔；沒選就不會換。</p>',
        *body, f'<script>{SCRIPT}</script></body></html>']), encoding='utf-8')
    print(page)


if __name__ == '__main__':
    main()
