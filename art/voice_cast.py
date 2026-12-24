# 五位學姊定案的聲音整理成一頁，量產前給 Roger 從頭聽一遍（12/24）。
# 每位幾句不同情緒的台詞，用量產的設定（v3）念、挑最好的一次，響度和網站上一樣；顏緋用已經上線的音檔，當對照。
#
#   art/ace-step/.venv/Scripts/python.exe -X utf8 art/voice_cast.py    # 寫 breezy/cast.html，用 voice_server.py 開
# 判斷存在 voice_picks.json 的 {角色: {'cast': {'voice': {'take': 'ok' 或 null（要改）, 'note': 備註}}}}
import html
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from voice_design import NAMES  # noqa: E402
from voice_export import AUDIO, BREEZY, best_takes, save_mp3  # noqa: E402
from voice_pick import SCRIPT, STYLE  # noqa: E402
from voice_ref_pick import shared_script  # noqa: E402

CAST = {
    'fei': ('B_s1', [('打招呼', 'start-004'), ('醫學', 'correct-009'), ('稱讚', 'correct-013'), ('連對十題', 'streak-005'),
                     ('好幾天沒來', 'comeback-005'), ('劇情', 'story-4-06')]),
    'jingcheng': ('G_s3', [('打招呼', 'start-004'), ('醫學', 'correct-004'), ('害羞', 'correct-013'), ('好幾天沒來', 'comeback-005'),
                           ('劇情', 'story-2-06'), ('劇情', 'story-4-03')]),
    'yiqing': ('G_s2', [('打招呼', 'start-002'), ('醫學', 'correct-007'), ('害羞', 'correct-013'), ('連對十題', 'streak-001'),
                        ('好幾天沒來', 'comeback-005'), ('劇情', 'story-4-04')]),
    'ying': ('C_s9', [('打招呼', 'start-004'), ('醫學', 'correct-014'), ('害羞', 'correct-013'), ('答錯', 'wrong-012'),
                      ('好幾天沒來', 'comeback-004'), ('劇情', 'story-4-06')]),
    'zhixun': ('A_s3', [('打招呼', 'start-006'), ('醫學', 'correct-009'), ('醫學', 'correct-015'), ('醫學', 'wrong-006'), ('答錯', 'wrong-002'),
                        ('害羞', 'correct-012'), ('好幾天沒來', 'comeback-005'), ('劇情', 'story-3-04'), ('劇情', 'story-4-06')]),
}

# 連續播放：換同一個 Audio 的 src（iPhone 不讓程式接著播另一個播放器）
PLAY_ALL = '''
const seq = new Audio()
let queue = []
function stop() {
  seq.pause()
  queue = []
  document.querySelectorAll('.now').forEach(e => e.classList.remove('now'))
  document.querySelectorAll('button.all').forEach(b => { b.textContent = '▶ 連續播放' })
}
function next() {
  document.querySelectorAll('.now').forEach(e => e.classList.remove('now'))
  const row = queue.shift()
  if (!row) return stop()
  row.classList.add('now')
  seq.src = row.querySelector('audio').getAttribute('src')
  seq.play().catch(stop)
}
seq.addEventListener('ended', () => setTimeout(() => queue.length ? next() : stop(), 500))
document.querySelectorAll('button.all').forEach(b => b.addEventListener('click', () => {
  const playing = b.textContent.startsWith('■')
  stop()
  document.querySelectorAll('audio').forEach(a => a.pause())
  if (playing) return
  b.textContent = '■ 停止'
  queue = [...b.closest('.line').querySelectorAll('tr.say-row')]
  next()
}))
document.addEventListener('play', stop, true)
'''


def main():
    parts = ['<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>五位學姊的聲音</title>'
             f'<style>{STYLE}\n.now{{background:#2a22}}button{{font:inherit;padding:4px 12px;cursor:pointer}}td:first-child{{white-space:nowrap}}</style>'
             '<body><div class="bar"><b>五位學姊的聲音</b><span id="count" class="status"></span></div>'
             '<p>按「連續播放」就會把那一位的台詞依序播完。每句目前只念了幾次、挑最好的，正式錄音時會念更多次再挑；'
             '「聽成」是電腦聽出來和台詞不一樣的，不一定真的念錯。聽完選「可以」或「要改」，會自動存檔。</p>']
    out = BREEZY / 'cast'
    out.mkdir(exist_ok=True)
    for cid, (ref, lines) in CAST.items():
        live = cid == 'fei'
        rows = {} if live else {key: (text, best) for key, text, best, _ in best_takes(cid, f'breeze2-seg-{ref}-v3')}
        texts = {}
        if live:
            data = json.loads((AUDIO.parent / 'lines' / f'{cid}.json').read_text(encoding='utf-8'))
            story = json.loads((AUDIO.parent / 'stories' / f'{cid}.json').read_text(encoding='utf-8'))
            stack = [data, story]
            while stack:
                x = stack.pop()
                if isinstance(x, dict):
                    if 'id' in x and 'text' in x:
                        texts[x['id']] = x['text']
                    stack += x.values()
                elif isinstance(x, list):
                    stack += x
        parts.append(f'<div class="line" data-cid="{cid}" data-cfg="cast" data-key="voice"><h2>{NAMES[cid]} <span class="dim">{ref}'
                     f'{"・已上線，對照用" if live else ""}</span><span class="status"></span></h2>'
                     '<p><button class="all">▶ 連續播放</button></p><table>')
        for label, short in lines:
            key = f'{cid}-{short}'
            note = ''
            if live:
                text = texts[key]
                shutil.copy(AUDIO / 'voice' / f'{key}.mp3', out / f'{key}.mp3')
            else:
                text, best = rows[key]
                save_mp3(BREEZY / cid / f'breeze2-seg-{ref}-v3' / f"{key}_t{best['take']}.wav", out / f'{key}.mp3')
                if best['misread']:
                    note = f'<br><span class="dim">聽成：{html.escape(best["heard"])}</span>'
                print(f"{key} 第 {best['take']} 次 念錯 {best['misread']:.0%} 多停 {best['extra']}：{best['heard']}")
            parts.append(f'<tr class="say-row"><td class="dim">{label}</td><td><audio controls preload="none" src="cast/{key}.mp3"></audio></td>'
                         f'<td>{html.escape(text)}{note}</td></tr>')
        parts.append(f'</table><p><label><input type="radio" name="{cid}" value="ok"> 可以</label>　'
                     f'<label><input type="radio" name="{cid}" value="none"> 要改</label>　'
                     '<input type="text" placeholder="備註（例如：太平、某一句語氣不對）"></p></div>')
    page = BREEZY / 'cast.html'
    page.write_text('\n'.join([*parts, f'<script>{shared_script(SCRIPT)}{PLAY_ALL}</script>']), encoding='utf-8')
    print(page)


if __name__ == '__main__':
    main()
