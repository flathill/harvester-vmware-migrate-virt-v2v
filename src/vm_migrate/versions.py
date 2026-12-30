"""対応する Harvester のバージョンと、固定するコンポーネント。対応の範囲は、vm-import-controller のコードの同一性で判定する"""
import hashlib, os
from common import Stop, VMSPEC
from messages import join, t

PART = "v1.9.1"          # 同梱した vm-import-controller のコードのバージョン
SAME = ("v1.8.2", "v1.9.1")          # vm-import-controller の pkg の Go コードが、PART とすべて一致することを確認したバージョン
TESTED = ("v1.8.2", "v1.9.1")          # クラスターで移行を確認したバージョン
SHA256 = "4f9c82be120a1c2cde1583deac13119fc8d25a6ad1dce5f08c011eb46f8838fe"          # 同梱した harvester-vmspec
IMAGE = "quay.io/kubev2v/forklift-virt-v2v@sha256:283b66235edc3b3d0cfefa00941c35f4bca4704c24329e663fd081c770fa9d26"          # virt-v2v 2.7.1（タグ release-2.9 で確認した物）


def supported(ver):
    """（対応しているか, 説明）を返す"""
    if ver not in SAME: return False, t("Harvester {ver} is not supported (supported: {versions})", ver=ver or t("(unknown)"), versions=join(SAME))
    return True, t("Harvester {ver} is supported (migration tested on a cluster)", ver=ver) if ver in TESTED else t("Harvester {ver} is supported (migration not tested on a cluster)", ver=ver)


def body():
    """同梱したコンポーネントを読み込む。存在しない場合、またはハッシュ値が一致しない場合は停止する"""
    here = os.path.dirname(os.path.abspath(__file__)); src = next((p for p in (os.path.join(d, VMSPEC) for d in (here, os.path.dirname(here))) if os.path.isfile(p)), None)
    if not src: raise Stop(t("The component {vmspec} is missing. Place it in the folder of the tool", vmspec=VMSPEC))
    try:
        with open(src, "rb") as f: b = f.read()
    except OSError as e: raise Stop(t("Cannot read the component {vmspec}: {error}", vmspec=VMSPEC, error=e))
    if hashlib.sha256(b).hexdigest() != SHA256: raise Stop(t("The component {vmspec} does not match the expected hash value", vmspec=VMSPEC))
    return b
