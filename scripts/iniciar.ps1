# Lanzador de un clic: abre Docker Desktop (si hace falta), levanta el sistema
# y abre el navegador cuando la página ya responde.
$ErrorActionPreference = 'Continue'
$proyecto = Split-Path -Parent $PSScriptRoot
Set-Location $proyecto
$Host.UI.RawUI.WindowTitle = 'Control de Obras - Iniciando...'

# Puerto desde .env (WEB_PORT); por defecto 8067
$puerto = '8067'
$linea = Get-Content (Join-Path $proyecto '.env') -ErrorAction SilentlyContinue |
    Where-Object { $_ -match '^\s*WEB_PORT\s*=\s*(\d+)' } | Select-Object -First 1
if ($linea -match '(\d+)\s*$') { $puerto = $Matches[1] }
# IP de esta PC en la red local (Wi-Fi o cable), para entrar también desde otras PC
$ip = Get-NetAdapter -Physical -ErrorAction SilentlyContinue | Where-Object Status -eq 'Up' |
    ForEach-Object { Get-NetIPAddress -InterfaceIndex $_.ifIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue } |
    Where-Object { $_.IPAddress -notlike '169.254.*' } |
    Select-Object -ExpandProperty IPAddress -First 1
if (-not $ip) { $ip = 'localhost' }
$url = if ($puerto -eq '80') { "http://$ip" } else { "http://${ip}:$puerto" }

# Firewall: abrir el puerto para la red local una sola vez (pide permiso de administrador)
$regla = "Control de Obras (puerto $puerto)"
netsh advfirewall firewall show rule name="$regla" *> $null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Abriendo el puerto $puerto en el Firewall (acepta el permiso de administrador)..."
    Start-Process powershell -Verb RunAs -Wait -ArgumentList @(
        '-NoProfile', '-ExecutionPolicy', 'Bypass',
        '-File', "`"$PSScriptRoot\permitir_red.ps1`"", '-Puerto', $puerto)
}

function Test-Docker { docker info *> $null; return ($LASTEXITCODE -eq 0) }

# 1) Docker Desktop
if (-not (Test-Docker)) {
    Write-Host 'Abriendo Docker Desktop...'
    $rutas = @(
        "$env:LOCALAPPDATA\Programs\DockerDesktop\Docker Desktop.exe",
        "$env:ProgramFiles\Docker\Docker\Docker Desktop.exe"
    )
    $exe = $rutas | Where-Object { Test-Path $_ } | Select-Object -First 1
    if (-not $exe) { Write-Host 'No encontre Docker Desktop instalado.' -ForegroundColor Red; Read-Host 'Enter para salir'; exit 1 }
    Start-Process $exe
    Write-Host -NoNewline 'Esperando a que Docker este listo'
    $limite = (Get-Date).AddMinutes(3)
    while (-not (Test-Docker)) {
        if ((Get-Date) -gt $limite) { Write-Host "`nDocker no arranco a tiempo." -ForegroundColor Red; Read-Host 'Enter para salir'; exit 1 }
        Write-Host -NoNewline '.'; Start-Sleep -Seconds 3
    }
    Write-Host ' listo.'
}

# 2) PRIMERA VEZ en este equipo: construir, restaurar los datos del traslado y crear accesos directos
$marca = Join-Path $proyecto '.instalado'
if (-not (Test-Path $marca)) {
    Write-Host 'Primera vez en este equipo: preparando el sistema (puede tardar unos minutos)...' -ForegroundColor Yellow
    docker compose build
    if ($LASTEXITCODE -ne 0) { Write-Host 'Error al construir el sistema.' -ForegroundColor Red; Read-Host 'Enter para salir'; exit 1 }
    $respaldo = Get-ChildItem (Join-Path $proyecto 'respaldos') -Filter 'respaldo_*.tar.gz' -ErrorAction SilentlyContinue |
        Sort-Object Name -Descending | Select-Object -First 1
    if ($respaldo) {
        Write-Host "Cargando los datos del traslado ($($respaldo.Name))..."
        & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'restaurar.ps1') -Archivo $respaldo.FullName
        if ($LASTEXITCODE -ne 0) { Write-Host 'No se pudieron cargar los datos.' -ForegroundColor Red; Read-Host 'Enter para salir'; exit 1 }
    }
    # Accesos directos: Escritorio y arranque automatico con Windows
    $ws = New-Object -ComObject WScript.Shell
    $bat = Join-Path $proyecto 'Iniciar Control de Obras.bat'
    $icono = @("$env:LOCALAPPDATA\Programs\DockerDesktop\Docker Desktop.exe", "$env:ProgramFiles\Docker\Docker\Docker Desktop.exe") |
        Where-Object { Test-Path $_ } | Select-Object -First 1
    foreach ($destino in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Startup'))) {
        $s = $ws.CreateShortcut((Join-Path $destino 'Control de Obras.lnk'))
        $s.TargetPath = $bat
        $s.WorkingDirectory = $proyecto
        if ($icono) { $s.IconLocation = "$icono,0" }
        $s.Save()
    }
    Set-Content -Path $marca -Value (Get-Date -Format s) -Encoding ASCII
    Write-Host 'Instalacion lista: acceso directo en el Escritorio y arranque automatico con Windows.' -ForegroundColor Green
}

# 3) Sistema (contenedores)
Write-Host 'Iniciando Control de Obras...'
docker compose up -d
if ($LASTEXITCODE -ne 0) { Write-Host 'Error al iniciar los contenedores (revisa que el puerto no este ocupado).' -ForegroundColor Red; Read-Host 'Enter para salir'; exit 1 }

# 4) Esperar a que la web responda y abrir el navegador
Write-Host -NoNewline 'Esperando la pagina'
$limite = (Get-Date).AddMinutes(2)
do {
    try { Invoke-WebRequest $url -UseBasicParsing -TimeoutSec 3 | Out-Null; $ok = $true }
    catch { $ok = $null -ne $_.Exception.Response }   # cualquier respuesta HTTP (p. ej. login) vale
    if (-not $ok) { Write-Host -NoNewline '.'; Start-Sleep -Seconds 2 }
} until ($ok -or (Get-Date) -gt $limite)
Write-Host ''

Start-Process $url

# Acceso directo con la dirección de red, para copiarlo a la otra PC
$escritorio = [Environment]::GetFolderPath('Desktop')
Set-Content -Path (Join-Path $escritorio 'Control de Obras (otra PC).url') -Encoding ASCII -Value "[InternetShortcut]`r`nURL=$url"

Write-Host ''
Write-Host "Listo. Direccion del sistema: $url" -ForegroundColor Green
Write-Host 'En la otra PC abre esa direccion en el navegador, o copia alli el'
Write-Host 'acceso directo "Control de Obras (otra PC)" de tu Escritorio.'
Start-Sleep -Seconds 8
