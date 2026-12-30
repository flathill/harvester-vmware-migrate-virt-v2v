# コントリビューションガイド

[トップページ](README.ja.md) > コントリビューションガイド

[English](CONTRIBUTING.md) | 日本語

## 設計方針

変更を提案する場合は、事前に Issue を作成してください。変更は、次の方針に従ってください。

- **移行元を変更しません。** vCenter に対して実行できる操作は、参照系の `vm.info`、`find`、`object.collect`、`datastore.ls` と、`export.ovf` だけです。この制限は `src/vm_migrate/runner.py` で実装しています。
- **各機能の動作は1通りとします。** 前回の状態によって動作を変えません。条件を満たさない場合は、処理を行わずに、理由と次の作業を提示します。
- **削除対象を限定します。** 削除するのは、その移行で作成し、UID が一致するリソースだけです。削除前に一覧を表示し、`yes` の入力を求めます。
- **移行した VM は、Harvester UI で新規に作成した VM と同じ状態にします。** 独自のラベルは付与しません。
- **機能は必要最小限とします。**

## テスト

テストは、vCenter とクラスターをモックに置き換えて実行します。実環境は必要ありません。

```
pip install -r requirements.txt
python -X utf8 tests/test_vm_migrate.py
pip install -r test-environment/requirements.txt
python -X utf8 tests/test_test_environment.py
```

移行ツールのテストは 101 件、試験環境のスクリプトのテストは 6 件です。Windows では、Linux 専用の 5 件をスキップします。

テストは、初期状態では日本語のメッセージで実行します。英語のメッセージで実行する場合は、環境変数 `TEST_LANGUAGE` に `en` を設定してください。両方の言語で実行してください。英語の出力に日本語が残らないことを確認する 1 件は、英語の場合だけ実行します。

画面または出力形式を変更した場合は、次の手順でドキュメントの画面とサンプルを再生成してください。

1. `python -X utf8 tests/make_examples.py <出力先の新規フォルダ>` を実行します。
2. 生成された `images` フォルダの `ja` と `en` を `docs/images` へ、生成された `examples` フォルダの `ja` と `en` を `examples` へコピーします。
3. `python -X utf8 docs/figures.py` を実行します。図の文字を変更した場合は、`docs/figures_en.py` の対訳も更新してください。

## ツールのメッセージ

- コードには、`t("… {name}", name=value)` の形式で英語の文を記載してください。1つの文を分割しないでください。
- 日本語訳は `src/vm_migrate/ja.json` に追加してください。試験環境のスクリプトは `test-environment/ja.json`、`windows/setup.ps1` はスクリプト内の表を使用します。
- 訳の不足、使用していない訳、埋め込む値の不一致は、自動テストで検出します。
- 訳を付けずに変更を提案することもできます。その場合は、プルリクエストに記載してください。

## ドキュメントの言語

ドキュメントは、英語版と日本語版を用意しています。変更する場合は、両方を更新してください。片方の言語だけで変更を提案することもできます。その場合は、プルリクエストに記載してください。

- `docs/en` と `docs/ja` には、同じ名前のファイルを配置します。
- その他のドキュメントは、英語版を `README.md`、日本語版を `README.ja.md` の形式の名前とします。
- 各ドキュメントからは、同じ言語のドキュメントへリンクします。

## ほかの Harvester のバージョンへの対応

[設計書の「対応バージョン」](docs/ja/design.md#対応バージョン)を参照してください。

## Issue とプルリクエスト

- 実際の IP アドレス、ホスト名、VM 名、ユーザー名、kubeconfig、パスワードを記載しないでください。例を示す場合は、`example.com` と `192.0.2.0/24` を使用してください。
- 日本語と英語のどちらでも受け付けます。
- 参加者は、[行動規範](CODE_OF_CONDUCT.ja.md)に従ってください。
- 提供された変更には、本リポジトリと同じ Apache License 2.0 を適用します。

## リリース手順

この手順は、メンテナーが実施します。

1. `src/vm_migrate/common.py` のバージョンと、`CHANGELOG.md`、`CHANGELOG.ja.md` を更新します。
2. Linux と Windows で、自動テストに合格することを確認します。
3. 移行の処理を変更した場合は、実環境で検証し、[テスト結果](docs/ja/test-report.md)を更新します。
4. `v0.10.0` の形式のタグを作成し、変更履歴の内容を GitHub Releases に掲載します。

`vm-migrate.zip` と `harvester-vmspec` は、Releases に添付しないでください。理由は、[サードパーティソフトウェア](THIRD_PARTY_NOTICES.ja.md)に記載しています。

---

[文書の一覧](README.ja.md#ドキュメント) | [このページの先頭へ](#コントリビューションガイド)
