#!/usr/bin/env bash
# 安裝端對端測試用的瀏覽器，在 web/ 底下執行：bash ../.github/install-browser.sh <chromium|webkit>
# 平常 15–30 秒，但下載偶爾會卡住不動（12/31、1/1 各一次，卡到整個工作逾時、測試沒跑）。
# 每次最多等 90 秒，不行就停掉重來，最多三次
set -u
limit="${INSTALL_LIMIT:-90}"
for i in 1 2 3; do
  timeout --kill-after=5 "$limit" npx playwright install --with-deps "$1" && exit 0
  echo "::warning::第 $i 次安裝 $1 沒有完成"
  # --with-deps 用 sudo 跑 apt，上面的 timeout 停不掉它；留著會鎖住下一次的 apt
  sudo pkill -x apt-get
  sudo dpkg --configure -a
done
exit 1
