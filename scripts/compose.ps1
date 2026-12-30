param([switch]$Full,[switch]$Intelligence,[switch]$Monitoring)
$ErrorActionPreference = "Stop"
Set-Location "$PSScriptRoot/.."
python scripts/setup.py
if($LASTEXITCODE){throw "Setup failed"}
mvn -B -f backend/pom.xml '-Dartifact.name=repomind-compose' package
if($LASTEXITCODE){throw "Gateway build failed"}
$env:BACKEND_DOCKERFILE='Dockerfile.local'
$files=@('-f','compose.yaml')
if($Full){$files+=@('-f','compose.full.yaml')}
if($Intelligence){
  python scripts/model.py
  if($LASTEXITCODE){throw "Model verification failed"}
  $files+=@('-f','compose.intelligence.yaml')
}
if($Monitoring){$files+=@('--profile','monitoring')}
docker compose @files build ai backend frontend
if($LASTEXITCODE){throw "Image build failed"}
docker compose @files up --no-build -d --wait
if($LASTEXITCODE){throw "Compose startup failed"}
