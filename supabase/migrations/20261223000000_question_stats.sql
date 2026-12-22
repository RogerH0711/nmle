-- 全站各題正確率（改進清單第 29 項）：作答後顯示「全站 43% 的人第一次就答對」。
--
-- 設計：
-- - 只算每個人對每一題的「第一次作答」（資料庫收到的順序），重做錯題不會把正確率刷高。
-- - 作答寫入時由 trigger 累加，不用排程，讀的時候也不用掃作答紀錄。
-- - 只存每題的人數和答對人數，沒有 user id。至少 5 個人寫過的題目才讀得到（RLS），
--   人太少時看得出是誰答對答錯。沒登入也讀得到：這是彙總數字，題庫本來就公開。
-- - 匯入正解重新判分時（seed 最後的 update）跟著調整。刪除帳號不扣回：數字已經連不回是誰（privacy.html 有寫）。

create table public.question_stats (
  question_id text primary key,
  answered int not null default 0,  -- 寫過的人數
  correct int not null default 0    -- 第一次就答對的人數
);

alter table public.question_stats enable row level security;

create policy "至少 5 人寫過的題目，所有人都看得到"
  on public.question_stats for select to anon, authenticated
  using (answered >= 5);

-- 不開 insert / update / delete：只有下面的 trigger 能寫
revoke insert, update, delete, truncate on public.question_stats from anon, authenticated;

-- 找同一個人的同一題要用
create index answers_user_question on public.answers (user_id, question_id);

-- 「第一次作答」：同一個人同一題裡 (synced_at, answered_at, id) 最小的那筆。
-- 同一批上傳的 synced_at 一樣（資料庫的 now()），所以再比作答時間和 id。

-- 一批作答彙總成一次更新，而且照題號順序：每筆各自更新的話，兩個人同時上傳很多題、順序又相反時會 deadlock
create function public.count_question_stats()
returns trigger
language plpgsql
security definer  -- 一般角色不能寫 question_stats
set search_path = ''
as $$
begin
  insert into public.question_stats as s (question_id, answered, correct)
  select n.question_id, count(*), count(*) filter (where n.correct)
  from new_answers n
  where n.graded
    and not exists (
      select 1 from public.answers b
      where b.user_id = n.user_id
        and b.question_id = n.question_id
        and (b.synced_at, b.answered_at, b.id) < (n.synced_at, n.answered_at, n.id)
    )
  group by n.question_id
  order by n.question_id
  on conflict (question_id) do update
    set answered = s.answered + excluded.answered, correct = s.correct + excluded.correct;
  return null;
end;
$$;

create trigger count_question_stats
  after insert on public.answers
  referencing new table as new_answers
  for each statement execute function public.count_question_stats();

-- 重新判分：對錯改了，或原本沒有正解、現在判得出來。只有匯入正解的 seed 會更新作答，逐筆處理就好
create function public.recount_question_stat()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  if exists (
    select 1 from public.answers b
    where b.user_id = new.user_id
      and b.question_id = new.question_id
      and (b.synced_at, b.answered_at, b.id) < (new.synced_at, new.answered_at, new.id)
  ) then
    return null;
  end if;
  insert into public.question_stats as s (question_id, answered, correct)
  values (new.question_id, new.graded::int, (new.graded and new.correct)::int)
  on conflict (question_id) do update
    set answered = s.answered + new.graded::int - old.graded::int,
        correct = s.correct + (new.graded and new.correct)::int - (old.graded and old.correct)::int;
  return null;
end;
$$;

create trigger recount_question_stat
  after update of graded, correct on public.answers
  for each row when (old.graded is distinct from new.graded or old.correct is distinct from new.correct)
  execute function public.recount_question_stat();

-- 已經有的作答
insert into public.question_stats (question_id, answered, correct)
select question_id, count(*), count(*) filter (where correct)
from (
  select distinct on (user_id, question_id) question_id, graded, correct
  from public.answers
  order by user_id, question_id, synced_at, answered_at, id
) firsts
where graded
group by question_id;
