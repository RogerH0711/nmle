#!/usr/bin/env bash
# 配音量產（Breeze TTS 2）：照顏緋定案的設定（seg 分段、短句併到下一段、各段音量對齊、語氣標記、換念法），
# 每輪每句多念 6 次、辨識，還不完美（念錯率不是 0 或多停）的下一輪再念，最多 ROUNDS 輪。最後只產生試聽頁，不匯出（Roger 說定案才匯出）。
#
# 在 Windows 的 Git Bash 執行：bash art/voice_rounds2.sh zhixun A_s3
# 已經念過、辨識過的不重做，中斷後重跑同一行會接著做。一次約 37 秒，112 句第一輪約 7 小時。
# 用獨立程序跑，關掉 VS Code 才不會停：
#   powershell: Start-Process 'C:\Program Files\Git\bin\bash.exe' -ArgumentList '-l','C:/Users/USER/NMLE/art/voice_rounds2.sh','zhixun','A_s3' -WindowStyle Hidden
# 要停：建立 art/bakeoff/voice/STOP 檔，念完手上這一輪就停；要馬上停，在 WSL 關掉 voice_breeze2.py
set -uo pipefail
cd "$(dirname "$0")/.."
cid=$1 ref=$2 tag=v3 ROUNDS=${ROUNDS:-3} PER=6
cfg="breeze2-seg-$ref-$tag" out=art/bakeoff/voice
log="$out/rounds-$cid.log"
rm -f "$out/STOP" "$out/rounds-$cid.done"
for ((r = 1; r <= ROUNDS; r++)); do
  if ((r == 1)); then
    lines=(--all --no-gift)
  else
    todo=$(art/ace-step/.venv/Scripts/python.exe -X utf8 art/voice_export.py "$cid" "$cfg" --todo | tr -d '\r')
    [[ -z $todo ]] && break
    lines=(--no-gift --lines $todo)
  fi
  echo "$(date +%T) == 第 $r 輪：${lines[*]}" >> "$log"
  MSYS_NO_PATHCONV=1 wsl.exe -e bash -lc "cd /mnt/c/Users/USER/NMLE && ~/code/breeze-tts/.venv/bin/python art/voice_breeze2.py $cid $ref --mode seg --tag $tag --merge-short --tags --say --takes $((PER * r)) ${lines[*]} 2>&1 | grep --line-buffered -E '[0-9]+/[0-9]+ |Error|Traceback'" >> "$log"
  .venv-tts/Scripts/python.exe -X utf8 art/voice_check.py breezy "$cid" > "$out/breezy/check.log" 2>&1
  [[ -f $out/STOP ]] && { echo "$(date +%T) 收到 STOP" >> "$log"; break; }
done
art/ace-step/.venv/Scripts/python.exe -X utf8 art/voice_export.py "$cid" "$cfg" --page >> "$log" 2>&1
echo "$(date +%T) 完成" >> "$log"
touch "$out/rounds-$cid.done"
