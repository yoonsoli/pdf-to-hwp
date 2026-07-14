# pdf-to-hwp 스킬 실행 환경 셋업 (Windows PowerShell, 1회 실행)
#
# 설치 내용:
#   1. Rust 툴체인 (rustup, 미설치 시 — winget)
#   2. poppler(pdftoppm/pdftotext) 또는 PyMuPDF, ImageMagick 또는 Pillow
#   3. rhwp 소스 클론 (~\workspace\rhwp) + 릴리즈 빌드
#
# 사용법 (PowerShell):
#   powershell -ExecutionPolicy Bypass -File install.ps1

$ErrorActionPreference = "Stop"

$RhwpDir = Join-Path $HOME "workspace\rhwp"

function Test-Command($name) {
    return $null -ne (Get-Command $name -ErrorAction SilentlyContinue)
}

Write-Host "=== [1/3] Rust 툴체인 확인 ==="
if ((Test-Command cargo) -or (Test-Path "$HOME\.cargo\bin\cargo.exe")) {
    Write-Host "cargo 있음 — 건너뜀"
} elseif (Test-Command winget) {
    winget install --id Rustlang.Rustup -e --accept-source-agreements --accept-package-agreements
} else {
    Write-Warning "winget 없음 — https://rustup.rs 에서 rustup을 수동 설치하세요"
}
$env:PATH = "$HOME\.cargo\bin;$env:PATH"

Write-Host "=== [2/3] PDF/이미지 도구 확인 ==="
# PDF → PNG: poppler(pdftoppm) 또는 PyMuPDF 중 하나면 충분
if (-not (Test-Command pdftoppm)) {
    if (Test-Command choco)      { choco install poppler -y }
    elseif (Test-Command scoop)  { scoop install poppler }
    elseif (Test-Command pip)    { pip install pymupdf }
    else { Write-Warning "poppler 설치 도구 없음 — 'pip install pymupdf'로 대체 가능" }
}
# 이미지 자르기: Pillow 또는 ImageMagick 중 하나면 충분
if (-not (Test-Command magick)) {
    if (Test-Command pip)        { pip install pillow }
    elseif (Test-Command winget) { winget install --id ImageMagick.ImageMagick -e --accept-source-agreements --accept-package-agreements }
    else { Write-Warning "Pillow/ImageMagick 설치 도구 없음 — 'pip install pillow' 권장" }
}

Write-Host "=== [3/3] rhwp 클론 + 빌드 ==="
if (-not (Test-Path $RhwpDir)) {
    git clone https://github.com/edwardkim/rhwp.git $RhwpDir
}
$RhwpBin = Join-Path $RhwpDir "target\release\rhwp.exe"
if (-not (Test-Path $RhwpBin)) {
    Push-Location $RhwpDir
    cargo build --release
    Pop-Location
}

Write-Host ""
Write-Host "=== 셋업 완료 ==="
if (Test-Path $RhwpBin) { & $RhwpBin --version }
$Py = if (Test-Command python) { "python" } else { "python3" }
$SkillDir = Split-Path -Parent $MyInvocation.MyCommand.Path
& $Py (Join-Path $SkillDir "skills\pdf-to-hwp\helpers\check_deps.py")
Write-Host ""
Write-Host "Claude Code에서 'PDF를 HWP로 변환해줘'라고 요청하면 스킬이 동작합니다."
