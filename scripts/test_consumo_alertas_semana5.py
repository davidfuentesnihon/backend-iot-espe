# PROYECTO EE-GP-0063-2026: ACTIVIDAD 8 - SEMANA 5
# SUITE DE PRUEBAS AUTOMATIZADAS: CONSUMO Y ALERTAS
import datetime
import json
import os
import sqlite3
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE_DIR, "src"))

import api_rest_iot  # noqa: E402

LOG_PATH = os.path.join(BASE_DIR, "logs", "pruebas_consumo_alertas_semana5.log")
EVIDENCE_JSON = os.path.join(BASE_DIR, "docs", "evidencia_semana5_respuesta.json")
HOST = "127.0.0.1"


def http_request(base_url, method, path, body=None, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(base_url + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read().decode("utf-8"))


def preparar_datos_simulados_noviembre():
    conn = sqlite3.connect(api_rest_iot.DB_PATH)
    # Limpiar lecturas de noviembre simuladas previas y alertas de prueba de Semana 5 para ejecucion repetible
    conn.execute("DELETE FROM lecturas_medidor WHERE tiempo_lectura LIKE '2026-11-%'")
    conn.execute("DELETE FROM alertas WHERE tipo_alerta IN ('FUGA_NOCTURNA', 'CONSUMO_ANOMALO', 'INACTIVIDAD_NODO', 'BATERIA_BAJA')")

    lecturas = [
        # MED-PILOTO-01 (Residencial Base: 10.00 -> 22.40 = 12.40 m3 mes; fuga nocturna 26/11 01h-03h)
        ("2026-11-01T06:00:00+00:00", 1, 10.0000, 0.850, 3620, -96, 8.8, 101, "01000186A003520E240000"),
        ("2026-11-15T12:00:00+00:00", 1, 15.8500, 1.420, 3610, -98, 8.5, 240, "0100026B24058C0E1A0000"),
        ("2026-11-21T08:00:00+00:00", 1, 19.1000, 1.350, 3605, -97, 8.4, 310, "010002EA1805460E150000"),
        ("2026-11-26T00:00:00+00:00", 1, 21.6500, 0.000, 3602, -98, 8.2, 370, "0100034DB400000E120000"),
        ("2026-11-26T01:00:00+00:00", 1, 21.6900, 0.660, 3601, -98, 8.2, 371, "0100034F4402940E110000"),
        ("2026-11-26T02:00:00+00:00", 1, 21.7300, 0.670, 3600, -98, 8.1, 372, "01000350D4029E0E100000"),
        ("2026-11-26T03:00:00+00:00", 1, 21.7700, 0.650, 3600, -99, 8.1, 373, "0100035264028A0E100000"),
        ("2026-11-26T23:00:00+00:00", 1, 22.2100, 0.250, 3598, -98, 8.2, 393, "010003639400FA0E0E0000"),
        ("2026-11-27T07:00:00+00:00", 1, 22.4000, 1.150, 3596, -97, 8.3, 401, "0100036B00047E0E0C0000"),

        # MED-PILOTO-02 (Residencial Base: 20.00 -> 41.80 = 21.80 m3 mes; pico diario 26/11 = 2.45 m3)
        ("2026-11-01T06:00:00+00:00", 2, 20.0000, 1.100, 3590, -101, 7.8, 101, "0100030D40044C0E060000"),
        ("2026-11-15T12:00:00+00:00", 2, 29.9000, 1.950, 3580, -100, 7.9, 240, "0100048FF8079E0DFC0000"),
        ("2026-11-21T08:00:00+00:00", 2, 35.4000, 1.800, 3575, -101, 7.7, 310, "01000566D007080DF70000"),
        ("2026-11-26T00:00:00+00:00", 2, 39.1000, 0.000, 3570, -100, 7.8, 370, "010005F75800000DF20000"),
        ("2026-11-26T14:00:00+00:00", 2, 40.9500, 4.850, 3568, -101, 7.6, 384, "0100063F9C12F20DF00000"),
        ("2026-11-26T23:00:00+00:00", 2, 41.5500, 0.300, 3566, -100, 7.7, 393, "010006570C012C0DEE0000"),
        ("2026-11-27T07:00:00+00:00", 2, 41.8000, 1.250, 3565, -100, 7.8, 401, "01000660D004E20DED0000"),

        # MED-PILOTO-03 (Comercial Estandar: 30.00 -> 49.60 = 19.60 m3 mes; inactivo 46h + bateria 3180 mV)
        ("2026-11-01T06:00:00+00:00", 3, 30.0000, 1.600, 3600, -95, 9.2, 101, "01000493E006400E100000"),
        ("2026-11-15T12:00:00+00:00", 3, 40.5000, 2.800, 3590, -95, 9.1, 240, "0100062E080AF00E060000"),
        ("2026-11-21T08:00:00+00:00", 3, 45.8000, 2.400, 3585, -96, 9.0, 310, "010006FD1009600E010000"),
        ("2026-11-25T10:00:00+00:00", 3, 49.6000, 2.150, 3180, -96, 8.9, 358, "010007918008660C6C0000"),
    ]
    conn.executemany(
        """INSERT INTO lecturas_medidor
           (tiempo_lectura, id_medidor, volumen_acum_m3, caudal_l_min, bateria_mv, rssi_dbm, snr_db, fcnt_uplink, payload_hex)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        lecturas,
    )
    conn.commit()
    conn.close()


def run_tests():
    preparar_datos_simulados_noviembre()
    server = ThreadingHTTPServer((HOST, 0), api_rest_iot.SmartWaterAPIHandler)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    time.sleep(0.15)
    base_url = f"http://{HOST}:{port}"

    lines = []

    def log(level, msg):
        ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        line = f"{ts} [{level}] {msg}"
        lines.append(line)
        print(line)

    passed = 0
    total = 6

    try:
        log("INFO", "MOTOR_CONSUMO | Conexion activa con smart_water_iot_local.sqlite")
        # Autenticar como administrador
        st, auth = http_request(base_url, "POST", "/api/v1/auth/login", {"correo_electronico": "admin@smartwater.local", "password": "Admin2026!"})
        assert st == 200, f"Login fallo: {st} {auth}"
        token = auth.get("access_token") or auth.get("token")

        # CP-01: Resumen diario, semanal y mensual
        st, res1 = http_request(base_url, "GET", "/api/v1/consumo/medidores/1/resumen?fecha_ref=2026-11-27T08:00:00Z", token=token)
        assert st == 200 and res1["agregacion"]["mensual"]["consumo_m3"] == 12.4
        passed += 1
        log("PASS", f"CP-01 GET /api/v1/consumo/medidores/1/resumen   | HTTP {st} | Diario={res1['agregacion']['diario']['consumo_m3']:.4f} m3 | Semanal={res1['agregacion']['semanal']['consumo_m3']:.4f} m3 | Mensual={res1['agregacion']['mensual']['consumo_m3']:.4f} m3")

        # CP-02: Historico filtrado
        st, res2 = http_request(base_url, "GET", "/api/v1/consumo/medidores/1/historico?fecha_inicio=2026-11-01T00:00:00&fecha_fin=2026-11-27T23:59:59", token=token)
        assert st == 200 and res2["total_registros"] == 9
        passed += 1
        log("PASS", f"CP-02 GET /api/v1/consumo/medidores/1/historico | HTTP {st} | Registros={res2['total_registros']}")

        # CP-03, CP-04, CP-05: Evaluacion de reglas de alertas
        st, res3 = http_request(base_url, "POST", "/api/v1/alertas/evaluar", {"fecha_ref": "2026-11-27T08:00:00+00:00", "dia_evaluar": "2026-11-26"}, token=token)
        tipos = {a["tipo_alerta"]: a for a in res3["detalle"]}
        assert st == 200 and "FUGA_NOCTURNA" in tipos and "CONSUMO_ANOMALO" in tipos and "INACTIVIDAD_NODO" in tipos
        passed += 3
        log("PASS", f"CP-03 POST /api/v1/alertas/evaluar | HTTP {st} | FUGA_NOCTURNA ({tipos['FUGA_NOCTURNA']['valor_detectado']} L/min)")
        log("PASS", f"CP-04 POST /api/v1/alertas/evaluar | HTTP {st} | CONSUMO_ANOMALO ({tipos['CONSUMO_ANOMALO']['valor_detectado']} m3)")
        log("PASS", f"CP-05 POST /api/v1/alertas/evaluar | HTTP {st} | INACTIVIDAD_NODO ({tipos['INACTIVIDAD_NODO']['valor_detectado']} h)")

        # CP-06: Listado de alertas activas
        st, res6 = http_request(base_url, "GET", "/api/v1/alertas?resuelta=false", token=token)
        assert st == 200 and res6["total"] >= 4
        passed += 1
        log("PASS", f"CP-06 GET /api/v1/alertas?resuelta=false | HTTP {st} | Alertas activas={res6['total']}")

        log("INFO", f"RESUMEN_SEMANA5 | Total pruebas: {total} | Aprobadas: {passed} | Fallidas: {total - passed}")

        evidencia = {
            "medidor": res1["codigo_medidor"],
            "agregacion": res1["agregacion"],
            "alertas_generadas_semana5": res3["detalle"],
        }
        with open(EVIDENCE_JSON, "w", encoding="utf-8") as fj:
            json.dump(evidencia, fj, indent=2, ensure_ascii=False)
    finally:
        server.shutdown()
        server.server_close()

    with open(LOG_PATH, "w", encoding="utf-8") as fl:
        fl.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    run_tests()
