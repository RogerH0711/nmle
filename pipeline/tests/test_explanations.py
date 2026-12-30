"""逐題讀過之後的詳解修正（explain/content_review.json）有沒有都在網站的詳解裡。不需要生成結果，CI 每次都跑。"""
import json

import pytest

import export_web as w

REVIEW = json.loads(w.REVIEW.read_text(encoding="utf-8"))


@pytest.mark.parametrize("exam_id", REVIEW)
def test_fixes_are_in_the_site_data(exam_id):
    """忘了重新匯出，或重新生成後沒有套用修正，這裡會不過。"""
    questions = json.loads((w.DEST / f"{exam_id}.json").read_text(encoding="utf-8"))["questions"]
    assert len(questions) == REVIEW[exam_id]["read"], "每一題都要讀過"
    for key, fixes in REVIEW[exam_id]["fixes"].items():
        text = questions[key]["text"]
        for i, f in enumerate(fixes):
            new = f["new"]
            for later in fixes[i + 1:]:  # 同一題後面的修正可能又改到這一句
                new = new.replace(later["old"], later["new"])
            assert w.polish(new).strip() in text, f"{exam_id} 第 {key} 題少了：{f['new']}"
            if f["old"] not in f["new"]:
                assert f["old"] not in text, f"{exam_id} 第 {key} 題還有：{f['old']}"


@pytest.mark.parametrize("exam_id", REVIEW)
def test_reviewed_text_is_polished(exam_id):
    questions = json.loads((w.DEST / f"{exam_id}.json").read_text(encoding="utf-8"))["questions"]
    for key, q in questions.items():
        assert w.polish(q["text"]) == q["text"], f"{exam_id} 第 {key} 題還有大陸用語或重複的英文"
        assert "terms" not in q, f"{exam_id} 第 {key} 題還有譯名提示，應該直接改進內文"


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


@pytest.mark.parametrize("text, expected", [
    ("線粒體的谷氨酸經脫氨基作用", "粒線體的麩胺酸經脫胺基作用"),
    ("異亮氨酸與賴氨酸", "異白胺酸與離胺酸"),
    ("異常染色體與常染色體顯性", "異常染色體與體染色體顯性"),
    ("組胺酸不是組胺", "組胺酸不是組織胺"),
    ("氨（ammonia）", "氨（ammonia）"),
    ("DNA（DNA）與 Avidin（avidin）", "DNA與 Avidin"),
    ("21-β hydroxylase（21-β hydroxylase）缺乏", "21-β hydroxylase缺乏"),
    ("DNA（deoxyribonucleic acid）", "DNA（deoxyribonucleic acid）"),
])
def test_polish(text, expected):
    assert w.polish(text) == expected
