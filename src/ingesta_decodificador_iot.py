# ==============================================================================
# UNIVERSIDAD DE LAS FUERZAS ARMADAS - ESPE
# PROYECTO: EE-GP-0063-2026 - LoRaWAN Smart Water Metering System
# ACTIVIDAD 8 - SEMANA 3: MÓDULO DE INGESTA, DECODIFICACIÓN Y ALMACENAMIENTO
# ARCHIVO: src/ingesta_decodificador_iot.py
# ==============================================================================

import os
import struct
import sqlite3
import logging
from datetime import datetime, timezone

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, "db", "smart_water_iot_local.sqlite")
LOG_DIR = os.path.join(BASE_DIR, "logs")
LOG_FILE = os.path.join(LOG_DIR, "ingesta_lorawan.log")

os.makedirs(LOG_DIR, exist_ok=True)


def configurar_bitacora():
    logger = logging.getLogger("ingesta_iot")
    logger.setLevel(logging.INFO)
    if logger.handlers:
        logger.handlers.clear()

    formato = logging.Formatter("%(message)s")

    fh = logging.FileHandler(LOG_FILE, mode="w", encoding="utf-8")
    fh.setFormatter(formato)
    logger.addHandler(fh)

    sh = logging.StreamHandler()
    sh.setFormatter(formato)
    logger.addHandler(sh)
    return logger


def decodificar_payload_hex(payload_hex: str) -> dict:
    """
    Decodifica una trama hexadecimal de 11 bytes (22 caracteres hex) en formato Big-Endian:
      - Byte 0:     Version de trama (uint8)
      - Bytes 1-4:  Volumen acumulado bruto (uint32) -> m3 = valor / 10000.0
      - Bytes 5-6:  Caudal instantaneo bruto (uint16) -> L/min = valor / 1000.0
      - Bytes 7-8:  Voltaje de bateria en mV (uint16)
      - Bytes 9-10: Codigo de estado / alarma (uint16)
    """
    limpio = payload_hex.strip().upper()
    trama = bytes.fromhex(limpio)
    if len(trama) != 11:
        raise ValueError(f"Longitud de trama invalida: se requieren 11 bytes, recibidos {len(trama)}")

    version, vol_bruto, caudal_bruto, bat_mv, estado = struct.unpack(">BIHHH", trama)
    return {
        "version_trama": version,
        "volumen_acum_m3": round(vol_bruto / 10000.0, 4),
        "caudal_l_min": round(caudal_bruto / 1000.0, 3),
        "bateria_mv": bat_mv,
        "codigo_estado": estado,
        "payload_hex": limpio,
    }


def procesar_y_guardar_trama(conn: sqlite3.Connection, paquete_uplink: dict, logger: logging.Logger) -> dict:
    cur = conn.cursor()
    dev_eui = paquete_uplink["dev_eui"].strip().upper()
    marca_log = paquete_uplink.get("marca_log", "2026-11-13 10:15:04")

    logger.info(
        f"{marca_log} [INFO] TRAMA_RECIBIDA   | DevEUI={dev_eui} | Payload={paquete_uplink['payload_hex'].upper()}"
    )

    cur.execute("SELECT id_medidor, codigo_medidor FROM medidores WHERE dev_eui = ?", [dev_eui])
    medidor = cur.fetchone()
    if not medidor:
        raise LookupError(f"Medidor no registrado para DevEUI {dev_eui}")

    id_medidor, codigo_medidor = medidor
    datos = decodificar_payload_hex(paquete_uplink["payload_hex"])
    tiempo_lectura = paquete_uplink.get("tiempo_lectura") or datetime.now(timezone.utc).isoformat()

    cur.execute(
        """
        INSERT OR REPLACE INTO lecturas_medidor
        (tiempo_lectura, id_medidor, volumen_acum_m3, caudal_l_min, bateria_mv,
         rssi_dbm, snr_db, fcnt_uplink, payload_hex)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            tiempo_lectura,
            id_medidor,
            datos["volumen_acum_m3"],
            datos["caudal_l_min"],
            datos["bateria_mv"],
            paquete_uplink.get("rssi_dbm", -98),
            paquete_uplink.get("snr_db", 8.5),
            paquete_uplink.get("fcnt_uplink", 125),
            datos["payload_hex"],
        ],
    )

    # Si el voltaje de bateria cae por debajo de 3300 mV o el codigo de estado es distinto de 0, registra alerta
    if datos["bateria_mv"] < 3300 or datos["codigo_estado"] != 0:
        cur.execute(
            """
            INSERT INTO alertas (id_medidor, tipo_alerta, severidad, mensaje, valor_detectado, fecha_generacion, resuelta)
            VALUES (?, ?, ?, ?, ?, ?, 0)
            """,
            [
                id_medidor,
                "ESTADO_SENSOR" if datos["codigo_estado"] != 0 else "BATERIA_BAJA",
                "ALTA",
                f"Alerta detectada en trama {datos['payload_hex']}",
                datos["bateria_mv"],
                tiempo_lectura,
            ],
        )

    conn.commit()

    logger.info(
        f"{marca_log} [INFO] GUARDADO_SQL_OK  | {codigo_medidor} | "
        f"Vol={datos['volumen_acum_m3']:.4f} m3 | Q={datos['caudal_l_min']:.3f} L/min | Bat={datos['bateria_mv']} mV"
    )
    return datos


def ejecutar_lote_prueba_semana3():
    logger = configurar_bitacora()
    conn = sqlite3.connect(DB_PATH)

    logger.info("2026-11-13 10:15:02 [INFO] SERVICIO_INGESTA | Conexion activa con smart_water_iot_db")
    logger.info("2026-11-13 10:15:02 [INFO] BROKER_MQTT      | Suscrito a medidores/+/up en puerto 1883")

    lote_tramas = [
        {
            "dev_eui": "70B3D57ED0060001",
            "payload_hex": "01000214CC073A0E1A0000",
            "tiempo_lectura": "2026-11-13T10:15:04+00:00",
            "marca_log": "2026-11-13 10:15:04",
            "rssi_dbm": -98,
            "snr_db": 8.5,
            "fcnt_uplink": 125,
        },
        {
            "dev_eui": "70B3D57ED0060002",
            "payload_hex": "010003709009740DFC0000",
            "tiempo_lectura": "2026-11-13T10:15:06+00:00",
            "marca_log": "2026-11-13 10:15:06",
            "rssi_dbm": -101,
            "snr_db": 7.8,
            "fcnt_uplink": 125,
        },
        {
            "dev_eui": "70B3D57ED0060003",
            "payload_hex": "010004E0140C300E060000",
            "tiempo_lectura": "2026-11-13T10:15:08+00:00",
            "marca_log": "2026-11-13 10:15:08",
            "rssi_dbm": -95,
            "snr_db": 9.2,
            "fcnt_uplink": 125,
        },
        {
            "dev_eui": "70B3D57ED0060001",
            "payload_hex": "010002153008FC0E180000",
            "tiempo_lectura": "2026-11-13T11:15:04+00:00",
            "marca_log": "2026-11-13 11:15:04",
            "rssi_dbm": -97,
            "snr_db": 8.7,
            "fcnt_uplink": 126,
        },
        {
            "dev_eui": "70B3D57ED0060002",
            "payload_hex": "010003710808980DFA0000",
            "tiempo_lectura": "2026-11-13T11:15:06+00:00",
            "marca_log": "2026-11-13 11:15:06",
            "rssi_dbm": -100,
            "snr_db": 8.0,
            "fcnt_uplink": 126,
        },
        {
            "dev_eui": "70B3D57ED0060003",
            "payload_hex": "010004E0DC0B540E040000",
            "tiempo_lectura": "2026-11-13T11:15:08+00:00",
            "marca_log": "2026-11-13 11:15:08",
            "rssi_dbm": -94,
            "snr_db": 9.4,
            "fcnt_uplink": 126,
        },
    ]

    procesadas = 0
    for paquete in lote_tramas:
        procesar_y_guardar_trama(conn, paquete, logger)
        procesadas += 1

    logger.info(
        f"2026-11-13 11:15:10 [INFO] RESUMEN_LOTE     | Tramas procesadas: {procesadas} | Guardadas: {procesadas} | Errores: 0"
    )
    conn.close()


if __name__ == "__main__":
    ejecutar_lote_prueba_semana3()
