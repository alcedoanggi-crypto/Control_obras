# Restaura un respaldo (base de datos + logos y fotos) en este equipo.
# Uso: powershell -ExecutionPolicy Bypass -File scripts\restaurar.ps1 [-Archivo respaldos\respaldo_....tar.gz]
# Sin -Archivo usa el respaldo mas reciente de la carpeta «respaldos».
# OJO: reemplaza los datos actuales del sistema por los del respaldo.
param([string]$Archivo = '')
$ErrorActionPreference = 'Continue'
$proyecto = Split-Path -Parent $PSScriptRoot
Set-Location $proyecto

if (-not $Archivo) {
    $f = Get-ChildItem (Join-Path $proyecto 'respaldos') -Filter 'respaldo_*.tar.gz' -ErrorAction SilentlyContinue |
        Sort-Object Name -Descending | Select-Object -First 1
    if (-not $f) { Write-Host 'No hay respaldos en la carpeta respaldos.' -ForegroundColor Red; exit 1 }
    $Archivo = $f.FullName
}
$Archivo = (Resolve-Path $Archivo).Path
$nombre = Split-Path $Archivo -Leaf
$carpeta = Split-Path $Archivo -Parent
Write-Host "Restaurando $nombre ..."

# 1) Base de datos encendida y lista; la web detenida mientras se restaura
docker compose up -d db | Out-Null
$limite = (Get-Date).AddMinutes(2)
do {
    docker compose exec -T db sh -c 'pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB"' *> $null
    $listo = ($LASTEXITCODE -eq 0)
    if (-not $listo) { Start-Sleep -Seconds 2 }
} until ($listo -or (Get-Date) -gt $limite)
if (-not $listo) { Write-Host 'La base de datos no arranco.' -ForegroundColor Red; exit 1 }
docker compose stop web *> $null

# 2) Restaurar base de datos y archivos (dentro de un contenedor con pg_restore)
$cmd = 'set -e; mkdir -p /tmp/r; tar -xzf "/r/' + $nombre + '" -C /tmp/r; ' +
       'export PGPASSWORD="$POSTGRES_PASSWORD"; ' +
       'pg_restore -h db -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner /tmp/r/base_de_datos.dump; ' +
       'rm -rf /u/logos /u/fotos; mkdir -p /u/logos /u/fotos; ' +
       'if [ -d /tmp/r/uploads ]; then cp -r /tmp/r/uploads/. /u/; fi; chown -R 1000:1000 /u; echo RESTAURADO'
docker compose run --rm --no-deps -T --entrypoint sh `
    -v "${carpeta}:/r:ro" -v 'control-obras_uploads:/u' respaldo -c $cmd
if ($LASTEXITCODE -ne 0) { Write-Host 'Error al restaurar el respaldo.' -ForegroundColor Red; exit 1 }
Write-Host "Datos restaurados desde $nombre" -ForegroundColor Green
exit 0
