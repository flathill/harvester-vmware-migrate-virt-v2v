# 出力ファイル

[トップページ](../../README.ja.md) > 出力ファイル

[English](../en/outputs.md) | 日本語

通常の運用で確認するファイルは、`list.xlsx` と、移行ごとのフォルダの直下にある3つのファイルです。

サンプルは[移行結果のサンプル](../../examples/README.ja.md)に掲載しています。サンプルは、vCenter と Harvester の API をモックに置き換えた環境で作成しました。VM 名とアドレスは架空の値です。処理時間と容量は、実際の移行とは異なり、ほぼ 0 です。

## 目次

- [1. フォルダ構成](#1-フォルダ構成)
- [2. 管理者が確認するファイル](#2-管理者が確認するファイル)
- [3. 障害の調査に使用するファイル](#3-障害の調査に使用するファイル)
- [4. 記録以外に作成されるファイルとリソース](#4-記録以外に作成されるファイルとリソース)
- [5. 取り扱い](#5-取り扱い)

## 1. フォルダ構成

移行を1回実行するごとに、VM のフォルダの中に1つのフォルダを作成します。直下の3つのファイルを、番号順に確認してください。`詳細` フォルダは障害の調査に使用します。

```
D:\vm-migrate\results\
├─ list.xlsx                                  すべての VM の移行状況。最初に確認
├─ Datacenter_Production_app-server01\        vCenter のフォルダ名と VM 名
│  └─ M0002_<開始日時>\                       管理番号と開始日時
│     ├─ 1_report_app-server01_M0002.xlsx     移行結果の報告書
│     ├─ 2_vm-manifest_app-server01.yaml      移行先に作成した VM の定義
│     ├─ 3_run.log                            失敗または要確認の場合に確認
│     └─ details\                             障害の調査用
└─ internal\                                  編集禁止。サンプルには含まない
```

![移行結果のフォルダの構成](../images/ja/output-folders.svg)

過去の移行の記録は、次の方法で検索できます。

| 手がかり | 検索方法 |
|---|---|
| VM 名、フォルダ名 | `results` フォルダの中のフォルダ名で検索します。異なるフォルダにある同名の VM は、別のフォルダに保存されます。 |
| 管理番号 | `M0001` から始まる、移行1回ごとの番号です。画面、Excel、フォルダ名で共通です。 |
| 日付、状態、移行先 | `list.xlsx` のフィルターを使用します。各行のリンクから、該当する記録を開けます。 |

途中で失敗した移行では、`1_` と `2_` のファイルが作成されない場合があります。その場合は `3_run.log` を確認してください。変換の工程で失敗した移行のログを、[サンプル](../../examples/ja/Datacenter_Production_db-server01/M0001_20260101-090000/3_run.log)に収録しています。

## 2. 管理者が確認するファイル

| ファイル | 内容 | サンプル |
|---|---|---|
| 一覧 | 管理番号、VM 名、状態、次の作業、移行元と移行先、各記録へのリンクを記載します。 | [list.xlsx](../../examples/ja/list.xlsx) |
| 移行結果報告書 | 入力値、ツールによる修正値、移行元との照合の結果、処理の実行主体を記載します。受入確認の記入欄があります。 | [1_report](../../examples/ja/Datacenter_Production_app-server01/M0002_20260101-090000/1_report_app-server01_M0002.xlsx) |
| VM マニフェスト | 移行先に作成した VM の定義です。PVC テンプレートを含みます。 | [2_vm-manifest](../../examples/ja/Datacenter_Production_app-server01/M0002_20260101-090000/2_vm-manifest_app-server01.yaml) |
| 実行ログ | 画面の表示と入力値を、時刻とともに記録します。クリーンアップの実行内容も追記します。 | [3_run.log](../../examples/ja/Datacenter_Production_app-server01/M0002_20260101-090000/3_run.log) |

### 移行結果報告書のシート

| シート | 内容 |
|---|---|
| 移行結果サマリ | 判定、手動入力値、ツールによる修正値を記載します。Windows の VM では、時計に設定した UTC との時差と、移行サーバーから取得した値か確認画面で入力した値かも記載します。 |
| パラメータ照合 | 移行元と移行先の設定を比較します。 |
| マニフェスト全項目 | 適用したすべての項目と、値の設定元を記載します。設定元は、手動入力、固定値、生成規則、引き継ぎ、自動付与などに分類します。 |
| 処理の実行主体 | 各工程を実行したコンポーネントを記載します。 |
| 処理時間 | 工程ごとの所要時間を記載します。 |
| vCenter 操作記録 | vCenter に対して実行したすべてのコマンドと時刻を記載します。 |
| 受入確認 | 管理者が確認の結果を記入します。 |

UUID、シリアル番号、マシンタイプ、ノードの条件は、クラスターが自動で付与します。移行元に対応する値がないため、「パラメータ照合」の一致の件数には含めません。

## 3. 障害の調査に使用するファイル

次のファイルは、`詳細` フォルダに格納します。

| ファイル | 内容 |
|---|---|
| [commands.log](../../examples/ja/Datacenter_Production_app-server01/M0002_20260101-090000/details/commands.log) | govc、kubectl、tar のすべてのコマンド、時刻、成否を記録します。 |
| [vcenter-operations.jsonl](../../examples/ja/Datacenter_Production_app-server01/M0002_20260101-090000/details/vcenter-operations.jsonl) | vCenter に対するコマンドだけを抽出した記録です。 |
| [export.log](../../examples/ja/Datacenter_Production_app-server01/M0002_20260101-090000/details/export.log) | OVF エクスポートの進捗を記録します。 |
| [tar.log](../../examples/ja/Datacenter_Production_app-server01/M0002_20260101-090000/details/tar.log) | OVA の作成時のメッセージを記録します。正常に終了した場合は空です。 |
| [conversion.log](../../examples/ja/Datacenter_Production_app-server01/M0002_20260101-090000/details/conversion.log) | virt-v2v のすべての出力を記録します。 |
| [result.json](../../examples/ja/Datacenter_Production_app-server01/M0002_20260101-090000/details/result.json) | 報告書の元になるデータです。 |
| [state.json](../../examples/ja/Datacenter_Production_app-server01/M0002_20260101-090000/details/state.json) | 工程の状態と、作成したリソースの UID を記録します。クリーンアップと一覧の作成に使用するため、編集しないでください。 |
| [manifests\1_pvc.yaml](../../examples/ja/Datacenter_Production_app-server01/M0002_20260101-090000/details/manifests/1_pvc.yaml) | クラスターに適用した PVC の定義です。 |
| [manifests\2_conversion-pod.yaml](../../examples/ja/Datacenter_Production_app-server01/M0002_20260101-090000/details/manifests/2_conversion-pod.yaml) | クラスターに適用した、virt-v2v を実行する一時的な Pod の定義です。Pod は変換後に自動で削除します。 |
| [manifests\input_VirtualMachineImport.yaml](../../examples/ja/Datacenter_Production_app-server01/M0002_20260101-090000/details/manifests/input_VirtualMachineImport.yaml) | vm-import-controller のコードに渡した入力値です。クラスターには適用しません。 |
| [manifests\definition_vm-import-controller.yaml](../../examples/ja/Datacenter_Production_app-server01/M0002_20260101-090000/details/manifests/definition_vm-import-controller.yaml) | vm-import-controller のコードが生成した VM の定義です。クラスターには適用しません。 |
| [manifests\definition_virt-v2v.yaml](../../examples/ja/Datacenter_Production_app-server01/M0002_20260101-090000/details/manifests/definition_virt-v2v.yaml) | virt-v2v が生成した VM の定義です。クラスターには適用しません。 |

## 4. 記録以外に作成されるファイルとリソース

サイズは、使用量 3.1 GiB の Linux を移行した場合の例です。

| 場所 | 種類 | サイズ | 「完了後のクリーンアップ」 |
|---|---|---|---|
| `D:\migration\work\<VM 名>\` | エクスポートした VMDK、OVF、MF | 1.4 GiB | 削除します。 |
| `D:\migration\<VM 名>.ova` | 変換の入力に使用する OVA | 1.4 GiB | 削除します。 |
| 移行先のクラスター | PVC、VM | PVC は移行元のディスクと同じ容量 | 削除しません。 |

- VMDK と OVA には、VM のディスクの全データが含まれます。動作確認が完了した後、「完了後のクリーンアップ」で削除してください。
- 移行結果のフォルダは、クリーンアップの後も残ります。

## 5. 取り扱い

- パスワードは記録しません。
- IP アドレス、VM 名、MAC アドレスを記録します。第三者へ提供する場合は、事前に内容を確認し、マスキングしてください。

---

前の文書：[手順書](guide.md) | 次の文書：[設計書](design.md) | [文書の一覧](../../README.ja.md#ドキュメント) | [このページの先頭へ](#出力ファイル)
