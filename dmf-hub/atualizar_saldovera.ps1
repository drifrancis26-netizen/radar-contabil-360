# Saldovera - atualizador (v3.0.30). Mantem o .venv e os dados (que ficam em %LOCALAPPDATA%\Saldovera, fora desta pasta).
# Procura Saldovera_ATUAL.zip nesta pasta, na pasta de cima e em Documentos\SALDOVERA_APLICACAO (inclusive no OneDrive).
# Guarda a versao atual em _anterior (para voltar, se precisar) e copia a nova por cima.
$ErrorActionPreference = 'Stop'
$dest = Split-Path -Parent $MyInvocation.MyCommand.Path
Write-Host ''
Write-Host '=== Atualizar o Saldovera ===' -ForegroundColor Cyan
if (-not (Test-Path (Join-Path $dest 'server.py'))) { Write-Host 'Coloque este arquivo na pasta do Saldovera (onde fica o server.py).' -ForegroundColor Red; exit 1 }
try {
  $porta = Get-NetTCPConnection -LocalPort 8501 -State Listen -ErrorAction SilentlyContinue
  if ($porta) { Write-Host 'O Saldovera esta aberto. Feche a janela preta do Saldovera e rode o atualizador de novo.' -ForegroundColor Yellow; exit 1 }
} catch {}
$lugares = @($dest, (Split-Path -Parent $dest))
foreach ($b in @([Environment]::GetFolderPath('MyDocuments'), $env:OneDrive, $env:OneDriveCommercial)) {
  if ($b) { $lugares += (Get-ChildItem -Path $b -Directory -Filter 'SALDOVERA_APLICA*' -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName })
            $lugares += (Get-ChildItem -Path (Join-Path $b 'Documents') -Directory -Filter 'SALDOVERA_APLICA*' -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName }) }
}
$zip = $null
foreach ($l in ($lugares | Where-Object { $_ } | Select-Object -Unique)) {
  $z = Join-Path $l 'Saldovera_ATUAL.zip'
  if (Test-Path $z) { if (-not $zip -or (Get-Item $z).LastWriteTime -gt (Get-Item $zip).LastWriteTime) { $zip = $z } }
}
if (-not $zip) { Write-Host 'Nao achei o Saldovera_ATUAL.zip. Coloque-o nesta pasta ou em Documentos\SALDOVERA_APLICACAO.' -ForegroundColor Red; exit 1 }
Write-Host "Pacote: $zip"
$tmp = Join-Path $env:TEMP ('saldovera_atualizar_' + [guid]::NewGuid().ToString('N'))
Expand-Archive -Path $zip -DestinationPath $tmp -Force
$srv = Get-ChildItem -Path $tmp -Recurse -Filter 'server.py' | Sort-Object { $_.FullName.Length } | Select-Object -First 1
if (-not $srv) { Write-Host 'O pacote nao tem o Saldovera dentro (server.py nao encontrado).' -ForegroundColor Red; exit 1 }
$src = $srv.DirectoryName
$nota = Get-ChildItem -Path $tmp -Recurse -Filter 'ATUALIZACAO_*LEIA_PRIMEIRO.txt' | Select-Object -First 1
if ($nota) { Write-Host ('Versao nova: ' + ($nota.BaseName -replace 'ATUALIZACAO_|_LEIA_PRIMEIRO','' -replace '_','.')) -ForegroundColor Green }
$ant = Join-Path $dest '_anterior'
if (Test-Path $ant) { Remove-Item $ant -Recurse -Force }
robocopy $dest $ant /E /XD .venv _anterior __pycache__ /NFL /NDL /NJH /NJS /NP | Out-Null
if ($LASTEXITCODE -ge 8) { Write-Host 'Nao consegui guardar a versao atual em _anterior. Nada foi alterado.' -ForegroundColor Red; exit 1 }
robocopy $src $dest /E /XD .venv _anterior __pycache__ /NFL /NDL /NJH /NJS /NP | Out-Null
if ($LASTEXITCODE -ge 8) { Write-Host 'Falha ao copiar a versao nova. A anterior esta em _anterior.' -ForegroundColor Red; exit 1 }
if ($nota) { Copy-Item $nota.FullName $dest -Force }
Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
Write-Host ''
Write-Host 'Saldovera atualizado. Seus dados e o .venv foram mantidos.' -ForegroundColor Green
Write-Host 'Para voltar a versao anterior: copie o conteudo de _anterior por cima desta pasta.'
$r = Read-Host 'Abrir o Saldovera agora? (S/N)'
if ($r -match '^[sS]') { Start-Process -FilePath (Join-Path $dest 'ABRIR_SALDOVERA.bat') -WorkingDirectory $dest }
