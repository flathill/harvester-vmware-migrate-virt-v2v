# 試験環境の準備

[トップページ](../README.ja.md) > 試験環境の準備

[English](README.md) | 日本語

移行ツールを試すための環境を、最初から準備する手順です。移行元のサンプル VM 2台と移行サーバーは、スクリプトで自動作成します。

> [!IMPORTANT]
> 試験専用の環境として使用してください。本番環境の vCenter と Harvester では実行しないでください。

## 目次

- [1. 構成](#1-構成)
- [2. 手順](#2-手順)
- [3. 障害時の対応](#3-障害時の対応)
- [4. 環境の削除](#4-環境の削除)
- [5. ファイルの一覧](#5-ファイルの一覧)

## 1. 構成

![試験環境の構成](../docs/images/ja/test-environment.svg)

| 要素 | 用途 | 準備の方法 |
|---|---|---|
| vCenter、ESXi | 移行元 | 利用者が用意します。検証済みのバージョンは 8.0.3 です。 |
| `sample-linux` | 移行元の VM。Ubuntu 24.04、ディスク2台 | スクリプトで作成します。 |
| `sample-windows` | 移行元の VM。Windows Server 2022、ディスク1台 | スクリプトで作成します。 |
| `migration01` | 移行サーバー。Windows Server 2022 | スクリプトで作成します。 |
| Harvester v1.8.2 または v1.9.1 | 移行先 | 手順2で構築します。 |
| 作業用 PC | スクリプトの実行 | 利用者が用意します。Linux または WSL と、Python 3.12 以上が必要です。 |

必要なリソースの目安は、次のとおりです。

| 要素 | CPU | メモリ | ディスク |
|---|---|---|---|
| `sample-linux` | 2 vCPU | 1 GiB | 10 GiB と 5 GiB |
| `sample-windows` | 2 vCPU | 4 GiB | 40 GiB |
| `migration01` | 4 vCPU | 8 GiB | 60 GiB と 100 GiB |
| ESXi の空きリソースの合計 | 8 vCPU | 13 GiB | 60 GiB 以上 |
| Harvester | 8 コア | 32 GiB | 250 GiB 以上の SSD |

ディスクはシンプロビジョニングで作成するため、ESXi に必要な空き容量は、ディスクの合計より小さくなります。Harvester の値は、公式の試験用の最小要件です。

IP アドレスは、VM 3台と、Harvester のノードおよび VIP のために、最大5個を使用します。VM では DHCP も選択できます。通信の要件は、[手順書の「前提条件」](../docs/ja/guide.md#2-前提条件)を参照してください。

### 準備の順序

![準備の順序](../docs/images/ja/test-environment-steps.svg)

## 2. 手順

### 手順1　vCenter と ESXi

既存の試験用の環境がある場合は、そのまま使用できます。次の3点を用意してください。

- VM を作成できる vCenter のアカウント
- VM を接続するポートグループ。初期状態の `VM Network` も使用できます。
- データストアの空き容量

新規に構築する場合は、Broadcom の製品ドキュメントに従ってください。ライセンスは利用者が用意します。

### 手順2　Harvester

1. ISO を入手します。v1.8.2 は [GitHub のリリースページ](https://github.com/harvester/harvester/releases/tag/v1.8.2)、v1.9.1 は [SUSE のダウンロードページ](https://scc.suse.com/rancher-docs/rancherprime/latest/en/suse-virtualization/suse-virtualization-downloads.html)を参照してください。
2. サーバーを ISO から起動し、次の値を入力してインストールします。その他の項目は初期値を使用できます。

   | 項目 | 入力内容 |
   |---|---|
   | インストールモード | `Create a new Harvester cluster` を選択します。 |
   | ノードのパスワード | 任意の値を設定します。 |
   | ディスク | インストール先を選択します。ディスクが1台の場合は、データ用と共用します。 |
   | ホスト名 | 任意の値を設定します。 |
   | 管理用ネットワーク | NIC を選択し、Static で IP アドレスとゲートウェイを入力します。 |
   | DNS サーバー | コンテナイメージの取得に必要です。 |
   | VIP | Static で、ノードとは別の IP アドレスを入力します。 |
   | クラスタートークン | 任意の値を設定します。 |
   | NTP サーバー | 到達可能なサーバーを指定します。 |

3. 再起動後、`https://<VIP>` をブラウザーで開き、`admin` のパスワードを設定します。
4. UI の「Support」から kubeconfig をダウンロードします。
5. 作業用 PC で次のコマンドを実行し、名前空間 `migration-test` と VM ネットワーク `lan` を作成します。kubectl が必要です。`lan` は、管理用のクラスターネットワーク `mgmt` を、VLAN タグなしで使用します。

   ```bash
   kubectl --kubeconfig <kubeconfig のパス> apply -f harvester.yaml
   ```

> [!NOTE]
> - Harvester は、物理サーバーへのインストールが要件です。仮想マシン上での動作は開発元のサポート対象外で、性能と安定性は保証されません。
> - サーバーは UEFI で起動してください。v1.8.0 以降は、BIOS で新規にインストールできません。
> - 1台構成では、ボリュームの複製数が不足するため、`harvester-longhorn` のボリュームが `Degraded` と表示されます。移行は実行できます。ライブマイグレーションは使用できません。
> - 詳細は、公式の[要件](https://docs.harvesterhci.io/v1.9/install/requirements)、[インストール手順](https://docs.harvesterhci.io/v1.9/install/index)、[1台構成の制約](https://docs.harvesterhci.io/v1.9/advanced/singlenodeclusters)を参照してください。

### 手順3　ファイルと設定の準備

作業用 PC で実施します。

1. 必要なソフトウェアを導入します。

   ```bash
   cd test-environment
   python3 -m venv ~/testenv-venv && . ~/testenv-venv/bin/activate
   pip install -r requirements.txt
   ```

   [govc](https://github.com/vmware/govmomi/releases) をダウンロードし、PATH の通ったフォルダに配置します。`govc version` を実行し、バージョンが表示されることを確認してください。

2. OS のファイルをダウンロードします。

   | ファイル | サイズ | 入手先 | 配置先 |
   |---|---|---|---|
   | `ubuntu-24.04-server-cloudimg-amd64.ova` | 約 550 MB | [Ubuntu Cloud Images](https://cloud-images.ubuntu.com/releases/24.04/release/) | `test-environment` フォルダ |
   | Windows Server 2022 評価版の英語版の ISO | 約 5 GB | [Microsoft Evaluation Center](https://www.microsoft.com/en-us/evalcenter/download-windows-server-2022)。利用者の登録が必要です。 | データストアの `iso` フォルダ。vCenter の画面でアップロードします。 |

3. 設定ファイルを作成し、データストア、リソースプール、IP アドレスなどを環境に合わせて変更します。

   ```bash
   cp config.example.ja.yaml config.yaml
   ```

   `sample-windows` と `migration01` の `timeZone` には、同じタイムゾーンを指定してください。移行ツールは、移行サーバーの UTC との時差を基に、移行した Windows の時計を設定します。

   リソースプールのパスは、`govc find / -type p` で確認できます。実行前に、vCenter の接続先を環境変数 `GOVC_URL`、`GOVC_USERNAME`、`GOVC_PASSWORD` に設定してください。

> [!NOTE]
> Windows Server の評価版の期限は 180 日です。インストールから 10 日以内にインターネット経由でのライセンス認証が行われない場合、自動的にシャットダウンされます。ISO とプロダクトキーは、本リポジトリに含まれません。

### 手順4　VM の作成

次のコマンドを1つずつ実行します。ターミナルを分けると、同時に実行できます。vCenter のアドレス、アカウント、Windows に設定するパスワードは、画面で入力します。

```bash
python3 create_vm.py config.yaml sample-linux
python3 create_vm.py config.yaml sample-windows
python3 create_vm.py config.yaml migration01
```

`完了：<VM 名> は稼働中です` と表示されれば、作成は完了です。テスト環境での所要時間は、Linux が約5分、Windows が約11分です。

スクリプトは、次の処理を行います。

| 処理 | `sample-linux` | `sample-windows`、`migration01` |
|---|---|---|
| OS | OVA からデプロイします。 | ISO から無人でインストールします。 |
| VMware Tools | OVA に含まれています。 | 自動でインストールします。 |
| ネットワーク | 設定ファイルの値を設定します。 | 設定ファイルの値を設定します。 |
| 確認用のデータ | ルートディスクに 64 MiB、2台目のディスクに 256 MiB のファイルを作成します。 | C ドライブに 64 MiB のファイルを作成します。 |
| ゲスト OS の設定 | インターネットに接続できる場合は、ゲストエージェントを導入します。 | 高速スタートアップを無効にします。`migration01` では、D ドライブを作成し、リモートデスクトップを有効にします。 |

- 同名の VM がある場合は、何も変更せずに停止します。
- Windows のパスワードを含む応答ファイルは、データストアに一時的に配置し、インストールの完了後に削除します。

### 手順5　移行ツールの配置

1. [README の手順](../README.ja.md#使用方法)で `vm-migrate.zip` を作成します。
2. リモートデスクトップで、`migration01` に `Administrator` としてサインインします。
3. [手順書の「初期設定」](../docs/ja/guide.md#3-初期設定)に従い、zip と kubeconfig を配置して「setup.cmd」を実行します。次の値を入力してください。

   | 項目 | 値 |
   |---|---|
   | Language | `2`（Japanese） |
   | 移行先の名前空間 | `migration-test` |
   | StorageClass | `harvester-longhorn` |

4. `sample-windows` に固定 IP アドレスを設定した場合は、`bin\settings.yaml` の `windowsStaticIPs` に指定します。指定しない場合、移行後に IP アドレスが失われます。MAC アドレスは、vCenter の VM の設定で確認できます。

   ```yaml
   windowsStaticIPs:
     "00:50:56:00:00:01": {ip: 192.0.2.32, prefix: 24, gateway: 192.0.2.1, dns: [192.0.2.53]}
   ```

### 手順6　移行と確認

[手順書の「移行」](../docs/ja/guide.md#4-移行)に従い、`sample-linux` と `sample-windows` を1台ずつ移行します。移行先のネットワークには `migration-test/lan` を選択してください。

移行後、Harvester UI で移行先の VM のコンソールを開き、データが一致することを確認します。

| VM | 確認方法 | 正常な結果 |
|---|---|---|
| `sample-linux` | サインイン前の画面の表示を確認します。追加ディスクのマウントと、データの SHA-256 の検査結果が表示されます。 | `testenv data check: OK (2 files on 2 disks)` |
| `sample-windows` | サインインし、`C:\testenv\verify.cmd` を実行します。IP アドレス、時刻、デバイスの状態も表示されます。 | `data check: OK` |

UEFI の `sample-windows` では、「Video Controller」がエラー状態のデバイスとして表示されます。操作に影響はありません。詳細は[対応範囲と制約の6章](../docs/ja/limitations.md#6-引き継ぎ対象外項目と変更される項目)を参照してください。

> [!WARNING]
> 移行元と移行先の同じ VM を、同時に起動しないでください。IP アドレスと MAC アドレスが重複します。

## 3. 障害時の対応

| 表示・症状 | 対処 |
|---|---|
| `同名の VM が既にあります` | 以前に作成した VM が残っています。不要であれば、vCenter で削除してから再実行してください。 |
| `… 分以内に完了しませんでした：Windows のインストール` | vCenter のコンソールで画面を確認してください。ISO が、英語版の Windows Server 2022 評価版であることも確認してください。 |
| `… 分以内に完了しませんでした：OS の初期設定` | コンソールで起動の状態を確認してください。IP アドレスとゲートウェイの設定も確認してください。 |
| `OS の初期設定に失敗しました` | 続けて表示される理由を確認してください。追加ディスクに関する場合は、`dataDiskGiB` の設定とデータストアの空き容量を確認してください。 |
| `… を削除できませんでした` | 処理を中断した場合など、VM が ISO を使用中に表示されます。ISO にはパスワードが含まれます。VM を停止または削除した後、vCenter でデータストアから ISO を削除してください。 |
| `resourcePool` や `datastore` に関するエラー | `config.yaml` のパスを、`govc find` の結果と照合してください。 |

途中で失敗した VM は、自動では削除されません。原因を確認した後、vCenter で削除して再実行してください。

## 4. 環境の削除

1. 移行ツールの「完了後のクリーンアップ」で、一時ファイルを削除します。
2. Harvester UI で、移行先の VM をディスクとともに削除します。
3. vCenter で、`sample-linux`、`sample-windows`、`migration01` を停止して削除します。
4. 名前空間 `migration-test` に必要なリソースが残っていないことを確認し、次のコマンドで名前空間と VM ネットワークを削除します。名前空間内のリソースは、すべて削除されます。

   ```bash
   kubectl --kubeconfig <kubeconfig のパス> delete -f harvester.yaml
   ```

## 5. ファイルの一覧

| ファイル | 内容 |
|---|---|
| [`create_vm.py`](create_vm.py) | VM の作成 |
| [`config.example.ja.yaml`](config.example.ja.yaml) | 設定ファイルのひな型 |
| [`linux-setup.sh`](linux-setup.sh) | Ubuntu の初期設定。初回の起動時に VM 内で実行 |
| [`autounattend.xml`](autounattend.xml)、[`windows-setup.ps1`](windows-setup.ps1) | Windows の無人インストールと初期設定。VM 内で実行 |
| [`harvester.yaml`](harvester.yaml) | 移行先の名前空間と VM ネットワーク |

---

前の文書：[対応範囲と制約](../docs/ja/limitations.md) | 次の文書：[手順書](../docs/ja/guide.md) | [文書の一覧](../README.ja.md#ドキュメント) | [このページの先頭へ](#試験環境の準備)
