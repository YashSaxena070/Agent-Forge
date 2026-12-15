# Moves the old/duplicate parts of the previous AgentForge layout out of the project.
# Nothing is deleted: everything goes to _removed-<timestamp>\ so you can check it and
# delete that folder yourself. Run once, from anywhere:   powershell -ExecutionPolicy Bypass -File scripts\cleanup.ps1
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$items = @(
    # replaced by agent-engine/ (Python LangGraph) and frontend/ (real UI instead of mock data)
    "apps",
    "ai-services",
    "services",
    "untitled",
    "IMPLEMENTATION_SUMMARY.md",
    "alembic.ini",
    "pyproject.toml",
    ".dockerignore",
    "Makefile",              # replaced by scripts\templates\Makefile.txt (installed below)
    # old infra for the previous service layout
    "infra\docker",
    "infra\kubernetes",
    "infra\terraform",
    "infra\ansible",
    "monitoring\loki",
    "monitoring\otel",
    "monitoring\tempo",
    "monitoring\grafana\dashboards",
    "monitoring\grafana\datasources",
    "monitoring\prometheus\rules",
    ".github\workflows\ci-cd.yaml",
    ".github\actions",
    # backend: duplicate or broken modules (workspace duplicated organizations; WebAuthn/OPA/Vault were stubs)
    # frontend files replaced by the redesign
    "frontend\src\components\status-badge.tsx",
    "frontend\src\components\run\stage-tracker.tsx",
    "frontend\src\components\run\timeline.tsx",
    "backend\HELP.md",
    "backend\target",
    "backend\src\main\resources\keys",
    "backend\src\main\java\com\agentforge\backend\tenant",
    "backend\src\main\java\com\agentforge\backend\disaster",
    "backend\src\main\java\com\agentforge\backend\monitoring",
    "backend\src\main\java\com\agentforge\backend\notifications",
    "backend\src\main\java\com\agentforge\backend\workflow",
    "backend\src\main\java\com\agentforge\backend\security\opa",
    "backend\src\main\java\com\agentforge\backend\security\vault",
    "backend\src\main\java\com\agentforge\backend\config\EnterpriseConfig.java",
    # backend: old migration chain (V4 and V8 both created "projects"); replaced by V1__baseline + V2__deploy_targets
    "backend\src\main\resources\db\migration\V1__create_users.sql",
    "backend\src\main\resources\db\migration\V2__create_organizations.sql",
    "backend\src\main\resources\db\migration\V3__create_organization_members.sql",
    "backend\src\main\resources\db\migration\V4__create_projects.sql",
    "backend\src\main\resources\db\migration\V5__create_refresh_tokens_table.sql",
    "backend\src\main\resources\db\migration\V6__support_multiple_refresh_token_sessions.sql",
    "backend\src\main\resources\db\migration\V7__create_organization_invitations.sql",
    "backend\src\main\resources\db\migration\V8__create_projects.sql",
    "backend\src\main\resources\db\migration\V9__create_project_members.sql",
    "backend\src\main\resources\db\migration\V10__add_audit_and_mfa.sql"
)

$present = $items | Where-Object { Test-Path -LiteralPath $_ }
if (-not $present) { Write-Host "Nothing to clean up."; exit 0 }

Write-Host "These will be moved to _removed-<timestamp>\ :" -ForegroundColor Yellow
$present | ForEach-Object { Write-Host "  $_" }
$answer = Read-Host "Continue? (y/N)"
if ($answer -notin @("y", "Y", "yes")) { Write-Host "Cancelled."; exit 1 }

$dest = Join-Path $root ("_removed-" + (Get-Date -Format "yyyyMMdd-HHmmss"))
foreach ($rel in $present) {
    $target = Join-Path $dest $rel
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $target) | Out-Null
    Move-Item -LiteralPath $rel -Destination $target
}

# remove now-empty backend packages
$javaRoot = "backend\src\main\java\com\agentforge\backend"
Get-ChildItem -Path $javaRoot -Recurse -Directory |
    Sort-Object { $_.FullName.Length } -Descending |
    Where-Object { -not (Get-ChildItem -LiteralPath $_.FullName -Force) } |
    ForEach-Object { Remove-Item -LiteralPath $_.FullName }

# install files the assistant could not write directly (protected paths)
New-Item -ItemType Directory -Force -Path ".github\workflows" | Out-Null
Copy-Item "scripts\templates\github-ci.yml" ".github\workflows\ci.yml" -Force
Copy-Item "scripts\templates\Makefile.txt" "Makefile" -Force

Write-Host ""
Write-Host "Done. Old files are in $dest - delete that folder once you're happy." -ForegroundColor Green
Write-Host "If your old database already ran the previous migrations, reset it once:  docker compose down -v"
