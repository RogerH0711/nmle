-- 使用統計多記「有沒有開聲音、聽了幾句配音」（1/2 Roger：配音花了很多時間，想知道有沒有人聽）。
--
-- 設計：
-- - sound：今天在這台裝置有沒有開著聲音。預設是靜音，角色模式選稱呼時會問要不要開，所以 true 是自己開的（之前開過、瀏覽器記得也算）。
-- - voices：今天聽了幾句配音。念了一半以上才算，一路快按過去的不算；只記句數，不記是哪一句。同一天只增不減，和作答題數一樣。
-- - 網頁測不到手機音量和 iPhone 的靜音模式，所以有算到不代表真的聽到了。
-- - null 是舊版前端送的，做法和 step 一樣（20270101160000_usage_step.sql）：新參數有預設值，不帶也叫得動，也不會清掉已經記的；
--   參數不同就是另一個函式，所以先 drop 舊的再建，才不會兩個同名的並存。

alter table public.usage_daily
  add column sound boolean,
  add column voices int check (voices between 0 and 5000);

drop function public.ping_usage(uuid, int, boolean, boolean, text, int);

create function public.ping_usage(
  device uuid, answered int, character_mode boolean, signed_in boolean, build text,
  step int default null, sound boolean default null, voices int default null
)
returns void
language plpgsql
security definer  -- 一般角色碰不到這張表，由函式代為寫入
set search_path = ''
as $$
declare
  today date := (now() at time zone 'Asia/Taipei')::date;
begin
  if device is null or answered is null or answered < 0 or answered > 5000 or step < 0 or step > 7 or voices < 0 or voices > 5000 then
    raise exception '使用統計的資料不合法';
  end if;
  -- 今天第一次出現的裝置才用額度；超過就不記，也不報錯。
  -- 分成兩層 if：SQL 的 and 不保證先算左邊，寫在一起的話已經記過的裝置也可能被扣額度
  if not exists (select 1 from public.usage_daily u where u.device_id = device and u.day = today) then
    if not public.take_quota('usage_new_devices', 'day', 5000) then
      return;
    end if;
  end if;
  insert into public.usage_daily as u (device_id, day, answered, character_mode, signed_in, build, step, sound, voices)
  values (device, today, answered, coalesce(character_mode, false), coalesce(signed_in, false), left(build, 40), step, sound, voices)
  on conflict (device_id, day) do update
    set answered = greatest(u.answered, excluded.answered),
        character_mode = excluded.character_mode,
        signed_in = u.signed_in or excluded.signed_in,
        build = excluded.build,
        step = greatest(u.step, excluded.step),  -- greatest 會略過 null
        sound = coalesce(u.sound or excluded.sound, u.sound, excluded.sound),  -- false or null 是 null，要留住原本的 false
        voices = greatest(u.voices, excluded.voices),
        last_seen = now();
end;
$$;

-- drop 之後權限也沒了，要重新設定
revoke execute on function public.ping_usage(uuid, int, boolean, boolean, text, int, boolean, int) from public;
grant execute on function public.ping_usage(uuid, int, boolean, boolean, text, int, boolean, int) to anon, authenticated;
