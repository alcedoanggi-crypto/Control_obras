#!/bin/sh
# Servicio «respaldo» (docker-compose): copia de seguridad de la base de datos y de los
# logos/fotos en /respaldos (carpeta «respaldos» del proyecto, en el disco de la PC).
#  - Automática: cada VIERNES desde la HORA_RESPALDO (una por viernes; si la PC estaba
#    apagada a esa hora, se hace en cuanto se encienda ese mismo viernes).
#  - Manual: cuando la web crea /respaldos/.solicitud («Generar respaldo ahora»).
# Se conservan los respaldos de los últimos DIAS_CONSERVAR días.
HORA_RESPALDO="${HORA_RESPALDO:-8}"
DIAS_CONSERVAR="${DIAS_CONSERVAR:-180}"
DESTINO=/respaldos
LOG="$DESTINO/registro.log"
export PGPASSWORD="$POSTGRES_PASSWORD"
mkdir -p "$DESTINO"

log() { echo "$(date '+%d/%m/%Y %H:%M:%S') | $*" >> "$LOG"; }

respaldar() {
    tipo="$1"
    nombre="respaldo_$(date '+%Y-%m-%d_%H%M')_${tipo}.tar.gz"
    tmp=$(mktemp -d)
    if pg_dump -h db -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc -f "$tmp/base_de_datos.dump" 2> "$tmp/error.txt"; then
        mkdir -p "$tmp/uploads" && cp -r /uploads/. "$tmp/uploads/" 2>/dev/null
        if tar -czf "$DESTINO/.$nombre.parcial" -C "$tmp" base_de_datos.dump uploads; then
            mv "$DESTINO/.$nombre.parcial" "$DESTINO/$nombre"
            tam=$(du -h "$DESTINO/$nombre" | cut -f1)
            log "OK    | $tipo | $nombre | $tam"
        else
            rm -f "$DESTINO/.$nombre.parcial"
            log "ERROR | $tipo | no se pudo comprimir el respaldo"
        fi
    else
        log "ERROR | $tipo | pg_dump: $(head -c 300 "$tmp/error.txt")"
    fi
    rm -rf "$tmp"
    # Limpieza: respaldos de más de DIAS_CONSERVAR días
    find "$DESTINO" -maxdepth 1 -name 'respaldo_*.tar.gz' -mtime +"$DIAS_CONSERVAR" -exec rm -f {} \;
}

log "INFO  | servicio de respaldo iniciado (automático: viernes desde las ${HORA_RESPALDO}:00)"
while true; do
    if [ -f "$DESTINO/.solicitud" ]; then
        rm -f "$DESTINO/.solicitud"
        respaldar manual
    fi
    # %u = 5 → viernes
    hora=$(date +%H); hora=${hora#0}
    if [ "$(date +%u)" = "5" ] && [ "${hora:-0}" -ge "$HORA_RESPALDO" ]; then
        if ! ls "$DESTINO"/respaldo_"$(date +%Y-%m-%d)"_*_auto.tar.gz >/dev/null 2>&1; then
            respaldar auto
        fi
    fi
    sleep 30
done
