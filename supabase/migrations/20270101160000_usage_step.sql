-- 使用統計多記「今天最遠走到哪一步」，才知道沒寫題目就走的人停在哪裡（1/1 Roger）。
-- 公開第一天打開網站的 87 台裝置有 55 台沒作答，原本只記題數，看不出是停在封面、說明還是地圖。
--
-- 設計：
-- - 只有一個數字，越大走得越遠，同一天只往前不往回（重送、亂序都沒關係）。不記按了什麼、看了哪一題：
--     1 封面、2 說明、3 選稱呼、4 地圖、5 劇情、6 題庫、7 看到題目
--   0 是打開了、還沒載入好（從題庫連結直接進來的人看不到封面）。有沒有作答看 answered。
--   和前端的 STEP（web/src/usageStep.ts）是同一組數字。
-- - null 是舊版前端送的：新參數有預設值，不帶也叫得動，也不會清掉已經記的。
-- - 參數不同就是另一個函式，所以先 drop 舊的再建。兩個同名的並存的話，舊版前端的呼叫會對不上是哪一個。

alter table public.usage_daily add column step smallint check (step between 0 and 7);

drop function public.ping_usage(uuid, int, boolean, boolean, text);

create function public.ping_usage(device uuid, answered int, character_mode boolean, signed_in boolean, build text, step int default null)
returns void
language plpgsql
security definer  -- 一般角色碰不到這張表，由函式代為寫入
set search_path = ''
as $$
declare
  today date := (now() at time zone 'Asia/Taipei')::date;
begin
  if device is null or answered is null or answered < 0 or answered > 5000 or step < 0 or step > 7 then
    raise exception '使用統計的資料不合法';
  end if;
  -- 今天第一次出現的裝置才用額度；超過就不記，也不報錯。
  -- 分成兩層 if：SQL 的 and 不保證先算左邊，寫在一起的話已經記過的裝置也可能被扣額度
  if not exists (select 1 from public.usage_daily u where u.device_id = device and u.day = today) then
    if not public.take_quota('usage_new_devices', 'day', 5000) then
      return;
    end if;
  end if;
  insert into public.usage_daily as u (device_id, day, answered, character_mode, signed_in, build, step)
  values (device, today, answered, coalesce(character_mode, false), coalesce(signed_in, false), left(build, 40), step)
  on conflict (device_id, day) do update
    set answered = greatest(u.answered, excluded.answered),
        character_mode = excluded.character_mode,
        signed_in = u.signed_in or excluded.signed_in,
        build = excluded.build,
        step = greatest(u.step, excluded.step),  -- greatest 會略過 null
        last_seen = now();
end;
$$;

-- drop 之後權限也沒了，要重新設定
revoke execute on function public.ping_usage(uuid, int, boolean, boolean, text, int) from public;
grant execute on function public.ping_usage(uuid, int, boolean, boolean, text, int) to anon, authenticated;
