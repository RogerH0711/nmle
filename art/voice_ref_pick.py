# 挑參考聲音：從 voice_design.py 的候選裡先篩出念得對的，用 Breeze TTS 2 各念幾句台詞，做成挑選頁給 Roger 選
#（12/23 沈靜澄、夏以晴、葉縈、溫芷薰）。直接聽參考音檔不準：網站上聽到的是 Breeze 照它念出來的，口音、語氣會再變一次。
#
# 順序（PY 是 art/ace-step/.venv/Scripts/python.exe -X utf8，有 pypinyin、soundfile）：
#   1. voice_design.py 補抽候選 → voice_check.py（辨識，寫 candidates.json）
#   2. PY art/voice_ref_pick.py refs [--n 5]     # 每位挑 n 個，寫 refs.json，印出要給 voice_breeze2.py 的參數
#   3. WSL：voice_breeze2.py <角色> <候選,候選,...> --mode seg --takes 1 → voice_check.py breezy
#   4. PY art/voice_ref_pick.py page             # 產生 breezy/ref-pick.html，用 voice_server.py 開
# 選的結果存在 voice_picks.json 的 {角色: {'reference': {'ref': {'take': 候選名稱, 'note': 備註}}}}，第二輪是 'ref2'
import html
import json
import shutil
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).parent))
from voice_check import gaps, plain  # noqa: E402
from voice_design import NAMES, OUT, VOICES, text_of  # noqa: E402
from voice_export import BREEZY, misread, pauses_allowed, score  # noqa: E402
from voice_pick import SCRIPT, STYLE  # noqa: E402

IDS = [c for c in VOICES if c != 'fei']  # 顏緋的已經定案（B_s1）
REFS = OUT / 'refs.json'
# 12/23 Roger 選的，挑選頁不再列。當時選的沈靜澄 G_s3、夏以晴 G_s2、葉縈 C_s9 在 12/24 重挑（不捲舌、葉縈要換），改用 voice_cast.py 的頁面
DECIDED = {'zhixun': 'A_s3'}
# Roger 聽過判不行的描述（開頭字母），不再列給他。12/23：沈靜澄「太像大陸腔，聲音太老」；
# 夏以晴「有大舌頭，發音不標準，也不像台灣年輕人說話的口音」——都是 Qwen 生成的
REJECTED = {'jingcheng': 'AB', 'yiqing': 'ABCDEF', 'ying': 'C'}  # 葉縈的 C 是 12/24 聽過 C_s9 後說「換新的聲音」
# 第幾輪：判過「都不行」的換一個存檔的 key，新的一輪才不會帶出舊的答案
ROUND = {'jingcheng': 2, 'yiqing': 2}
WORST = 0.25  # 醫學名詞的同音字辨識常寫錯（肽聚醣、尺神經），門檻放寬一點
SHOW = 5


def pitch(y, sr):
    """有聲部分的 (音高中位數 Hz, 起伏：p10–p90 幾個半音)。自相關法，40 ms 一框，只用來比較候選之間的高低"""
    n, hop = int(sr * 0.04), int(sr * 0.02)
    lo, hi = int(sr / 650), int(sr / 90)
    top = np.sqrt((y ** 2).mean())
    out = []
    for i in range(0, len(y) - n - hi, hop):
        a = y[i:i + n]
        if np.sqrt((a ** 2).mean()) < top * 0.5:
            continue
        b = np.lib.stride_tricks.sliding_window_view(y[i:i + n + hi], n)[lo:hi]
        r = b @ a / (np.linalg.norm(b, axis=1) * np.linalg.norm(a) + 1e-9)
        k = int(np.argmax(r > r.max() * 0.93))  # 第一個夠高的峰，避免抓到兩倍週期
        while k + 1 < len(r) and r[k + 1] > r[k]:
            k += 1
        if r[k] > 0.7:
            out.append(sr / (lo + k))
    if len(out) < 10:
        return 0.0, 99.0
    p10, p50, p90 = np.percentile(out, [10, 50, 90])
    return float(p50), float(12 * np.log2(p90 / p10))


def dullness(y, sr):
    """4 kHz 以上的能量比以下低幾 dB。12/23 葉縈 -25 以下的（悶、像耳語）Breeze 都念糊，其他人 -14 到 -22"""
    n = int(sr * 0.02)
    p = (np.abs(np.fft.rfft(y[:len(y) // n * n].reshape(-1, n) * np.hanning(n), axis=1)) ** 2).mean(0)
    f = np.fft.rfftfreq(n, 1 / sr)
    return float(10 * np.log10(p[f > 4000].sum() / p[f <= 4000].sum()))


def candidates(cid):
    """每個候選的評分資料，念錯率低、不多停、音高起伏窄的在前（Roger 11/18 挑的都是起伏窄的）"""
    data = json.loads((OUT / 'candidates.json').read_text(encoding='utf-8'))
    rows = []
    for name, c in data.items():
        if not name.startswith(cid + '/'):
            continue
        text = text_of(cid, name.split('/')[1])
        y, sr = sf.read(OUT / f'{name}.wav', dtype='float32')
        hz, spread = pitch(y, sr)
        rows.append({'ref': name.split('/')[1], 'heard': c['heard'], 'secs': c['secs'], 'misread': misread(text, c['heard']),
                     'extra': max(0, len(gaps(y, sr)) - pauses_allowed(text)), 'hz': hz, 'spread': spread,
                     'rate': len(plain(text)) / c['secs'], 'dull': dullness(y, sr)})
    rows.sort(key=lambda r: (round(r['misread'], 2), r['extra'], r['spread']))
    return rows


# 參考音檔實際念的和原文不一樣的地方（12/23 看辨識結果）。「留著」24 個都聽成「留住」，模型把「著」念成 zhù
SPOKEN = {
    ('jingcheng', ''): [('留著', '留住')],
    ('ying', 'B_s4'): [('沒關係', '沒有關係')],
    ('ying', 'A_s5'): [('記下來', '記起來')],
    ('zhixun', 'A_s3'): [('按時讀喔', '按時讀')],
}


def spoken_text(cid, ref):
    text = text_of(cid, ref).lstrip('…')
    for a, b in SPOKEN.get((cid, ''), []) + SPOKEN.get((cid, ref), []):
        text = text.replace(a, b)
    return text


def refs(n):
    out = {}
    for cid in IDS:
        rows = candidates(cid)
        print(f'\n{NAMES[cid]}（{len(rows)} 個候選）')
        for i, r in enumerate(rows[:max(n + 7, 12)]):
            print(f"{'*' if i < n else ' '} {r['ref']:6} 念錯 {r['misread']:.0%} 多停 {r['extra']} {r['hz']:.0f} Hz 起伏 {r['spread']:.1f} {r['secs']:.1f} 秒 {r['rate']:.1f} 字/秒 高頻 {r['dull']:.0f}  {r['heard']}")
        # 差幾個字的多半是辨識寫錯（「藥要」寫成「要要」），用原文；看過辨識、確定念得不一樣的寫在 SPOKEN；差很多的用辨識結果
        out[cid] = {r['ref']: spoken_text(cid, r['ref']) if r['misread'] <= 0.2 else r['heard'] for r in rows}
    REFS.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
    for cid in IDS:
        print(cid, ','.join(list(out[cid])[:n]))


def shared_script(script):
    """和 voice_pick.py 同一支程式，差別是一頁有好幾位、值是文字（候選名稱、ok）不是第幾次"""
    script = (script.replace("Number(picked.value)", "picked.value").replace('cid: page.cid, cfg: page.cfg', 'cid: line.dataset.cid, cfg: line.dataset.cfg')
              .replace("  const mine = (all[page.cid] || {})[page.cfg] || {}\n", '')
              .replace('const p = mine[line.dataset.key]', "const p = ((all[line.dataset.cid] || {})[line.dataset.cfg] || {})[line.dataset.key]")
              .replace(' 句`', ' 位`'))
    assert 'page.cid' not in script and 'mine[' not in script
    return script


def page():
    results = json.loads((BREEZY / 'results.json').read_text(encoding='utf-8'))
    parts = ['<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>挑參考聲音</title>'
             f'<style>{STYLE}</style><body><div class="bar"><b>挑參考聲音</b><span id="count" class="status"></span></div>'
             '<p>每位學姊選一個最像她的聲音，之後全部台詞都照這個聲音念。先聽音色和口音，個別的字念錯沒關係，量產時每句會念很多次再挑。'
             '點一個就會自動存檔；都不行就點「都不行」，在備註寫哪裡不對。</p>']
    for cid in IDS:
        if cid in DECIDED:
            continue
        key_name = f'ref{ROUND[cid]}' if cid in ROUND else 'ref'
        info = {r['ref']: r for r in candidates(cid)}
        prefix = 'breeze2-seg-'
        # 念糊的不列（12/23 夏以晴、葉縈第一批的醫學句整句聽不懂）：三句都要念過，每句念錯率 WORST 以下，最多列 SHOW 個
        worst = {}
        for c, r in results.get(cid, {}).items():
            ref = c[len(prefix):]
            if c.startswith(prefix) and ref in info and len(r['takes']) >= 3 and ref[0] not in REJECTED.get(cid, ''):
                errs = [min(score(r['text'][k], t)[1] for t in ts) for k, ts in r['takes'].items()]
                worst[ref] = (max(errs), sum(errs) / len(errs))
        tried = sorted((ref for ref in worst if worst[ref][0] <= WORST), key=lambda ref: worst[ref][1])[:SHOW]
        print(NAMES[cid], '列出', tried, '沒列', {ref: f'{w:.0%}' for ref, (w, _) in worst.items() if ref not in tried})
        parts.append(f'<div class="line" data-cid="{cid}" data-cfg="reference" data-key="{key_name}"><h2>{NAMES[cid]}<span class="status"></span></h2><table>')
        (BREEZY / cid / 'refs').mkdir(exist_ok=True)
        for ref in tried:
            shutil.copy(OUT / cid / f'{ref}.wav', BREEZY / cid / 'refs' / f'{ref}.wav')
            r = results[cid][prefix + ref]
            parts.append(f'<tr><td><label><input type="radio" name="{cid}" value="{ref}"> <b>{ref}</b></label></td><td colspan="2" class="dim">'
                         f'音高 {info[ref]["hz"]:.0f} Hz・原始聲音 <audio controls preload="none" src="{cid}/refs/{ref}.wav"></audio></td></tr>')
            for key, takes in r['takes'].items():
                t = min(takes, key=lambda t: score(r['text'][key], t))
                note = '' if t['misread'] == 0 else f'<br><span class="bad">聽成：{html.escape(t["heard"])}</span>'
                parts.append(f'<tr><td></td><td><audio controls preload="none" src="{cid}/{prefix}{ref}/{key}_t{t["take"]}.wav"></audio></td>'
                             f'<td>{html.escape(r["text"][key])}{note}</td></tr>')
        parts.append(f'<tr><td><label><input type="radio" name="{cid}" value="none"> 都不行</label></td>'
                     '<td colspan="2"><input type="text" placeholder="備註（例如：太像大陸腔、聲音太老）"></td></tr></table></div>')
    script = shared_script(SCRIPT)
    out = BREEZY / 'ref-pick.html'
    out.write_text('\n'.join([*parts, f'<script>{script}</script>']), encoding='utf-8')
    print(out)


if __name__ == '__main__':
    cmd, *rest = sys.argv[1:]
    page() if cmd == 'page' else refs(int(rest[1]) if rest[:1] == ['--n'] else 5)
