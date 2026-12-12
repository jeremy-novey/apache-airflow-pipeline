$ErrorActionPreference = 'Stop'
$scheduler = @(docker ps --filter 'label=com.docker.compose.service=scheduler' --format '{{.Names}}' |
    Where-Object { $_ -match '^airflow_.+-scheduler-\d+$' })
if ($scheduler.Count -ne 1) { throw 'Start the repository Astro scheduler first.' }
$network = docker inspect $scheduler[0] --format '{{range $name, $cfg := .NetworkSettings.Networks}}{{$name}}{{end}}'
$package = (Resolve-Path "$PSScriptRoot/../../airflow/include/repository_intelligence").Path
docker build -q -t ri-dashboard:local $PSScriptRoot
if ($LASTEXITCODE) { throw 'Dashboard build failed.' }

# Transfer only the selected connection over stdin to a private, memory-backed file.
$readConnection = @'
import json
from airflow.models.connection import Connection
c = Connection.get_connection_from_secrets("repository_intelligence_db")
assert c.schema == "repository_intelligence"
print(json.dumps(dict(host=c.host, port=c.port or 5432, dbname=c.schema, user=c.login, password=c.password)))
'@
$settings = $readConnection | docker exec -i $scheduler[0] python -B - | Select-Object -Last 1
if ($LASTEXITCODE -or $settings -notmatch '^\{"host":') { throw 'Cannot read the Airflow database connection.' }
$name = 'ri-dashboard'
docker run -d --rm --name $name --network $network -p 127.0.0.1:8501:8501 -v "${PSScriptRoot}:/app:ro" -v "${package}:/project/include/repository_intelligence:ro" ri-dashboard:local
if ($LASTEXITCODE) { throw 'Dashboard launch failed. Check the container name and port 8501.' }
$settings | docker exec -i $name sh -c 'umask 077 && cat > /dev/shm/db.json'
if ($LASTEXITCODE) {
    docker stop $name
    throw 'Could not initialize the dashboard connection.'
}
Write-Output 'http://127.0.0.1:8501'
