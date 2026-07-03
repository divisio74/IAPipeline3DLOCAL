# ============================================================
#  setup.ps1 — Installe l'environnement de la pipeline
#  Usage :  powershell -ExecutionPolicy Bypass -File .\setup.ps1
# ============================================================
$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
Set-Location $root

Write-Host "=== Pipeline IA : installation de l'environnement ===" -ForegroundColor Cyan

# --- 1) Python 3.10 ---
Write-Host "`n[1/6] Recherche de Python 3.10..." -ForegroundColor Yellow
$py = $null
try { & py -3.10 --version | Out-Null; $py = "py -3.10" } catch { }
if (-not $py) {
    Write-Host "Python 3.10 introuvable (py -3.10). Installe-le depuis python.org." -ForegroundColor Red
    exit 1
}
Write-Host "  OK : $py"

# --- 2) venv ---
Write-Host "`n[2/6] Création du venv .venv..." -ForegroundColor Yellow
if (-not (Test-Path "$root\.venv")) {
    Invoke-Expression "$py -m venv `"$root\.venv`""
}
$pyexe = "$root\.venv\Scripts\python.exe"
& $pyexe -m pip install --upgrade pip setuptools wheel

# --- 3) PyTorch (build CUDA 12.1) ---
Write-Host "`n[3/6] Installation de PyTorch CUDA 12.1 (~2.5 Go)..." -ForegroundColor Yellow
& $pyexe -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cu121

# --- 4) Dépendances Python ---
Write-Host "`n[4/6] Installation des dépendances (requirements.txt)..." -ForegroundColor Yellow
& $pyexe -m pip install -r "$root\requirements.txt"

# --- 5) TripoSR (clone GitHub) ---
Write-Host "`n[5/6] Récupération de TripoSR..." -ForegroundColor Yellow
$tp = "$root\third_party\TripoSR"
if (-not (Test-Path $tp)) {
    New-Item -ItemType Directory -Force "$root\third_party" | Out-Null
    git clone https://github.com/VAST-AI-Research/TripoSR.git $tp
}
# torchmcubes (marching cubes GPU) — requis par TripoSR.
# Nécessite le CUDA Toolkit + MSVC Build Tools pour compiler.
Write-Host "  Installation de torchmcubes (compilation : peut échouer sans CUDA Toolkit)..."
try {
    & $pyexe -m pip install git+https://github.com/tatsy/torchmcubes.git
} catch {
    Write-Host "  [!] torchmcubes non compilé. Installe 'CUDA Toolkit 12.1' + 'Build Tools C++' puis relance cette ligne." -ForegroundColor Red
}

# --- 6) Vérification CUDA ---
Write-Host "`n[6/6] Vérification PyTorch + CUDA..." -ForegroundColor Yellow
& $pyexe -c "import torch; print('torch', torch.__version__, '| CUDA dispo:', torch.cuda.is_available(), '|', (torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'CPU'))"

Write-Host "`n=== Installation terminée ===" -ForegroundColor Green
Write-Host "Active le venv :  .\.venv\Scripts\Activate.ps1"
Write-Host "Puis lance     :  python run.py `"un dragon de feu`""
Write-Host "(Blender doit être installé séparément pour le post-traitement.)"
