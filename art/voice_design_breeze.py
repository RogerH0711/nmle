# 用 Breeze TTS 2 的 Voice Design（只給文字描述、不給參考音檔）生成參考聲音
#
# 12/23 Roger 聽 Qwen3-TTS 生成的（voice_design.py）：沈靜澄「太像大陸腔，聲音太老」、夏以晴「有大舌頭，發音不標準，也不像台灣年輕人說話的口音」。
# Qwen 的底子是大陸口音，描述改不掉；Breeze 聽得懂 Taiwanese Mandarin（11/13 語氣指示加台灣腔時 Roger 說「太重了，鄉音很濃」），
# 所以描述寫「現在台北年輕人平常講話」，並註明不要太重。
#
# 在 WSL 執行：~/code/breeze-tts/.venv/bin/python art/voice_design_breeze.py jingcheng yiqing [--seeds 1-4] [--only G]
# 輸出和 voice_design.py 同一個地方（art/bakeoff/voice/<角色>/<描述>_s<seed>.wav），之後照樣用 voice_check.py、voice_ref_pick.py。
# 授權：Breeze 的輸出不能拿去改進其他語音模型；這裡只當它自己的參考音檔。
import argparse
import sys
from pathlib import Path

ART = Path(__file__).resolve().parent
REPO = Path.home() / 'code' / 'breeze-tts'
CKPT = Path.home() / 'code' / 'breeze-tts-2'
sys.path[:0] = [str(ART), str(REPO)]

from voice_design import OUT, VOICES, text_of  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('ids', nargs='+')
    ap.add_argument('--only', help='只用這幾段描述，例如 GH')
    ap.add_argument('--seeds', default='1-4')
    ap.add_argument('--cfg-scale', type=float, default=4.0)  # 官方範例
    args = ap.parse_args()
    first, last = map(int, args.seeds.split('-'))

    import numpy as np
    import soundfile as sf
    import torch
    from breeze_infer.runtime import load_runtime, set_all_seeds, update_generation_config_for_breeze
    from breeze_infer.templates import get_template, prepare_inputs, select_template_name
    from models.fast_streaming import FastBreezeStreamingRuntime, FastStreamingConfig

    tokenizer, model, audio_tokenizer = load_runtime(CKPT, device='cuda:0', attn_implementation='eager')
    update_generation_config_for_breeze(model)
    runtime = FastBreezeStreamingRuntime(model, audio_tokenizer, FastStreamingConfig(
        max_new_tokens=1500, max_seq_len=2048, fast_all=False, fast_text_encoder=False, fast_backbone_prefill=False,
        fast_backbone_decode=False, fast_depth_decoder=False, fast_codec=False, repetition_penalty=1.1), tokenizer=tokenizer)
    for cid in args.ids:
        for name, v in VOICES[cid].items():
            if not isinstance(v, dict) or 'breeze' not in v or (args.only and name not in args.only):
                continue
            for seed in range(first, last + 1):
                path = OUT / cid / f'{name}_s{seed}.wav'
                if path.exists():
                    continue
                set_all_seeds(seed)
                req = {'id': f'{cid}-{name}-{seed}', 'text': text_of(cid, name), 'speaker': 'S0', 'instruction': v['breeze']}
                inputs = prepare_inputs(tokenizer, audio_tokenizer, model, [req], get_template(select_template_name(req)),
                                        guidance_scale=args.cfg_scale, guidance_scale_ref=None, guidance_scale_ins=None)
                y = np.concatenate([c.audio for c in runtime.iter_audio_chunks(inputs, request_id=req['id'], seed=seed)])
                sf.write(path, y, runtime.sample_rate, subtype='PCM_16')
                print(f'{cid}/{path.stem} {len(y) / runtime.sample_rate:.1f} 秒  peak GPU {torch.cuda.max_memory_allocated() / 2**30:.2f} GiB', flush=True)


if __name__ == '__main__':
    main()
