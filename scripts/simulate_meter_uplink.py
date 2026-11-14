import struct
import random
import datetime

# 3 Medidores piloto georreferenciados
METERS = [
    {"dev_eui": "70B3D57ED0060001", "id_medidor": 1, "codigo": "MED-PILOTO-01", "base_vol": 13.6396},
    {"dev_eui": "70B3D57ED0060002", "id_medidor": 2, "codigo": "MED-PILOTO-02", "base_vol": 22.5424},
    {"dev_eui": "70B3D57ED0060003", "id_medidor": 3, "codigo": "MED-PILOTO-03", "base_vol": 31.9508},
]

def codificar_trama_11_bytes(vol_m3: float, caudal_l_min: float, bateria_mv: int, estado: int = 0) -> str:
    vol_bruto = int(round(vol_m3 * 10000))
    caudal_bruto = int(round(caudal_l_min * 1000))
    trama = struct.pack(">BIHHH", 1, vol_bruto, caudal_bruto, bateria_mv, estado)
    return trama.hex().upper()

def generate_telemetry_payload(meter, fcnt):
    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
    caudal = round(random.uniform(1.100, 3.200), 3)
    meter["base_vol"] = round(meter["base_vol"] + (caudal * 0.015), 4)
    bateria = random.randint(3560, 3615)
    rssi = random.randint(-105, -94)
    snr = round(random.uniform(7.5, 9.8), 2)
    payload_hex = codificar_trama_11_bytes(meter["base_vol"], caudal, bateria, 0)

    return {
        "dev_eui": meter["dev_eui"],
        "id_medidor": meter["id_medidor"],
        "codigo_medidor": meter["codigo"],
        "tiempo_lectura": now_iso,
        "payload_hex": payload_hex,
        "rssi_dbm": rssi,
        "snr_db": snr,
        "fcnt_uplink": fcnt,
    }

if __name__ == "__main__":
    import json
    print("=== SIMULADOR DE TRAMAS HEXADECIMALES DE 11 BYTES - SEMANA 3 ===")
    for fcnt in range(125, 127):
        for m in METERS:
            pkt = generate_telemetry_payload(m, fcnt)
            print(f"Topico: medidores/{m['dev_eui']}/up")
            print(json.dumps(pkt, indent=2))
            print("-" * 60)
