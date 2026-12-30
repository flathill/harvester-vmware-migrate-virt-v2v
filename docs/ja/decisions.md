# 設計判断の記録

[トップページ](../../README.ja.md) > 設計判断の記録

[English](../en/decisions.md) | 日本語

本書は、移行した VM に付与するラベルとアノテーションについて、決定した内容と理由を説明します。

移行した VM は、Harvester UI で新規に作成した VM と同じ状態にします。不要なラベルとアノテーションは付与しません。

## 目次

- [1. 決定事項](#1-決定事項)
- [2. 移行した VM に付与される項目](#2-移行した-vm-に付与される項目)
- [3. PVC テンプレートを付与する理由](#3-pvc-テンプレートを付与する理由)
- [4. imported=true を付与しない理由](#4-importedtrue-を付与しない理由)
- [5. 独自のラベルを付与しない理由と代替方法](#5-独自のラベルを付与しない理由と代替方法)
- [6. イメージを誤って削除した場合の影響](#6-イメージを誤って削除した場合の影響)
- [7. 根拠](#7-根拠)

## 1. 決定事項

| 項目 | 決定 | 理由 |
|---|---|---|
| `harvesterhci.io/volumeClaimTemplates` | 付与します。 | Harvester UI で作成した VM に付与されるアノテーションです。ない場合は、ストレージ移行を実行できません。本書では PVC テンプレートと呼びます。 |
| `migration.harvesterhci.io/imported=true` | 付与しません。 | ゴールデンイメージの PVC を VM に直接接続するための許可です。本ツールはゴールデンイメージを作成しません。 |
| `run-id` などのツール独自のラベル | 付与しません。 | クリーンアップの対象の識別だけに使用するラベルで、移行後もクラスターに残ります。 |

ラベルとアノテーションは、いずれも Kubernetes のリソースに付与するキーと値の組です。ラベルは検索と選択に、アノテーションは補足情報の保持に使用します。

## 2. 移行した VM に付与される項目

| 対象 | 項目 | 付与するコンポーネント |
|---|---|---|
| VM のラベル | なし | — |
| VM のアノテーション | `harvesterhci.io/volumeClaimTemplates` | 移行ツール |
| VM のアノテーション | `harvesterhci.io/mac-address`、`harvesterhci.io/vmRunStrategy` | Harvester |
| VM のアノテーション | `kubevirt.io/latest-observed-api-version`、`kubevirt.io/storage-observed-api-version` | KubeVirt |
| Pod テンプレートのラベル | `harvesterhci.io/vmName` | 移行ツール |
| PVC | Kubernetes が付与するアノテーションだけ | Kubernetes |

`harvesterhci.io/vmName` は、vm-import-controller のコードが生成する値です。Harvester UI で作成した VM にも付与されます。

Harvester UI またはテンプレートで作成した VM には、作成元を示す `harvesterhci.io/creator` や、OS の種類を示す `harvesterhci.io/os` が付与される場合があります。これらは VM の動作に必要ではないため、本ツールは付与しません。

## 3. PVC テンプレートを付与する理由

![PVC テンプレート](../images/ja/claim-templates.svg)

PVC テンプレートは、VM が使用する PVC の名前、容量、StorageClass などを、VM のアノテーションに保持する情報です。Harvester UI で VM を作成すると、Harvester はこの情報を基に PVC を作成し、以降の機能でも参照します。

PVC テンプレートの有無により、次の違いが生じます。

| 場面 | PVC テンプレートあり | PVC テンプレートなし |
|---|---|---|
| 起動、通常の稼働 | 影響はありません。 | 影響はありません。 |
| ストレージ移行 | 実行できます。 | エラーになります。 |
| プロジェクトのリソースクォータの計算の一部 | PVC の容量を算入します。 | 0 として算入します。 |
| ディスクの追加と取り外し | PVC テンプレートも更新されます。 | 操作は可能ですが、PVC テンプレートは更新されません。 |
| VM のクローンの作成、テンプレートの作成 | 可能です。 | 可能です。 |
| VM を残して PVC だけを削除した場合 | 同名の空の PVC が自動で再作成されます。 | 再作成されません。 |

vm-import-controller は PVC テンプレートを付与しません。このため、ストレージ移行の可否が次のように異なります。

![ストレージ移行での、PVC テンプレートの有無による動作の違い](../images/ja/storage-migration.svg)

| VM の作成方法 | ストレージ移行 |
|---|---|
| Harvester UI で新規に作成した VM | 実行できます。 |
| 本ツールで移行した VM | 実行できます。 |
| vm-import-controller で移行した VM | `source volume … not found in volumeClaimTemplates annotation` のエラーで終了します。VM の稼働に影響はありません。 |

次の表は、本ツールで移行した VM で、ストレージ移行を実行した結果です。

| 確認項目 | 実行前 | 実行後 |
|---|---|---|
| VM が使用する PVC | `app-server01-disk0` | `app-server01-disk0-new` |
| StorageClass | `harvester-longhorn` | `longhorn` |
| PVC テンプレートの内容 | 移行前の PVC | 移行後の PVC |
| VM の状態 | 稼働中 | 稼働中。停止せずに別のノードへ移動 |

ストレージ移行が完了すると、Harvester が PVC テンプレートを移行後の PVC の内容に更新します。移行前の PVC は自動では削除されません。移行後の動作を確認した後、管理者が削除してください。

## 4. imported=true を付与しない理由

![imported=true の要否](../images/ja/imported.svg)

- Harvester は、ゴールデンイメージの PVC を VM に直接接続する操作を拒否します。ゴールデンイメージが書き換えられると、それを基にしたほかの VM に影響するためです。
- CDI は、ディスクイメージを PVC に取り込む KubeVirt のコンポーネントです。vm-import-controller は、CDI を使用する方式の場合、移行元のディスクをゴールデンイメージとして登録し、複製せずに VM へ直接接続します。この接続を許可する設定が `imported=true` です。
- 本ツールは、ゴールデンイメージを作成せず、VM 専用の PVC に直接書き込みます。拒否の対象にならないため、許可は必要ありません。
- 付与した場合、使用しない許可が VM に残ります。後からゴールデンイメージを誤って接続しても、Harvester が拒否しなくなります。

## 5. 独自のラベルを付与しない理由と代替方法

![クリーンアップの削除対象の識別](../images/ja/uid.svg)

クラスターに識別用のラベルを残さず、作成時の UID を移行サーバーに記録して識別します。同名の別のリソースは削除しません。UID が不明なリソースは削除せず、管理者に確認を求めます。

## 6. イメージを誤って削除した場合の影響

| VM の作成方法 | イメージの削除操作に対する動作 |
|---|---|
| Harvester UI で、backing image 方式のイメージから作成した VM | PVC が存在する間、Harvester が削除を拒否します。 |
| vm-import-controller で、CDI を使用する方式で移行した VM | 使用中かどうかが検査されず、VM が使用中の PVC も削除の対象になります。イメージを削除しないでください。 |
| 本ツールで移行した VM | イメージがないため、該当しません。 |

## 7. 根拠

3章の比較と6章の動作は、次のコードに基づきます。

| コード | ファイル | 内容 |
|---|---|---|
| Harvester v1.8.0 | `pkg/api/vm/` | ストレージ移行 |
| Harvester v1.8.0 | `pkg/webhook/resources/virtualmachine/validator.go` | ゴールデンイメージの検査 |
| Harvester v1.8.0 | `pkg/webhook/resources/persistentvolumeclaim/mutator.go` | PVC に対する処理 |
| Harvester v1.8.0 | `pkg/image/cdi/validate.go`、`pkg/image/backingimage/validate.go` | イメージの削除の検査 |
| vm-import-controller v1.9.1 | `pkg/controllers/migration/virtualmachine.go`、`pkg/source/helper.go` | VM の作成と定義の生成 |

ストレージ移行の動作は、実環境でも検証しています。結果は[テスト結果](test-report.md)を参照してください。

---

前の文書：[設計書](design.md) | 次の文書：[テスト結果](test-report.md) | [文書の一覧](../../README.ja.md#ドキュメント) | [このページの先頭へ](#設計判断の記録)
