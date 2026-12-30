$ErrorActionPreference='Stop'
Set-Location "$PSScriptRoot/.."
$env:APP_ENV='development'
$env:SERVICE_KEY=[guid]::NewGuid().ToString('N')
$env:PYTHONPATH="$PWD/.deps"
$ai=Start-Process python -ArgumentList '-m uvicorn main:app --app-dir ai-service --no-access-log' -WindowStyle Hidden -PassThru -RedirectStandardError ai.log
$api=Start-Process java -ArgumentList '-jar backend/target/repomind-1.jar' -WindowStyle Hidden -PassThru -RedirectStandardOutput gateway.log
try {
 for($i=0;$i -lt 90;$i++){
  if($api.HasExited -or $ai.HasExited){throw "Startup failed. Check gateway.log and ai.log"}
  if((curl.exe -s http://127.0.0.1:8080/actuator/health) -match "UP"){break}
  Start-Sleep 1
 }
 Set-Location frontend
 npm start
} finally {
 if(!$ai.HasExited){$ai.Kill()}
 if(!$api.HasExited){$api.Kill()}
}
