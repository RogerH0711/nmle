"""把題庫正解匯出成 SQL，給 Supabase 的 question_keys 表（資料庫用它判斷作答對錯）。

用法：
    python pipeline/export_keys.py

輸出 supabase/seed/question_keys.<內容雜湊>.sql，由 Roger 執行 npm run db:push 匯入。
題庫有更新（新年度、更正答案、人工修正）就重跑一次再 push；重複執行是安全的。

檔名一定要跟著內容變：Supabase CLI 用路徑記錄 seed 跑過沒有，路徑一樣、內容不同時
只更新它記的雜湊，不會執行 SQL，也不會報錯（11/20 加 105–109 年時因此少匯入 1,800 題）。
最後會用新的正解重新判斷已經存在的作答紀錄。
"""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SEED_DIR = ROOT / "supabase" / "seed"


def main():
    rows = []
    for path in sorted((ROOT / "data" / "questions").glob("*.json")):
        for q in json.loads(path.read_text(encoding="utf-8"))["questions"]:
            # 沒出題的題目不會有人作答；但官方一律給分的仍要匯入，模擬考滿分才會是 100 分
            if not q["valid"] and not q["free_point"]:
                continue
            answers = "{" + ",".join(q["answers"]) + "}"
            rows.append(f"('{q['id']}', '{answers}', {'true' if q['free_point'] else 'false'})")

    sql = [
        "-- 由 pipeline/export_keys.py 產生，不要手動修改",
        f"-- {len(rows)} 題",
        "insert into public.question_keys (question_id, answers, free_point) values",
        ",\n".join(rows),
        "on conflict (question_id) do update set answers = excluded.answers, free_point = excluded.free_point;",
        "",
        "-- 用正解重新判斷所有作答紀錄（包含匯入正解之前就同步上來的）",
        "update public.answers a",
        "set correct = (k.free_point or a.picked = any (k.answers)), graded = true",
        "from public.question_keys k",
        "where k.question_id = a.question_id;",
        "",
    ]
    text = "\n".join(sql)
    out = SEED_DIR / f"question_keys.{hashlib.sha256(text.encode('utf-8')).hexdigest()[:8]}.sql"
    SEED_DIR.mkdir(parents=True, exist_ok=True)
    for old in SEED_DIR.glob("question_keys*.sql"):
        if old != out:
            old.unlink()
    out.write_text(text, encoding="utf-8", newline="\n")
    print(f"{len(rows)} 題 → {out.relative_to(ROOT)}（{out.stat().st_size // 1024} KB）")


if __name__ == "__main__":
    main()
