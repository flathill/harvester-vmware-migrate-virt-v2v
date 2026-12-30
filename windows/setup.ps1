# 移行サーバー（Windows Server）の準備。setup.cmd から、管理者権限で実行する。再実行に対応
# 処理内容：NFS サーバーの機能をインストールし、D:\migration を、移行先クラスターのノードに限定して読み取り専用で共有する
param([string]$Data = 'D:\migration')
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$root = Split-Path $PSScriptRoot -Parent; $share = 'migration'
# 画面の文の日本語訳。環境変数 VMOVA_LANGUAGE が ja の場合に使用する
$ja = @{
  '[1/4] Checking the prerequisites' = '[1/4] 前提条件の確認'
  'Run this program on Windows Server. The NFS server feature is not available on this OS' = 'Windows Server で実行してください。この OS では NFS サーバーの機能を使用できません'
  '{0} does not exist or is not a local disk. Create a drive for data, and then run this program again' = '{0} が存在しないか、ローカルディスクではありません。データ用のドライブを作成してから実行してください'
  '{0} is not formatted with NTFS ({1})' = '{0} が NTFS ではありません（{1}）'
  'Place only one kubeconfig file (.yaml) downloaded from Harvester in {0}. Files found: {1}' = 'Harvester からダウンロードした kubeconfig（.yaml）を、{0} に1つだけ配置してください。現在は {1} 個です'
  'Cannot connect to the cluster. Check the kubeconfig and the connection to port 6443 of the cluster' = 'クラスターに接続できません。kubeconfig と、クラスターの 6443 番ポートへの通信を確認してください'
  'Cannot get the IP addresses of the nodes' = 'ノードの IP アドレスを取得できません'
  '  Cluster nodes: {0}' = '  クラスターのノード：{0}'
  '[2/4] Installing the NFS server feature. This can take several minutes' = '[2/4] NFS サーバーの機能のインストール（数分かかる場合があります）'
  'Windows must be restarted. Restart it, and then run this program again' = 'Windows の再起動が必要です。再起動した後、再度実行してください'
  '[3/4] Sharing {0} (read-only, cluster nodes only)' = '[3/4] {0} の共有（読み取り専用。アクセス元はノードに限定）'
  'A share with the same name exists for another path: {0}' = '同名の共有が、別のパスに存在します：{0}'
  '{0} already contains files. Nothing was changed' = '{0} に、既存のファイルがあります。変更は行っていません'
  'Cannot set the permissions of the folder' = 'フォルダの権限を設定できません'
  'Cannot set the permissions of {0}' = '{0} の権限を設定できません'
  '[4/4] Verifying' = '[4/4] 確認'
  'The NFS server does not respond (port 2049)' = 'NFS サーバーが応答しません（2049 番ポート）'
  '  Free space: {0} {1:N0} GiB' = '  空き容量：{0} {1:N0} GiB'
  'govc does not start' = 'govc が起動しません'
  'Python does not start' = 'Python が起動しません'
  'The server is ready. Next, the settings file is created' = 'サーバーの準備が完了しました。続けて、移行ツールの設定ファイルを作成します'
}
function T($text) { if ($env:VMOVA_LANGUAGE -eq 'ja') { $text = $ja[$text] }; $text -f $args }
function Stop-Setup($m) { Write-Host "NG  $m" -ForegroundColor Red; exit 1 }
try {
  # コンソールが最初に描画する日本語は重なって表示されるため、先に全角の空白を出力する
  if ($env:VMOVA_LANGUAGE -eq 'ja') { Write-Host ([string][char]0x3000) }
  Write-Host (T '[1/4] Checking the prerequisites')
  if ((Get-CimInstance Win32_OperatingSystem).ProductType -eq 1) { Stop-Setup (T 'Run this program on Windows Server. The NFS server feature is not available on this OS') }
  $drive = Split-Path $Data -Qualifier
  $disk = Get-CimInstance Win32_LogicalDisk -Filter "DeviceID='$drive'"
  if (-not $disk -or $disk.DriveType -ne 3) { Stop-Setup (T '{0} does not exist or is not a local disk. Create a drive for data, and then run this program again' $drive) }
  if ($disk.FileSystem -ne 'NTFS') { Stop-Setup (T '{0} is not formatted with NTFS ({1})' $drive $disk.FileSystem) }
  $kc = @(Get-ChildItem $root -File | Where-Object { $_.Extension -in '.yaml', '.yml' })
  if ($kc.Count -ne 1) { Stop-Setup (T 'Place only one kubeconfig file (.yaml) downloaded from Harvester in {0}. Files found: {1}' $root $kc.Count) }
  $json = & "$root\bin\kubectl.exe" --kubeconfig $kc[0].FullName get nodes -o json --request-timeout=20s
  if ($LASTEXITCODE -ne 0) { Stop-Setup (T 'Cannot connect to the cluster. Check the kubeconfig and the connection to port 6443 of the cluster') }
  $nodes = @((($json -join "`n") | ConvertFrom-Json).items | ForEach-Object { $_.status.addresses } | Where-Object type -eq 'InternalIP' | ForEach-Object address)
  if (-not $nodes) { Stop-Setup (T 'Cannot get the IP addresses of the nodes') }
  Write-Host (T '  Cluster nodes: {0}' ($nodes -join ', '))

  Write-Host (T '[2/4] Installing the NFS server feature. This can take several minutes')
  $f = Install-WindowsFeature FS-NFS-Service -IncludeManagementTools
  if ($f.RestartNeeded -eq 'Yes') { Stop-Setup (T 'Windows must be restarted. Restart it, and then run this program again') }
  Import-Module NFS

  Write-Host (T '[3/4] Sharing {0} (read-only, cluster nodes only)' $Data)
  $s = Get-NfsShare -Name $share -ErrorAction SilentlyContinue
  if ($s -and $s.Path.TrimEnd('\') -ne $Data) { Stop-Setup (T 'A share with the same name exists for another path: {0}' $s.Path) }
  if (-not $s) {
    if ((Test-Path $Data) -and (Get-ChildItem $Data -Force | Select-Object -First 1)) { Stop-Setup (T '{0} already contains files. Nothing was changed' $Data) }
    New-Item $Data -ItemType Directory -Force | Out-Null
    # 書き込みは管理者と SYSTEM に限定する。Everyone の読み取り権限は、ノード（UNIX のユーザー）からの NFS アクセスに必要。S-1-5-32-544 は管理者、S-1-5-18 は SYSTEM、S-1-1-0 は Everyone
    & icacls $Data /inheritance:r /grant '*S-1-5-32-544:(OI)(CI)F' '*S-1-5-18:(OI)(CI)F' '*S-1-1-0:(OI)(CI)RX' | Out-Null
    if ($LASTEXITCODE -ne 0) { Stop-Setup (T 'Cannot set the permissions of the folder') }
    New-NfsShare -Name $share -Path $Data -Authentication sys -EnableUnmappedAccess $true -Permission no-access | Out-Null
  }
  foreach ($n in $nodes) { Grant-NfsSharePermission -Name $share -ClientName $n -ClientType host -Permission readonly -AllowRootAccess $true | Out-Null }
  New-Item "$Data\work" -ItemType Directory -Force | Out-Null
  # このフォルダには kubeconfig があるため、アクセスを管理者に限定する
  & icacls $root /inheritance:r /grant '*S-1-5-32-544:(OI)(CI)F' '*S-1-5-18:(OI)(CI)F' | Out-Null
  if ($LASTEXITCODE -ne 0) { Stop-Setup (T 'Cannot set the permissions of {0}' $root) }

  Write-Host (T '[4/4] Verifying')
  if (-not (Test-NetConnection localhost -Port 2049 -InformationLevel Quiet -WarningAction SilentlyContinue)) { Stop-Setup (T 'The NFS server does not respond (port 2049)') }
  Get-NfsSharePermission -Name $share | Format-Table ClientName, Permission, AllowRootAccess -AutoSize | Out-String | Write-Host
  Write-Host (T '  Free space: {0} {1:N0} GiB' $drive ($disk.FreeSpace / 1GB))
  & "$root\bin\govc.exe" version; if ($LASTEXITCODE -ne 0) { Stop-Setup (T 'govc does not start') }
  & "$root\bin\python\python.exe" -c 'import yaml'; if ($LASTEXITCODE -ne 0) { Stop-Setup (T 'Python does not start') }
  Write-Host (T 'The server is ready. Next, the settings file is created') -ForegroundColor Green
} catch { Stop-Setup $_.Exception.Message }
