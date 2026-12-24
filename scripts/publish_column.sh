#!/bin/bash
# 작업 브랜치에 커밋된 칼럼 파일 하나만 main 에 올린다. 사용: scripts/publish_column.sh posts/파일.md "커밋 메시지"
set -eu
cd "$(dirname "$0")/.."; F="$1"; MSG="$2"
python3 scripts/check_column.py "$F"
git diff --quiet HEAD -- "$F" || { echo "먼저 커밋하세요"; exit 1; }
B=$(git rev-parse HEAD); T=$(mktemp -d); trap 'git worktree remove --force "$T/w" 2>/dev/null || true' EXIT
git fetch -q origin main; git worktree add -q --detach "$T/w" origin/main
( cd "$T/w"; git checkout -q "$B" -- "$F"; git commit -qm "$MSG"; [ "$(git diff --name-only HEAD~1 | wc -l)" = 1 ]; git push -q origin HEAD:main; git rev-parse HEAD )
