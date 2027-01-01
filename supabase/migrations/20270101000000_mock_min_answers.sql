-- 模擬考寫不到 50 題就不列入排行榜。
-- 原本只擋「不到 10 分鐘就交卷」：點進去寫一題就離開，2 小時到了自動交卷，也會排進去（1/1 Roger 在榜上看到 0 題的紀錄）。
-- 和時間不合理的一樣：第一次不列入，這份考卷就沒有成績，不會改採第二次。分數、錯題複習照常。
-- 前端的 MIN_RANKED_ANSWERS（web/src/mock.ts）是同一個數字。

create or replace function public.prepare_mock_exam()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
  new.synced_at := now();
  new.ranked := new.started_at >= now() - interval '3 days 2 hours 1 minute'
                and new.submitted_at <= now() + interval '5 minutes'
                and new.submitted_at - new.started_at >= interval '10 minutes'
                -- 格式不對的由資料表的 check 擋下來
                and jsonb_typeof(new.picks) = 'object'
                and (select count(*) from jsonb_object_keys(
                       case when jsonb_typeof(new.picks) = 'object' then new.picks else '{}'::jsonb end)) >= 50;
  return new;
end;
$$;

-- 已經在榜上的也套用
update public.mock_exams
set ranked = false
where ranked and (select count(*) from jsonb_object_keys(picks)) < 50;
