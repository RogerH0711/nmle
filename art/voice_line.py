# 整句一次念完，一次生成好幾個版本（12/24）。取代 voice_breeze2.py 的 seg（分段念再接起來）
#
# 12/24 Roger 聽五位的整理頁：「句跟句之間的連接有很大的落差，明顯感覺得出來中間不是同一句話一起錄音」。
# seg 把句號前後分開生成，量出來接縫兩邊的音高最多差 7.5 個半音、語速差 2.7 倍。這裡整句一次生成，停頓不夠長的
# 由 voice_line_pick.py 對齊文字後拉長（11/12 Roger：逗號、句號的停頓不夠，「……」念不好，當初才改成分段）。
#
# 在 WSL 裡執行（一次只能跑一個，顯示記憶體 8 GB）：
#   ~/code/breeze-tts/.venv/bin/python art/voice_line.py zhixun A_s3 --takes 8 --lines zhixun-start-006 zhixun-story-4-06
# 輸出：art/bakeoff/voice/breezy/<角色>/line-<參考聲音>[-後綴]/<語音 key>_t<k>.wav（模型的原始輸出）和 sent.json
#
# 速度：官方的整批生成（breeze_infer/api.py 的 _generate_batch_pcm）一次念同一句的好幾個版本；
# 文字編碼器只有開頭用一次，用完移出顯示卡，省下約 3 GB，不然 8 GB 會滿出去、慢好幾倍。
#
# 顯示記憶體：一般念法一批 32 個最高 6.4–6.5 GiB。加語氣指示（--instruct）要多算一份沒有指示的，等於兩倍的批次，所以自動減半：
# 12/25 沒減半時最長的那批到 7.41 GiB，加上桌面用的就超過 8 GB，開始借主記憶體，念了 465 秒（平常 65 秒）。超過 FULL 時後面也會自動減半
#
# 主記憶體：電腦同時要做別的事時，包一層上限跑（WSL 預設可以吃到 15.6 GB，讀模型檔的快取也算）：
#   systemd-run --user --scope -q -p MemoryMax=3G -p MemorySwapMax=0 nice -n 10 <上面的指令>
# 3 GB 和不設上限一樣快（程式自己 1.8 GiB，其餘是可以收回的模型檔快取），Windows 的可用記憶體大約少 4 GB
import argparse
import json
import re
import sys
import time
import zlib
from pathlib import Path

ART = Path(__file__).resolve().parent
REPO = Path.home() / 'code' / 'breeze-tts'
CKPT = Path.home() / 'code' / 'breeze-tts-2'
sys.path[:0] = [str(ART), str(REPO)]

from voice_breeze2 import ref_text, spoken  # noqa: E402
from voice_breezy import DATA, OUT, story_lines, voice_items  # noqa: E402

FPS = 12.5  # 每秒幾格
FULL = 7.1  # 一批最高用到幾 GiB 以上，後面的批次就減半


def limit(n):
    """n 個字最多念幾秒。平均大約 1.1＋0.22n 秒，念對的最長不到這裡（12/25 量過 2,809 次）；超過的是念過頭停不下來，提早收掉"""
    return 4 + 0.36 * n


def one_breath(text):
    """「……」「——」換成模型念得順的標點。原本要停多久由 voice_line_pick.py 照原文補"""
    text = re.sub(r'^(?:……)+', '', text)
    text = re.sub(r'(?<=[。！？，、])(?:……|——)+', '', text)   # 「好。……謝謝」→「好。謝謝」
    text = re.sub(r'(?:……|——)+(?=[。！？，、]|$)', '', text)  # 句尾的「……」：讓語氣自然落下
    text = re.sub(r'(?:……|——)+', '，', text)
    return text if re.search(r'[。！？～]$', text) else text + '。'


def ram():
    """這個程式用的主記憶體：自己的（收不回來）＋對應到檔案的（需要時系統會收回）"""
    kb = dict(re.findall(r'(RssAnon|RssFile):\s+(\d+)', Path('/proc/self/status').read_text()))
    return f"{int(kb['RssAnon']) / 2**20:.1f}＋{int(kb['RssFile']) / 2**20:.1f} GiB"


class Speaker:
    """載入模型；文字編碼器平常不放在顯示卡上"""

    def __init__(self):
        import torch
        from breeze_infer.runtime import load_runtime, update_generation_config_for_breeze
        self.torch = torch
        self.tokenizer, model, self.codec = load_runtime(CKPT, device='cpu', attn_implementation='eager')
        update_generation_config_for_breeze(model)
        gpu = torch.device('cuda:0')
        enc = model.text_encoder
        for name, m in model.named_children():
            if name not in ('text_encoder', 'embed_text_tokens'):  # embed_text_tokens 有文字編碼器時只會讀它的 dtype
                m.to(gpu)
        for name, p in list(model.named_parameters(recurse=False)) + list(model.named_buffers(recurse=False)):
            p.data = p.data.to(gpu)
        type(model).device = property(lambda _: gpu)
        encode = model._batched_text_encoder_forward
        # 留著剛載入的那份（直接對應到模型檔，記憶體不夠時系統可以收回），用完換回來，不從顯示卡搬一份 2.7 GB 的下來
        home = [(p, p.data) for p in [*enc.parameters(), *enc.buffers()]]

        def encode_then_leave(*a, **k):
            for p, data in home:
                p.data = data.to(gpu)
            try:
                return encode(*a, **k)
            finally:
                for p, data in home:
                    p.data = data
                torch.cuda.empty_cache()

        model._batched_text_encoder_forward = encode_then_leave
        self.codec.model.to(gpu)
        self.codec.device = gpu
        self.model = model
        self.depth = {}
        print(f'loaded, GPU {torch.cuda.memory_allocated() / 2**30:.2f} GiB，主記憶體 {ram()}', flush=True)

    def say(self, requests, seed, cfg=1.0, seconds=30.0):
        """一次念完整批（同一句的好幾個版本，或不同聲音、不同句子），回傳 [波形]（24 kHz）和有沒有被長度上限切斷。
        seconds 是最多念幾秒，可以每一個分開給；念過頭的先收掉，不用整批等它。模板要一樣（都有或都沒有語氣指示）；整批等最長的那個念完，長度差不多的放一起才快"""
        from breeze_infer.batch import BatchDepthDecoder, eager_batch_modules
        from breeze_infer.runtime import set_all_seeds
        from breeze_infer.templates import get_template, prepare_inputs, select_template_name
        from models.logits_process import GeneratedTokenRepetitionPenaltyLogitsProcessor
        from transformers import LogitsProcessorList, MaxLengthCriteria, StoppingCriteriaList
        torch, model = self.torch, self.model
        n = len(requests)
        frames = [int(s * FPS) for s in (seconds if isinstance(seconds, list) else [seconds] * n)]

        class EachLimit(MaxLengthCriteria):  # Breeze 只認得 MaxLengthCriteria，其他種類的停止條件會被丟掉
            def __init__(self):
                super().__init__(max_length=10**6)
                self.most, self.at = torch.tensor(frames, device='cuda:0'), 0

            def __call__(self, input_ids, scores, **_):
                self.at += 1
                return self.at >= self.most

        set_all_seeds(seed)
        inputs = prepare_inputs(self.tokenizer, self.codec, model, requests, get_template(select_template_name(requests[0])),
                                guidance_scale=cfg, guidance_scale_ref=None, guidance_scale_ins=None)
        with eager_batch_modules(model), torch.inference_mode():
            if 'graph' not in self.depth:
                self.depth['graph'] = BatchDepthDecoder(model, max_batch_size=64)
            graph = self.depth['graph']
            graph.prepare(n)

            # cfg 1 時官方是逐格呼叫 depth_decoder.generate()，很慢；改用同一張預先錄好的計算圖（兩份輸入一樣，等於沒有 cfg）
            def fast(input_ids, backbone_last_hidden_state, **_):
                return graph.generate_with_cfg(input_ids, backbone_last_hidden_state, backbone_last_hidden_state, 1.0)

            slow = model.depth_decoder.generate
            if cfg == 1.0:
                model.depth_decoder.generate = fast
            set_all_seeds(seed)  # 錄計算圖會用掉亂數
            try:
                with graph.bound(model):
                    audio = model.generate(**inputs, output_audio=True, audio_tokenizer=self.codec, max_new_tokens=max(frames),
                                           stopping_criteria=StoppingCriteriaList([EachLimit()]),
                                           logits_processor=LogitsProcessorList([GeneratedTokenRepetitionPenaltyLogitsProcessor(1.1)]))
            finally:
                model.depth_decoder.generate = slow
        out = [a.detach().float().cpu().numpy().reshape(-1) for a in audio]
        return out, [len(a) >= (f - 1) / FPS * 24000 for a, f in zip(out, frames)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('character')
    ap.add_argument('refs', help='參考聲音，用逗號分開可以一次給好幾個')
    ap.add_argument('--takes', type=int, default=8, help='每句念幾次（現在的寫法）')
    ap.add_argument('--batch', type=int, default=8, help='一次生成幾個版本')
    ap.add_argument('--lines', nargs='+', help='台詞 id；有 {gift} 的會展開成每種禮物一句')
    ap.add_argument('--keys', nargs='+', help='只念這幾個展開後的 key（例如 fei-correct-013.f）')
    ap.add_argument('--double', nargs='+', default=[], help='這幾個 key 念兩倍的次數（沒有一次全對、又沒有換念法時補念）')
    ap.add_argument('--all', action='store_true', help='全部台詞；要念禮物名稱的除外')
    ap.add_argument('--accent', type=int, choices=[0, 1, 2], help='加念一段量捲舌用的句子（voice_phone.py 的 CURL_BASE 第幾段）')
    ap.add_argument('--instruct', help='語氣指示（英文），cfg 1.5')
    ap.add_argument('--tag')
    args = ap.parse_args()
    cid = args.character

    import soundfile as sf
    from voice_phone import CURL_BASE
    lines = json.loads((DATA / f'{cid}.json').read_text(encoding='utf-8'))['lines'] + story_lines(cid)
    want = None if args.all else set((args.lines or []) + [k.split('.')[0] for k in args.keys or []])
    gift = {l['id'] for l in lines if '{gift}' in l['text']} if args.all else set()
    items = [(k, t) for k, t in voice_items(lines, want) if k.split('.')[0] not in gift and (not args.keys or k in args.keys)]
    if args.accent is not None:
        items.append((f'{cid}-accent{args.accent}', list(CURL_BASE)[args.accent]))
    jobs = []
    for ref in args.refs.split(','):
        out = OUT / cid / (f'line-{ref}' + (f'-{args.tag}' if args.tag else ''))
        out.mkdir(parents=True, exist_ok=True)
        path = out / 'sent.json'
        sent = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
        for key, text in items:
            say = one_breath(spoken(key, text, say=True, tags=True))
            old, since = sent.get(key), 1
            if old:  # 換過寫法（voice_say.py 的同音字）：舊的留著當候選，新寫法從下一號開始念 --takes 次
                since = old.get('since', 1) if old['text'] == say else 1 + max(
                    (int(p.stem.rsplit('_t', 1)[1]) for p in out.glob(f'{key}_t*.wav')), default=0)
            sent[key] = {'text': say, 'pieces': [say], 'raw': text, 'since': since}
            request = {'id': key, 'text': say, 'speaker': 'S0', 'ref_text': ref_text(cid, ref),
                       'ref_audio_path': str(ART / 'bakeoff' / 'voice' / cid / f'{ref}.wav')}
            if args.instruct:
                request['instruction'] = args.instruct
            jobs += [(len(re.sub(r'\W', '', say)), key, ref, k, out / f'{key}_t{k}.wav', request)
                     for k in range(since, since + args.takes * (2 if key in args.double else 1)) if not (out / f'{key}_t{k}.wav').exists()]
        path.write_text(json.dumps(sent, ensure_ascii=False, indent=1), encoding='utf-8')
    if not jobs:
        return print('都念過了')
    jobs.sort(key=lambda j: j[:4])  # 長度差不多的放同一批
    sp = Speaker()
    start = time.time()
    size, done = max(1, args.batch // 2) if args.instruct else args.batch, 0
    while done < len(jobs):
        part = jobs[done:done + size]
        t0 = time.time()
        sp.torch.cuda.reset_peak_memory_stats()
        # 種子照「哪一句的第幾次」給。用這一輪的第幾批的話，同一句單獨補念會念出一模一樣的（12/25 補的 8 次和前 8 次完全相同）
        seed = zlib.crc32(part[0][4].stem.encode()) % 2**31
        ys, cut = sp.say([j[5] for j in part], seed, 1.5 if args.instruct else 1.0, [limit(j[0]) for j in part])
        for j, y in zip(part, ys):
            sf.write(j[4], y, 24000, subtype='PCM_16')
        done += len(part)
        peak = sp.torch.cuda.max_memory_allocated() / 2**30
        left = (time.time() - start) / done * (len(jobs) - done)
        print(f'{done}/{len(jobs)} {part[0][1]}～{part[-1][1]}：{time.time() - t0:.1f} 秒念了 {sum(map(len, ys)) / 24000:.0f} 秒，'
              f'最高 {peak:.2f} GiB，主記憶體 {ram()}，還要 {left / 60:.1f} 分'
              + (f"，被切斷：{' '.join(j[4].stem for j, c in zip(part, cut) if c)}" if any(cut) else ''), flush=True)
        if peak > FULL and size > 4:
            size //= 2
            print(f'顯示記憶體快滿了，後面每批改成 {size} 個', flush=True)


if __name__ == '__main__':
    main()
