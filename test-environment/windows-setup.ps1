# 試験環境の VM（Windows Server）の初期設定。1：インストール直後、2：再起動後。どちらも終了時にシャットダウンし、create_vm.py が次の処理へ進む
param([int]$Stage)
$ErrorActionPreference = 'Stop'; $d = 'C:\testenv'; Start-Transcript "$d\setup-$Stage.log" | Out-Null
$c = Get-Content "$d\config.json" -Raw | ConvertFrom-Json
if ($Stage -eq 1) {
  powercfg /h off          # 高速スタートアップが有効な場合、ディスクが変更できない状態で停止するため
  if ($c.ip -ne 'dhcp') {
    $nic = (Get-NetAdapter | Sort-Object ifIndex | Select-Object -First 1).ifIndex; $a, $len = $c.ip -split '/'
    $p = @{ InterfaceIndex = $nic; IPAddress = $a; PrefixLength = [int]$len }; if ($c.gateway) { $p.DefaultGateway = $c.gateway }
    New-NetIPAddress @p | Out-Null; if ($c.dns) { Set-DnsClientServerAddress -InterfaceIndex $nic -ServerAddresses $c.dns }
  }
  if ($c.remoteDesktop) { Set-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\Terminal Server' fDenyTSConnections 0; Enable-NetFirewallRule -Group '@FirewallAPI.dll,-28752' }
  Set-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\RunOnce' testenv "powershell -NoProfile -ExecutionPolicy Bypass -File $d\setup.ps1 2"
  Stop-Transcript | Out-Null; shutdown /s /t 5; exit
}
# 自動サインインの設定（パスワードを含む）を削除する
$w = 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon'; Set-ItemProperty $w AutoAdminLogon '0'; Remove-ItemProperty $w DefaultPassword, AutoLogonCount -ErrorAction SilentlyContinue
# D ドライブをデータ用に使用するため、光学ドライブの文字を後方へ移す
$z = [int][char]'Z'; Get-CimInstance Win32_Volume -Filter 'DriveType=5' | ForEach-Object { Set-CimInstance $_ -Property @{ DriveLetter = "$([char]$z):" }; $z-- }
$raw = Get-Disk | Where-Object PartitionStyle -eq 'RAW' | Select-Object -First 1
if ($raw) {
  Set-Disk $raw.Number -IsOffline $false; Set-Disk $raw.Number -IsReadOnly $false; Initialize-Disk $raw.Number -PartitionStyle GPT
  New-Partition $raw.Number -UseMaximumSize -DriveLetter D | Format-Volume -FileSystem NTFS -NewFileSystemLabel Data | Out-Null
}
for ($i = 0; -not $s -and $i -lt 180; $i++) { Start-Sleep 5; $s = 'Z', 'Y', 'X' | ForEach-Object { "${_}:\setup64.exe" } | Where-Object { Test-Path $_ } | Select-Object -First 1 }
if (-not $s) { throw 'The VMware Tools installer does not exist' }
Start-Process -Wait $s -ArgumentList '/S /v"/qn REBOOT=R"'
# 確認用のデータと、照合用のスクリプト
$b = New-Object byte[] 67108864; (New-Object Random).NextBytes($b); [IO.File]::WriteAllBytes("$d\root.bin", $b)
(Get-FileHash "$d\root.bin").Hash | Set-Content "$d\root.sha256"
@'
@powershell -NoProfile -Command "if ((Get-FileHash C:\testenv\root.bin).Hash -eq (Get-Content C:\testenv\root.sha256)) { 'data check: OK' } else { 'data check: NG' }; Get-Date; w32tm /tz; Get-NetIPAddress -AddressFamily IPv4 | Format-Table InterfaceAlias, IPAddress; Get-PnpDevice -PresentOnly | Where-Object Status -eq Error | Format-Table FriendlyName, Status"
@pause
'@ | Set-Content "$d\verify.cmd" -Encoding ascii
Remove-Item "$d\config.json"; Stop-Transcript | Out-Null
& "$env:ProgramFiles\VMware\VMware Tools\vmtoolsd.exe" --cmd 'info-set guestinfo.testenv done'; shutdown /s /t 30
