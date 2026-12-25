// 每個語音檔的內容雜湊（語音 id → 雜湊），build 時由 vite.config.ts 填入，用法同 bank.ts 的 __DATA_VERSIONS__。
// 語音有幾百個檔案，聲音又預設關著，所以獨立成一個檔案：播第一句語音時才載入（audio.ts），不用讓每個人開站時都下載。
declare const __VOICE_VERSIONS__: Record<string, string>
// 先指定給變數再匯出：直接 export default __VOICE_VERSIONS__ 的話，打包時會被當成型別拿掉，整個檔案變成空的
const versions = __VOICE_VERSIONS__
export default versions
