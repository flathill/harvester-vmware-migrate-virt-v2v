#!/usr/bin/env python3
"""移行元の VM に、ゲスト OS の正常なシャットダウンを1回だけ要求する。

移行ツールとは別のファイル。allow-stop フォルダに配置されている場合だけ、移行ツールが呼び出す。
配布の初期状態ではoptional フォルダにあり、呼び出されない。停止の可否は、利用者が判断する。

使用方法（移行ツールが呼び出す）: python stop_source.py <VM名> <VMのUUID>
処理：対象の VM の一致、稼働状態、VMware Tools の稼働を確認し、govc vm.power -s を1回実行する
対象外：強制的な電源断、起動、設定変更、削除。停止の完了は、移行ツールが確認する
メッセージは英語で出力し、移行ツールが日本語に置き換える
終了コード: 0=要求した、1=要求していない（理由を表示）
"""
import json, os, subprocess, sys


def govc(*args):
    env = {**os.environ, "GOVC_PERSIST_SESSION": "false"}
    for k in ("GOVC_DEBUG", "GOVC_VERBOSE", "GOVC_TRACE"): env.pop(k, None)
    r = subprocess.run(["govc", *args], env=env, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace", timeout=300)
    if r.returncode: sys.exit(f"govc {args[0]} failed: {r.stderr.strip()[-300:]}")
    return r.stdout


def main(vm, uuid):
    if vm.startswith("-") or any(c in vm for c in "*?[]\\"): sys.exit("A wildcard cannot be used in the VM name")
    vms = json.loads(govc("vm.info", "-json", vm) or "{}").get("virtualMachines") or []
    if len(vms) != 1 or vms[0]["config"]["uuid"] != uuid: sys.exit("The specified VM could not be identified uniquely")
    if vms[0]["runtime"]["powerState"] != "poweredOn": sys.exit("The VM is not powered on")
    if (vms[0].get("guest") or {}).get("toolsRunningStatus") != "guestToolsRunning": sys.exit("VMware Tools is not running, so a normal shutdown cannot be requested")
    govc("vm.power", "-s", vm)


if __name__ == "__main__":
    if len(sys.argv) != 3: sys.exit(__doc__)
    main(*sys.argv[1:])
