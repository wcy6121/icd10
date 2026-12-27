#!/usr/bin/env bash
# 把原作者的更新合併到目前的 checkout，重新產生 index.html，跑測試，全過才提交（不推送）。
# 結束碼 0 並印 changed=true/false；原始碼衝突或測試失敗則非 0。
set -euo pipefail
UPSTREAM_URL="${UPSTREAM_URL:-https://github.com/xyzKIWI/icd10.git}"
UPSTREAM_REF="${UPSTREAM_REF:-main}"
BRANCH=sync-upstream
out() { echo "$1"; [ -z "${GITHUB_OUTPUT:-}" ] || echo "$1" >> "$GITHUB_OUTPUT"; }
stop() { echo "::error::$1"; exit 1; }

git fetch -q "$UPSTREAM_URL" "$UPSTREAM_REF"
UP=$(git rev-parse FETCH_HEAD)
if git merge-base --is-ancestor "$UP" HEAD; then echo "原作者沒有新的更新"; out changed=false; exit 0; fi

# GITHUB_TOKEN 不能推送改到 workflow 的 commit，先擋下並說明
if ! git diff --quiet "HEAD...$UP" -- .github/workflows; then
  stop "原作者改了 .github/workflows，需要手動同步一次"
fi

LOG=$(git log --no-merges --format='- %h %s' "HEAD..$UP")
git checkout -q -B "$BRANCH"
git merge --no-commit --no-ff "$UP" || true
[ -f "$(git rev-parse --git-path MERGE_HEAD)" ] || stop "git merge 沒有開始"
CONFLICTS=$(git diff --name-only --diff-filter=U | grep -vx index.html || true)
[ -z "$CONFLICTS" ] || stop "原始碼衝突，需要手動處理：$(echo $CONFLICTS)"

# index.html 是產生出來的檔案：取原作者的當資料來源，再由合併後的原始碼重做
git checkout "$UP" -- index.html
python3 src/restore_build.py --force
python3 src/build_html.py
cp dist/icd_ed.html index.html
grep -q 'rel="manifest"' index.html || stop "重新產生的 index.html 少了 PWA 設定"

T=$(mktemp -d); declare -A PID
python3 src/test_data.py      > "$T/data"   2>&1 & PID[data]=$!
node src/test_search.js       > "$T/search" 2>&1 & PID[search]=$!
node src/test_safety.js       > "$T/safety" 2>&1 & PID[safety]=$!
node --test src/test_ui.js    > "$T/ui"     2>&1 & PID[ui]=$!
FAILED=
for n in data search safety ui; do
  if wait "${PID[$n]}"; then echo "通過：$n"; else FAILED="$FAILED $n"; tail -40 "$T/$n"; fi
done
[ -z "$FAILED" ] || stop "測試沒過：$FAILED"

git add index.html
git commit -q -m "Merge upstream xyzKIWI/icd10 (${UP:0:7}); rebuild index.html"
[ -z "${LOG_FILE:-}" ] || echo "$LOG" > "$LOG_FILE"
out changed=true
out "upstream=${UP:0:7}"
