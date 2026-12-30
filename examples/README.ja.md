# 移行結果のサンプル

[トップページ](../README.ja.md) > [出力ファイル](../docs/ja/outputs.md) > 移行結果のサンプル

[English](README.md) | 日本語

移行ツールが出力するファイルのサンプルです。VM 名とアドレスは架空の値です。各ファイルの説明は[出力ファイル](../docs/ja/outputs.md)を参照してください。

## すべての移行の一覧

| ファイル | 内容 |
|---|---|
| [list.xlsx](ja/list.xlsx) | すべての移行の状態と、各記録へのリンク |

## 完了した移行

| ファイル | 内容 |
|---|---|
| [1_report_app-server01_M0002.xlsx](ja/Datacenter_Production_app-server01/M0002_20260101-090000/1_report_app-server01_M0002.xlsx) | 移行結果報告書 |
| [2_vm-manifest_app-server01.yaml](ja/Datacenter_Production_app-server01/M0002_20260101-090000/2_vm-manifest_app-server01.yaml) | 作成した VM の定義 |
| [3_run.log](ja/Datacenter_Production_app-server01/M0002_20260101-090000/3_run.log) | 実行ログ |
| [details](ja/Datacenter_Production_app-server01/M0002_20260101-090000/details) | 障害調査用のファイル |

## 失敗した移行

virt-v2v 変換の工程で失敗した例です。移行結果報告書と VM マニフェストは作成されません。

| ファイル | 内容 |
|---|---|
| [3_run.log](ja/Datacenter_Production_db-server01/M0001_20260101-090000/3_run.log) | 実行ログ。失敗の理由と次の作業を含みます。 |
| [details/conversion.log](ja/Datacenter_Production_db-server01/M0001_20260101-090000/details/conversion.log) | virt-v2v の出力 |
| [details](ja/Datacenter_Production_db-server01/M0001_20260101-090000/details) | 障害調査用のファイル |

---

[出力ファイル](../docs/ja/outputs.md) | [文書の一覧](../README.ja.md#ドキュメント) | [このページの先頭へ](#移行結果のサンプル)
