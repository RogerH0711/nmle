-- 回報疑義和使用統計的裝置代碼分開
--
-- 兩張表原本用同一個裝置代碼。登入時回報過疑義的人，reports 有 user_id，對照 usage_daily 就知道是誰、
-- 每天寫幾題，和隱私權政策寫的「使用統計不會連到你的帳號」不一致。
-- 前端改成回報用另一個代碼（web/src/device.ts）；這裡把已經有的回報換成新的亂數。
-- reports.device_id 只用來限制一分鐘內的回報次數（prepare_report），換掉不影響其他功能。

update public.reports set device_id = gen_random_uuid();
