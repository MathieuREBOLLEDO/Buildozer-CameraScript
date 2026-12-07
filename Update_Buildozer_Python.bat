<# :
@echo off
setlocal
title Buildozer - Python scripts update
powershell -NoProfile -ExecutionPolicy Bypass -Command "& ([ScriptBlock]::Create((Get-Content -LiteralPath '%~f0' -Raw -Encoding UTF8)))"
echo.
pause
exit /b
#>

# ---------------------------------------------------------------------------
# Buildozer Python scripts updater
# Double-click this file: it downloads the GitHub repository and copies the
# content of its "__Python__" folder into Documents\Buildozer\__Python__.
# Existing files are replaced, missing files and folders are created,
# nothing is ever deleted.
# ---------------------------------------------------------------------------

# ----- Settings ------------------------------------------------------------
$Repo       = 'MathieuREBOLLEDO/Buildozer-CameraScript'
$Branch     = 'main'
$RepoFolder = '__Python__'          # folder of the repo copied to the target
$Language   = 'fr'                  # 'en' or 'fr'

$Target = Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'Buildozer\__Python__'
if ($env:BZ_TARGET) { $Target = $env:BZ_TARGET }   # optional override

$ZipUrl = "https://github.com/$Repo/archive/refs/heads/$Branch.zip"
if ($env:BZ_ZIP_URL) { $ZipUrl = $env:BZ_ZIP_URL }  # optional override

# ----- Texts (English is the reference) -----------------------------------
$Texts = @{
  en = @{
    title      = 'Buildozer - Python scripts update'
    target     = 'Destination : {0}'
    download   = 'Downloading {0} ...'
    dlFail     = 'Download failed. Check the network connection (or that the repository is not empty).'
    noFolder   = 'The repository has no "{0}" folder: nothing to copy.'
    created    = 'Folder created : {0}'
    new        = '  + new      {0}'
    updated    = '  ~ updated  {0}'
    failed     = '  ! failed   {0}  ({1})'
    summary    = 'Done: {0} new, {1} updated, {2} unchanged, {3} failed.'
    lockedHint = 'Files that failed may be in use: close Buildozer and run the update again.'
  }
  fr = @{
    title      = 'Buildozer - Mise a jour des scripts Python'
    target     = 'Destination : {0}'
    download   = 'Telechargement de {0} ...'
    dlFail     = 'Echec du telechargement. Verifie la connexion reseau (ou que le depot n''est pas vide).'
    noFolder   = 'Le depot ne contient pas de dossier "{0}" : rien a copier.'
    created    = 'Dossier cree : {0}'
    new        = '  + nouveau  {0}'
    updated    = '  ~ mis a jour {0}'
    failed     = '  ! echec    {0}  ({1})'
    summary    = 'Termine : {0} nouveau(x), {1} mis a jour, {2} inchange(s), {3} echec(s).'
    lockedHint = 'Les fichiers en echec sont peut-etre ouverts : ferme Buildozer et relance la mise a jour.'
  }
}
$T = $Texts[$Language]; if (-not $T) { $T = $Texts['en'] }

# ----- Run ----------------------------------------------------------------
$ErrorActionPreference = 'Stop'
$ProgressPreference    = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
# Corporate proxy: reuse the Windows session credentials
[Net.WebRequest]::DefaultWebProxy.Credentials = [Net.CredentialCache]::DefaultNetworkCredentials

Write-Host ''
Write-Host $T.title -ForegroundColor Cyan
Write-Host ($T.target -f $Target)
Write-Host ''

$Work = Join-Path $env:TEMP ('bz_update_' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $Work | Out-Null

try {
  # 1. Download and extract
  $Zip = Join-Path $Work 'repo.zip'
  Write-Host ($T.download -f $ZipUrl)
  try {
    Invoke-WebRequest -Uri $ZipUrl -OutFile $Zip -UseBasicParsing
  } catch {
    Write-Host $T.dlFail -ForegroundColor Red
    Write-Host $_.Exception.Message -ForegroundColor DarkGray
    exit 1
  }
  $Extract = Join-Path $Work 'x'
  try {
    Expand-Archive -LiteralPath $Zip -DestinationPath $Extract -Force
  } catch {
    Write-Host $T.dlFail -ForegroundColor Red
    exit 1
  }

  # GitHub zips contain a single top folder: <repo>-<branch>
  $Root   = Get-ChildItem -LiteralPath $Extract -Directory | Select-Object -First 1
  $Source = Join-Path $Root.FullName $RepoFolder
  if (-not (Test-Path -LiteralPath $Source -PathType Container)) {
    Write-Host ($T.noFolder -f $RepoFolder) -ForegroundColor Red
    exit 1
  }

  # 2. Create the destination (Buildozer and __Python__ included) if needed
  if (-not (Test-Path -LiteralPath $Target)) {
    New-Item -ItemType Directory -Path $Target -Force | Out-Null
    Write-Host ($T.created -f $Target) -ForegroundColor Yellow
  }

  # 3. Copy: replace existing files, create missing ones, delete nothing
  $nNew = 0; $nUpd = 0; $nSame = 0; $nFail = 0
  $SourceLen = (Get-Item -LiteralPath $Source).FullName.TrimEnd('\').Length + 1
  foreach ($f in Get-ChildItem -LiteralPath $Source -Recurse -File -Force) {
    $rel  = $f.FullName.Substring($SourceLen)
    $dest = Join-Path $Target $rel
    try {
      if (Test-Path -LiteralPath $dest) {
        if ((Get-FileHash -LiteralPath $dest).Hash -eq (Get-FileHash -LiteralPath $f.FullName).Hash) {
          $nSame++; continue
        }
        Copy-Item -LiteralPath $f.FullName -Destination $dest -Force
        Write-Host ($T.updated -f $rel) -ForegroundColor Yellow
        $nUpd++
      } else {
        $dir = Split-Path -Parent $dest
        if (-not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
        Copy-Item -LiteralPath $f.FullName -Destination $dest
        Write-Host ($T.new -f $rel) -ForegroundColor Green
        $nNew++
      }
    } catch {
      Write-Host ($T.failed -f $rel, $_.Exception.Message) -ForegroundColor Red
      $nFail++
    }
  }

  Write-Host ''
  $color = 'Green'; if ($nFail -gt 0) { $color = 'Red' }
  Write-Host ($T.summary -f $nNew, $nUpd, $nSame, $nFail) -ForegroundColor $color
  if ($nFail -gt 0) { Write-Host $T.lockedHint -ForegroundColor Red }
}
finally {
  Remove-Item -LiteralPath $Work -Recurse -Force -ErrorAction SilentlyContinue
}
