# Abre el puerto del sistema en el Firewall de Windows SOLO para la red local.
# Necesita permisos de administrador (PERMITIR_RED.bat los solicita).
param([string]$Puerto = '8067')
$ErrorActionPreference = 'Stop'

$nombre = "Control de Obras (puerto $Puerto)"
try {
    Get-NetFirewallRule -DisplayName $nombre -ErrorAction SilentlyContinue | Remove-NetFirewallRule
    New-NetFirewallRule -DisplayName $nombre `
        -Direction Inbound -Protocol TCP -LocalPort $Puerto -Action Allow `
        -Profile Any -RemoteAddress LocalSubnet | Out-Null
    Write-Host "Firewall: puerto $Puerto permitido para la red local."
} catch {
    Write-Host "[!] No se pudo configurar el Firewall: $($_.Exception.Message)"
    Write-Host '    Ejecuta PERMITIR_RED.bat y acepta el permiso de administrador.'
    Read-Host 'Enter para continuar'
    exit 1
}
Start-Sleep -Seconds 2
