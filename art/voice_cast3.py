# 配音第三輪試聽（12/25）：沈靜澄去掉背景雜訊、葉縈的英文念快一點。Roger 用手機聽，字少、直接點
#
# 先跑 voice_line.py（沈靜澄用降噪過的參考聲音 R_s1c、I_s16c、I_s5c，降噪在 voice_denoise.py）和 voice_line_pick.py，再：
#   .venv-tts/Scripts/python.exe -X utf8 art/voice_cast3.py    # 寫 breezy/cast3.html，用 voice_server.py 開
# 存在 voice_picks.json 的 {角色: {'cast3': {'voice': {'take': …}}}}（take 是 null 表示「都不行」），不動第二輪的 ref3
# 「上次」是 cast2.html 的錄音（breezy/cast2/）
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from voice_cast import SCRIPT, STYLE, button, esc, heard, label_of  # noqa: E402
from voice_design import NAMES  # noqa: E402
from voice_export import BREEZY, save_mp3  # noqa: E402
from voice_line_pick import explain  # noqa: E402

VOICES = [('A', 'R_s1'), ('B', 'I_s16'), ('C', 'I_s5')]
YING = ['correct-014', 'correct-010', 'wrong-010', 'correct-015']
JING = ['start-004', 'correct-004', 'correct-013', 'comeback-005', 'story-4-03', 'mock_high-001']
CSS = '''.sub button{min-height:38px;padding:4px;color:#666;background:none;font-size:14px}.line{margin-top:14px}
.grid{margin:4px 0 6px}@media (prefers-color-scheme:dark){.sub button{color:#aaa}}'''


def pack(out, wav, name):
    """壓成網站用的 mp3（同樣的響度）"""
    save_mp3(wav, out / f'{name}.mp3')
    return f'{out.name}/{name}.mp3'


def row(cols, buttons, kind=''):
    return f'<div class="grid {kind}" style="grid-template-columns:repeat({cols},1fr)">' + ''.join(buttons) + '</div>'


def everything(cols):
    """每一欄從頭播到完"""
    return row(len(cols), [f'<button class="all" data-col="{c}">▶ {esc(t)}<br>全部</button>' for c, t in cols], 'head')


def radios(cid, options, cfg='cast3'):
    return (f'<div class="pick" data-cid="{cid}" data-cfg="{cfg}" data-key="voice">'
            + ''.join(f'<label><input type="radio" name="{cid}" value="{v}"> {esc(t)}</label>' for v, t in options)
            + f'<label><input type="radio" name="{cid}" value="none"> 都不行</label><input type="text" placeholder="備註"></div></section>')


def section(cid, title, note):
    return f'<section><h2>{NAMES[cid]}：{esc(title)}<span class="status"></span></h2><p>{esc(note)}</p>'


def jingcheng(out):
    cid = 'jingcheng'
    data = {ref: json.loads((BREEZY / cid / f'line-{ref}c' / 'pick.json').read_text(encoding='utf-8')) for _, ref in VOICES}
    part = [section(cid, '雜訊去掉了', '聲音沒有換，只去掉背景的雜訊。灰色那排是上次的錄音。'),
            everything([(n, n) for n, _ in VOICES])]
    for short in JING:
        key = f'{cid}-{short}'
        raw = data[VOICES[0][1]][key]['raw']
        part.append(f'<div class="line"><span class="dim">{label_of(short) or "模擬考高分"}</span> {esc(raw)}</div>')
        new, old, rows = [], [], []
        for n, ref in VOICES:
            p = data[ref][key]
            src = pack(out, BREEZY / cid / f'line-{ref}c' / 'final' / f'{key}.wav', f'{cid}-{ref}c-{short}')
            new.append(button(src, n, f'{n}・{raw}', n))
            rows.append((n, raw, p['heard'] if explain(raw, p) else raw))
            before = BREEZY / 'cast2' / f'{cid}-{ref}-{short}.mp3'
            if before.exists():
                old.append(button(f'cast2/{before.name}', f'{n}old', f'{n} 上次・{raw}', f'{n} 上次'))
        part += [row(3, new), row(3, old, 'sub') if old else '', heard(rows)]
    part.append(radios(cid, [(f'{ref}c', f'用 {n}') for n, ref in VOICES]))
    return part


def ying(out):
    """上次＝字母分開寫的念法；快一點＝縮寫連著寫（voice_say.py 的 CLOSE）、挑念得快的那次；再快一點＝同一次的英文再加快（voice_tempo.py）"""
    cid = 'ying'
    names = [('old', '上次'), ('line-I_s16', '快一點'), ('line-I_s16-fast', '再快一點')]
    before, quick, fast = (json.loads((BREEZY / cid / f / 'pick.json').read_text(encoding='utf-8')) for f in ('line-I_s16-var', 'line-I_s16', 'line-I_s16-fast'))
    part = [section(cid, '英文念快一點', '聲音是你選的 D。「再快一點」和「快一點」是同一次錄音，只有英文再加快。'), everything(names)]
    for short in YING:
        key = f'{cid}-{short}'
        raw = quick[key]['raw']
        done = BREEZY / 'cast2' / f'{cid}-I_s16-{short}.mp3'
        old = f'cast2/{done.name}' if done.exists() else pack(out, BREEZY / cid / 'line-I_s16-var' / 'final' / f'{key}~now.wav', f'{cid}-old-{short}') if f'{key}~now' in before else None
        cells = [button(old, 'old', f'上次・{raw}', '上次') if old else '<span class="miss">—</span>']
        rows = []
        for (v, name), data in zip(names[1:], (quick, fast)):
            src = pack(out, BREEZY / cid / v / 'final' / f'{key}.wav', f'{cid}-{v}-{short}')
            cells.append(button(src, v, f'{name}・{raw}', name))
            rows.append((name, raw, data[key]['heard'] if explain(raw, data[key]) else raw))
        part += [f'<div class="line"><span class="dim">{label_of(short)}</span> {esc(raw)}</div>', row(3, cells), heard(rows)]
    part.append(radios(cid, [(v, f'用「{t}」') for v, t in names[1:]]))
    return part


def page(body, name='cast3', title='配音第三輪'):
    path = BREEZY / f'{name}.html'
    path.write_text('\n'.join([
        f'<!doctype html><html lang="zh-Hant"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>{title}</title>',
        f'<style>{STYLE}{CSS}</style><body><div class="bar"><b>{title}</b><span id="count" class="status"></span><div id="now"></div><audio id="player" controls></audio></div>',
        *body, f'<script>{SCRIPT}</script></body></html>']), encoding='utf-8')
    print(path)


def main():
    out = BREEZY / 'cast3'
    out.mkdir(exist_ok=True)
    page([*jingcheng(out), *ying(out)])


if __name__ == '__main__':
    main()
