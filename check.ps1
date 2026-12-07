# DCITP Windows check: venv -> dependencies (mirror fallback) -> database -> migrations -> tests.
# Put this file next to manage.py and run it with run_check.bat. Output goes to check_report.txt (no secrets are printed).
$ErrorActionPreference = "Continue"
$env:PYTHONUTF8 = "1"
Set-Location $PSScriptRoot
Start-Transcript -Path "check_report.txt" -Force | Out-Null

function Step($name) { Write-Host ""; Write-Host "=== $name ===" }
function Finish($code) {
    Write-Host ""
    Write-Host "Report saved to check_report.txt - please send that file."
    Stop-Transcript | Out-Null
    exit $code
}
function Load-DotEnv($path) {
    if (-not (Test-Path $path)) { return }
    foreach ($line in Get-Content $path -Encoding UTF8) {
        $t = $line.Trim()
        if ($t -eq "" -or $t.StartsWith("#") -or -not $t.Contains("=")) { continue }
        $i = $t.IndexOf("=")
        $k = $t.Substring(0, $i).Trim()
        $v = $t.Substring($i + 1).Trim()
        if ($v.Length -ge 2 -and $v[0] -eq $v[$v.Length - 1] -and ($v[0] -eq '"' -or $v[0] -eq "'")) { $v = $v.Substring(1, $v.Length - 2) }
        if (-not [Environment]::GetEnvironmentVariable($k, "Process")) { [Environment]::SetEnvironmentVariable($k, $v, "Process") }
    }
}

if (-not (Test-Path "manage.py")) { Write-Host "manage.py not found. Put check.ps1 and run_check.bat in the project folder (next to manage.py)."; Finish 1 }
$py = ".venv\Scripts\python.exe"

Step "System"
python --version
Write-Host ("Windows: " + [System.Environment]::OSVersion.Version)

if (-not (Test-Path $py)) { Step "Creating venv"; python -m venv .venv }
if (-not (Test-Path $py)) { Write-Host "venv creation failed (is Python installed and on PATH?)"; Finish 1 }

Step "Installing dependencies"
$mirrors = @("", "https://mirror-pypi.runflare.com/simple", "https://pypi.tuna.tsinghua.edu.cn/simple/")
$ok = $false
foreach ($m in $mirrors) {
    if ($m -eq "") {
        Write-Host "Trying default PyPI..."
        & $py -m pip install --default-timeout=30 --retries 1 -r requirements.txt
    } else {
        Write-Host "Trying mirror $m ..."
        & $py -m pip install --default-timeout=60 --retries 2 -r requirements.txt -i $m
    }
    & $py -c "import django, rest_framework, psycopg, argon2, jwt, cryptography, dns, segno, redis" 2>$null
    if ($LASTEXITCODE -eq 0) { $ok = $true; break }
}
if (-not $ok) {
    Write-Host "DEPENDENCY INSTALL FAILED with every source. Use the offline wheels method (pip download on a machine with internet)."
    Finish 1
}
& $py -c "import django; print('Django', django.get_version())"

if (-not (Test-Path ".env")) { Step "Creating .env"; & $py scripts\gen_dev_env.py }
Load-DotEnv ".env"

Step "Database"
$dockerOk = $false
if (Get-Command docker -ErrorAction SilentlyContinue) {
    docker compose up -d db
    for ($i = 0; $i -lt 30; $i++) {
        docker compose exec -T db pg_isready -U dcitp 2>$null | Out-Null
        if ($LASTEXITCODE -eq 0) { $dockerOk = $true; break }
        Start-Sleep -Seconds 2
    }
    docker compose ps
    if (-not $dockerOk) { Write-Host "Docker database did not become ready." }
} else {
    Write-Host "Docker not found. A PostgreSQL server with role/database 'dcitp' must already exist (see README)."
}

Step "makemigrations"
& $py manage.py makemigrations accounts audit workflow identity business channels activity notifications complaints reports partners adminops
if ($LASTEXITCODE -ne 0) { Write-Host "makemigrations FAILED"; Finish 1 }

Step "migrate"
& $py manage.py migrate
if ($LASTEXITCODE -ne 0) { Write-Host "migrate FAILED (database connection problem?)"; Finish 1 }

Step "audit_install_triggers"
& $py manage.py audit_install_triggers
Step "seed_roles"
& $py manage.py seed_roles

Step "Tests (may take several minutes)"
& $py manage.py test apps --noinput
$testCode = $LASTEXITCODE
Write-Host ""
if ($testCode -eq 0) { Write-Host "RESULT: ALL TESTS PASSED" } else { Write-Host "RESULT: TESTS FAILED (exit code $testCode)" }
Finish $testCode
