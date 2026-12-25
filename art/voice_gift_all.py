# 收禮台詞要念禮物名稱的那幾句（{gift}，15 種禮物各錄一版）放在同一頁給 Roger 聽（12/25，顏緋以外四位；顏緋的在 voice_gift_line.py）
#
#   ~/code/breeze-tts/.venv/bin/python art/voice_line.py jingcheng R_s1c --takes 8 --lines jingcheng-gift-001 jingcheng-gift-003   # WSL，先念
#   .venv-tts/Scripts/python.exe -X utf8 art/voice_line_pick.py jingcheng line-R_s1c
#   .venv-tts/Scripts/python.exe -X utf8 art/voice_gift_all.py jingcheng/line-R_s1c ying/line-I_s16-fast …    # 寫 breezy/full-gift.html，用 voice_server.py 開
# 每種禮物放電腦挑的最好那次，聽到不對的勾「要改」。存法和 voice_full.py 一樣（voice_picks.json 的 take: null），voice_export.py 直接讀
import json
import sys
from pathlib import Path

import soundfile as sf

sys.path.insert(0, str(Path(__file__).parent))
from voice_breezy import DATA, gift_names, voice_items  # noqa: E402
from voice_cast import SCRIPT, STYLE, button, esc  # noqa: E402
from voice_design import NAMES  # noqa: E402
from voice_export import BREEZY, save_mp3  # noqa: E402
from voice_line_pick import choose, clean, explain, render  # noqa: E402

CSS = '''.gifts{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:0 20px}
.gift{display:flex;flex-wrap:wrap;align-items:center;gap:4px 10px;padding:8px 0;border-bottom:1px solid #8883}
.gift b{flex:1;min-width:96px;font-weight:normal}.gift label{padding:10px 0;white-space:nowrap}.gift .dim{flex-basis:100%}'''

PAGE_SCRIPT = '''
const fixes = [...document.querySelectorAll('input.fix')]
function count() { document.getElementById('count').textContent = `標了 ${fixes.filter(i => i.checked).length} 個要改` }
fixes.forEach(i => i.addEventListener('change', () => {
  const s = i.closest('section')
  save(s.dataset.cid, s.dataset.cfg, i.dataset.key, i.checked ? null : Number(i.dataset.take), '', s.querySelector('.status')); count() }))
fetch('/picks').then(r => r.json()).then(all => {
  fixes.forEach(i => { const s = i.closest('section'), v = ((all[s.dataset.cid] || {})[s.dataset.cfg] || {})[i.dataset.key]; i.checked = !!v && v.take === null })
  count()
}).catch(() => {})
'''


def main():
    out = BREEZY / 'full-gift'
    out.mkdir(exist_ok=True)
    names, body, used, total, secs, doubt = gift_names(), [], set(), 0, 0.0, []
    for arg in sys.argv[1:]:
        cid, cfg = arg.split('/')
        picks = choose(cid, cfg, quiet=True)
        lines = [l for l in json.loads((DATA / f'{cid}.json').read_text(encoding='utf-8'))['lines'] if '{gift}' in l['text']]
        for line in lines:
            keys = [k for k, _ in voice_items([line])]
            if any(k not in picks for k in keys):
                raise SystemExit(f'{cid} 還沒念完：{[k for k in keys if k not in picks]}')
            text = line['text'].replace('{gift}', '（禮物）').replace('{player}', '學弟')
            body.append(f'<section data-cid="{cid}" data-cfg="{cfg}"><h2>{NAMES[cid]}<span class="status"></span></h2><p>{esc(text)}</p>'
                        '<div class="grid head" style="grid-template-columns:1fr"><button class="all" data-col="1">▶ 全部播一遍</button></div><div class="gifts">')
            for gid, gift in names.items():
                mine = [k for k in keys if gid in k.split('.')]
                cells, boxes, notes = [], [], []
                for n, key in enumerate(mine):
                    p = picks[key]
                    name = f"{key}_t{p['take']}.mp3"
                    wav, _ = render(cid, cfg, p['take'], key)
                    save_mp3(wav, out / name)
                    wav.unlink()
                    used.add(name)
                    total, secs = total + 1, secs + sf.info(out / name).duration
                    who = {'m': '學弟', 'f': '學妹'}.get(key.rsplit('.', 1)[-1], '')
                    cells.append(button(f'full-gift/{name}', '1' if n == 0 else 'f', f'{NAMES[cid]}・{gift}{who}', who or '播放'))
                    boxes.append(f'<label><input type="checkbox" class="fix" data-key="{esc(key)}" data-take="{p["take"]}"> {who}要改</label>')
                    if not clean(p) and p['by'] != 'roger':
                        doubt.append(key)
                        notes.append(f'{who}{"；".join(explain(p["raw"], p))}')
                body.append(f'<div class="gift"><b>{esc(gift)}</b>{"".join(cells)}{"".join(boxes)}' + (f'<div class="dim">{"<br>".join(map(esc, notes))}</div>' if notes else '') + '</div>')
            body.append('</div></section>')
    for old in out.glob('*'):
        if old.name not in used:
            old.unlink()  # 這個資料夾只放這一頁的音檔
    page = BREEZY / 'full-gift.html'
    page.write_text('\n'.join([
        '<!doctype html><html lang="zh-Hant"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>收禮台詞</title>',
        f'<style>{STYLE}{CSS}</style><body><div class="bar"><b>收禮台詞</b><span id="count" class="status"></span><div id="now"></div><audio id="player" controls></audio></div>',
        f'<p>每句台詞 15 種禮物各一版，共 {total} 個，全部聽完大約 {round(secs / 60)} 分鐘。聽到不對的勾「要改」就好，會自動存檔；沒勾的當作可以。你說可以才會放上網站。</p>',
        *body, f'<script>{SCRIPT}{PAGE_SCRIPT}</script></body></html>']), encoding='utf-8')
    print(page, f'{total} 個語音，{secs / 60:.1f} 分鐘；沒有一次全對的 {len(doubt)}：{" ".join(doubt)}')


if __name__ == '__main__':
    main()
