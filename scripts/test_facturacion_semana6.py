# PROYECTO EE-GP-0063-2026: ACTIVIDAD 8 - SEMANA 6
# PRUEBAS UNITARIAS E INTEGRALES DEL MOTOR DE FACTURACION (BACKEND IoT v1.0)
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
import facturacion_iot  # noqa: E402

LOG_PATH = os.path.join(BASE_DIR, "logs", "pruebas_facturacion_semana6.log")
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


def run_tests():
    # Limpiar prefacturas del periodo de prueba 2026-11 para ejecucion repetible
    conn = sqlite3.connect(api_rest_iot.DB_PATH)
    conn.execute("DELETE FROM prefacturas WHERE periodo_anio_mes = '2026-11'")
    conn.commit()
    conn.close()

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
    total = 7

    try:
        log("INFO", "MOTOR_FACTURA | Inicio suite pruebas unitarias e integrales Backend IoT v1.0")

        # PU-01: RESIDENCIAL_BASE dentro de rango (12.40 m3 <= 15.00; fijo=$3.50, exc=$0.25)
        u1 = facturacion_iot.calcular_prefactura_decimal(12.40, 15.00, 3.50, 0.25)
        assert u1["total_pagar_usd"] == 3.50 and u1["subtotal_exceso_usd"] == 0.00
        passed += 1
        log("PASS", f"PU-01 RESIDENCIAL_BASE (12.40 m3 <= 15) | Base=${u1['subtotal_base_usd']:.2f} | Exceso=${u1['subtotal_exceso_usd']:.2f} | Total=${u1['total_pagar_usd']:.2f}")

        # PU-02: RESIDENCIAL_BASE con exceso (21.80 m3 -> 6.80 m3 * $0.25 = $1.70 -> Total $5.20)
        u2 = facturacion_iot.calcular_prefactura_decimal(21.80, 15.00, 3.50, 0.25)
        assert u2["subtotal_exceso_usd"] == 1.70 and u2["total_pagar_usd"] == 5.20
        passed += 1
        log("PASS", f"PU-02 RESIDENCIAL_BASE (21.80 m3)       | Base=${u2['subtotal_base_usd']:.2f} | Exceso=${u2['subtotal_exceso_usd']:.2f} | Total=${u2['total_pagar_usd']:.2f}")

        # PU-03: COMERCIAL_ESTANDAR con exceso (19.60 m3 -> 4.60 m3 * $0.55 = $2.53 -> Total $8.53)
        u3 = facturacion_iot.calcular_prefactura_decimal(19.60, 15.00, 6.00, 0.55)
        assert u3["subtotal_exceso_usd"] == 2.53 and u3["total_pagar_usd"] == 8.53
        passed += 1
        log("PASS", f"PU-03 COMERCIAL_ESTANDAR (19.60 m3)     | Base=${u3['subtotal_base_usd']:.2f} | Exceso=${u3['subtotal_exceso_usd']:.2f} | Total=${u3['total_pagar_usd']:.2f}")

        # PU-04: OFICIAL_COMUNITARIA y redondeo Decimal exacto (27.33 m3 -> 2.33 * $0.20 = $0.47 -> Total $2.97)
        u4 = facturacion_iot.calcular_prefactura_decimal(27.33, 25.00, 2.50, 0.20)
        assert u4["subtotal_exceso_usd"] == 0.47 and u4["total_pagar_usd"] == 2.97
        passed += 1
        log("PASS", f"PU-04 OFICIAL_COMUNITARIA redondeo exacto | Exceso=${u4['subtotal_exceso_usd']:.2f} | Total=${u4['total_pagar_usd']:.2f}")

        # Login Administrador
        st, auth = http_request(base_url, "POST", "/api/v1/auth/login", {"correo_electronico": "admin@smartwater.local", "password": "Admin2026!"})
        assert st == 200
        token = auth.get("access_token") or auth.get("token")

        # PI-01: Cierre mensual periodo 2026-11
        st, cierre = http_request(base_url, "POST", "/api/v1/facturacion/cierre-mensual", {"periodo_anio_mes": "2026-11"}, token=token)
        assert st == 201 and cierre["total_prefacturas"] == 3 and cierre["monto_total_usd"] == 17.23
        passed += 1
        log("PASS", f"PI-01 POST /api/v1/facturacion/cierre-mensual | HTTP {st} | Prefacturas={cierre['total_prefacturas']} | Total=${cierre['monto_total_usd']:.2f} USD")

        # PI-02: Bloqueo de cierre duplicado
        st_dup, dup_res = http_request(base_url, "POST", "/api/v1/facturacion/cierre-mensual", {"periodo_anio_mes": "2026-11"}, token=token)
        assert st_dup == 409
        passed += 1
        log("PASS", f"PI-02 Bloqueo cierre duplicado 2026-11 | HTTP {st_dup} Conflict")

        # PI-03: Consulta consolidada GET /api/v1/facturacion/prefacturas
        st_get, lista = http_request(base_url, "GET", "/api/v1/facturacion/prefacturas?periodo=2026-11", token=token)
        assert st_get == 200 and lista["total"] == 3
        passed += 1
        log("PASS", f"PI-03 GET /api/v1/facturacion/prefacturas?periodo=2026-11 | HTTP {st_get} | Consolidado verificado (7/7 PASS)")

        log("INFO", f"RESUMEN_SEMANA6 | Total pruebas: {total} | Aprobadas: {passed} | Fallidas: {total - passed}")

        print("\n--- CONSOLIDADO PREFACTURAS PERIODO 2026-11 ---")
        for pf in lista["prefacturas"]:
            print(f"ID={pf['id_prefactura']} | {pf['codigo_medidor']} | {pf['tarifa']} | Consumo={pf['consumo_m3']:.4f} m3 | Base=${pf['subtotal_base_usd']:.2f} | Exceso=${pf['subtotal_exceso_usd']:.2f} | Total=${pf['total_pagar_usd']:.2f} | {pf['estado_pago']}")
    finally:
        server.shutdown()
        server.server_close()

    with open(LOG_PATH, "w", encoding="utf-8") as fl:
        fl.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    run_tests()
