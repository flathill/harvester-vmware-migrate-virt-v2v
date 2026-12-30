# harvester-vmware-migrate-virt-v2v

[English](README.md) | 日本語

VMware vSphere の VM を、SUSE Virtualization（Harvester）へ1台ずつ移行する非公式のツールです。virt-v2v でディスクを変換し、vm-import-controller のコードで VM 定義を生成します。画面で VM と移行先を選択すると、エクスポート、ディスク変換、VM の作成、起動、照合を自動で実行し、結果を Excel に出力します。

`harvester-vmware-migrate-virt-v2v` は、このリポジトリの名前です。ツールの名前は `vm-migrate` で、配布用パッケージは `vm-migrate.zip`、起動用のファイルは `vm-migrate.cmd` です。

すべての文書は[ドキュメント](#ドキュメント)に掲載しています。各文書の先頭と末尾のリンクから、このページに戻れます。

> [!IMPORTANT]
> 本ツールは非公式であり、SUSE および Broadcom とは関係がありません。両社のサポートの対象外で、[ライセンス](LICENSE)に基づき無保証で提供します。
> 使用前に[対応範囲と制約](docs/ja/limitations.md)を確認し、検証用の VM で動作を確認してください。

> [!NOTE]
> 画面、Excel、ログの言語は、英語と日本語に対応しています。初期設定で選択します。初期値は英語です。ファイルとフォルダの名前は、どちらの言語でも英語です。

## 実行例

![メイン画面から移行の完了までの操作の流れ](docs/images/ja/demo.svg)

*メイン画面、入力、確認、完了の順に自動で切り替わります。表示内容はサンプルデータです。*

## システム構成

![システム構成とデータの流れ](docs/images/ja/overview.svg)

## 特長

- **移行元の VM を変更しません。** vCenter に対する処理は、設定の参照と、停止中のディスクのエクスポートに限定しています。VM の停止は管理者が行います。
- **移行先のディスクがイメージに依存しません。** [virt-v2v](https://github.com/libguestfs/virt-v2v) が、移行先の PVC へ直接書き込みます。
- **移行元の設定と照合します。** VM の作成前と作成後に、CPU、メモリ、MAC アドレスなどを移行元と比較します。作成前の照合で不一致を検出した場合は、VM を作成しません。
- **すべての操作を記録します。** 入力値、置換した値、実行したコマンドを、Excel とログに保存します。
- **障害時の対処を提示します。** 発生事象、現在の状態、次の作業を画面に表示します。

## 対応環境

| 項目 | 検証済みの環境 |
|---|---|
| 移行先 | Harvester v1.8.2、v1.9.1 |
| ストレージ | Longhorn |
| 移行元 | vCenter 8.0.3、ESXi 8.0.3 |
| ゲスト OS | Ubuntu、Windows Server 2022。ファームウェアは BIOS と UEFI |
| 移行サーバー | Windows Server 2022 |

移行先が上記以外のバージョンの場合、ツールは移行を開始しません。詳細は[対応範囲と制約](docs/ja/limitations.md)、検証内容は[テスト結果](docs/ja/test-report.md)を参照してください。

## 使用方法

試験用の環境がない場合は、[試験環境の準備](test-environment/README.ja.md)に従って、移行元のサンプル VM と移行サーバーを作成できます。

### 1. パッケージの作成

本リポジトリには、ソースコードだけを収録しています。移行サーバーに配置するパッケージは、利用者が作成します。この作業は初回だけ必要です。

インターネットに接続できる Linux または WSL で、次のコマンドを実行してください。Go 1.21 以上と Python 3.12 以上が必要です。

```bash
bash src/vmspec/build.sh dist
pip install -r requirements.txt
python3 tools/package.py dist/harvester-vmspec dist/windows
```

- `build.sh` は、vm-import-controller の関数を呼び出すプログラム `harvester-vmspec` をビルドします。`OK  matches SHA256 in versions.py` と表示されれば、開発元がビルドしたプログラムと同一です。
- `package.py` は、govc、kubectl、Python を公開元から取得してハッシュ値を検証し、`dist/windows/vm-migrate.zip` を作成します。

> [!WARNING]
> 作成した zip を第三者に提供する前に、[サードパーティソフトウェア](THIRD_PARTY_NOTICES.ja.md)を確認してください。

### 2. 移行サーバーへの配置

`vm-migrate.zip` を、Windows Server の D ドライブに展開します。Harvester の kubeconfig を同じフォルダに配置し、「setup.cmd」を実行してください。

Windows の VM を移行する場合は、移行サーバーに、移行対象の Windows と同じタイムゾーンを設定してください。ツールは、移行サーバーの UTC との時差を基に、移行した Windows の時計を設定します。時差は、確認画面で VM ごとに変更できます。その他の条件は、[手順書の前提条件](docs/ja/guide.md#2-前提条件)を参照してください。

### 3. 移行の実行

「vm-migrate.cmd」を起動し、VM と移行先を選択します。詳細は[手順書](docs/ja/guide.md)を参照してください。

## ドキュメント

![文書の構成と、読む順序](docs/images/ja/documents.svg)

| 文書 | 内容 |
|---|---|
| [概要とアーキテクチャ](docs/ja/overview.md) | システム構成、移行の工程、方式の選定理由 |
| [対応範囲と制約](docs/ja/limitations.md) | 検証済みの範囲、移行できない構成、vm-import-controller との違い |
| [試験環境の準備](test-environment/README.ja.md) | 試験環境の構成図、Harvester の準備、サンプル VM と移行サーバーの自動作成 |
| [手順書](docs/ja/guide.md) | 前提条件、初期設定、移行、クリーンアップ、障害時の対応 |
| [出力ファイル](docs/ja/outputs.md) | Excel、YAML、ログの説明とサンプル |
| [設計書](docs/ja/design.md) | モジュール構成、排他制御、状態管理、クリーンアップの仕様 |
| [設計判断の記録](docs/ja/decisions.md) | VM に付与するラベルとアノテーション、その理由 |
| [テスト結果](docs/ja/test-report.md) | 自動テストと実環境テストの項目と結果 |
| [変更履歴](CHANGELOG.ja.md) | バージョンごとの変更点 |

### サンプル

| サンプル | 内容 | 説明の掲載場所 |
|---|---|---|
| [移行ツールの設定ファイル](config.example.ja.yaml) | 通常は初期設定が自動で作成します。 | [手順書の「設定の変更」](docs/ja/guide.md#設定の変更) |
| [試験環境の設定ファイル](test-environment/config.example.ja.yaml) | 試験環境を作成するスクリプトの設定です。 | [試験環境の準備](test-environment/README.ja.md#2-手順) |
| [移行結果](examples/README.ja.md) | Excel、YAML、ログです。 | [出力ファイル](docs/ja/outputs.md) |

## ディレクトリ構成

```
src/vm_migrate/   移行ツール本体（Python）
src/vmspec/       vm-import-controller の関数を呼び出すプログラム（Go）
src/optional/     移行元に停止を要求するスクリプト。初期状態では無効
windows/          Windows 用の起動用バッチファイルと、サーバーの初期設定
tools/package.py  移行サーバーに配置するパッケージの作成
test-environment/ 試験環境を準備するスクリプトと手順書
tests/            自動テスト。実環境は不要
docs/ja/          日本語のドキュメント
docs/en/          英語のドキュメント
examples/         移行結果のサンプル。内容はサンプルデータ
```

## 貢献とライセンス

- 問い合わせ：[サポート](SUPPORT.ja.md)
- 変更の提案と開発への参加：[コントリビューションガイド](CONTRIBUTING.ja.md)、[行動規範](CODE_OF_CONDUCT.ja.md)
- 脆弱性の報告：[セキュリティ](SECURITY.ja.md)
- ライセンス：[Apache License 2.0](LICENSE)
- 使用するソフトウェアのライセンス：[サードパーティソフトウェア](THIRD_PARTY_NOTICES.ja.md)
