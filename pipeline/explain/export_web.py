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

content_review.json 是逐題讀過之後的修正，匯出時直接改進內文（格式見 README.md）。修正對不到原文就停下來，不寫檔案。
所有題目最後都統一用語（WORDS）、把藥名換成英文（drug_names.py）。
"""
import argparse
import re
import sys
from pathlib import Path

import drug_names
from common import ROOT, all_exam_ids, out_dir, read_json, write_json

DEST = ROOT / "data" / "explanations"
QUESTIONS = ROOT / "data" / "questions"
REVIEW = ROOT / "pipeline" / "explain" / "content_review.json"
MODEL = "qwen3.6:27b-fp8-v2"
CHECK_LABEL = "vllm-27b-think"
MODEL_NAME = "Qwen3.6-27B"

# 「中文（English）」的括號；前面要是中文字，避免動到選項代號 (A)
EN_PAREN = re.compile(r"(?<=[一-鿿])\s*[（(]\s*([A-Za-z][A-Za-z0-9 ,.'\-]{2,70}?)\s*[)）]")


# 生成時寫壞的名詞，整份看過再加。藥名只留英文（docs/design.md「專有名詞以英文為準」）
FIXES = {
    "奧昔メタ唑啉（oxymetazoline）": "oxymetazoline ",  # 111100_2 #65，混了日文假名
    "苯並[ghi]䓛（Benzo[ghi]perylene, BghiP）": "Benzo[ghi]perylene（BghiP）",  # 105020_1 #90，䓛是 chrysene
    "melarsporol": "melarsoprol",  # 109100_2 #4，拼錯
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


def apply_fixes(text, fixes, where):
    """套用逐題讀過之後的修正。old 要剛好出現一次；同一句全部要換的，在修正裡寫 "all": true。"""
    for f in fixes:
        n = text.count(f["old"])
        if n == 0 or (n > 1 and not f.get("all")):
            raise SystemExit(f"{where}：修正的原句在詳解裡出現 {n} 次，沒有寫檔案：{f['old']}")
        text = text.replace(f["old"], f["new"])
    return text.strip()


# 大陸用語換成考選部題目的說法，依序換。只放前後文都看過、不會換錯的；題目自己兩種都常用的（例如核糖體、腎小球）不換
WORDS = [(re.compile(a), b) for a, b in [
    ("酰", "醯"),
    ("對?乙醯氨基酚", "乙醯胺酚"),
    ("煙醯胺", "菸鹼醯胺"),
    ("[谷穀][氨胺]酸", "麩胺酸"),
    ("賴[氨胺]酸", "離胺酸"),
    ("亮[氨胺]酸", "白胺酸"),
    ("氨(?=酸|基|酶)|(?<=[脫轉])氨", "胺"),
    ("谷胱甘肽", "穀胱甘肽"),
    ("線粒體", "粒線體"),
    ("脫氧(?=核|皮質|[胸尿腺鳥胞]苷)", "去氧"),
    ("下丘腦", "下視丘"),
    ("白(?:細胞)?介素", "介白素"),
    ("(?<!蛋)白細胞", "白血球"),
    ("(?<![異正非])常染色體", "體染色體"),
    ("甲狀旁腺", "副甲狀腺"),
    ("甘油三酯", "三酸甘油酯"),
    ("催乳素", "泌乳素"),
    ("去甲腎上腺素", "正腎上腺素"),
    ("促甲狀腺激素", "甲狀腺刺激素"),
    ("(?:胰高血糖素|升糖素)樣(?=胜?肽)", "類升糖素"),
    ("胰高血糖素", "升糖素"),
    ("生長抑素", "體抑素"),
    ("血管緊張素", "血管收縮素"),
    ("組胺(?!酸)", "組織胺"),
    ("神經遞質", "神經傳導物質"),
    ("阿片", "鴉片"),
    ("細胞因子", "細胞激素"),
    ("成纖維細胞", "纖維母細胞"),
    ("自然殺傷細胞", "自然殺手細胞"),
    ("自身(?=免疫|抗體)", "自體"),
    ("系膜", "繫膜"),
    ("細胞器(?!官)", "胞器"),
    ("過氧化物酶體", "過氧化體"),
    ("翻譯", "轉譯"),
    ("多糖", "多醣"),
    ("糖原", "肝醣"),
    ("多克隆", "多株"),
    ("綜合症", "症候群"),
    ("患病率", "盛行率"),
    ("假(?=[陽陰]性)", "偽"),
    ("粥樣硬化", "粥狀硬化"),
    ("哮喘", "氣喘"),
    ("袢利尿[劑藥]", "亨利氏環利尿劑"),
    ("骶", "薦"),
    ("岡(?=[上下][肌窩])", "棘"),
    ("小腦幕", "小腦天幕"),
    ("螫合", "螯合"),
    ("霉菌", "黴菌"),
    ("柯薩奇", "克沙奇"),
    ("阿司匹林", "阿斯匹靈"),
    ("甲型(?=[或與和及、][乙丙丁戊]型肝炎)", "A型"),
    ("乙型(?=[或與和及、][丙丁戊]型肝炎)", "B型"),
    ("甲型(?=肝炎)", "A型"),
    ("乙型(?=肝炎)", "B型"),
    ("丙型(?=肝炎)", "C型"),
    ("丁型(?=肝炎)", "D型"),
    ("戊型(?=肝炎)", "E型"),
    ("([高低])([鉀鈉鈣脂])血症", r"\1血\2症"),
    ("雙鏈(?!球)", "雙股"),
    ("逆轉錄", "反轉錄"),
    ("(?<![物介])質粒(?![線子徑])", "質體"),
    ("亞基(?!因)", "次單元"),
    ("半胱天冬酶[^（\n]{0,3}（(caspase[^）]*)）", r"\1"),
    ("外周(?![圍邊])", "周邊"),
    ("毛細血管", "微血管"),
    ("胸導管", "胸管"),
    ("晶狀體", "水晶體"),
    ("信號", "訊號"),
    ("激動劑", "致效劑"),
    ("抗原呈遞", "抗原呈現"),
    ("呈遞給", "呈現給"),
    ("糖酵解", "糖解"),
    ("(?<=[單雙])糖(?!尿)", "醣"),
    ("透明質酸", "玻尿酸"),
    ("卵泡刺激素", "濾泡刺激素"),
    ("應激反應", "壓力反應"),
    ("相對危險度", "相對危險性"),
    ("靈敏度", "敏感度"),
    ("(?<![隔拒杜斷])絕經(?![由過])", "停經"),
    ("驚厥", "抽搐"),
    ("乳腺癌", "乳癌"),
    ("銀屑病", "乾癬"),
    ("暴發性(?=肝炎)", "猛爆性"),
    ("滅活(?=疫苗)", "不活化"),
    ("內啡肽", "腦內啡"),
    ("孕激素", "黃體素"),
    ("叔[胺銨]", "三級胺"),
    ("季銨", "四級銨"),
    ("(?:間隙|縫隙)連接", "間隙接合"),
    ("姐妹", "姊妹"),
    ("染色單體", "染色分體"),
    ("腮弓", "咽弓"),
    ("漏鬥", "漏斗"),
    ("肝豆狀核變性", "威爾森氏症"),
    ("麻風", "痲瘋"),
    ("沙眼", "砂眼"),
    ("衣原體", "披衣菌"),
    ("支原體", "黴漿菌"),
    ("弓形蟲", "弓漿蟲"),
    ("按蚊", "瘧蚊"),
    ("微絲蚴", "微絲蟲"),
    ("(?<=囊尾|六鉤|裂頭)蚴", "幼蟲"),
    ("囊蚴", "囊幼"),
    ("尾蚴", "尾動幼蟲"),
]]
# 「DNA（DNA）」「Avidin（avidin）」：括號裡和前面一樣
SAME_ENGLISH = re.compile(
    r"(?<![A-Za-z0-9])([A-Za-z0-9α-ω][A-Za-z0-9α-ω'\-]*(?: [A-Za-z0-9α-ω'\-]+)*)\s*[（(]\s*\1\s*[)）]", re.I)


# 拿掉重複的英文之後，中文和中文之間會多出空格
GAP = re.compile("(?<=[一-鿿]) +(?=[一-鿿])")


def unify(text):
    for pattern, word in WORDS:
        text = pattern.sub(word, text)
    return text


DRUGS = drug_names.load(unify)


def polish(text, question=""):
    """每一題最後都整理一次：統一用語、藥名只留英文、拿掉重複的英文和多出來的空格。

    question 是那一題的題目和選項：裡面用到的中文藥名不換。
    """
    text = DRUGS.convert(SAME_ENGLISH.sub(r"\1", unify(text)), question)
    return GAP.sub("", DRUGS.space(SAME_ENGLISH.sub(r"\1", text)))


def was_read(review, key):
    """content_review.json 的 read：整份讀過寫題數，只讀了一部分寫題號清單。"""
    read = (review or {}).get("read", [])
    return isinstance(read, int) or int(key) in read


def questions_of(exam_id):
    """題號 → 題目和選項的文字"""
    data = read_json(QUESTIONS / f"{exam_id}.json", {"questions": []})
    return {str(q["number"]): "\n".join([q["stem"], *q["options"]]) for q in data["questions"]}


def hints(flagged, text, question):
    """要在詳解下面提示的名詞：名詞檢查判定譯錯，而且那個中文名還留在內文裡。

    沒有 correct 的是以英文為準（terms.py 的 review）。有 correct 但不在 known（國教院和題庫的譯名）裡的是模型自己想的，
    整筆不放：10/22 抽樣約 12% 比原文還差（毛地黃→地高辛、利福平→利福黴素，docs/design.md）
    """
    wrong = {}
    for t in flagged:
        if t.get("judge") != "wrong" or ("correct" in t and t["correct"] not in t["known"]):
            continue
        if polish(t["zh"], question) != t["zh"] or t["zh"] not in text:
            continue  # 用語統一或換成英文藥名時改過了，或逐題修正時改掉了
        if t["zh"].replace("糖", "醣").endswith(tuple(k.replace("糖", "醣") for k in t["known"])):
            continue  # 去氧核糖核酸、去氧核醣核酸都對
        # 名詞檢查是逐處標記，同一個名詞出現幾次就有幾筆；網站只需要列一次
        wrong.setdefault(t["en"].lower(), {k: t[k] for k in ("en", "correct") if k in t})
    return list(wrong.values())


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
    review = read_json(REVIEW, {}).get(exam_id)
    asked = questions_of(exam_id)
    questions, skipped = {}, 0
    for key, g in sorted(gen["questions"].items(), key=lambda x: int(x[0])):
        if g.get("done_reason") == "length" or not g.get("text"):
            skipped += 1
            continue
        fixes = (review or {}).get("fixes", {}).get(key, [])
        text = drop_repeated_english(clean(g["text"]))
        text = polish(apply_fixes(text, fixes, f"{exam_id} 第 {key} 題"), asked.get(key, ""))
        # 讀過或修正過的題目，提示的譯名都看過、直接改進內文了，不用再提示
        seen = fixes or was_read(review, key)
        wrong = [] if seen else hints(terms.get(key, {}).get("flagged", []), text, asked.get(key, ""))
        item = {"text": text, "level": level_of(checks.get(key), wrong)}
        if wrong:
            item["terms"] = wrong
        questions[key] = item
    write_json(args.dest / f"{exam_id}.json", {"model": args.model_name, "questions": questions})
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
    ap.add_argument("--dest", type=Path, default=DEST, help="寫到別的資料夾，先和現在的比對再換")
    args = ap.parse_args()
    exams = all_exam_ids() if args.exams == ["all"] else args.exams
    args.dest.mkdir(parents=True, exist_ok=True)
    for exam_id in exams:
        r = export(exam_id, args)
        if r is None:
            print(exam_id, "沒有生成結果，略過")
            continue
        n, skipped, counts = r
        print(exam_id, n, "題", counts, f"（略過截斷 {skipped} 題）" if skipped else "")


if __name__ == "__main__":
    main()
