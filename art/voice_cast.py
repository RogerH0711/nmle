# 五位學姊的配音整理成一頁給 Roger 聽（12/25 第二輪）：沈靜澄、夏以晴、葉縈確認聲音，溫芷薰確認新念法，顏緋挑一次。
# 第一輪（每位幾句、選「可以／要改」）的版本在 git 的 d3909b1，結果是 voice_picks.json 的 {角色: {'cast': …}}；
# 那次的音檔（breezy/cast/）放在「上次」那一欄比較。
#
# 先跑 voice_line.py（念）和 voice_line_pick.py（檢查、挑最好的一次、補停頓），再：
#   .venv-tts/Scripts/python.exe -X utf8 art/voice_cast.py    # 寫 breezy/cast2.html，用 voice_server.py 開
# 存在 voice_picks.json（take 是 null 表示「要改」）：聲音 {角色: {'reference': {'ref3': {'take': 'R_s1'}}}}、溫芷薰 {'cast': {'line': {'take': 'ok'}}}
# 和每句的 {'review2': {語音 key: {'take': 'redo'}}}、顏緋 {'line2': {'fei-comeback-005': {'take': '設定:第幾次'}}}
import html
import json
import shutil
import sys
from pathlib import Path

import soundfile as sf

sys.path.insert(0, str(Path(__file__).parent))
from voice_design import NAMES  # noqa: E402
from voice_export import AUDIO, BREEZY, save_mp3  # noqa: E402
from voice_line_pick import finish, wrong  # noqa: E402

LABEL = {'start': '打招呼', 'correct': '答對', 'wrong': '答錯', 'streak': '連對十題', 'comeback': '好幾天沒來', 'story': '劇情'}
LINES = {
    'jingcheng': ['start-004', 'correct-004', 'correct-013', 'comeback-005', 'story-4-03'],
    'yiqing': ['start-002', 'correct-007', 'correct-013', 'comeback-005', 'story-4-04'],
    'ying': ['start-004', 'correct-014', 'correct-013', 'comeback-004', 'story-4-06'],
    'zhixun': ['start-006', 'correct-009', 'correct-015', 'wrong-006', 'wrong-002', 'correct-012', 'comeback-005', 'story-3-04', 'story-4-06'],
}
# 確認聲音：(參考聲音, 說明)。第一個是建議用的；MORE 收在下面，第一個不行才需要聽
VOICE = {
    'jingcheng': [('R_s1', '你上次選的聲音，重念成會輕輕捲舌')],
    'yiqing': [('R_s1', '你上次選的聲音，捲舌比上次多一點'), ('I_s30', '別的聲音，捲舌清楚一些'), ('I_s9', '別的聲音，捲舌最清楚')],
    'ying': [('I_s26', '新的聲音，音高比較高'), ('R_s2', '12/23 放過、你沒選的聲音，重念成會捲舌'), ('I_s3', '新的聲音，比較低'), ('I_s16', '新的聲音，也比較低')],
}
MORE = {'jingcheng': [('I_s16', '別的聲音'), ('I_s5', '和原本很像的聲音，說話比較慢')]}
WHY = {
    'jingcheng': '聲音沒有換。上次的ㄓㄔㄕ量起來和ㄗㄘㄙ一樣，就是你說的「完全不捲舌」，A 是同一個聲音重念成會輕輕捲舌的。',
    'yiqing': 'A 是你上次選的聲音。如果你覺得捲舌還是太少，再聽 B、C。',
    'ying': '你說要換新的聲音，這裡有四個。',
}
# 已知的疑慮，聽的時候留意
DOUBT = {
    'jingcheng': ['A 的五句電腦都聽對，聲調也都對。'],
    'yiqing': ['A 的捲舌大約是顏緋、溫芷薰的一半（上次的只有四分之一），同一個聲音試了幾種做法，最多只到這樣。',
               'B、C 的聲調比較容易跑掉，例如「請你喝飲料」。', '「等你一階考完」的「階」，電腦在 B、C 聽成「屆」「節」，A 沒有。'],
    'ying': ['C 的捲舌比較少，大約是顏緋、溫芷薰的四成；A、B 和她們差不多，D 約七成。', 'D 的「劃掉」6 次都念錯，那句沒有列。'],
    'zhixun': ['「累積」原本都念糊，換了同音字之後念對了。', '「只是芷薰」前面停得比較久（約 1 秒）。'],
    'fei': ['重念 24 次，一半以上把「訊息」念錯（念成「線系」「信息」），這裡列的 4 次都念對。'],
}
HIDE = {('I_s16', 'ying-comeback-004')}  # 6 次都念錯的不列
FEI = [('line-B_s1', 11, '平常語氣'), ('line-B_s1', 6, '平常語氣'), ('line-B_s1-emo', 2, '加了擔心的語氣'), ('line-B_s1-emo', 7, '加了擔心的語氣')]  # 顏緋 comeback-005 的 (設定, 第幾次, 說明)

STYLE = '''body{font:16px/1.6 sans-serif;max-width:860px;margin:0 auto;padding:0 16px 5em;color:#222;background:#fff}
.bar{position:sticky;top:0;background:#fff;padding:10px 0;border-bottom:1px solid #ddd;z-index:1}
.bar audio{width:100%;height:36px;margin-top:6px}#now{color:#666;font-size:14px;min-height:1.6em}
section{border-left:4px solid #ddd;padding-left:14px;margin:2.4em 0}section.done{border-color:#2a2}section.none{border-color:#c33}
a{color:inherit}h2{margin:.2em 0}.dim{color:#666;font-size:14px}.status{font-size:14px;color:#666;font-weight:normal;margin-left:8px}
.grid{display:grid;gap:8px;margin:4px 0 14px}.head{margin-top:14px}.miss{align-self:center;text-align:center;color:#666;font-size:14px}
ul{margin:.4em 0;padding-left:1.3em}summary{cursor:pointer;padding:10px 0;min-height:24px}details{margin-bottom:10px}
button{font:inherit;padding:8px 4px;border:1px solid #bbb;border-radius:8px;background:#f6f6f6;color:inherit;cursor:pointer;min-height:44px}
button.now{background:#2a7;border-color:#2a7;color:#fff}label{cursor:pointer}.pick label{display:inline-block;padding:8px 14px 8px 0}
input[type=text]{font:inherit;width:100%;box-sizing:border-box;padding:8px;margin-top:6px}input[type=radio],input[type=checkbox]{width:18px;height:18px;vertical-align:-3px}
@media (prefers-color-scheme:dark){body,.bar{background:#1b1b1b;color:#ddd}.bar{border-color:#444}button{background:#2a2a2a;border-color:#555}.dim,.status,#now,.miss{color:#aaa}}'''

SCRIPT = '''
const player = document.getElementById('player'), now = document.getElementById('now')
let queue = [], cur = null
function step() {
  cur && cur.classList.remove('now')
  cur = queue.shift() || null
  if (!cur) { now.textContent = ''; return }
  cur.classList.add('now')
  now.textContent = cur.dataset.label
  player.src = cur.dataset.src
  player.play().catch(e => { if (e.name !== 'AbortError') now.textContent = `播不出來（${e.name}），重新整理再試一次` })
}
function halt() { queue = []; player.pause(); cur && cur.classList.remove('now'); cur = null; now.textContent = '' }
player.addEventListener('ended', () => setTimeout(step, queue.length ? 450 : 0))
// 上面播放列的 ▶（12/25：顏緋那頁只按這顆，沒有聲音）：還沒點過就從第一句連播，停下來之後從那一句接著播
const every = [...document.querySelectorAll('button.p')]
if (every.length) player.src = every[0].dataset.src
player.addEventListener('play', () => {
  if (cur) return
  const i = Math.max(0, every.findIndex(b => new URL(b.dataset.src, location.href).href === player.src))
  cur = every[i]; queue = every.slice(i + 1)
  cur.classList.add('now'); now.textContent = cur.dataset.label
})
document.querySelectorAll('button.p').forEach(b => b.addEventListener('click', () => {
  if (cur === b && !player.paused) return halt()
  queue = [b]; step()
}))
document.querySelectorAll('button.all').forEach(b => b.addEventListener('click', () => {
  queue = [...b.closest('section').querySelectorAll(`button.p[data-col="${b.dataset.col}"]`)]; step()
}))
const picks = [...document.querySelectorAll('.pick')]
function count() {
  document.getElementById('count').textContent = `已選 ${picks.filter(p => p.querySelector('input:checked')).length}/${picks.length} ${document.body.dataset.unit || '位'}`
}
function mark(p) {
  const c = p.querySelector('input[type=radio]:checked'), s = p.closest('section')
  s.classList.toggle('done', !!c && c.value !== 'none'); s.classList.toggle('none', !!c && c.value === 'none')
}
async function save(cid, cfg, key, take, note, status) {
  status.textContent = '存檔中…'
  try {
    const r = await fetch('/picks', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ cid, cfg, key, take, note }) })
    if (!r.ok) throw new Error(r.status)
    status.textContent = '已存'
  } catch (e) { status.textContent = '沒存到（伺服器沒開）' }
}
for (const p of picks) {
  const status = p.closest('section').querySelector('.status'), note = p.querySelector('input[type=text]')
  const send = () => {
    const c = p.querySelector('input[type=radio]:checked')
    if (!c) { status.textContent = '先選一個，備註才會存'; return }
    save(p.dataset.cid, p.dataset.cfg, p.dataset.key, c.value === 'none' ? null : p.dataset.num ? Number(c.value) : c.value, note.value.trim(), status)
    mark(p); count()
  }
  p.querySelectorAll('input[type=radio]').forEach(i => i.addEventListener('change', send))
  note.addEventListener('change', send)
}
document.querySelectorAll('input.redo').forEach(i => i.addEventListener('change', () =>
  save(i.dataset.cid, 'review2', i.dataset.key, i.checked ? 'redo' : 'ok', '', i.closest('section').querySelector('.status'))))
fetch('/picks').then(r => r.json()).then(all => {
  const get = (cid, cfg, key) => ((all[cid] || {})[cfg] || {})[key]
  for (const p of picks) {
    const v = get(p.dataset.cid, p.dataset.cfg, p.dataset.key)
    if (!v) continue
    const i = p.querySelector(`input[value="${v.take === null ? 'none' : v.take}"]`)
    if (i) i.checked = true
    p.querySelector('input[type=text]').value = v.note || ''
    mark(p)
  }
  document.querySelectorAll('input.redo').forEach(i => { const v = get(i.dataset.cid, 'review2', i.dataset.key); i.checked = !!v && v.take === 'redo' })
  count()
}).catch(() => { document.getElementById('count').textContent = '讀不到已存的結果（伺服器沒開）' })
'''


def esc(s):
    return html.escape(str(s), quote=True)


def clip(out, name, wav):
    """壓成網站用的 mp3（同樣的響度）"""
    save_mp3(wav, out / f'{name}.mp3')
    return f'cast2/{name}.mp3'


def button(src, col, label, text):
    return f'<button class="p" data-src="{esc(src)}" data-col="{esc(col)}" data-label="{esc(label)}">▶ {esc(text)}</button>'


def heard(rows):
    """[(名稱, 原文, 辨識結果)]，只列和台詞不一樣的"""
    bad = [f'{esc(n)} 聽成：{esc(h)}' for n, raw, h in rows if wrong(raw, h)]
    return f'<div class="dim">{"<br>".join(bad)}</div>' if bad else ''


def label_of(short):
    return LABEL.get(short.split('-')[0], '')


def intro(cid, title):
    return (f'<section><h2>{NAMES[cid]}：{title}<span class="status"></span></h2>' + (f'<p>{esc(WHY[cid])}</p>' if cid in WHY else '')
            + '<ul>' + ''.join(f'<li>{esc(d)}</li>' for d in DOUBT[cid]) + '</ul>')


def grid(cid, cols, out):
    """每句一列、每個聲音一欄。cols：[(欄名, 參考聲音)]，參考聲音是 None 的放上次的錄音"""
    css = f'grid-template-columns:repeat({len(cols)},1fr)'
    data = {ref: json.loads((BREEZY / cid / f'line-{ref}' / 'pick.json').read_text(encoding='utf-8')) for _, ref in cols if ref}
    part = [f'<div class="grid head" style="{css}">' + ''.join(f'<button class="all" data-col="{n}">▶ {n}{" 全部" if len(cols) < 4 else "<br>全部"}</button>' for n, _ in cols) + '</div>']
    for short in LINES[cid]:
        key = f'{cid}-{short}'
        raw = next(iter(data.values()))[key]['raw']
        part.append(f'<div><span class="dim">{label_of(short)}</span> {esc(raw)}</div><div class="grid" style="{css}">')
        rows = []
        for n, ref in cols:
            if ref is None:
                shutil.copy(BREEZY / 'cast' / f'{key}.mp3', out / f'{key}-old.mp3')
                part.append(button(f'cast2/{key}-old.mp3', n, f'{NAMES[cid]} {n}・{raw}', n))
            elif (ref, key) in HIDE:
                part.append('<span class="miss">念錯</span>')
            else:
                src = clip(out, f'{cid}-{ref}-{short}', BREEZY / cid / f'line-{ref}' / 'final' / f'{key}.wav')
                part.append(button(src, n, f'{NAMES[cid]} {n}・{raw}', n))
                rows.append((n, raw, data[ref][key]['heard']))
        part.append('</div>' + heard(rows))
    return part


def voices(cid, out):
    main, more = VOICE[cid], MORE.get(cid, [])
    name = {ref: 'ABCDEFGH'[i] for i, (ref, _) in enumerate(main + more)}
    legend = lambda items: '<ul>' + ''.join(f'<li><b>{name[r]}</b>：{esc(d)}</li>' for r, d in items) + '</ul>'
    part = [intro(cid, '確認聲音' if cid != 'ying' else '挑一個新的聲音'), legend(main), *grid(cid, [*((name[r], r) for r, _ in main), ('上次', None)], out)]
    if more:
        part += [f'<details><summary>{name[main[0][0]]} 不行的話，這裡還有 {len(more)} 個別的聲音</summary>', legend(more), *grid(cid, [(name[r], r) for r, _ in more], out), '</details>']
    part.append(f'<div class="pick" data-cid="{cid}" data-cfg="reference" data-key="ref3">'
                + ''.join(f'<label><input type="radio" name="{cid}" value="{r}"> 可以，用 {name[r]}</label>' for r, _ in main + more)
                + f'<label><input type="radio" name="{cid}" value="none"> 要改</label><input type="text" placeholder="備註（例如：B 最像，但尾音太嗲）"></div></section>')
    return part


def zhixun(out):
    cid, ref = 'zhixun', 'A_s3'
    data = json.loads((BREEZY / cid / f'line-{ref}' / 'pick.json').read_text(encoding='utf-8'))
    cols = 'grid-template-columns:1fr 1fr auto;align-items:center'
    part = [intro(cid, '聲音不變，聽新的念法') + f'<div class="grid head" style="{cols}"><button class="all" data-col="new">▶ 這次全部</button><button class="all" data-col="old">▶ 上次全部</button><span></span></div>']
    for short in LINES[cid]:
        key = f'{cid}-{short}'
        raw = data[key]['raw']
        new = clip(out, f'{cid}-{ref}-{short}', BREEZY / cid / f'line-{ref}' / 'final' / f'{key}.wav')
        shutil.copy(BREEZY / 'cast' / f'{key}.mp3', out / f'{key}-old.mp3')
        part.append(f'<div><span class="dim">{label_of(short)}</span> {esc(raw)}</div><div class="grid" style="{cols}">'
                    + button(new, 'new', f'{NAMES[cid]} 這次・{raw}', '這次') + button(f'cast2/{key}-old.mp3', 'old', f'{NAMES[cid]} 上次・{raw}', '上次')
                    + f'<label><input type="checkbox" class="redo" data-cid="{cid}" data-key="{key}"> 這句要改</label></div>' + heard([('這次', raw, data[key]['heard'])]))
    part.append(f'<div class="pick" data-cid="{cid}" data-cfg="cast" data-key="line"><label><input type="radio" name="{cid}" value="ok"> 可以</label>'
                f'<label><input type="radio" name="{cid}" value="none"> 要改</label><input type="text" placeholder="備註（例如：哪一句、哪個字不對）"></div></section>')
    return part


def fei(out):
    cid, key = 'fei', 'fei-comeback-005'
    names = '1234567'
    n = len(FEI) + 1
    cols = f'grid-template-columns:repeat({n},1fr)'
    part, rows, radios = [], [], []
    for i, (cfg, take, desc) in enumerate(FEI):
        folder = BREEZY / cid / cfg
        d = json.loads((folder / 'check.json').read_text(encoding='utf-8'))[f'{key}_t{take}']
        raw = json.loads((folder / 'sent.json').read_text(encoding='utf-8'))[key]['raw']
        wav = out / f'{key}-{cfg}-{take}.wav'
        sf.write(wav, *finish(folder / f'{key}_t{take}.wav', d), subtype='PCM_16')
        src = clip(out, wav.stem, wav)
        part.append((button(src, names[i], f'{NAMES[cid]} {names[i]}・{raw}', names[i]), desc))
        rows.append((names[i], raw, d['heard']))
        radios.append(f'<label><input type="radio" name="{cid}" value="{cfg}:{take}"> {names[i]}</label>')
    shutil.copy(AUDIO / 'voice' / f'{key}.mp3', out / f'{key}-live.mp3')
    return [intro(cid, '「傳訊息也沒回」挑一次'),
            f'<div>{esc(raw)}</div><div class="grid" style="{cols}">' + ''.join(f'<div class="grid" style="margin:0">{b}<span class="dim">{esc(d)}</span></div>' for b, d in part)
            + '<div class="grid" style="margin:0">' + button(f'cast2/{key}-live.mp3', 'live', f'{NAMES[cid]} 現在的・{raw}', '現在的') + '</div></div>' + heard(rows),
            f'<div class="pick" data-cid="{cid}" data-cfg="line2" data-key="{key}">' + ''.join(radios)
            + f'<label><input type="radio" name="{cid}" value="none"> 要改</label><input type="text" placeholder="備註"></div></section>']


def main():
    out = BREEZY / 'cast2'
    out.mkdir(exist_ok=True)
    body = [*voices('jingcheng', out), *voices('yiqing', out), *voices('ying', out), *zhixun(out), *fei(out)]
    page = BREEZY / 'cast2.html'
    page.write_text('\n'.join([
        '<!doctype html><html lang="zh-Hant"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>配音第二輪</title>',
        f'<style>{STYLE}</style><body><div class="bar"><b>配音第二輪</b><span id="count" class="status"></span><div id="now"></div><audio id="player" controls></audio></div>',
        '<p>這次改了兩件事：每句台詞整句一次念完，不再分段接；ㄓㄔㄕ輕輕捲舌，聽得出來但不重。</p>'
        '<p>按「▶ A 全部」會從頭播到完，按單一按鈕只播那一句，「上次」是 12/24 那頁的錄音。最後選「可以」或「要改」，備註也會自動存檔。'
        '「聽成」是電腦聽到的字，不一定真的念錯。</p><p>聽完這頁，還有一頁是<a href="fei-gift-line.html">顏緋收到禮物的兩句台詞</a>。</p>',
        *body, f'<script>{SCRIPT}</script></body></html>']), encoding='utf-8')
    print(page)


if __name__ == '__main__':
    main()
