# 只把句子裡的英文念快一點，音高不變（WSOLA：把波形切成短短的小段，挑接得起來的位置重疊相加）。12/25 葉縈用
# 沒有加速的地方每個取樣點都和原本一樣，不會有接縫
#
#   .venv-tts/Scripts/python.exe -X utf8 art/voice_tempo.py ying line-I_s16 1.15    # 寫 line-I_s16-fast/，之後照常用 voice_line_pick.py 檢查、voice_export.py 匯出
#   .venv-tts/Scripts/python.exe -X utf8 art/voice_tempo.py    # 自我檢查
import json
import shutil
import sys
from pathlib import Path

import numpy as np


def quicken(y, sr, spans, rate, ramp=0.04):
    """spans：[(開始, 結束)]（秒），裡面的速度是 rate 倍，頭尾各用 ramp 秒慢慢變快、變慢。回傳 (新的聲音, 舊的秒數換成新的秒數的函式)"""
    win = int(0.030 * sr) // 2 * 2
    hop = win // 2
    reach = int(0.008 * sr)  # 最低的女聲約 150 Hz，一個週期不到 7 毫秒，找這麼遠一定找得到接得起來的地方
    fade = np.hanning(win + 1)[:win].astype(np.float32)
    x = np.concatenate([np.zeros(win, np.float32), y.astype(np.float32), np.zeros(win * 2 + reach, np.float32)])
    knots = sorted({t for a, b in spans for t in (a - ramp, a + ramp, b - ramp, b + ramp)})
    speed = {t: 1.0 for t in knots}
    for a, b in spans:
        speed[a + ramp] = speed[b - ramp] = rate
    at = lambda t: float(np.interp(t, knots, [speed[k] for k in knots], 1.0, 1.0)) if knots else 1.0
    out = np.zeros(len(x) + win, np.float32)
    pos, want, k = 0, 0.0, 0
    old, new = [0.0], [0.0]
    while pos + win < len(x) - reach - hop:
        out[k * hop:k * hop + win] += fade * x[pos:pos + win]
        want += hop * at((pos - win + hop) / sr)
        flow = pos + hop  # 不加速的話就是接著往下
        if abs(flow - want) <= reach / 2 and at((pos - win + hop) / sr) == 1:  # 完全沒加速的段落：內插的兩端都是 1，算出來剛好是 1
            nxt, want = flow, float(flow)
        else:
            c = int(round(want))
            lo = max(0, c - reach)
            ref = x[flow:flow + win]
            seg = np.lib.stride_tricks.sliding_window_view(x[lo:c + reach + win], win)
            score = seg @ ref / (np.sqrt((seg ** 2).sum(1)) + 1e-6)
            nxt = lo + int(score.argmax())
        pos, k = nxt, k + 1
        old.append((pos - win) / sr)
        new.append((k * hop - win) / sr)
    y2 = out[win:k * hop]
    return y2, lambda t: float(np.interp(t, old, new))


MOST = 3       # 有英文的句子加快幾次來挑（加快之後重新辨識，萬一念糊了還有別次）
SHORT = 0.35   # 短到幾乎沒差的英文不動（秒）


def convert(cid, cfg, rate):
    """每句挑好的那次放進 <設定>-fast/：沒有英文的原封不動（檢查結果也帶過去），有英文的加快，要重新檢查。
    可以重跑：加快後和上次一模一樣的沿用上次的檢查結果，換了幾句就只要檢查那幾句"""
    from voice_line_pick import BREEZY, clean
    src, out = BREEZY / cid / cfg, BREEZY / cid / f'{cfg}-fast'
    pick, check, sent = (json.loads((src / f'{n}.json').read_text(encoding='utf-8')) for n in ('pick', 'check', 'sent'))
    old = json.loads((out / 'check.json').read_text(encoding='utf-8')) if (out / 'check.json').exists() else {}
    before = {k: (out / f'{k}.wav').read_bytes() for k in old if (out / f'{k}.wav').exists()}
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir()
    keep = {}
    for key, p in pick.items():
        spans = lambda t: [(a, a + secs) for _, secs, _, a in check[t].get('english', []) if secs > SHORT]
        takes = [p['take'], *(k for k in p['rank'] if k != p['take'] and clean(check[f'{key}_t{k}']))][:MOST]
        if not spans(f"{key}_t{p['take']}"):
            name = f"{key}_t{p['take']}"
            shutil.copy2(src / f'{name}.wav', out / f'{name}.wav')
            keep[name] = check[name]
            continue
        for k in takes:
            y, sr = sf.read(src / f'{key}_t{k}.wav', dtype='float32')
            z, _ = quicken(y, sr, spans(f'{key}_t{k}'), rate)
            wav = out / f'{key}_t{k}.wav'
            sf.write(wav, z, sr, subtype='PCM_16')
            if before.get(wav.stem) == wav.read_bytes():
                keep[wav.stem] = {**old[wav.stem], 'mtime': round(wav.stat().st_mtime, 1)}
        print(f"{key} 第 {'、'.join(map(str, takes))} 次，英文 {' '.join(f'{w}（每音節是中文的 {x} 倍）' for w, _, x, _ in check[f'{key}_t{takes[0]}']['english'])}")
    (out / 'check.json').write_text(json.dumps(keep, ensure_ascii=False, indent=1), encoding='utf-8')
    (out / 'sent.json').write_text(json.dumps({k: sent[k] for k in pick}, ensure_ascii=False, indent=1), encoding='utf-8')
    print(f"{len(pick)} 句 → {out}，要檢查的 {sum(w.stem not in keep for w in out.glob('*.wav'))} 個")


def test():
    """沒加速的地方要和原本完全一樣，加速的地方音高不變"""
    sr = 24000
    t = np.arange(sr * 3) / sr
    tone = (0.3 * np.sin(2 * np.pi * 210 * t) * (1 + 0.3 * np.sin(2 * np.pi * 3 * t))).astype(np.float32)
    z, move = quicken(tone, sr, [(1.0, 2.0)], 1.15)
    n = int(0.9 * sr)
    print('前段誤差', float(np.abs(z[:n] - tone[:n]).max()), '長度', len(tone) / sr, '→', round(len(z) / sr, 3), '應該約', round(3 - 1 + 1 / 1.15, 3))
    m = z[int(1.2 * sr):int(1.7 * sr)]
    f = np.fft.rfftfreq(len(m) * 8, 1 / sr)[np.abs(np.fft.rfft(m * np.hanning(len(m)), len(m) * 8)).argmax()]
    print('加速處音高', round(f, 1), 'Hz（原本 210）', '1.5 秒移到', round(move(1.5), 3))


if __name__ == '__main__':
    if len(sys.argv) > 1:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import soundfile as sf
        convert(sys.argv[1], sys.argv[2], float(sys.argv[3]))
    else:
        test()
