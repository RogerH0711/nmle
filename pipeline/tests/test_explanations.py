"""逐題讀過之後的修正（explain/content_review.json）、用語和藥名的統一，有沒有都在網站的詳解裡。

不需要生成結果，CI 每次都跑。
"""
import json
from functools import lru_cache

import pytest

import export_web as w

REVIEW = json.loads(w.REVIEW.read_text(encoding="utf-8"))
EXAMS = sorted(p.stem for p in w.DEST.glob("*.json"))


@lru_cache(maxsize=None)
def site(exam_id):
    return json.loads((w.DEST / f"{exam_id}.json").read_text(encoding="utf-8"))["questions"]


@lru_cache(maxsize=None)
def asked(exam_id):
    return w.questions_of(exam_id)


@pytest.mark.parametrize("exam_id", REVIEW)
def test_fixes_are_in_the_site_data(exam_id):
    """忘了重新匯出，或重新生成後沒有套用修正，這裡會不過。"""
    questions, read = site(exam_id), REVIEW[exam_id]["read"]
    if isinstance(read, int):
        assert len(questions) == read, "寫題數代表整份都讀過"
    else:
        assert read == sorted(set(read)) and {str(n) for n in read} <= questions.keys()
    for key, fixes in REVIEW[exam_id]["fixes"].items():
        text, question = questions[key]["text"], asked(exam_id)[key]
        assert "terms" not in questions[key], f"{exam_id} 第 {key} 題還有譯名提示，應該直接改進內文"
        for i, f in enumerate(fixes):
            new = f["new"]
            for later in fixes[i + 1:]:  # 同一題後面的修正可能又改到這一句
                new = new.replace(later["old"], later["new"])
            assert w.polish(new, question).strip() in text, f"{exam_id} 第 {key} 題少了：{f['new']}"
            if f["old"] not in new:
                assert f["old"] not in text, f"{exam_id} 第 {key} 題還有：{f['old']}"


@pytest.mark.parametrize("exam_id", EXAMS)
def test_site_text_is_polished(exam_id):
    """網站上的每一題都統一過用語、藥名只留英文：再整理一次不會變。"""
    for key, q in site(exam_id).items():
        assert w.polish(q["text"], asked(exam_id)[key]) == q["text"], f"{exam_id} 第 {key} 題沒有重新匯出"


def test_fix_reasons_are_written():
    for exam_id, review in REVIEW.items():
        for key, fixes in review["fixes"].items():
            for f in fixes:
                assert f["kind"] in ("error", "minor") and f["old"] and f["why"], f"{exam_id} 第 {key} 題：{f}"


def test_apply_fixes_stops_when_the_sentence_is_missing_or_ambiguous():
    fix = {"old": "左腎", "new": "右腎"}
    assert w.apply_fixes("左腎較低。", [fix], "x") == "右腎較低。"
    assert w.apply_fixes("左腎、左腎", [{**fix, "all": True}], "x") == "右腎、右腎"
    for text in ("沒有這一句", "左腎、左腎"):
        with pytest.raises(SystemExit):
            w.apply_fixes(text, [fix], "x")


def test_was_read():
    assert w.was_read({"read": 100}, "7")
    assert w.was_read({"read": [4, 7]}, "7") and not w.was_read({"read": [4, 7]}, "40")
    assert not w.was_read(None, "7")


@pytest.mark.parametrize("text, expected", [
    ("線粒體的谷氨酸經脫氨基作用", "粒線體的麩胺酸經脫胺基作用"),
    ("異亮氨酸與賴氨酸", "異白胺酸與離胺酸"),
    ("異常染色體與常染色體顯性", "異常染色體與體染色體顯性"),
    ("組胺酸不是組胺", "組胺酸不是組織胺"),
    ("氨（ammonia）", "氨（ammonia）"),
    ("DNA（DNA）與 Avidin（avidin）", "DNA與 Avidin"),
    ("21-β hydroxylase（21-β hydroxylase）缺乏", "21-β hydroxylase缺乏"),
    ("DNA（deoxyribonucleic acid）", "DNA（deoxyribonucleic acid）"),
    ("膠原蛋白細胞外基質、細胞質線粒體、肺炎雙鏈球菌", "膠原蛋白細胞外基質、細胞質粒線體、肺炎雙鏈球菌"),
    ("乙型或丙型肝炎，甲型流感", "B型或C型肝炎，甲型流感"),
    ("高鉀血症與低鈣血症", "高血鉀症與低血鈣症"),
    ("微絲蚴、囊尾蚴、囊蚴、尾蚴", "微絲蟲、囊尾幼蟲、囊幼、尾動幼蟲"),
    ("外周血與細胞外周圍", "周邊血與細胞外周圍"),
    ("細胞 的存活，T 細胞", "細胞的存活，T 細胞"),
])
def test_polish(text, expected):
    assert w.polish(text) == expected


@pytest.mark.parametrize("text, expected", [
    ("使用阿德福韋（Adefovir）治療。阿德福韋會", "使用 adefovir 治療。adefovir 會"),
    ("甲氨蝶呤（methotrexate, MTX）抑制", "methotrexate（MTX）抑制"),
    ("Modafinil（莫達非尼）屬於", "modafinil 屬於"),
    ("西妥昔單株抗體（cetuximab）", "cetuximab"),
    ("他汀類藥物（statins）與噻嗪類利尿劑（thiazide diuretics）", "statin 類藥物與 thiazide 類利尿劑"),
    ("chloroquine屬於抗瘧藥", "chloroquine 屬於抗瘧藥"),
    # 同一個中文對到兩種藥：以附的英文為準，沒附英文的用表裡先出現的
    ("唑吡坦（Zaleplon）半衰期短，唑吡坦", "zaleplon 半衰期短，zaleplon"),
    ("唑吡坦半衰期短", "zolpidem 半衰期短"),
    # 考題常用的中文名、意譯的類別不換
    ("萬古黴素（vancomycin）與雙胍類（biguanides）", "萬古黴素（vancomycin）與雙胍類（biguanides）"),
    # 不只一種意思的中文，有附英文才換
    ("毛地黃（digoxin）中毒", "digoxin 中毒"),
    ("毛地黃中毒", "毛地黃中毒"),
])
def test_drug_names(text, expected):
    assert w.polish(text) == expected


def test_drug_names_in_the_question_are_kept():
    text = "奎寧（quinine）與甲氟喹（mefloquine）"
    assert w.polish(text, "下列何者不是奎寧的副作用？").startswith("奎寧（quinine）與")
    assert w.polish(text).startswith("quinine 與")


def test_hints_only_for_names_still_in_the_text():
    def flag(zh, en, **more):
        return {"zh": zh, "en": en, "judge": "wrong", "known": [], **more}

    text = "使用 adefovir 治療路維小體（Lewy body）與去氧核糖核酸（DNA）"
    flagged = [
        flag("路維小體", "Lewy body", correct="路易氏體", known=["路易氏體"]),
        flag("路維小體", "Lewy body", correct="路易氏體", known=["路易氏體"]),  # 出現兩次只列一次
        flag("阿德福韋", "Adefovir"),  # 已經換成英文
        flag("去氧核糖核酸", "DNA", correct="去氧核醣核酸", known=["去氧核醣核酸"]),  # 糖、醣都對
        flag("嗜鋇小體", "Lewy body"),  # 逐題修正時改掉了
        flag("路維小體", "Lewy", correct="自己想的", known=[]),  # 建議的譯名查不到出處
    ]
    assert w.hints(flagged, text, "") == [{"en": "Lewy body", "correct": "路易氏體"}]
