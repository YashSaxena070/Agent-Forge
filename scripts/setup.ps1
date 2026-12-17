# AgentForge first-time setup for Windows (PowerShell 5.1+).
# Creates .env with strong random secrets and asks which LLM to use.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

function New-Secret([int]$bytes) {
    $buf = New-Object byte[] $bytes
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($buf)
    return [Convert]::ToBase64String($buf)
}
function New-Token([int]$bytes) {
    return (New-Secret $bytes).Replace("+", "A").Replace("/", "B").Replace("=", "")
}

if (Test-Path .env) {
    $backup = ".env.backup-" + (Get-Date -Format "yyyyMMdd-HHmmss")
    Copy-Item .env $backup
    Write-Host "Existing .env saved as $backup"
}

Write-Host ""
Write-Host "Which LLM should the agents use?"
Write-Host "  1) Google Gemini  - free key from https://aistudio.google.com/apikey (recommended)"
Write-Host "  2) Groq           - free key from https://console.groq.com/keys"
Write-Host "  3) Ollama         - runs on this PC, no key (needs https://ollama.com)"
$choice = Read-Host "Choose 1, 2 or 3 [1]"
$provider = "gemini"; $baseUrl = ""; $key = ""
switch ($choice) {
    "2" { $provider = "groq"; $key = Read-Host "Groq API key" }
    "3" { $provider = "ollama"; $baseUrl = "http://host.docker.internal:11434/v1"
          Write-Host "Remember to run:  ollama pull qwen2.5-coder:7b" }
    default { $key = Read-Host "Gemini API key" }
}

$values = @{
    "POSTGRES_PASSWORD"  = New-Token 24
    "ENCRYPTION_KEY"     = New-Secret 32
    "INTERNAL_API_TOKEN" = New-Token 36
    "GRAFANA_ADMIN_PASSWORD" = New-Token 16
    "LLM_PROVIDER"       = $provider
    "LLM_API_KEY"        = $key
    "LLM_BASE_URL"       = $baseUrl
}
$lines = Get-Content .env.example | ForEach-Object {
    if ($_ -match '^([A-Z_]+)=' -and $values.ContainsKey($Matches[1])) { "$($Matches[1])=$($values[$Matches[1]])" } else { $_ }
}
[System.IO.File]::WriteAllLines((Join-Path $root ".env"), $lines)

Write-Host ""
Write-Host ".env created. Next:" -ForegroundColor Green
Write-Host "  docker compose up -d --build"
Write-Host "  open http://localhost:3000"
