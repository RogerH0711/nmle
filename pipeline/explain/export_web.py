"""把生成的詳解連同比對、名詞檢查的結果匯出成網站用的 data/explanations/<考卷>.json。

用法：
    python pipeline/explain/export_web.py all
    python pipeline/explain/export_web.py 110020_1 --model qwen3.6:27b-fp8-vllm --check-label colab-qwen3.6-27b-fp8-vllm-think
    python pipeline/explain/export_web.py 105020_1 --model qwen3.5:35b-a3b --model-name Qwen3.5-35B-A3B   # 105–109 年
（不加考卷 id 的 all 用預設模型，只適合 110–115 年；105–109 年是另一個模型，要列出考卷 id）

分級（網站依此標示，做法見 docs/design.md「詳解與題目正確率」）：
- checked：和參考詳解比對沒有衝突，名詞檢查也沒有判定譯錯
- terms：比對沒有衝突，但有名詞被判定譯錯（附上建議的譯名；藥名和查不到出處的只附英文，網站顯示「以英文為準」）
- conflict：和參考詳解的結論衝突
- unchecked：沒有參考詳解可以比對，或比對失敗
生成被截斷的題目不匯出，網站上那題維持只有「問 AI」。
只匯出模型生成的文字和判定結果，不含學生詳解的任何內容。
"""
import argparse
import re
import sys

from common import ROOT, all_exam_ids, out_dir, read_json, write_json

DEST = ROOT / "data" / "explanations"
MODEL = "qwen3.6:27b-fp8-v2"
CHECK_LABEL = "vllm-27b-think"
MODEL_NAME = "Qwen3.6-27B"

# 「中文（English）」的括號；前面要是中文字，避免動到選項代號 (A)
EN_PAREN = re.compile(r"(?<=[一-鿿])\s*[（(]\s*([A-Za-z][A-Za-z0-9 ,.'\-]{2,70}?)\s*[)）]")


# 生成時寫壞的名詞，整份看過再加。藥名只留英文（docs/design.md「專有名詞以英文為準」）
FIXES = {
    "奧昔メタ唑啉（oxymetazoline）": "oxymetazoline ",  # 111100_2 #65，混了日文假名
    "苯並[ghi]䓛（Benzo[ghi]perylene, BghiP）": "Benzo[ghi]perylene（BghiP）",  # 105020_1 #90，䓛是 chrysene
}


def clean(text):
    """拿掉不是詳解的部分：模型偶爾把英文的思考過程一起寫進答案（正式的詳解在 </think> 後面），或在最後加一行字數檢查。

    要在 drop_repeated_english 之前做，不然思考過程出現過的英文名詞，正式的詳解裡就被當成重複拿掉了。
    """
    text = text.rsplit("</think>", 1)[-1]
    text = "\n".join(line for line in text.split("\n") if not re.match(r"\s*[（(]?\s*count\b", line, re.I))
    for wrong, right in FIXES.items():
        text = text.replace(wrong, right)
    return plain_math(text).strip()


BRACES = r"\{((?:[^{}]|\{[^{}]*\})*)\}"  # {…}，裡面可以再有一層：V_{max}


def plain_math(text):
    """$v = \\frac{V_{max} [S]}{K_m + [S]}$ → v = (V_{max} [S])/(K_m + [S])

    模型偶爾夾 LaTeX，網站不會排版，會直接露出來。上下標的記號留著，網站會顯示成上下標（web/src/scriptText.ts）。
    """
    def part(s):
        s = s.strip()
        return f"({s})" if " " in s else s

    def plain(m):
        s = re.sub(r"\\frac" + BRACES + BRACES, lambda f: f"{part(f[1])}/{part(f[2])}", m[1])
        return s.replace(r"\times", "×")

    return re.sub(r"\$([^$\n]{1,200})\$", plain, text)


def drop_repeated_english(text):
    """模型每次提到名詞都附英文，只留第一次出現的，其餘的括號拿掉。"""
    seen = set()

    def repl(m):
        key = m.group(1).lower()
        if key in seen:
            return ""
        seen.add(key)
        return m.group(0)

    return EN_PAREN.sub(repl, text)


def level_of(check, wrong_terms):
    verdict = (check or {}).get("verdict")
    if verdict == "fail":
        return "conflict"
    if verdict == "pass":
        return "terms" if wrong_terms else "checked"
    return "unchecked"


def export(exam_id, args):
    folder = out_dir(args.model, think=True)
    gen = read_json(folder / f"{exam_id}.json", None)
    if not gen:
        return None
    checks = read_json(folder / f"{exam_id}.check.{args.check_label}.json", {})
    terms = read_json(folder / f"{exam_id}.terms.json", {})
    questions, skipped = {}, 0
    for key, g in sorted(gen["questions"].items(), key=lambda x: int(x[0])):
        if g.get("done_reason") == "length" or not g.get("text"):
            skipped += 1
            continue
        # 沒有 correct 的是以英文為準（terms.py 的 review）。有 correct 但不在 known（國教院和題庫的譯名）裡的是模型自己想的，
        # 整筆不放：10/22 抽樣約 12% 比原文還差（毛地黃→地高辛、利福平→利福黴素，docs/design.md）
        wrong = {}
        for t in terms.get(key, {}).get("flagged", []):
            if t.get("judge") != "wrong" or ("correct" in t and t["correct"] not in t["known"]):
                continue
            # 名詞檢查是逐處標記，同一個名詞出現幾次就有幾筆；網站只需要列一次
            wrong.setdefault(t["en"].lower(), {k: t[k] for k in ("en", "correct") if k in t})
        wrong = list(wrong.values())
        item = {"text": drop_repeated_english(clean(g["text"])), "level": level_of(checks.get(key), wrong)}
        if wrong:
            item["terms"] = wrong
        questions[key] = item
    write_json(DEST / f"{exam_id}.json", {"model": args.model_name, "questions": questions})
    counts = {}
    for q in questions.values():
        counts[q["level"]] = counts.get(q["level"], 0) + 1
    return len(questions), skipped, counts


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("exams", nargs="+", help="考卷 id，或 all 代表全部")
    ap.add_argument("--model", default=MODEL)
    ap.add_argument("--check-label", default=CHECK_LABEL)
    ap.add_argument("--model-name", default=MODEL_NAME, help="網站上顯示的模型名稱")
    args = ap.parse_args()
    exams = all_exam_ids() if args.exams == ["all"] else args.exams
    DEST.mkdir(parents=True, exist_ok=True)
    for exam_id in exams:
        r = export(exam_id, args)
        if r is None:
            print(exam_id, "沒有生成結果，略過")
            continue
        n, skipped, counts = r
        print(exam_id, n, "題", counts, f"（略過截斷 {skipped} 題）" if skipped else "")


if __name__ == "__main__":
    main()
