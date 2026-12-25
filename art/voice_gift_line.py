# 顏緋收禮台詞（{gift} 兩句 × 15 種禮物）的試聽頁：整句一次念完的新版（12/25），每種禮物列檢查過的前三次，旁邊放 11/19 分段接好的
#
# 先念、再檢查，最後做頁面：
#   ~/code/breeze-tts/.venv/bin/python art/voice_line.py fei B_s1 --takes 8 --lines fei-gift-001 fei-gift-004   # WSL
#   .venv-tts/Scripts/python.exe -X utf8 art/voice_line_pick.py fei line-B_s1
#   .venv-tts/Scripts/python.exe -X utf8 art/voice_gift_line.py    # 寫 breezy/fei-gift-line.html，用 voice_server.py 開
# Roger 選完之後，加 --final 寫 breezy/fei-gift-final.html：每種禮物只放會匯出到網站的那一版（voice_export.py 的 line_rows），最後確認用
# 存在 voice_picks.json：每種禮物 {'fei': {'line-B_s1': {語音 key: {'take': 第幾次，null 是都不行}}}}（沒選的用第一個），
# 整句的判斷 {'fei': {'line2': {'fei-gift-001': {'take': 'ok'，null 是要改, 'note': …}}}}
import json
import sys
from pathlib import Path

import soundfile as sf

sys.path.insert(0, str(Path(__file__).parent))
from voice_cast import SCRIPT, STYLE, button, esc  # noqa: E402
from voice_export import BREEZY, save_mp3  # noqa: E402
from voice_line_pick import finish, score, wrong  # noqa: E402

CID, CFG = 'fei', 'line-B_s1'
OLD = BREEZY / CID / 'breeze2-seg-B_s1-v5'  # 11/19 名稱和後半句分開挑、再接起來的
GIFTS = Path(__file__).resolve().parent.parent / 'data' / 'gifts.json'
TITLE = {'fei-gift-001': '剛認識的時候', 'fei-gift-004': '比較熟之後'}
SHOW = 3
# 辨識聽不出「拭鏡布」（沒有這個詞），寫成同音的字；11/19 Roger 聽過說沒問題
CLOTH = ('是進步', '試進步', '試鏡步', '試鏡不', '是鏡布', '試鏡布')

ROW_SCRIPT = '''
document.querySelectorAll('.row').forEach(r => r.querySelectorAll('input').forEach(i => i.addEventListener('change', () =>
  save('fei', r.dataset.cfg, r.dataset.key, i.value === 'none' ? null : Number(i.value), '', r.closest('section').querySelector('.status')))))
fetch('/picks').then(r => r.json()).then(all => document.querySelectorAll('.row').forEach(r => {
  const v = ((all.fei || {})[r.dataset.cfg] || {})[r.dataset.key]
  const i = v && r.querySelector(`input[value="${v.take === null ? 'none' : v.take}"]`)
  if (i) i.checked = true
})).catch(() => {})
'''


def candidates(raw, takes):
    """[(第幾次, 聽成的字)]：全對的前 SHOW 次，照分數排。不到兩次的話補上只差沒聽到「喔」的（辨識常漏掉，念了也聽不出來），
    還是沒有就列最接近的兩次；這兩種都附上聽成什麼"""
    rows = []
    for k, t in takes.items():
        heard = t['heard']
        for w in CLOTH:
            heard = heard.replace(w, '拭鏡布')
        t = {**t, 'misread': wrong(raw, heard)}
        if t['extra'] or any(b[3] == '台' for b in t['bad']):  # 詞中間多停一下、台灣讀音念錯（「東西」的西要一聲）
            tier = 2
        else:
            tier = 0 if not t['misread'] else 1 if not wrong(raw.replace('喔，', ''), heard) else 2
        rows.append((tier, score(raw, t), k, t['heard'] if tier else ''))
    rows.sort()
    show = [r for r in rows if r[0] == 0][:SHOW]
    if len(show) < 2:
        show = [r for r in rows if r[0] < 2][:SHOW] or rows[:2]
    return [(k, h) for _, _, k, h in show]


def final():
    from voice_export import KEEP, line_rows
    out = BREEZY / 'gift-final'
    out.mkdir(exist_ok=True)
    gifts = {g['id']: g['name'] for g in json.loads(GIFTS.read_text(encoding='utf-8'))['gifts']}
    rows = {key: (text, wav, why) for key, text, _, wav, why in line_rows(CID, CFG)}

    def cell(key, label, name):
        text, wav, why = rows[key]
        if why:
            raise SystemExit(f'{key} 不會匯出：{why}')
        save_mp3(wav, out / f'{key}.mp3')
        return button(f'gift-final/{key}.mp3', '1', label, name)

    body = []
    for line, title in TITLE.items():
        text = rows[f'{line}.latte'][0].replace(gifts['latte'], '（禮物）', 1)
        cells = [cell(f'{line}.{g}', f'{title}・{n}', n + ('（上次的）' if f'{line}.{g}' in KEEP else '')) for g, n in gifts.items()]
        body.append(f'<section><h2>{title}</h2><p>{esc(text)}</p><div class="grid head"><button class="all" data-col="1">▶ 全部播一遍</button></div>'
                    f'<div class="grid" style="grid-template-columns:repeat(auto-fill,minmax(130px,1fr))">{"".join(cells)}</div></section>')
    key = 'fei-comeback-005'
    body.append(f'<section><h2>好幾天沒來</h2><div class="grid head">{cell(key, "好幾天沒來", rows[key][0])}</div></section>')
    body.append(f'<section><h2>都可以嗎？<span class="status"></span></h2><div class="pick" data-cid="{CID}" data-cfg="final" data-key="gift">'
                '<label><input type="radio" name="final" value="ok"> 可以，放上網站</label><label><input type="radio" name="final" value="none"> 還要改</label>'
                '<input type="text" placeholder="備註（例如：哪個禮物、哪裡不對）"></div></section>')
    page = BREEZY / 'fei-gift-final.html'
    page.write_text('\n'.join([
        '<!doctype html><html lang="zh-Hant"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>顏緋收禮台詞：最後確認</title>',
        f'<style>{STYLE}</style><body data-unit="項"><div class="bar"><b>顏緋：最後確認</b><span id="count" class="status"></span><div id="now"></div><audio id="player" controls></audio></div>',
        '<p>每種禮物都是你選的那一版，禮物和下一句之間的雜音已經處理掉。這裡聽到的就是會放上網站的聲音。</p>',
        *body, f'<script>{SCRIPT}</script></body></html>']), encoding='utf-8')
    print(page)


def main():
    if '--final' in sys.argv[1:]:
        return final()
    folder, out = BREEZY / CID / CFG, BREEZY / 'gift-line'
    out.mkdir(exist_ok=True)
    checks = json.loads((folder / 'check.json').read_text(encoding='utf-8'))
    sent = json.loads((folder / 'sent.json').read_text(encoding='utf-8'))
    gifts = {g['id']: g['name'] for g in json.loads(GIFTS.read_text(encoding='utf-8'))['gifts']}
    body = []
    for line, title in TITLE.items():
        keys = [f'{line}.{g}' for g in gifts]
        text = sent[keys[0]]['raw'].replace(gifts[keys[0].split('.')[1]], '（禮物）', 1)
        body.append(f'<section><h2>{title}<span class="status"></span></h2><p>{esc(text)}</p><div class="grid head" style="grid-template-columns:1fr 1fr">'
                    '<button class="all" data-col="1">▶ 這次，全部播一遍</button><button class="all" data-col="old">▶ 上次，全部播一遍</button></div>')
        for key in keys:
            gift, raw = gifts[key.split('.')[1]], sent[key]['raw']
            show = candidates(raw, {int(w.rsplit('_t', 1)[1]): t for w, t in checks.items() if w.rsplit('_t', 1)[0] == key})
            cells = []
            for n, (k, _) in enumerate(show, 1):
                name = f'{key}_t{k}'
                sf.write(out / f'{name}.wav', *finish(folder / f'{name}.wav', checks[name]), subtype='PCM_16')
                save_mp3(out / f'{name}.wav', out / f'{name}.mp3')
                (out / f'{name}.wav').unlink()
                cells.append(button(f'gift-line/{name}.mp3', str(n), f'{title}・{gift} {n}', str(n)))
            cells += ['<span></span>'] * (SHOW - len(cells))
            old = OLD / f'{key}_t1.wav'
            if old.exists():
                save_mp3(old, out / f'{key}-old.mp3')
                cells.append(button(f'gift-line/{key}-old.mp3', 'old', f'{title}・{gift} 上次', '上次'))
            else:
                cells.append('<span class="miss">上次沒有</span>')
            body.append(f'<div><b>{esc(gift)}</b></div><div class="grid" style="grid-template-columns:repeat({SHOW + 1},1fr);margin-bottom:0">{"".join(cells)}</div>'
                        + '<div class="dim">' + '<br>'.join(f'{n} 聽成：{esc(h)}' for n, (_, h) in enumerate(show, 1) if h) + '</div>'
                        + f'<div class="row" data-cfg="{CFG}" data-key="{key}">' + ''.join(f'<label><input type="radio" name="{key}" value="{k}"> 用 {n}</label>' for n, (k, _) in enumerate(show, 1))
                        + f'<label><input type="radio" name="{key}" value="none"> 都不行</label></div>')
            print(key, '列', ' '.join(f't{k}' + ('（' + h + '）' if h else '') for k, h in show))
        body.append(f'<div class="pick" data-cid="{CID}" data-cfg="line2" data-key="{line}"><b>這句整體：</b><label><input type="radio" name="{line}" value="ok"> 可以</label>'
                    f'<label><input type="radio" name="{line}" value="none"> 要改</label><input type="text" placeholder="備註（例如：哪個禮物、哪裡不對）"></div></section>')
    page = BREEZY / 'fei-gift-line.html'
    page.write_text('\n'.join([
        '<!doctype html><html lang="zh-Hant"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>顏緋收禮台詞</title>',
        f'<style>{STYLE}.row{{margin-bottom:12px}}.row label{{display:inline-block;padding:8px 14px 8px 0}}</style>'
        '<body data-unit="句"><div class="bar"><b>顏緋收禮台詞</b><span id="count" class="status"></span><div id="now"></div><audio id="player" controls></audio></div>',
        '<p>兩句台詞，15 種禮物各一版。「上次」是禮物名稱和後半句分開錄再接的，這次整句一次念完。</p>'
        '<p>先按「▶ 這次，全部播一遍」，會播每種禮物的 1。哪個不行再聽 2、3，選要用的那個；沒選就用 1。最後選「可以」或「要改」，都會自動存檔。'
        '「聽成」是電腦聽到的字，常漏掉「喔」，不一定真的沒念。</p><p><a href="cast2.html">← 五位的聲音</a></p>',
        *body, f'<script>{SCRIPT}{ROW_SCRIPT}</script></body></html>']), encoding='utf-8')
    print(page)


if __name__ == '__main__':
    main()
