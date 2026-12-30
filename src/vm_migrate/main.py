#!/usr/bin/env python3
"""VMware の VM を、Harvester（SUSE Virtualization）へ1台ずつ移行する。

使用方法
  main.py                               メイン画面を開く（環境の状態、移行の状況、操作の選択）
  main.py /データセンター/vm/フォルダ/VM名   非対話モードで、1台を最後まで移行する（StorageClass とネットワークは、設定ファイルか引数で指定）
  main.py --setup                       設定ファイルを作る（最初に1回だけ）
  main.py --idle                        実行中の移行やクリーンアップがなければ 0、あれば 1 で終わる

移行元に対して行うのは、設定の参照と、停止中の VM のディスクの読み出し（エクスポート）だけ。停止・起動・設定変更・削除は行わない。
終了コード：0 完了、1 失敗・開始せず、2 引数または設定の誤り、3 移行先の VM は作成済みで、確認が必要"""
import argparse, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))          # 配布する Python（embeddable package）は、このフォルダをモジュールの検索対象に含めない
import common as C, config, console, flows, messages, screens
from common import ConfigError, Refuse, Stop
from job import active
from messages import name, t
from runner import Runner
from source import FORM

HERE = os.path.dirname(os.path.abspath(__file__))


def keep_console():
    """Windows のコンソールの簡易編集モードを無効にする（クリックによる処理の一時停止を防止）"""
    if os.name != "nt": return
    import ctypes
    k = ctypes.windll.kernel32; h = k.GetStdHandle(-10); m = ctypes.c_uint32()
    if k.GetConsoleMode(h, ctypes.byref(m)): k.SetConsoleMode(h, (m.value & ~0x40) | 0x80)


def main(argv=None, runner_class=Runner):
    p = argparse.ArgumentParser(description=t("Migrates a VMware VM to SUSE Virtualization (Harvester). An administrator shuts down the source VM"), formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("vm", nargs="?", help=t("Full path of the source VM ({form}). If omitted, the main menu opens", form=t(FORM))); p.add_argument("--config", default=os.path.join(HERE, "settings.yaml"), help=t("Settings file (default: settings.yaml in the same folder)"))
    p.add_argument("--setup", action="store_true", help=t("Create the settings file interactively")); p.add_argument("--target-name", help=t("Name of the destination VM (default: the source name converted to lowercase)"))
    p.add_argument("--storage-class", help=t("Destination StorageClass (default: the value in the settings file)")); p.add_argument("--network", action="append", default=[], metavar=t("PORTGROUP=NAMESPACE/NAME"), help=t("Destination network. Repeat for each port group"))
    p.add_argument("--nic-name", action="append", default=[], metavar=t("NAME"), help=t("Name of a destination NIC. Repeat in the order of the NICs (default: nic-0, nic-1, ...)")); p.add_argument("--idle", action="store_true", help=t("Check whether a migration is running"))
    a = p.parse_args(argv); messages.use(config.language(a.config))
    try:
        keep_console()
        if a.setup:
            if not C.interactive(): raise ConfigError(t("Run setup in an interactive terminal"))
            if os.path.exists(a.config): console.say(t("The settings file already exists: {config}\nTo create it again, rename this file and run setup again", config=a.config)); return 0
            config.setup(a.config, runner_class); return 0
        if a.idle and not os.path.exists(a.config): return 0
        if not os.path.exists(a.config): raise ConfigError(t("The settings file does not exist: {config}. Run setup first", config=a.config))
        cfg = config.load_config(a.config); os.makedirs(cfg["stateDir"], exist_ok=True)
        if a.idle:
            busy = list(active(cfg).values()); [print(t("Running: {name} {path} ({id})", name=name(x.get('op')), path=x.get('path'), id=x.get('id') or t("ID not issued yet"))) for x in busy]
            if busy: print(t("\nSetup was not started because a migration or cleanup is running. The running process is not affected.\nWhat to do next\n  - Open setup again after the running process finishes"))
            return 1 if busy else 0
        console.start(cfg)
        if a.vm:
            nets = dict(cfg["networks"])
            for x in a.network:
                k, _, v = x.rpartition("=")
                if not k or v.count("/") != 1: raise ConfigError(t("Specify --network in the format PORTGROUP=NAMESPACE/NAME"))
                nets[k] = v
            cfg.update(networks=nets, storageClass=a.storage_class or cfg["storageClass"], nicNames=a.nic_name); config.use_vcenter(cfg); console.begin()
            return flows.migrate(cfg, a.vm, a.target_name, runner_class(cfg, True))
        if not C.interactive(): raise ConfigError(t("Specify the source VM by its full path"))
        return screens.main(cfg, runner_class)
    except (KeyboardInterrupt, EOFError): print(t("\nExited"), file=sys.stderr); return 1
    except ConfigError as e: print(t("Invalid setting or argument: {error}", error=e), file=sys.stderr); return 2
    except Refuse as e: print(t("Cannot start: {error}", error=e), file=sys.stderr); return 1
    except Stop as e: print(t("Stopped: {error}", error=e), file=sys.stderr); return 1
    except OSError as e: print(t("Failed to read or write a file: {error}", error=e), file=sys.stderr); return 1


if __name__ == "__main__": sys.exit(main())
