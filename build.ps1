$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$python = Join-Path $root ".venv\Scripts\python.exe"

if (-not (Test-Path $python)) {
    throw "未找到构建环境：$python"
}

Push-Location $root
try {
    & $python -m PyInstaller --noconfirm --clean "InkToolbox.spec"
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller 构建失败" }

    $source = Join-Path $root "dist\InkToolbox.exe"
    $target = Join-Path $root "dist\ShuiMoNT.exe"
    $legacy = Join-Path $root "dist\水墨工具箱.exe"
    Copy-Item -LiteralPath $source -Destination $target -Force
    if (Test-Path $legacy) { Remove-Item -LiteralPath $legacy -Force }
    Copy-Item -LiteralPath (Join-Path $root "README.md") -Destination (Join-Path $root "dist\README.md") -Force
    Copy-Item -LiteralPath (Join-Path $root "THIRD_PARTY_NOTICES.md") -Destination (Join-Path $root "dist\THIRD_PARTY_NOTICES.md") -Force
    New-Item -ItemType Directory -Force -Path (Join-Path $root "dist\docs") | Out-Null
    Copy-Item -Path (Join-Path $root "docs\*") -Destination (Join-Path $root "dist\docs") -Recurse -Force
    $hash = (Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash
    "SHA256  $hash  ShuiMoNT.exe" | Set-Content -Encoding UTF8 (Join-Path $root "dist\SHA256SUMS.txt")

    Write-Host ""
    Write-Host "构建完成：" -ForegroundColor Green
    Get-Item $source, $target | Select-Object Name, Length, LastWriteTime | Format-Table -AutoSize
}
finally {
    Pop-Location
}