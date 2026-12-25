# 配音第四輪試聽（12/25）：夏以晴的聲調。Roger 選的 I_s9 有些字的聲調會跑掉（挑好的還有一成左右，其他三位大約 2%），
# 和改過最好的那一組並排給 Roger 比。Roger 用手機聽，字少、直接點
#
# 改法：參考音檔換成她自己念得比較準的那次（I_s9b），再加語氣指示（voice_line.py --instruct，聲調念清楚、輕輕捲舌）。同樣 8 句：
#   聲調偏掉的字（挑好的）：現在的 13.7%，只加指示 8.1%，只換參考 8.6%，兩個都做 4.1%，再加捲舌的指示也是 4.1%
#   捲舌和平舌的差距：現在的 1.05，沒加捲舌指示的 0.79（退回被嫌「完全不捲舌」的程度），加了 1.05。聲紋相似度 0.975，音高起伏一樣
# 先跑 voice_line.py 和 voice_line_pick.py，再：
#   .venv-tts/Scripts/python.exe -X utf8 art/voice_cast4.py    # 寫 breezy/cast4.html，用 voice_server.py 開
# 存在 voice_picks.json 的 {'yiqing': {'cast4': {'voice': {'take': 資料夾}}}}（null 是都不行）
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from voice_cast import button, esc, heard, label_of  # noqa: E402
from voice_cast3 import everything, pack, page, radios, row, section  # noqa: E402
from voice_export import BREEZY  # noqa: E402
from voice_line_pick import clean, explain  # noqa: E402

CID = 'yiqing'
VOICES = [('A', 'line-I_s9', '現在的'), ('B', 'line-I_s9b-curl', '改過的')]
LINES = ['start-002', 'start-006', 'correct-012', 'comeback-005', 'story-4-04']
NOTE = 'A 是你上次選的，大約每 7 個字有 1 個聲調跑掉。B 是同一個聲音重念，大約每 25 個字 1 個；捲舌和 A 差不多，說話慢一點點。'


def main():
    out = BREEZY / 'cast4'
    out.mkdir(exist_ok=True)
    picks = {cfg: json.loads((BREEZY / CID / cfg / 'pick.json').read_text(encoding='utf-8')) for _, cfg, _ in VOICES}
    part = [section(CID, '聲調念準一點', NOTE), everything([(n, f'{n} {t}') for n, _, t in VOICES])]
    for short in LINES:
        key = f'{CID}-{short}'
        raw = picks[VOICES[0][1]][key]['raw']
        cells, rows = [], []
        for n, cfg, name in VOICES:
            p = picks[cfg][key]
            if not clean(p):  # 念錯的不列
                print(key, cfg, '沒有一次全對，不列')
                cells.append('<span class="miss">—</span>')
                continue
            cells.append(button(pack(out, BREEZY / CID / cfg / 'final' / f'{key}.wav', f'{cfg}-{short}'), n, f'{n}・{raw}', f'{n} {name}'))
            rows.append((n, raw, p['heard'] if explain(raw, p) else raw))
        part += [f'<div class="line"><span class="dim">{label_of(short)}</span> {esc(raw)}</div>', row(len(VOICES), cells), heard(rows)]
    part.append(radios(CID, [(VOICES[0][1], '用 A，現在的'), (VOICES[1][1], '用 B，改過的（建議）')], 'cast4'))
    page(part, 'cast4', '夏以晴的聲調')


if __name__ == '__main__':
    main()
