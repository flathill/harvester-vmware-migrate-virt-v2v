"""ドキュメントの図（docs/images/ja/*.svg と docs/images/en/*.svg）を生成する。使用方法: python docs/figures.py
図の文字は日本語で記述し、英語版では figures_en.py の対訳に置き換える。screen-*.svg は、tests/make_examples.py で生成する"""
import html, os, re, sys
sys.dont_write_bytecode = True
from figures_en import EN
TOOL, VMW, HV, V2V, HUMAN, GRAY, WHITE, BAD = "#fff2cc", "#e6e6e6", "#ddebf7", "#e2efda", "#fbe5d6", "#f5f5f5", "#ffffff", "#fbe3e0"
LEGEND = [("移行ツール", TOOL), ("VMware（移行元）", VMW), ("Harvester（移行先）", HV), ("virt-v2v", V2V), ("管理者", HUMAN)]


LANG = "ja"


def tr(s):
    """英語版では、対訳に置き換える。対訳がない日本語はエラーとする"""
    if LANG == "ja" or not re.search(r"[^\x00-\x7f…—]", s): return s
    m = re.fullmatch(r"(\d+)分(?:(\d+)秒)?", s)
    return (f"{m[1]} min" + (f" {int(m[2])} s" if m[2] else "")) if m else EN[s]


def wide(s, size): return sum(size if ord(c) > 255 else size * 0.58 for c in tr(s))          # 文字列の幅の概算


def tx(x, y, s, size=14, anchor="middle", bold=False, color="#222"): return f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}" fill="{color}"{" font-weight=\"bold\"" if bold else ""}>{html.escape(tr(s))}</text>'


def box(x, y, w, h, lines, fill=WHITE, size=14, dash=False, sub=12, top=False, stroke="#777", bold=True):
    """矩形とテキスト。1行目は見出し、2行目以降は小さい文字"""
    lines = [lines] if isinstance(lines, str) else lines; o = f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="5" fill="{fill}" stroke="{stroke}" stroke-width="1.5"{" stroke-dasharray=\"6 4\"" if dash else ""}/>'
    tot = size + (len(lines) - 1) * (sub + 6); yy = y + 22 if top else y + (h - tot) / 2 + size - 2
    for i, s in enumerate(lines):
        if wide(s, size if i == 0 else sub) > w: print(f"文字が枠に収まりません（{LANG}）：{tr(s)}")
        o += tx(x + w / 2, round(yy, 1), s, size if i == 0 else sub, bold=bold and i == 0); yy += sub + 6 if i or True else 0
    return o


def arrow(*p, dash=False, color="#444", w=2):
    return f'<polyline points="{" ".join(f"{a},{b}" for a, b in p)}" fill="none" stroke="{color}" stroke-width="{w}" marker-end="url(#{"r" if color == "#c00000" else "a"})"{" stroke-dasharray=\"6 4\"" if dash else ""}/>'


def cross(x, y, r=9): return f'<path d="M{x-r},{y-r}L{x+r},{y+r}M{x+r},{y-r}L{x-r},{y+r}" stroke="#c00000" stroke-width="3.5"/>'
def cap(x, y, s, size=13, anchor="middle", color="#444"): return tx(x, y, s, size, anchor, color=color)


def legend(x, y, names=None, items=LEGEND):
    o = ""
    for n, c in items:
        if names and n not in names: continue
        o += f'<rect x="{x}" y="{y-12}" width="18" height="14" fill="{c}" stroke="#777"/>' + tx(x + 25, y, n, 12, "start"); x += 46 + wide(n, 12)
    return o


def fig(w, h, body, alt): return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" font-family="Meiryo,&quot;Hiragino Sans&quot;,&quot;Noto Sans CJK JP&quot;,sans-serif" role="img" aria-label="{html.escape(tr(alt))}"><defs><marker id="a" markerWidth="9" markerHeight="9" refX="7" refY="4" orient="auto" markerUnits="userSpaceOnUse"><path d="M0,0L8,4L0,8z" fill="#444"/></marker><marker id="r" markerWidth="9" markerHeight="9" refX="7" refY="4" orient="auto" markerUnits="userSpaceOnUse"><path d="M0,0L8,4L0,8z" fill="#c00000"/></marker></defs><rect width="{w}" height="{h}" fill="#fff"/>{body}</svg>'


def 全体():
    b = box(10, 40, 230, 250, ["移行元", ""], GRAY, top=True) + box(35, 85, 180, 60, ["vCenter、ESXi"], VMW) + box(35, 185, 180, 80, ["移行元の VM", "停止状態で残存"], VMW)
    b += box(390, 40, 230, 250, ["移行サーバー", ""], GRAY, top=True) + box(415, 85, 180, 60, ["移行ツール", "Windows Server"], TOOL) + box(415, 185, 180, 80, ["一時ファイル", "D ドライブの VMDK、OVA"], TOOL)
    b += box(770, 40, 240, 250, ["SUSE Virtualization（Harvester）", ""], GRAY, 13, top=True) + box(795, 85, 190, 60, ["変換用の Pod", "virt-v2v。完了後に削除"], V2V) + box(795, 185, 190, 80, ["移行先の VM", "専用の PVC"], HV)
    b += arrow((415, 115), (217, 115)) + cap(315, 105, "1. 設定の取得") + arrow((215, 225), (413, 225)) + cap(315, 215, "2. エクスポート") + arrow((595, 115), (793, 115)) + cap(694, 105, "3. 作成を要求") + arrow((595, 212), (730, 212), (730, 132), (793, 132)) + cap(692, 235, "4. OVA の読込（NFS）") + arrow((890, 145), (890, 183)) + cap(900, 170, "5. 書き込み", anchor="start")
    return fig(1020, 330, b + legend(10, 318, ["移行ツール", "VMware（移行元）", "Harvester（移行先）", "virt-v2v"]), "移行元、移行サーバー、移行先の構成とデータの流れ")


def 工程():
    s = [("1/9", "設定取得", "移行可否の判定", TOOL, "約10秒"), ("2/9", "停止確認", "管理者が停止", HUMAN, "—"), ("3/9", "エクスポート", "vCenter、ESXi", VMW, "長時間"), ("4/9", "OVA 作成", "アーカイブ", TOOL, "短時間"), ("5/9", "PVC 作成", "空の PVC", HV, "数秒"), ("6/9", "変換", "virt-v2v", V2V, "長時間"), ("7/9", "マニフェスト", "生成、照合", TOOL, "数秒"), ("8/9", "VM 起動", "作成、起動", HV, "約1〜5分"), ("9/9", "照合", "移行元と比較", TOOL, "数秒")]
    b = ""
    for i, (n, a, c, f, t) in enumerate(s):
        x = 8 + i * 113; b += box(x, 40, 100, 86, [n, a, c], f, sub=12) + cap(x + 50, 148, t, 12)
        if i < 8: b += arrow((x + 100, 83), (x + 112, 83))
    b += f'<path d="M8,172H786" stroke="#c00000" stroke-width="2"/><path d="M800,172H1012" stroke="#2f75b5" stroke-width="2"/>' + cap(397, 194, "この範囲での停止は「失敗」。「失敗後のクリーンアップ」後に再実行", color="#c00000") + cap(906, 194, "作成後は「完了」または「要確認」", color="#2f75b5") + cap(8, 24, "工程（色は処理の実行主体）", 13, "start")
    return fig(1020, 236, b + legend(8, 226), "移行の9工程と実行主体")


def ディスク():
    b = tx(10, 24, "vm-import-controller で移行する場合", 14, "start", True) + box(10, 40, 170, 66, ["移行元のディスク", "VMDK"], VMW) + box(290, 40, 190, 66, ["仮想マシンイメージ", "VirtualMachineImage"], BAD) + box(590, 40, 170, 66, ["移行先のディスク", "PVC"], HV) + box(860, 40, 150, 66, ["移行先の VM"], HV)
    b += arrow((180, 73), (288, 73)) + cap(234, 63, "RAW に変換", 12) + arrow((480, 73), (588, 73)) + cap(534, 63, "基に作成", 12) + arrow((760, 73), (858, 73)) + cap(809, 63, "使用", 12) + arrow((675, 106), (675, 136), (385, 136), (385, 108), dash=True, color="#c00000") + cap(530, 156, "イメージへの依存が残存。イメージは削除禁止", 13, color="#c00000")
    b += tx(10, 200, "本ツールで移行する場合", 14, "start", True) + box(10, 216, 170, 66, ["移行元のディスク", "VMDK"], VMW) + box(290, 216, 190, 66, ["virt-v2v", "変換、ドライバーの導入"], V2V) + box(590, 216, 170, 66, ["移行先のディスク", "PVC（VM 専用）"], HV) + box(860, 216, 150, 66, ["移行先の VM"], HV)
    b += arrow((180, 249), (288, 249)) + cap(234, 239, "OVA", 12) + arrow((480, 249), (588, 249)) + cap(534, 239, "直接書き込み", 12) + arrow((760, 249), (858, 249)) + cap(809, 239, "使用", 12) + cap(530, 306, "イメージを作成しないため、依存関係なし", 13)
    return fig(1020, 316, b, "ディスクの移行方式の比較")


def 定義():
    b = box(10, 20, 250, 62, ["vm-import-controller のコード", "VM 定義のベースを生成"], HV) + box(10, 102, 250, 62, ["virt-v2v", "CPU、メモリ、ディスクの接続"], V2V) + box(10, 184, 250, 62, ["画面での入力", "NIC 名、ネットワーク、StorageClass"], HUMAN) + box(10, 266, 250, 62, ["作成した PVC", "PVC 名、PVC テンプレート"], HV)
    b += box(400, 118, 190, 112, ["移行ツールで合成", "移行元と照合", "不一致の場合は作成せずに終了"], TOOL) + box(700, 118, 150, 112, ["VM マニフェスト", "適用する定義"]) + box(900, 118, 110, 112, ["Harvester", "が作成"], HV)
    for y in (51, 133, 215, 297): b += f'<path d="M260,{y}H330" stroke="#444" stroke-width="2" fill="none"/>'
    b += '<path d="M330,51V297" stroke="#444" stroke-width="2"/>' + arrow((330, 174), (398, 174)) + arrow((590, 174), (698, 174)) + arrow((850, 174), (898, 174))
    return fig(1020, 345, b, "VM 定義の生成元")


def PVCテンプレート():
    b = box(10, 20, 440, 210, ["VM の定義", ""], GRAY, top=True) + box(30, 62, 400, 60, ["volumes（VM が使用する PVC）", "app-server01-disk0"], HV) + box(30, 146, 400, 66, ["volumeClaimTemplates（PVC テンプレート）", "名前、容量、StorageClass、アクセスモード、種類"], TOOL)
    b += box(700, 40, 300, 100, ["PVC（ディスクの実体）", "app-server01-disk0", "10 GiB、harvester-longhorn"], HV) + arrow((430, 92), (698, 92)) + cap(575, 82, "接続", 13) + arrow((430, 179), (850, 179), (850, 142), dash=True) + cap(640, 199, "同じ内容を保持", 13)
    return fig(1020, 244, b, "volumeClaimTemplates は、VM のアノテーションに保持する PVC の情報")


def 移行前後():
    b = tx(10, 22, "PVC テンプレートあり（Harvester UI で作成した VM、本ツールで移行した VM）", 14, "start", True) + box(10, 36, 200, 64, ["ストレージ移行の操作", "移行する PVC と移行先を指定"], HUMAN) + box(290, 36, 200, 64, ["PVC を検索", "テンプレートに該当あり"], HV) + box(570, 36, 200, 64, ["データをコピー", "VM は稼働を継続"], HV) + box(850, 36, 160, 64, ["移行後の PVC で", "稼働を継続"], HV)
    for x in (210, 490, 770): b += arrow((x, 68), (x + 78, 68))
    b += tx(10, 142, "PVC テンプレートなし（vm-import-controller で移行した VM）", 14, "start", True) + box(10, 156, 200, 64, ["ストレージ移行の操作", "移行する PVC と移行先を指定"], HUMAN) + box(290, 156, 200, 64, ["PVC を検索", "テンプレートに該当なし"], BAD) + box(570, 156, 440, 64, ["エラーで終了（VM への影響なし）", "source volume … not found in volumeClaimTemplates annotation"], BAD) + arrow((210, 188), (288, 188)) + arrow((490, 188), (568, 188), color="#c00000")
    return fig(1020, 234, b, "ストレージ移行での、PVC テンプレートの有無による違い")


def 付与の要否():
    b = ""
    for i, (t, a, l, c, n, f) in enumerate([("Harvester UI で新規に作成した VM", "元のイメージ", "複製・差分", HV, "不要", GRAY), ("vm-import-controller で移行した VM（CDI 方式）", "ゴールデンイメージ", "", BAD, "必要（直接接続の許可）", BAD), ("本ツールで移行した VM", "virt-v2v", "書き込み", V2V, "不要", V2V)]):
        y = 30 + i * 112; b += tx(10, y - 8, t, 14, "start", True) + box(10, y, 170, 56, a, f)
        if l: b += arrow((180, y + 28), (318, y + 28)) + cap(249, y + 18, l, 12) + box(320, y, 170, 56, "VM 専用のディスク", HV) + arrow((490, y + 28), (578, y + 28))
        else: b += arrow((180, y + 28), (578, y + 28), color="#c00000") + cap(380, y + 18, "複製せずに直接接続", 12, color="#c00000")
        b += box(580, y, 110, 56, "VM", HV) + tx(720, y + 24, "imported=true", 13, "start", True) + tx(720, y + 44, n, 13, "start", color="#c00000" if "必要" in n else "#222")
    return fig(1020, 330, b, "imported=true の要否")


def 状態():
    b = box(10, 116, 150, 60, ["状態を確認", "メイン画面"], GRAY) + box(230, 116, 110, 60, "移行", TOOL)
    for y, n, s, f, a, c in ((16, "完了", "移行先の VM が起動", V2V, "移行先の VM の動作確認", "その後、「完了後のクリーンアップ」"), (116, "要確認", "VM は作成済み。確認が必要", TOOL, "Harvester UI で VM を確認", "問題がなければ、「完了後のクリーンアップ」"), (216, "失敗", "VM の作成前に停止", BAD, "原因の解消", "「失敗後のクリーンアップ」後に再実行")): b += box(430, y, 220, 60, [n, s], f) + box(730, y, 280, 60, [a, c], WHITE, bold=False) + arrow((650, y + 30), (728, y + 30))
    return fig(1020, 290, b + arrow((160, 146), (228, 146)) + arrow((340, 146), (428, 146)) + '<path d="M385,146V46M385,146V246" stroke="#444" stroke-width="2"/>' + arrow((385, 46), (428, 46)) + arrow((385, 246), (428, 246)), "移行結果の3つの種別と、次の作業")


def クリーンアップ():
    items = [("移行元の VM", "vCenter", 0, 0), ("エクスポートデータ（VMDK）", "D ドライブ", 1, 1), ("OVA", "D ドライブ", 1, 1), ("変換用の Pod（残存時）", "Harvester", 1, 1), ("移行先のディスク（PVC）", "Harvester", 0, 1), ("移行先の VM", "Harvester", 0, 2), ("移行結果（Excel、ログ）", "移行サーバー", 0, 0)]
    b = tx(20, 28, "対象", 14, "start", True) + tx(300, 28, "場所", 14, "start", True) + tx(560, 28, "完了後のクリーンアップ", 14, bold=True) + tx(840, 28, "失敗後のクリーンアップ", 14, bold=True)
    for i, (n, p, a, c) in enumerate(items):
        y = 44 + i * 40; b += tx(20, y + 22, n, 14, "start") + tx(300, y + 22, p, 13, "start", color="#555")
        for x, v in ((560, a), (840, c)): b += box(x - 115, y, 230, 32, ["保持", "削除", "なし（作成前に失敗）"][v], [V2V, BAD, GRAY][v], bold=v == 1)
    return fig(1020, 336, b, "2種類のクリーンアップの削除対象")


def UID():
    b = box(10, 40, 210, 70, ["移行時", "PVC、Pod、VM を作成"], TOOL) + box(300, 40, 260, 70, ["UID を記録", "移行サーバーの details\\state.json"], TOOL) + arrow((220, 75), (298, 75)) + box(640, 10, 180, 60, ["種類・名前・UID", "すべて一致"], V2V) + box(640, 90, 180, 60, ["名前は一致", "UID が不一致"], BAD) + arrow((600, 75), (600, 40), (638, 40)) + arrow((600, 75), (600, 120), (638, 120)) + '<path d="M560,75H600" stroke="#444" stroke-width="2"/>' + arrow((820, 40), (868, 40)) + arrow((820, 120), (868, 120)) + box(870, 10, 140, 60, ["削除", "この移行で作成"]) + box(870, 90, 140, 60, ["削除しない", "別のリソース"]) + cap(560, 178, "クリーンアップ時に、クラスター上のリソースと照合", 13)
    return fig(1020, 190, b, "クリーンアップの削除対象の識別")


def 同時():
    b = ""
    for i, (n, v) in enumerate([("ターミナル 1", "app-server01 を移行中"), ("ターミナル 2", "db-server01 を移行中"), ("ターミナル 3", "app-server01 を指定")]):
        y = 16 + i * 84; b += box(10, y, 210, 62, [n, v], TOOL if i < 2 else BAD)
        if i < 2: b += arrow((220, y + 31), (358, y + 31)) + box(360, y, 250, 62, [f"M000{i+1} の専用フォルダ", "データ、ログ、Excel"], WHITE) + f'<path d="M610,{y+31}H660" stroke="#444" stroke-width="2"/>'
    b += '<path d="M660,47V131" stroke="#444" stroke-width="2"/>' + arrow((660, 89), (748, 89)) + cap(704, 78, "排他制御", 12) + box(750, 48, 260, 82, ["共有データ", "list.xlsx、管理番号、前回の選択", "書き込みは同時に1つだけ"], WHITE) + arrow((220, 215), (358, 215), color="#c00000") + box(360, 184, 650, 62, ["開始を拒否。「この VM は、別のターミナルで移行を実行中です」", "リソースの作成なし。ターミナル 1 の移行は継続"], BAD)
    return fig(1020, 262, b, "複数の VM を同時に移行するときの動作")


def 画面():
    b = box(380, 10, 260, 60, ["メイン画面", "環境の状態、移行の状況、操作"], TOOL); xs = [(10, "1 移行"), (156, ["2 クリーンアップ", "完了後"]), (302, ["3 クリーンアップ", "失敗後"]), (448, "L VM の一覧"), (594, "R 状態の再確認"), (740, "V 接続先"), (886, "0 終了")]
    b += '<path d="M510,70V95M75,95H948" stroke="#444" stroke-width="2"/>'
    for x, n in xs: b += arrow((x + 62, 95), (x + 62, 118)) + box(x, 120, 126, 44, n, WHITE, 13)
    for x, l in ((10, [("選択と入力", HUMAN), ("確認（yes で開始）", HUMAN), ("実行（9工程）", TOOL), ("結果", TOOL)]), (156, [("対象の選択", HUMAN), ("確認（yes で開始）", HUMAN), ("実行", TOOL), ("結果", TOOL)]), (302, [("対象の選択", HUMAN), ("確認（yes で開始）", HUMAN), ("実行", TOOL), ("結果", TOOL)])):
        for i, (n, f) in enumerate(l): b += arrow((x + 63, 164 + i * 58), (x + 63, 180 + i * 58)) + box(x, 182 + i * 58, 126, 40, n, f, 12, bold=False)
    b += tx(480, 210, "・入力と選択の画面では、0 で1つ前の画面に戻ります", 14, "start") + tx(480, 236, "・確認画面では、番号で該当する項目だけを再入力できます", 14, "start") + tx(480, 262, "・確認で yes と入力するまで、リソースの作成と削除は行いません", 14, "start") + tx(480, 288, "・結果の確認後、Enter でメイン画面に戻ります", 14, "start") + tx(480, 314, "・実行中は前の画面に戻れません。中止は Ctrl+C です", 14, "start") + legend(480, 360, ["移行ツール", "管理者"])
    return fig(1020, 410, b, "画面遷移")


def 試験環境():
    b = box(10, 20, 470, 300, ["ESXi（1台）", ""], GRAY, top=True) + box(35, 62, 200, 64, ["vCenter", "利用者が用意"], VMW) + box(255, 62, 200, 64, ["移行サーバー", "migration01（192.0.2.20）"], TOOL)
    b += box(35, 146, 200, 64, ["サンプル VM（Linux）", "sample-linux（192.0.2.31）"], VMW) + box(255, 146, 200, 64, ["サンプル VM（Windows）", "sample-windows（192.0.2.32）"], VMW)
    b += box(35, 232, 420, 66, ["データストア", "VM のディスク、Windows の ISO"], WHITE)
    b += box(570, 20, 440, 300, ["Harvester v1.8.2 または v1.9.1（1台構成可）", ""], GRAY, top=True) + box(595, 62, 390, 64, ["名前空間 migration-test", "harvester.yaml で作成"], HV) + box(595, 146, 390, 64, ["移行先の VM", "移行ツールが作成"], HV) + box(595, 232, 190, 66, ["VM ネットワーク lan", "mgmt、VLAN タグなし"], HV) + box(795, 232, 190, 66, ["StorageClass", "harvester-longhorn"], HV)
    b += '<path d="M10,382H1010" stroke="#2f75b5" stroke-width="5"/>' + tx(510, 408, "同一の LAN（例：192.0.2.0/24）", 14, color="#1f4e79") + '<path d="M245,320V380M790,320V380M150,432V384" stroke="#2f75b5" stroke-width="2.5" fill="none"/>'
    b += box(35, 432, 230, 64, ["作業用 PC", "Linux または WSL。スクリプトを実行"], HUMAN) + box(755, 432, 230, 64, ["インターネット", "コンテナイメージ、パッケージの取得"], WHITE) + '<path d="M870,384V430" stroke="#2f75b5" stroke-width="2.5"/>'
    return fig(1020, 540, b + legend(10, 526, ["移行ツール", "VMware（移行元）", "Harvester（移行先）", "管理者"]), "試験環境の構成。ESXi 上の vCenter、移行サーバー、サンプル VM と、Harvester を同一の LAN に接続します")


def 準備の順序():
    s = [("1", "vCenter、ESXi", "利用者が用意", HUMAN), ("2", "Harvester", "インストール、設定", HUMAN), ("3", "ファイルの準備", "OVA、ISO、設定", HUMAN), ("4", "VM の作成", "スクリプトで3台", TOOL), ("5", "移行ツールの配置", "setup.cmd", HUMAN), ("6", "移行と確認", "vm-migrate.cmd", TOOL)]
    b = ""
    for i, (n, a, c, f) in enumerate(s):
        x = 8 + i * 170; b += box(x, 20, 148, 84, [n, a, c], f)
        if i < 5: b += arrow((x + 148, 62), (x + 168, 62))
    return fig(1020, 146, b + legend(8, 134, items=[("自動", TOOL), ("管理者", HUMAN)]), "環境の準備の順序")


def 通信():
    b = box(390, 100, 240, 80, ["移行サーバー", "Windows Server、D ドライブ"], TOOL) + box(10, 100, 190, 80, ["vCenter、ESXi"], VMW) + box(820, 100, 190, 80, ["Harvester のノード"], HV) + box(820, 230, 190, 56, ["quay.io（インターネット）"], WHITE)
    b += arrow((390, 140), (202, 140)) + cap(296, 130, "443") + arrow((630, 125), (818, 125)) + cap(724, 115, "6443（API）") + arrow((820, 158), (632, 158)) + cap(724, 178, "2049（NFS、OVA の読込）") + arrow((915, 180), (915, 228)) + cap(925, 210, "443", anchor="start") + arrow((870, 100), (870, 40), (105, 40), (105, 98)) + cap(490, 30, "443（VM 定義の生成時）") + cap(490, 262, "数字は接続先のポート番号、矢印は接続の開始方向", 13)
    return fig(1020, 300, b, "必要な通信")


def 文書構成():
    b = box(10, 120, 140, 76, ["README", "概要、開始手順"], GRAY)
    for y, t, l in ((20, "利用者", [("概要", "構成、工程"), ("制限事項", "移行の可否"), ("環境の準備", "必要な場合だけ"), ("手順書", "準備、移行"), ("出力ファイル", "結果、ログ")]), (220, "開発者", [("設計書", "構成、データ"), ("設計判断の記録", "選択の理由"), ("テスト結果", "検証の範囲"), ("CONTRIBUTING", "変更の手順")])):
        b += tx(200, y + 8, t, 14, "start", True)
        for i, (n, c) in enumerate(l):
            x = 200 + i * 165; b += box(x, y + 20, 145, 66, [n, c], TOOL if y == 20 else HV, dash=n == "環境の準備")
            if i: b += arrow((x - 20, y + 53), (x - 2, y + 53))
    b += '<path d="M150,158H175M175,73V273" stroke="#444" stroke-width="2" fill="none"/>' + arrow((175, 73), (198, 73)) + arrow((175, 273), (198, 273))
    return fig(1020, 320, b, "文書の構成と、読む順序")


def 出力先():
    b = box(10, 20, 230, 60, ["results", "D:\\vm-migrate"], GRAY) + box(290, 20, 270, 60, ["list.xlsx", "すべての VM の移行状況"], V2V) + box(290, 110, 270, 60, ["VM のフォルダ", "vCenter のフォルダ名と VM 名"], GRAY) + box(290, 330, 270, 60, ["internal", "編集禁止"], BAD)
    b += '<path d="M240,50H265M265,50V360M560,140H605M605,140V380" stroke="#444" stroke-width="2" fill="none"/>' + arrow((265, 50), (288, 50)) + arrow((265, 140), (288, 140)) + arrow((265, 360), (288, 360)) + cap(425, 192, "移行1回ごとに、管理番号のフォルダを作成", 12)
    for y, n, c, f in ((110, "1_report", "結果と照合の報告書", V2V), (190, "2_vm-manifest", "作成した VM の定義", V2V), (270, "3_run.log", "画面の表示と入力の記録", V2V), (350, "details", "コマンド、変換のログ、状態の記録", GRAY)): b += box(690, y, 320, 60, [n, c], f) + arrow((605, y + 30), (688, y + 30))
    b += cap(850, 98, "M0002_<開始日時>", 13) + legend(10, 440, items=[("通常の運用で確認", V2V), ("必要に応じて使用", GRAY), ("編集禁止", BAD)])
    return fig(1020, 452, b, "移行結果のフォルダの構成")


TIMES = [("Linux A（使用量 3.1 GiB）", [("エクスポート", 77), ("変換", 156), ("起動確認", 44), ("その他", 17)]), ("Linux B（使用量 2.6 GiB）", [("エクスポート", 63), ("変換", 145), ("起動確認", 87), ("その他", 16)]), ("Linux C（使用量 約12.8 GiB）", [("エクスポート", 458), ("変換", 461), ("起動確認", 60), ("その他", 87)]), ("Windows（使用量 9.6 GiB）", [("エクスポート", 292), ("変換", 542), ("起動確認", 290), ("その他", 35)])]


def 時間():
    col = dict(zip(("エクスポート", "変換", "起動確認", "その他"), ("#257de0", "#f47230", "#00b894", "#f2a600"))); x0, k = 250, 0.56; b = ""; x = x0
    for n, c in col.items(): b += f'<rect x="{x}" y="10" width="14" height="14" rx="2" fill="{c}"/>' + tx(x + 20, 22, n, 13, "start"); x += 50 + wide(n, 14)
    for m in range(0, 21, 5): X = x0 + m * 60 * k; b += f'<path d="M{X},38V232" stroke="#ddd"/>' + tx(X, 250, f"{m}分", 12, color="#666")
    for i, (n, p) in enumerate(TIMES):
        y = 50 + i * 46; b += tx(x0 - 12, y + 18, n, 13, "end"); x = x0
        for a, s in p:
            w = s * k; b += f'<rect x="{x:.1f}" y="{y}" width="{max(w-2,1):.1f}" height="24" rx="2" fill="{col[a]}"><title>{tr(n)} {tr(a)} {tr(f"{s//60}分{s%60:02d}秒")}</title></rect>'; x += w
        t = sum(s for _, s in p); b += tx(x + 8, y + 18, f"{t//60}分{t%60:02d}秒", 13, "start")
    return fig(1020, 262, b, "1台ずつ移行した場合の所要時間の内訳")


def demo(d):
    """画面の画像（screen-*.svg）を順に切り替えるアニメーション"""
    W, H, SEC = 940, 640, 5
    S = [("menu", "1. メイン画面：環境の状態を確認し、「1 移行」を選択"), ("input", "2. 入力：移行元の VM と、移行先の StorageClass・ネットワークを選択"), ("confirm", "3. 確認：内容を確認し、yes で開始"), ("done", "4. 完了：9工程の結果と、出力ファイルの場所を表示")]
    n = len(S); p = 100 / n
    o = f'<style>.s{{opacity:0;animation:k {n * SEC}s infinite}}@keyframes k{{0%{{opacity:0}}1%{{opacity:1}}{p - 1:g}%{{opacity:1}}{p:g}%{{opacity:0}}100%{{opacity:0}}}}</style><rect width="{W}" height="{H}" fill="#0c0c0c"/>'
    for i, (name, title) in enumerate(S):
        with open(os.path.join(d, f"screen-{name}.svg"), encoding="utf-8") as f: s = f.read().strip()
        w, h = map(int, re.search(r'viewBox="0 0 (\d+) (\d+)"', s).groups()); view = min(h, H - 40)          # 長い画面は、ターミナルと同じく末尾を表示する
        s = re.sub(r"<svg [^>]*>", f'<svg x="0" y="40" width="{w}" height="{view}" viewBox="0 {h - view} {w} {view}">', s, count=1)
        o += f'<g class="s" style="animation-delay:{i * SEC}s"><rect width="{W}" height="40" fill="#1f4e79"/>{tx(16, 26, title, 16, "start", True, "#fff")}{s}</g>'
    return fig(W, H, o, "メイン画面から移行の完了までの操作の流れ")


FIGS = {"documents": 文書構成, "output-folders": 出力先, "overview": 全体, "test-environment": 試験環境, "test-environment-steps": 準備の順序, "stages": 工程, "disk": ディスク, "definition": 定義, "claim-templates": PVCテンプレート, "storage-migration": 移行前後, "imported": 付与の要否, "states": 状態, "cleanup": クリーンアップ, "uid": UID, "concurrent": 同時, "screens": 画面, "network": 通信, "time": 時間}

if __name__ == "__main__":
    for LANG in ("ja", "en"):
        d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "images", LANG); os.makedirs(d, exist_ok=True)
        for n, f in [*FIGS.items(), ("demo", lambda: demo(d))]:
            with open(os.path.join(d, n + ".svg"), "w", encoding="utf-8", newline="\n") as o: o.write(f() + "\n")
