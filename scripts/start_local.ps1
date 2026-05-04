$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $projectRoot

$condaExe = "D:\ProgramData\miniconda3\Scripts\conda.exe"

if (-not (Test-Path $condaExe)) {
  throw "Conda executable not found at $condaExe"
}

Write-Host "Starting ComfyUI Web service with conda env: comfyui"
& $condaExe run -n comfyui python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
