<#
Démarre tout ce qu'il faut pour développer en local :
  1. Docker Desktop (si pas déjà lancé)
  2. Le conteneur Postgres/pgvector (créé s'il n'existe pas, démarré s'il est arrêté)
  3. Attend que Postgres accepte les connexions
  4. Lance uvicorn (via le venv du projet) avec --reload

Usage : .\scripts\dev-up.ps1
#>

$root = Split-Path -Parent $PSScriptRoot
$containerName = "pgvector"

function Test-DockerReady {
    docker info 2>$null 1>$null
    return $LASTEXITCODE -eq 0
}

# 1. Docker Desktop
if (-not (Test-DockerReady)) {
    Write-Host "Démarrage de Docker Desktop..."
    $dockerDesktop = "$env:ProgramFiles\Docker\Docker\Docker Desktop.exe"
    if (-not (Test-Path $dockerDesktop)) {
        throw "Docker Desktop introuvable à $dockerDesktop. Ajustez le chemin dans ce script."
    }
    Start-Process $dockerDesktop

    $elapsed = 0
    $timeoutSec = 90
    while (-not (Test-DockerReady)) {
        if ($elapsed -ge $timeoutSec) {
            throw "Docker Desktop n'a pas démarré après $timeoutSec secondes."
        }
        Start-Sleep -Seconds 2
        $elapsed += 2
    }
}
Write-Host "Docker est prêt."

# 2. Conteneur pgvector
$existing = docker ps -a --filter "name=^/$containerName`$" --format "{{.Names}}"

if (-not $existing) {
    Write-Host "Création du conteneur $containerName..."
    $envPath = Join-Path $root ".env"
    if (-not (Test-Path $envPath)) {
        throw "Fichier .env introuvable à $envPath"
    }
    $envContent = Get-Content $envPath -Raw
    if ($envContent -notmatch 'DATABASE_URL=postgresql://([^:]+):([^@]+)@[^/]+/(\S+)') {
        throw "DATABASE_URL introuvable ou mal formée dans .env"
    }
    $pgUser = $Matches[1]
    $pgPassword = $Matches[2]
    $pgDb = $Matches[3]

    docker run -d --name $containerName `
        -e POSTGRES_USER=$pgUser `
        -e POSTGRES_PASSWORD=$pgPassword `
        -e POSTGRES_DB=$pgDb `
        -p 5432:5432 -v pgdata:/var/lib/postgresql pgvector/pgvector:pg18 | Out-Null
}
else {
    $running = docker ps --filter "name=^/$containerName`$" --format "{{.Names}}"
    if (-not $running) {
        Write-Host "Démarrage du conteneur $containerName..."
        docker start $containerName | Out-Null
    }
    else {
        Write-Host "Le conteneur $containerName tourne déjà."
    }
}

# 3. Attendre que Postgres accepte les connexions
Write-Host "Attente de Postgres..."
$ready = $false
for ($i = 0; $i -lt 30; $i++) {
    docker exec $containerName pg_isready -U postgres 2>$null 1>$null
    if ($LASTEXITCODE -eq 0) { $ready = $true; break }
    Start-Sleep -Seconds 1
}
if (-not $ready) {
    throw "Postgres n'a pas répondu à temps."
}
Write-Host "Postgres prêt."

# 4. Lancer l'API
$pythonExe = Join-Path $root "venv\Scripts\python.exe"
if (-not (Test-Path $pythonExe)) {
    throw "venv introuvable à $pythonExe. Créez-le avec : python -m venv venv"
}
Set-Location $root
& $pythonExe -m uvicorn app.main:app --reload
