// Supabase 專案的網址和公開金鑰。獨立一個檔：errorReport.ts 要比其他程式先載入，不能先載入整個 supabase-js。
// .github/workflows/keepalive.yml 也從這個檔案讀。
// publishable key 本來就是給前端用的公開金鑰；資料權限由資料庫的 Row Level Security 控管
export const SUPABASE_URL = 'https://gppcwxkhkzfogdfudebu.supabase.co'
export const SUPABASE_KEY = 'sb_publishable_Bni_NigVr36ZggiBvrcpHA_nRSuneoJ'
