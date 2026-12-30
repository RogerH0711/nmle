# 一位學姊的全部台詞放在同一頁給 Roger 聽（12/25，量產前的試念）：voice_line.py --all 念完、voice_line_pick.py 挑好之後
#
#   .venv-tts/Scripts/python.exe -X utf8 art/voice_full.py zhixun line-A_s3    # 寫 breezy/full-zhixun.html，用 voice_server.py 開
#   加 --last breezy/full-zhixun-last.json（{語音 key: 上次頁面用第幾次}）：和上次不同的句子集中放在最上面，只要聽那幾句
#   加 --new jealous：這次才補錄的情境自己一區，放最上面
#   <設定>/ask.json（{語音 key: {"title": "曲線", "note": …, "takes": [9, 12, 3], "clip": {"9": [開始, 結束]}, "say": {"12": "另一種說法"}}}）：請他從幾次裡選一個，放最上面；clip 是只聽有問題的那一小段（秒），say 是台詞改寫、那一次說的不一樣
# 沒有一次全對的排在最上面，列 2–3 次給他選；其他每句放最好的那次，照情境分區，劇情附上旁白和主角的話（11/14：沒有上下文判斷不了情緒）。
# 存在 voice_picks.json：每句 {角色: {設定: {語音 key: {'take': 第幾次，null 是要改}}}}，voice_export.py 直接讀；整體 {角色: {'cast': {'full': …}}}
import json
import sys
import time
from pathlib import Path

import soundfile as sf

sys.path.insert(0, str(Path(__file__).parent))
from voice_breezy import DATA, rival_names, story_lines, voice_items  # noqa: E402
from voice_cast import SCRIPT, STYLE, button, esc  # noqa: E402
from voice_design import NAMES  # noqa: E402
from voice_export import BREEZY, save_mp3  # noqa: E402
from voice_line_pick import choose, clean, explain, render  # noqa: E402

LABEL = {'start': '打招呼', 'comeback': '好幾天沒來', 'correct': '答對', 'wrong': '答錯', 'streak': '連對十題', 'finish': '一回合結束', 'mock_high': '模擬考考得好',
         'gift': '收到禮物', 'gift_liked': '收到喜歡的禮物', 'outfit': '換衣服', 'jealous': '吃醋'}
SHOW = 3
CODE = max(p.stat().st_mtime for p in Path(__file__).parent.glob('voice_*.py') if p.name in ('voice_line_pick.py', 'voice_export.py', 'voice_hush.py'))  # 剪接或音量的做法改過，舊的 mp3 就要重做
WHO = {'narration': '旁白', 'player': '你'}
# 電腦聽錯、實際念對的（逐句對過原文和聽成的字）：{語音 key: 說明}。不排進上面的疑慮區，但還是附「聽成」
MISHEARD = {}

CSS = '''.line{display:grid;grid-template-columns:auto 1fr auto;gap:4px 12px;align-items:center;padding:8px 0;border-bottom:1px solid #8883}
.line .play{display:flex;flex-wrap:wrap;gap:6px}.line button{min-width:56px}.line>label{white-space:nowrap;padding:10px 0}.line .dim{grid-column:1/-1}
.line.many>*{grid-column:1/-1}.line.many .text{order:-1}.line.many label{display:inline-block;white-space:nowrap;margin:0 14px 6px 0}
.ctx{color:#666;font-size:14px;margin:6px 0 6px 12px}.doubt{margin:0 0 18px}.doubt label{display:inline-block;padding:8px 14px 8px 0}
@media (max-width:600px){.line{grid-template-columns:1fr auto}.line .text{grid-column:1/-1}}
@media (prefers-color-scheme:dark){.ctx{color:#aaa}}'''

PAGE_SCRIPT = '''
const CID = document.body.dataset.cid, CFG = document.body.dataset.cfg
function count() {
  document.getElementById('count').textContent = `標了 ${document.querySelectorAll('input.fix:checked, .doubt input[value=none]:checked').length} 句要改`
}
document.getElementById('every').addEventListener('click', () => { queue = [...document.querySelectorAll('button.p[data-col="1"]')]; step() })
document.getElementById('resume')?.addEventListener('click', e => {
  const from = document.getElementById(e.target.dataset.at)
  queue = [...document.querySelectorAll('button.p[data-col="1"]')].filter(b => from.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING); step() })
player.addEventListener('play', () => { if (cur && queue.length) cur.closest('.line, .doubt').scrollIntoView({ block: 'center', behavior: 'smooth' }) })
document.querySelectorAll('input.fix').forEach(i => i.addEventListener('change', () => {
  save(CID, CFG, i.dataset.key, i.checked ? null : Number(i.dataset.take), '', i.closest('section').querySelector('.status')); count() }))
document.querySelectorAll('.doubt').forEach(d => d.querySelectorAll('input').forEach(i => i.addEventListener('change', () => {
  save(CID, CFG, d.dataset.key, i.value === 'none' ? null : Number(i.value), '', d.closest('section').querySelector('.status')); count() })))
fetch('/picks').then(r => r.json()).then(all => {
  const mine = (all[CID] || {})[CFG] || {}
  document.querySelectorAll('input.fix').forEach(i => { const v = mine[i.dataset.key]; i.checked = !!v && v.take === null })
  document.querySelectorAll('.doubt').forEach(d => { const v = mine[d.dataset.key], i = v && d.querySelector(`input[value="${v.take === null ? 'none' : v.take}"]`); if (i) i.checked = true })
  count()
}).catch(() => {})
'''


def main():
    cid, cfg = sys.argv[1], sys.argv[2]
    last = json.loads((BREEZY / Path(sys.argv[sys.argv.index('--last') + 1]).name).read_text(encoding='utf-8')) if '--last' in sys.argv else None
    new = sys.argv[sys.argv.index('--new') + 1] if '--new' in sys.argv else None
    resume = sys.argv[sys.argv.index('--resume') + 1] if '--resume' in sys.argv else None  # 上次聽到這個情境之前，多一個從這裡接著播的按鈕
    brief = '--fixed' in sys.argv  # 只放 ask.json 和 again.json 的句子，寫到 fix-<角色>.html：全部聽過了，只剩改過的要確認
    folder, out = BREEZY / cid / cfg, BREEZY / f'full-{cid}'
    out.mkdir(exist_ok=True)
    again = json.loads((folder / 'again.json').read_text(encoding='utf-8')) if (folder / 'again.json').exists() else {}  # 他標過「要改」、改好了請他再聽的：{語音 key: 改了什麼}
    picks = choose(cid, cfg, quiet=True)
    checks = json.loads((folder / 'check.json').read_text(encoding='utf-8'))
    lines = json.loads((DATA / f'{cid}.json').read_text(encoding='utf-8'))['lines'] + story_lines(cid)
    items = [(k, t) for k, t in voice_items([l for l in lines if brief or '{gift}' not in l['text']]) if k in picks]  # 要念禮物名稱的另外一頁（voice_gift_all.py）
    situation = {l['id']: l['situation'] for l in lines}
    used, secs = set(), 0.0

    def mp3(key, take, part=None):
        nonlocal secs
        name = f'{key}_t{take}'
        done = out / f'{name}{"-part" if part else ""}.mp3'
        if not done.exists() or done.stat().st_mtime < max(CODE, (folder / f'{name}.wav').stat().st_mtime):  # 沒變的沿用：換一句不用整頁重做，他正在聽也不會斷
            wav, _ = render(cid, cfg, take, key)
            if part:
                y, sr = sf.read(wav, dtype='float32')
                sf.write(wav, y[int(part[0] * sr):int(part[1] * sr)], sr, subtype='PCM_16')
            save_mp3(wav, out / '_new.mp3')
            wav.unlink()
            for _ in range(20):  # 寫好再換上去；手機正在下載這個檔案時換不了，等一下再試
                try:
                    (out / '_new.mp3').replace(done)
                    break
                except PermissionError:
                    time.sleep(0.5)
        used.add(done.name)
        secs += sf.info(done).duration if not part else 0
        return f'full-{cid}/{done.name}'

    doubt = [k for k, _ in items if not clean(picks[k]) and picks[k]['by'] != 'roger' and k not in MISHEARD]
    ask = json.loads((folder / 'ask.json').read_text(encoding='utf-8')) if (folder / 'ask.json').exists() else {}
    again = {k: v for k, v in again.items() if k not in ask}
    doubt = [k for k in doubt if k not in ask and k not in again]
    fresh = [k for k, _ in items if k not in doubt and k not in ask and k not in again and last.get(k) != picks[k]['take'] and situation[k.split('.')[0]] != new] if last else []
    version = {'m': '學弟', 'f': '學妹', **rival_names(cid)}

    def heard(key, take, n='', raw=None):
        what = explain(raw or picks[key]['raw'], checks[f'{key}_t{take}'])
        return f'{n} {"；".join(what)}'.strip() if what else ''

    def row(base, keys, top=False):
        """一句台詞：學弟、學妹兩版放同一列，連續播放只播學弟版。top 是最上面「換過的」那一區，兩版都要播"""
        text = picks[keys[0]]['raw']
        buttons, fixes, notes = [], [], []
        for n, key in enumerate(keys):
            who = version.get(key.rsplit('.', 1)[-1], '')
            take = picks[key]['take']
            if key in doubt or key in ask or (key in fresh or key in again) and not top:
                buttons.append(f'<span class="miss">{who}見上面</span>')
                continue
            buttons.append(button(mp3(key, take), '1' if n == 0 or top else 'f', f'{NAMES[cid]}・{picks[key]["raw"]}', who or '播放'))
            fixes.append(f'<label><input type="checkbox" class="fix" data-key="{esc(key)}" data-take="{take}"> {who}要改</label>')
            notes += [heard(key, take, who), again.get(key, '') if top else '']
        notes = [n for n in notes if n]
        return (f'<div class="line{" many" if len(keys) > 2 else ""}"><div class="play">{"".join(buttons)}</div><div class="text">{esc(text)}</div><div>{"".join(fixes)}</div>'
                + (f'<div class="dim">{"<br>".join(map(esc, notes))}</div>' if notes else '') + '</div>')

    def head(title, note='', at=''):
        return f'<section{at and f" id={at}"}><h2>{title}<span class="status"></span></h2>{note}<div class="grid head" style="grid-template-columns:1fr"><button class="all" data-col="1">▶ 播這一區</button></div>'

    def box(key, takes, clip={}, say={}):
        """同一句的幾次放在一起，選一個或都不行。clip 有的話多一排按鈕，只播那一小段"""
        who = version.get(key.rsplit('.', 1)[-1], '')
        said = {k: say.get(str(k), picks[key]['raw']) for k in takes}
        cells = [button(mp3(key, k), '1' if n == 1 else str(n), f'{NAMES[cid]}・{said[k]}', f'{n}（整句）' if clip else str(n)) for n, k in enumerate(takes, 1)]
        parts = [button(mp3(key, k, clip[str(k)]), 'c', f'{NAMES[cid]}・只聽這一段（{n}）', f'{n}（只聽這段）') for n, k in enumerate(takes, 1) if str(k) in clip]
        notes = [x for x in (heard(key, k, str(n), said[k]) for n, k in enumerate(takes, 1)) if x]
        text = '<br>'.join(f'{n}：{esc(said[k])}' for n, k in enumerate(takes, 1)) if say else esc(picks[key]['raw'])
        grid = f'<div class="grid" style="grid-template-columns:repeat({len(takes)},1fr);margin-bottom:4px">'
        return (f'<div class="doubt" data-key="{esc(key)}"><div>{text}{f"（{who}版）" if who else ""}</div>'
                + (f'{grid}{"".join(parts)}</div>' if parts else '') + f'{grid}{"".join(cells)}</div><div class="dim">{"<br>".join(map(esc, notes))}</div>'
                + ''.join(f'<label><input type="radio" name="{esc(key)}" value="{k}"> 用 {n}</label>' for n, k in enumerate(takes, 1))
                + f'<label><input type="radio" name="{esc(key)}" value="none"> 都不行</label></div>')

    group = {}
    for key, _ in items:
        group.setdefault(key.split('.')[0], []).append(key)
    body = []
    for key, a in ask.items():
        body.append(f'<section><h2>{esc(a["title"])}（請選一個）<span class="status"></span></h2><p>{esc(a.get("note", ""))}</p>{box(key, a["takes"], a.get("clip", {}), a.get("say", {}))}</section>')
    if again:
        body += [head(f'你標的另外 {len(again)} 句，改好了' if ask else f'你標的 {len(again)} 句，改好了', '<p>還是不對就再勾一次「要改」。</p>'), *(row(k.split('.')[0], [k], True) for k in again), '</section>']
    if new:
        bases = [b for b in group if situation[b] == new]
        body += [head(f'{LABEL[new]}（新補的 {len(bases)} 句）', '<p>之前漏錄，這次補上。同一句有四版的，差在吃誰的醋。</p>'), *(row(b, group[b], True) for b in bases), '</section>']
    if doubt:
        body.append(f'<section><h2>有疑慮的 {len(doubt)} 句<span class="status"></span></h2><p>每句念了好幾次，電腦都覺得有地方不對。選一個能用的，都不行就選「都不行」，正式錄音前會再處理。</p>')
        body += [*(box(key, picks[key]['rank'][:SHOW]) for key in doubt), '</section>']
    if fresh:
        base = {}
        for key in fresh:
            base.setdefault(key.split('.')[0], []).append(key)
        body += [head(f'換過的 {len(base)} 句', '<p>聽過上一版的話，只要聽這一區，其他句子和上一版一樣。</p>'), *(row(b, ks, True) for b, ks in base.items()), '</section>']
    for sit, label in LABEL.items():
        bases = [b for b in group if situation[b] == sit and sit != new]
        if bases and not brief:
            body += [head(f'{label}（{len(bases)} 句）', at=f'at-{sit}'), *(row(b, group[b]) for b in bases), '</section>']

    def story(ls):
        for l in ls:
            if l['speaker'] == 'choice':
                for o in l['options']:
                    yield f'<div class="ctx">選「{esc(o["text"])}」：</div>'
                    yield from story(o['lines'])
            elif l.get('id') in group:
                yield row(l['id'], group[l['id']])
            else:
                yield f'<div class="ctx">{WHO.get(l["speaker"], NAMES.get(l["speaker"], ""))}：{esc(l["text"].replace("{player}", "學弟"))}</div>'

    for n, scene in enumerate(json.loads((DATA.parent / 'stories' / f'{cid}.json').read_text(encoding='utf-8'))['scenes'] if not brief else [], 1):
        body += [head(f'劇情第 {n} 幕：{esc(scene["title"])}'), *story(scene['lines']), '</section>']
    body.append(f'<section><h2>整體<span class="status"></span></h2><div class="pick" data-cid="{cid}" data-cfg="cast" data-key="full"><label><input type="radio" name="full" value="ok"> 可以</label>'
                '<label><input type="radio" name="full" value="none"> 要改</label><input type="text" placeholder="備註（例如：哪一句、哪裡不對）"></div></section>')
    for old in out.glob('*'):
        if not brief and old.name not in used and time.time() - old.stat().st_mtime > 86400:
            old.unlink()  # 上次挑的留一天：他手機上可能還開著舊的那一頁
    if brief:
        page = BREEZY / f'fix-{cid}.html'
        page.write_text('\n'.join([
            f'<!doctype html><html lang="zh-Hant"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>{NAMES[cid]}：改好的句子</title>',
            f'<style>{STYLE}{CSS}</style><body data-cid="{cid}" data-cfg="{cfg}"><div class="bar"><b>{NAMES[cid]}：改好的句子</b><span id="count" class="status"></span>'
            '<div id="now"></div><audio id="player" controls></audio></div>',
            '<p>只有你標的這幾句，其他都當作可以。選了會自動存檔。</p><p><button id="every" style="padding:8px 16px">▶ 從頭播到完</button></p>',
            *body[:-1], f'<script>{SCRIPT}{PAGE_SCRIPT}</script></body></html>']), encoding='utf-8')
        print(page, f'選一個的 {len(ask)} 句，改好的 {len(again)} 句，有疑慮 {len(doubt)}')
        return
    page = BREEZY / f'full-{cid}.html'
    page.write_text('\n'.join([
        f'<!doctype html><html lang="zh-Hant"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>{NAMES[cid]}全部台詞</title>',
        f'<style>{STYLE}{CSS}</style><body data-cid="{cid}" data-cfg="{cfg}"><div class="bar"><b>{NAMES[cid]}全部台詞</b><span id="count" class="status"></span>'
        '<div id="now"></div><audio id="player" controls></audio></div>',
        f'<p>這是正式錄音，你說可以才會放上網站。共 {len(group)} 句台詞、{len(items)} 個語音（叫學弟、學妹的各一版），每句放電腦挑的最好那次，全部聽完大約 {round(secs / 60)} 分鐘。</p>'
        '<p>聽到不對的勾「要改」就好，會自動存檔；沒勾的當作可以。「聽成」是電腦聽到的字，不一定真的念錯。要念禮物名稱的在<a href="full-gift.html">收禮台詞</a>那一頁。</p>'
        '<p><button id="every" style="padding:8px 16px">▶ 從頭播到完</button>'
        + (f' <button id="resume" data-at="at-{resume}" style="padding:8px 16px">▶ 從「{LABEL[resume]}」接著播</button>' if resume else '') + '</p>',
        *body, f'<script>{SCRIPT}{PAGE_SCRIPT}</script></body></html>']), encoding='utf-8')
    print(page, f'{len(group)} 句 {len(items)} 個語音，有疑慮 {len(doubt)}，換過 {len(fresh)}，{secs / 60:.1f} 分鐘')


if __name__ == '__main__':
    main()
