# Muestra las direcciones para entrar al sistema desde otras PC de la red local.
param([string]$Puerto = '8067')

# Solo tarjetas físicas conectadas (Wi-Fi o cable): descarta VPN, WSL, Docker, etc.
$fisicas = Get-NetAdapter -Physical -ErrorAction SilentlyContinue | Where-Object Status -eq 'Up'
$ips = $fisicas | ForEach-Object {
        Get-NetIPAddress -InterfaceIndex $_.ifIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue
    } |
    Where-Object { $_.IPAddress -notlike '169.254.*' } |
    Select-Object -ExpandProperty IPAddress

Write-Host ''
Write-Host '=========================================================='
Write-Host '  DIRECCION PARA ENTRAR DESDE OTRA PC DE LA RED:'
foreach ($ip in $ips) { Write-Host "     http://${ip}:$Puerto" }
Write-Host "     http://$($env:COMPUTERNAME):$Puerto   (por nombre de equipo)"
Write-Host ''
Write-Host '  En ESTA PC tambien funciona: http://localhost:' -NoNewline; Write-Host $Puerto
Write-Host '=========================================================='
