# サードパーティソフトウェア

[トップページ](README.ja.md) > サードパーティソフトウェア

[English](THIRD_PARTY_NOTICES.md) | 日本語

本リポジトリには、移行ツールのソースコードとドキュメントだけを収録しています。次の表のソフトウェアは収録していません。パッケージの作成時または移行の実行時に、各公開元から取得します。

| ソフトウェア | 用途 | ライセンス | 取得のタイミング |
|---|---|---|---|
| [govc](https://github.com/vmware/govmomi) v0.56.2 | vCenter の参照と、OVF のエクスポート | Apache-2.0 | `tools/package.py` の実行時 |
| [kubectl](https://github.com/kubernetes/kubernetes) v1.37.2 | Harvester の操作 | Apache-2.0 | `tools/package.py` の実行時 |
| [Python](https://www.python.org/) 3.13 embeddable package | 移行ツールの実行 | PSF-2.0 | `tools/package.py` の実行時 |
| [PyYAML](https://github.com/yaml/pyyaml) | YAML の読み書き | MIT | `pip install -r requirements.txt` の実行時 |
| [openpyxl](https://foss.heptapod.net/openpyxl/openpyxl) | Excel の読み書き | MIT | `pip install -r requirements.txt` の実行時 |
| [et_xmlfile](https://foss.heptapod.net/openpyxl/et_xmlfile) | openpyxl が使用する XML の書き込み | MIT。一部は PSF | `pip install -r requirements.txt` の実行時 |
| [pycdlib](https://github.com/clalancette/pycdlib) | 試験環境の準備で使用する ISO の作成 | LGPL-2.1 | `pip install -r test-environment/requirements.txt` の実行時 |
| [virt-v2v](https://github.com/libguestfs/virt-v2v) 2.7.1 | ディスクの変換 | GPL-2.0 以降 | 移行の実行時に、Harvester のノードが quay.io から取得 |
| [forklift](https://github.com/kubev2v/forklift) のコンテナイメージ | virt-v2v の実行環境 | Apache-2.0 | 移行の実行時に、Harvester のノードが quay.io から取得 |
| [vm-import-controller](https://github.com/harvester/vm-import-controller) v1.9.1 | VM 定義の生成 | 明記なし | `src/vmspec/build.sh` の実行時 |

試験環境の準備で使用する Ubuntu のイメージと Windows Server の ISO も収録していません。利用者が公開元から取得し、各ライセンス条項に従って使用してください。

## vm-import-controller のライセンスについて

2026-12-29 時点で、vm-import-controller のリポジトリには LICENSE ファイルがありません。自動生成されたファイルのヘッダーには Apache License 2.0 の表示がありますが、その他のコードには表示がありません。

このため、本リポジトリには次の2点を収録していません。

- vm-import-controller のコード
- 同コードを組み込んだ実行ファイル `harvester-vmspec`

`harvester-vmspec` は、利用者が各自でビルドしてください。ビルドした `harvester-vmspec` と、それを含む `vm-migrate.zip` を第三者に提供する前に、vm-import-controller の利用条件を開発元に確認してください。

## 商標

VMware、vCenter、ESXi は、Broadcom Inc. またはその関連会社の商標または登録商標です。SUSE、Harvester、Longhorn、Windows、Kubernetes、Linux などは、それぞれの権利者の商標または登録商標です。本プロジェクトは、これらの権利者と提携しておらず、承認や支援も受けていません。

---

[文書の一覧](README.ja.md#ドキュメント) | [このページの先頭へ](#サードパーティソフトウェア)
