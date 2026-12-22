-- 線上錯誤回報（改進清單第 7 項）：網站在使用者的瀏覽器出錯時記下來，不用等人來說。
--
-- 設計：
-- - 同一種錯誤、同一個網站版本、同一種瀏覽器只有一列，記有幾台裝置遇到。前端每台裝置每種錯誤、每個版本只送一次。
-- - 不記 user id，也不記裝置代碼：連不回是誰。瀏覽器只記「Safari 18 / iOS 18」這種粗略的名稱。
--   訊息裡的網址參數、Email、權杖、id 由前端先遮掉（web/src/errorRules.ts）。
-- - 只能透過 report_error() 寫入；沒有任何 policy，只有 Dashboard 看得到（查詢方式見 supabase/README.md）。
-- - 沒登入也能送，所以一定擋不住刻意灌假資料的人，只限制最多寫多少：每天 5,000 次、300 列新的錯誤，
--   一列最多約 2.5 KB。超過就不記，也不報錯。
-- - 超過 90 天沒再發生的，收到新的錯誤時一起刪掉。

create table public.client_errors (
  build text not null check (char_length(build) <= 40),          -- 網站版本（部署時的 commit）
  fingerprint text not null,                                     -- 種類、訊息、stack 前三行的 md5
  browser text not null check (char_length(browser) <= 60),
  kind text not null check (kind in ('render', 'error', 'promise', 'load', 'sync')),
  message text not null check (char_length(message) <= 300),
  stack text check (char_length(stack) <= 2000),
  page text check (char_length(page) <= 60),                     -- 第一次發生時的網址 # 後面（不含搜尋字）
  devices int not null default 1,
  first_seen timestamptz not null default now(),
  last_seen timestamptz not null default now(),
  primary key (build, fingerprint, browser)
);

alter table public.client_errors enable row level security;
-- 不開任何 policy：前端不能直接讀寫，只能呼叫下面的函式

create function public.report_error(kind text, message text, stack text, page text, browser text, build text)
returns void
language plpgsql
security definer  -- 一般角色碰不到這張表，由函式代為寫入
set search_path = ''
as $$
declare
  fp text;
begin
  if kind is null or kind not in ('render', 'error', 'promise', 'load', 'sync')
     or coalesce(message, '') = '' or coalesce(build, '') = '' then
    raise exception '錯誤回報的資料不合法';
  end if;
  if not public.take_quota('errors', 'day', 5000) then
    return;
  end if;
  message := left(message, 300);
  stack := left(stack, 2000);
  build := left(build, 40);
  browser := left(coalesce(browser, ''), 60);
  -- 只看 stack 前三行：同一個錯誤從不同地方觸發，後面幾層會不一樣
  fp := md5(concat_ws(E'\n', kind, message, array_to_string((string_to_array(stack, E'\n'))[1:3], E'\n')));

  update public.client_errors e
  set devices = e.devices + 1, last_seen = now()
  where e.build = report_error.build and e.fingerprint = fp and e.browser = report_error.browser;
  if found then
    return;
  end if;

  if not public.take_quota('errors_new', 'day', 300) then
    return;
  end if;
  delete from public.client_errors e where e.last_seen < now() - interval '90 days';
  insert into public.client_errors as e (build, fingerprint, browser, kind, message, stack, page)
  values (build, fp, browser, kind, message, stack, left(page, 60))
  on conflict on constraint client_errors_pkey do update  -- 兩台裝置同時送來第一筆
    set devices = e.devices + 1, last_seen = now();
end;
$$;

revoke execute on function public.report_error(text, text, text, text, text, text) from public;
grant execute on function public.report_error(text, text, text, text, text, text) to anon, authenticated;
