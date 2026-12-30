#!/bin/bash
# harvester-vmspec をビルドする（Linux 用だけ。Harvester 上の Pod で実行する）。使用方法：bash build.sh <出力先>
# 前提条件：Linux（WSL を含む）、Go（1.21 以上。GO に指定したバージョンは、Go が自動で取得する）、python3、インターネット接続
# Windows 用は対象外：vm-import-controller の依存モジュールが Windows に対応せず、コードの変更が必要になるため
set -euo pipefail
VER=v1.9.1; GO=go1.26.12          # 同じバージョンでビルドすると、同じハッシュ値になる（src/vm_migrate/versions.py の SHA256）
export GOTOOLCHAIN=$GO GOFLAGS=-mod=mod
HERE=$(cd "$(dirname "$0")" && pwd); OUT=$(realpath -m "$1"); W=$(mktemp -d); trap 'rm -r "$W"' EXIT
mkdir -p "$OUT"; cp "$HERE/main.go" "$W/"; cd "$W"
SRC=$(go mod download -json github.com/harvester/vm-import-controller@$VER | python3 -c 'import json,sys;print(json.load(sys.stdin)["Dir"])')
# 依存モジュールのバージョンは、vm-import-controller の go.mod に従う（モジュール名だけを変更し、vm-import-controller 自身を require に加える）
sed 's#^module .*#module harvester-vmspec#' "$SRC/go.mod" > go.mod; cat "$SRC/go.sum" > go.sum
go mod edit -require=github.com/harvester/vm-import-controller@$VER; go mod tidy
go mod verify            # 取得したコードが、go.sum のハッシュ値と一致し、改変されていないことを検証する
CGO_ENABLED=0 GOOS=linux GOARCH=amd64 go build -trimpath -ldflags="-s -w" -o "$OUT/harvester-vmspec" .
cd "$OUT"; ./harvester-vmspec --version; sha256sum harvester-vmspec
WANT=$(sed -n 's/^SHA256 = "\([0-9a-f]*\)".*/\1/p' "$HERE/../vm_migrate/versions.py")
if [ "$(sha256sum harvester-vmspec | cut -d' ' -f1)" = "$WANT" ]; then echo "OK  matches SHA256 in versions.py"; else echo "NG  does not match SHA256 in versions.py ($WANT)"; exit 1; fi
