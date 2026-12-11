#!/usr/bin/env bash
set -euo pipefail
repo="$(git rev-parse --show-toplevel)"
port=0b1f9fc601154c8f668c44b070823d8baeecbc85
target=fdb40f8706b4e5081bf721cdc5726b2791a6e1f9
old=cf0ea440074b548c695553ba854a92f363666722
dest="$1"
report="$2"
mkdir -p "$report"
report="$(realpath "$report")"
git fetch --no-tags https://github.com/etlegacy/etlegacy.git refs/tags/v2.86.2:refs/tags/vita-upstream-2862 refs/tags/v2.76:refs/tags/vita-upstream-276
test "$(git rev-parse 'refs/tags/vita-upstream-2862^{commit}')" = "$target"
test "$(git rev-parse 'refs/tags/vita-upstream-276^{commit}')" = "$old"
git worktree add --detach "$dest" "$target"
cd "$dest"
# Only console-specific sources and build definitions are carried as whole files.
git checkout "$port" -- src/psp2 Makefile src/cgame/Makefile src/game/Makefile src/ui/Makefile src/cgame/cgame.yml src/game/qagame.yml src/ui/ui.yml tools/verify-vita-memory.py tools/test-vita-cleanup.c
mkdir -p tools/vita2862
git show "$repo_bootstrap:tools/vita2862/adapt.py" > tools/vita2862/adapt.py
git show "$repo_bootstrap:tools/vita2862/README.md" > tools/vita2862/README.md
git show "$repo_bootstrap:tools/vita2862/build-version.py" > tools/vita2862/build-version.py
python3 tools/vita2862/adapt.py "$old" "$port" "$report"
# Record exactly which upstream files have been adapted; never resolve conflicts by choosing the old source wholesale.
git diff --stat "$target" > "$report/adapted-stat.txt"
git diff --check "$target" > "$report/whitespace-check.txt" || true
git add -A
git -c user.name='EnemyTerritoryVita port' -c user.email='vita-port@users.noreply.github.com' commit -m 'Import ET Legacy 2.86.2 upstream; initial PS Vita platform adaptation'
git rev-parse HEAD > "$report/modern-commit.txt"
git merge-base --is-ancestor "$target" HEAD
printf '%s\n' "$target" > "$report/upstream-commit.txt"
