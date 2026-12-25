param([Parameter(Mandatory=$true)][string]$Server,[string]$RemoteDirectory='/opt/mesai-backups',[Parameter(Mandatory=$true)][string]$Destination)
$ErrorActionPreference='Stop'
if ($Server -notmatch '^(?:[a-zA-Z0-9_][a-zA-Z0-9_.-]*@)?[a-zA-Z0-9][a-zA-Z0-9.-]*$' -or $RemoteDirectory -notmatch '^/[a-zA-Z0-9_/-]+$') {throw 'Sunucu veya uzak dizin geçersiz.'}
New-Item -ItemType Directory -Force -Path $Destination | Out-Null
$remoteName=& ssh $Server "cat $RemoteDirectory/latest-verified"
if ($LASTEXITCODE -ne 0 -or -not $remoteName) {throw 'Sunucuya bağlanılamadı veya yedek bulunamadı.'}
$name=($remoteName -join "").Trim()
if ($LASTEXITCODE -ne 0 -or $name -notmatch '^mesai-[0-9]{8}T[0-9]{6}Z[.]tar[.]gz$') {throw 'Doğrulanmış yedek bulunamadı.'}
& scp "${Server}:$RemoteDirectory/$name" (Join-Path $Destination "$name.partial")
if ($LASTEXITCODE -ne 0) {throw 'Yedek indirilemedi.'}
$expected=(& ssh $Server "cat $RemoteDirectory/$name.sha256").Split(' ')[0]
if ($LASTEXITCODE -ne 0 -or $expected -notmatch '^[a-f0-9]{64}$') {throw 'Doğrulama bilgisi alınamadı.'}
$download=Join-Path $Destination "$name.partial"
if ((Get-FileHash -LiteralPath $download -Algorithm SHA256).Hash.ToLower() -ne $expected) {throw 'Yedek bütünlüğü doğrulanamadı.'}
Move-Item -LiteralPath $download -Destination (Join-Path $Destination $name) -Force
Write-Output "Sunucu dışı yedek doğrulandı: $name"
