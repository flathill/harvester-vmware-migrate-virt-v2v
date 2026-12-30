#!/bin/sh
# サンプル VM（Ubuntu）の初期設定。cloud-init から、初回の起動時に1回だけ実行する
# 引数：<IP アドレス/プレフィックス長 か dhcp> <ゲートウェイ か -> <DNS（カンマ区切り）か -> <追加のディスクの数>
set -u
ng() { vmware-rpctool "info-set guestinfo.testenv error: $1"; exit 1; }          # create_vm.py が理由を表示して停止する
mac=$(cat "$(ls -d /sys/class/net/en* | head -1)/address")
{
  echo "network:"; echo "  version: 2"; echo "  ethernets:"; echo "    lan:"; echo "      match: {macaddress: '$mac'}"          # 移行後は NIC の名前が変わるため、MAC アドレスで指定する
  if [ "$1" = dhcp ]; then echo "      dhcp4: true"; echo "      dhcp-identifier: mac"; else
    echo "      addresses: ['$1']"
    [ "$2" = - ] || echo "      routes: [{to: default, via: '$2'}]"
    [ "$3" = - ] || echo "      nameservers: {addresses: [$3]}"
  fi
} > /etc/netplan/60-testenv.yaml
chmod 600 /etc/netplan/60-testenv.yaml; rm -f /etc/netplan/50-cloud-init.yaml; echo "network: {config: disabled}" > /etc/cloud/cloud.cfg.d/99-testenv.cfg; netplan apply; sleep 10

# 移行後の起動確認に使用するゲストエージェント。パッケージリポジトリに接続できない場合は、導入しない
export DEBIAN_FRONTEND=noninteractive
timeout 300 apt-get -qq -o Acquire::Retries=1 -o Acquire::http::Timeout=20 update && timeout 600 apt-get -qq -y install qemu-guest-agent

# 確認用のデータ。追加のディスクがある場合は、そのディスクにも作成する
mkdir -p /testenv; dd if=/dev/urandom of=/testenv/root.bin bs=1M count=64 status=none || ng "cannot write test data"
if [ "$4" -gt 0 ]; then
  root=$(lsblk -no PKNAME "$(findmnt -no SOURCE /)"); disk=$(lsblk -dnb -e 2,7,11 -o NAME,TYPE,SIZE | awk -v r="$root" '$2=="disk" && $1!=r && $3>0{print $1; exit}')          # フロッピー、ループデバイス、光学ドライブを除く
  [ -n "$disk" ] && [ -z "$(wipefs -n "/dev/$disk")" ] || ng "no unused data disk"
  mkfs.ext4 -q -L testdata "/dev/$disk" && mkdir -p /testenv/data && echo "LABEL=testdata /testenv/data ext4 defaults,nofail 0 2" >> /etc/fstab || ng "cannot format data disk"
  systemctl daemon-reload; mount /testenv/data && dd if=/dev/urandom of=/testenv/data/data.bin bs=1M count=256 status=none || ng "cannot mount or write data disk"
fi
find /testenv -name '*.bin' -exec sha256sum {} + > /testenv/SHA256SUMS

# 起動のたびにデータを照合し、結果をログイン画面に表示する（サインインは不要）
cat > /usr/local/sbin/testenv-verify <<'V'
#!/bin/sh
if { ! grep -q LABEL=testdata /etc/fstab || mountpoint -q /testenv/data; } && sha256sum --quiet -c /testenv/SHA256SUMS >/dev/null 2>&1; then r=OK; else r=NG; fi
printf '\ntestenv data check: %s (%s files on %s disks)\n\n' "$r" "$(wc -l < /testenv/SHA256SUMS)" "$(sed 's/^[^ ]*  //' /testenv/SHA256SUMS | xargs stat -c %d | sort -u | wc -l)" > /run/testenv.issue
agetty --reload          # 表示中のログイン画面を更新する
V
chmod 755 /usr/local/sbin/testenv-verify
mkdir -p /etc/issue.d; ln -sf /run/testenv.issue /etc/issue.d/testenv.issue          # 実体は再起動で消えるため、以前の結果は表示されない
cat > /etc/systemd/system/testenv-verify.service <<'U'
[Unit]
Description=Verify test data
After=local-fs.target testenv-data.mount
Before=getty.target
[Service]
Type=oneshot
ExecStart=/usr/local/sbin/testenv-verify
[Install]
WantedBy=multi-user.target
U
systemctl enable -q --now testenv-verify.service; systemctl restart getty@tty1; sync
vmware-rpctool "info-set guestinfo.testenv done"
