# 用語音辨識檢查配音念錯的字：Breeze-ASR-25（聯發科，台灣華語微調的 Whisper large-v2，Apache-2.0）
#
# 環境：.venv-tts（transformers 4.57），顯示記憶體約 3 GB。
#   .venv-tts/Scripts/python.exe -X utf8 art/voice_check.py            # 檢查 voice_design.py 的候選聲音
#   .venv-tts/Scripts/python.exe -X utf8 art/voice_check.py breezy [角色 ...]   # 檢查念好的台詞，沒給角色就是全部
# 錯字率（CER）是辨識結果和原文的編輯距離 ÷ 原文字數，標點、空白不算。辨識本身也會錯，
# 所以 CER 高的只是「要人聽」的名單，不代表一定念錯。最長停頓用來抓卡住、拖很久沒聲音的音檔。
import html
import re
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

# 辨識用的套件（soxr、torch、transformers）在用到的函式裡才載入，plain／cer 在沒有這些套件的環境也能用（voice_gift_splice.py page）
PUNCT = re.compile(r'[\s，。、！？!?,.…—\-－～~「」『』（）()：:；;""\'＂]+')


def plain(text):
    return PUNCT.sub('', text).replace('姐', '姊')  # 台灣兩個字同音，辨識結果哪個都可能出現


def cer(ref, hyp):
    """逐字的編輯距離 ÷ 原文字數"""
    a, b = plain(ref), plain(hyp)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1] / max(len(a), 1)


def longest_pause(wav, sr, frame=0.02):
    """音量低於最大音量 -40 dB 的最長連續秒數（頭尾的靜音不算）"""
    n = int(sr * frame)
    frames = wav[: len(wav) // n * n].reshape(-1, n)
    rms = np.sqrt((frames ** 2).mean(axis=1) + 1e-12)
    loud = rms > rms.max() * 10 ** (-40 / 20)
    idx = np.flatnonzero(loud)
    if len(idx) == 0:
        return 0.0
    gaps = np.diff(idx) - 1
    return float(gaps.max() * frame) if len(gaps) else 0.0


def gaps(wav, sr, floor_db=-35, min_secs=0.12):
    """句子中間的停頓：音量低於最大音量 floor_db、至少 min_secs 秒的段落，回傳 [(開始秒數, 長度)]，頭尾的靜音不算。
    11/12 Roger 指出「笨蛋｜學弟」「來了｜就坐好」中間多停了一下，這兩處分別是 0.42、0.56 秒"""
    n = int(sr * 0.01)
    frames = wav[: len(wav) // n * n].reshape(-1, n)
    rms = np.sqrt((frames ** 2).mean(axis=1) + 1e-12)
    loud = np.flatnonzero(rms > rms.max() * 10 ** (floor_db / 20))
    if len(loud) == 0:
        return []
    out = []
    for a, b in zip(loud[:-1], loud[1:]):
        if (b - a - 1) * 0.01 >= min_secs:
            out.append((round((a + 1) * 0.01, 2), round((b - a - 1) * 0.01, 2)))
    return out


def load_asr():
    import torch
    from transformers import pipeline
    # device_map：權重直接放到顯示卡。用 device= 會先在主記憶體轉成 float16 再搬，多占 2.9 GB
    return pipeline('automatic-speech-recognition', model='MediaTek-Research/Breeze-ASR-25',
                    torch_dtype=torch.float16, device_map='cuda:0')


def check(asr, items, batch=8):
    """items：[(音檔路徑, 原文)]，回傳每個音檔的 (路徑, 秒數, 最長停頓, CER, 辨識結果)。
    一次辨識 batch 個，每多一個約多用 0.25 GB 顯示記憶體。12/24 以前是一個一個來、beam 5（pipeline 的預設），每個約 3 秒；
    改成 beam 1 一次 8 個是 0.35 秒，32 個裡 26 個結果一樣，其他大多差一兩個字（beam 5 有一個漏掉整個後半句）"""
    import soxr
    rows, audio = [], []
    for path, ref in items:
        wav, sr = sf.read(path, dtype='float32')
        if wav.ndim > 1:
            wav = wav.mean(axis=1)
        # Whisper 要 16 kHz；自己先轉，pipeline 才能正確判斷有沒有超過 30 秒
        audio.append(soxr.resample(wav, sr, 16000))
        rows.append((path, len(wav) / sr, longest_pause(wav, sr), ref))
    opts = {'generate_kwargs': {'language': 'zh', 'task': 'transcribe', 'num_beams': 1}}
    long = [i for i, a in enumerate(audio) if len(a) > 30 * 16000]  # 超過 30 秒的要分段辨識，不能和別的放同一批
    short = sorted((i for i in range(len(audio)) if i not in long), key=lambda i: len(audio[i]))  # 長度差不多的一起，字數接近才不會互相等
    heard = {i: asr(audio[i], return_timestamps=True, **opts)['text'] for i in long}
    if short:
        heard.update(zip(short, (r['text'] for r in asr([audio[i] for i in short], batch_size=batch, return_timestamps=False, **opts))))
    return [(path, secs, pause, cer(ref, heard[i]), heard[i]) for i, (path, secs, pause, ref) in enumerate(rows)]


PASS = 0.10  # 試聽頁只放錯字率在這以下的候選


def page(rows):
    """候選聲音的試聽頁：每位學姊一區，描述 A、B 分開，只放錯字率 PASS 以下的"""
    from voice_design import NAMES, OUT, VOICES, instructs, text_of

    parts = ['<!doctype html><meta charset="utf-8"><title>候選聲音</title><style>'
             'body{font:15px/1.6 sans-serif;max-width:860px;margin:24px auto;padding:0 16px}'
             'td{padding:4px 8px;vertical-align:middle}audio{height:32px}.dim{color:#888;font-size:13px}</style>'
             '<h1>候選聲音</h1><p class="dim">art/voice_design.py 生成、art/voice_check.py 檢查。'
             f'只列語音辨識錯字率 {PASS:.0%} 以下的；錯字率是辨識結果和原文比對，辨識本身也會錯。</p>']
    for cid, v in VOICES.items():
        mine = [r for r in rows if r[0].parent.name == cid]
        parts.append(f'<h2>{NAMES[cid]}</h2><p>台詞：{html.escape(v["text"])}</p>')
        for name, instruct in instructs(v).items():
            ok = [r for r in mine if r[0].stem.startswith(name + '_') and r[3] <= PASS]
            parts.append(f'<h3>描述 {name}（{len(ok)} 個）</h3><p class="dim">{html.escape(instruct)}</p><table>')
            for path, secs, pause, e, hyp in ok:
                rate = len(plain(text_of(cid, path.stem))) / secs
                parts.append(f'<tr><td>{path.stem}</td><td><audio controls preload="none" src="{cid}/{path.name}"></audio></td>'
                             f'<td>{secs:.1f} 秒・{rate:.1f} 字/秒・錯字率 {e:.0%}<br><span class="dim">{html.escape(hyp)}</span></td></tr>')
            parts.append('</table>')
    (OUT / 'index.html').write_text('\n'.join(parts), encoding='utf-8')


def check_breezy(asr, only=()):
    """voice_breezy.py 念的台詞。每句念了好幾次（<台詞 id>_t<k>.wav），每次都辨識，結果寫進 results.json；
    每個設定（資料夾）印出每句最好的那次，和「最好的那次錯字率 5% 以下」的句數"""
    import json
    from voice_breezy import DATA, OUT, PLAYER, expand, story_lines

    # 已經辨識過的音檔沿用 results.json 的結果。11/15：改了台詞、舊檔移走後重念，新檔和舊檔同名，沿用到舊的辨識結果
    #（2-01 看圖題被當成還在念「圖善題」）。現在每次記下檔案的修改時間（mtime），不一樣就重新辨識
    old_path = OUT / 'results.json'
    old = json.loads(old_path.read_text(encoding='utf-8')) if old_path.exists() else {}
    results = {c: r for c, r in old.items() if only and c not in only}  # 這次沒檢查的角色沿用舊結果
    for cdir in sorted(p for p in OUT.iterdir() if p.is_dir() and (not only or p.name in only)):
        texts = {}
        for l in json.loads((DATA / f'{cdir.name}.json').read_text(encoding='utf-8'))['lines'] + story_lines(cdir.name):
            texts[l['id']] = l['text'].replace('{player}', '學弟')  # 10/25 試念的檔名沒有 .m／.f，念的是學弟
            for k, v in PLAYER.items():
                texts[f"{l['id']}.{k}"] = l['text'].replace('{player}', v)
            texts.update(expand(l['id'], l['text']))  # {gift} 每種禮物一版
        for r in sorted(p for p in cdir.iterdir() if p.is_dir()):
            wavs = sorted(r.glob('*_t*.wav'))  # 沒有 _t 的是 10/25 第一次試念，沒有固定 seed，不算
            done = {(lid, t['take']): t for lid, ts in old.get(cdir.name, {}).get(r.name, {}).get('takes', {}).items() for t in ts}
            takes = {}
            new = []
            skipped = []
            for w in wavs:
                lid, k = w.stem.rsplit('_t', 1)
                if lid not in texts:  # 前後半分開念的收禮台詞（<key>.head），由 voice_gift_splice.py 自己檢查
                    skipped.append(lid)
                    continue
                old_take = done.get((lid, int(k)))
                if old_take and old_take.get('mtime') == round(w.stat().st_mtime, 1):
                    takes.setdefault(lid, []).append(old_take)
                else:
                    new.append((w, texts[lid]))
            if skipped:
                print(f'{cdir.name}/{r.name}：略過 {len(skipped)} 個不是整句台詞的音檔', flush=True)
            for path, secs, pause, e, hyp in check(asr, new):
                lid, k = path.stem.rsplit('_t', 1)
                takes.setdefault(lid, []).append({'take': int(k), 'secs': round(secs, 1), 'pause': round(pause, 1),
                                                  'cer': round(e, 3), 'heard': hyp, 'mtime': round(path.stat().st_mtime, 1)})
            for lid, ts in takes.items():
                for t in ts:
                    if 'gaps' not in t:  # 11/12 以前的結果沒有，不用重新辨識，直接讀音檔算
                        wav, sr = sf.read(r / f"{lid}_t{t['take']}.wav", dtype='float32')
                        t['gaps'] = gaps(wav if wav.ndim == 1 else wav.mean(axis=1), sr)
            if not takes:
                continue
            results.setdefault(cdir.name, {})[r.name] = {'text': {lid: texts[lid] for lid in takes}, 'takes': takes}
            good = 0
            for lid, ts in takes.items():
                best = min(ts, key=lambda t: (t['cer'], t['pause']))
                good += best['cer'] <= 0.05
                cers = '/'.join(f"{t['cer']:.0%}" for t in sorted(ts, key=lambda t: t['take']))
                print(f"{cdir.name}/{r.name}/{lid}\t最好 t{best['take']} {best['cer']:.0%}\t各次 {cers}\t{best['heard']}", flush=True)
            print(f'== {cdir.name}/{r.name}：{good}/{len(takes)} 句最好的那次錯字率 5% 以下', flush=True)
    (OUT / 'results.json').write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding='utf-8')


def main():
    sys.path.insert(0, str(Path(__file__).parent))
    if sys.argv[1:2] == ['breezy']:
        return check_breezy(load_asr(), sys.argv[2:])
    from voice_design import OUT, VOICES, text_of

    items = [(p, text_of(c, p.stem)) for c in VOICES for p in sorted((OUT / c).glob('*.wav'))]
    # 辨識過的沿用 candidates.json（voice_ref_pick.py 也讀這份），檔案的修改時間不一樣才重新辨識
    import json
    old_path = OUT / 'candidates.json'
    old = json.loads(old_path.read_text(encoding='utf-8')) if old_path.exists() else {}
    name = lambda p: f'{p.parent.name}/{p.stem}'
    mtime = lambda p: round(p.stat().st_mtime, 1)
    new = [it for it in items if old.get(name(it[0]), {}).get('mtime') != mtime(it[0])]
    for path, secs, pause, e, hyp in (check(load_asr(), new) if new else []):
        old[name(path)] = {'secs': secs, 'pause': pause, 'cer': e, 'heard': hyp, 'mtime': mtime(path)}
    old_path.write_text(json.dumps(old, ensure_ascii=False, indent=1), encoding='utf-8')
    rows = [(p, *(old[name(p)][k] for k in ('secs', 'pause', 'cer', 'heard'))) for p, _ in items]
    for path, secs, pause, e, hyp in rows:
        rate = len(plain(text_of(path.parent.name, path.stem))) / secs
        print(f'{path.parent.name}/{path.name}\t{secs:.1f}s\t{rate:.1f}字/s\t停頓{pause:.1f}s\tCER {e:.0%}\t{hyp}', flush=True)
    page(rows)


if __name__ == '__main__':
    main()
