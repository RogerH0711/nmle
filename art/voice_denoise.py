# 參考聲音去掉固定的背景嘶聲（12/25 Roger：沈靜澄「講話的時候會有一種雜訊在背後干擾的感覺」）
#
# 模型會連參考聲音的底噪一起學：參考聲音有嘶聲，念出來的每一句都有。所以只要處理參考聲音，不用處理每一句台詞。
# 做法：從停頓處估每個頻率的底噪，和底噪差不多大的部分壓低 32 dB；比底噪大很多的人聲不動（大聲處每個頻段的變化都在 0.3 dB 以內）
#   .venv-tts/Scripts/python.exe -X utf8 art/voice_denoise.py <輸入 wav> <輸出 wav>
# 輸出的檔名慣例是原本的名字加 c（R_s1 → R_s1c），refs.json 也要加同樣的文字
import sys

import numpy as np
import scipy.signal as ss
import soundfile as sf


def denoise(y, sr, over=6.0, floor=-32):
    n, hop = 1024, 256
    _, _, z = ss.stft(y, sr, nperseg=n, noverlap=n - hop, padded=True)
    p = np.abs(z) ** 2
    e = 10 * np.log10(p.sum(0) + 1e-14)
    talk = np.percentile(e, 90)
    alive = e > talk - 75  # 完全沒有聲音的格子不算
    pause = alive & (e < max(talk - 38, np.percentile(e[alive], 4) + 4)) & (e < talk - 28)  # 停頓少的聲音取最安靜的那幾格
    if pause.sum() < 5:
        raise SystemExit('找不到停頓，估不出底噪')
    noise = np.median(p[:, pause], 1) / np.log(2)
    noise = np.convolve(np.pad(noise, 4, 'edge'), np.ones(9) / 9, 'valid')
    gain = np.maximum(1 - over * noise[:, None] / np.maximum(p, 1e-14), 0) ** 0.5
    gain = ss.convolve2d(gain, np.outer(np.ones(3) / 3, np.array([.25, .5, .25])), 'same', 'symm')  # 平滑，避免水聲
    gain = np.maximum(gain, 10 ** (floor / 20))
    _, x = ss.istft(z * gain, sr, nperseg=n, noverlap=n - hop)
    return x[:len(y)].astype(np.float32), 10 * np.log10(noise.sum()) - talk


if __name__ == '__main__':
    y, sr = sf.read(sys.argv[1], dtype='float32')
    x, level = denoise(y if y.ndim == 1 else y.mean(1), sr)
    sf.write(sys.argv[2], x, sr, subtype='PCM_16')
    print(f'底噪比說話小 {-level:.0f} dB，已去掉')
