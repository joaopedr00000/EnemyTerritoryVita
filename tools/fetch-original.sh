#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
rev=40342a9e3690cb5b627a433d4d5cbf30e3c57698
if [[ ! -d upstream/.git ]]; then
  git clone --no-checkout https://github.com/id-Software/Enemy-Territory.git upstream
fi
git -C upstream fetch origin "$rev"
git -C upstream checkout --detach "$rev"
test "$(git -C upstream rev-parse HEAD)" = "$rev"
git -C upstream diff --exit-code
