# PROYECTO EE-GP-0063-2026: ACTIVIDAD 8 - SEMANA 4
# SUITE DE PRUEBAS AUTOMATIZADAS DE LA API REST Y SEGURIDAD JWT
import datetime
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE_DIR, "src"))

import api_rest_iot  # noqa: E402

LOG_PATH = os.path.join(BASE_DIR, "logs", "pruebas_api_semana4.log")
HOST = "127.0.0.1"
DEFAULT_PORT = int(os.getenv("API_PORT", "8080"))


def http_request(base_url: str, method: str, path: str, body: dict = None, token: str = None):
    url = base_url + path
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read().decode("utf-8"))


def start_test_server():
    try:
        server = ThreadingHTTPServer((HOST, DEFAULT_PORT), api_rest_iot.SmartWaterAPIHandler)
    except OSError:
        server = ThreadingHTTPServer((HOST, 0), api_rest_iot.SmartWaterAPIHandler)
    actual_port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    time.sleep(0.2)
    return server, actual_port


def run_tests():
    os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
    server, actual_port = start_test_server()
    base_url = f"http://{HOST}:{actual_port}"

    lines = []

    def log(level: str, msg: str):
        ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        line = f"{ts} [{level}] {msg}"
        lines.append(line)
        print(line)

    passed = 0
    failed = 0
    log("INFO", f"API_REST_START   | Servidor activo en http://localhost:{actual_port}")

    try:
        # CP-01: Login exitoso administrador
        status, data = http_request(
            base_url,
            "POST",
            "/api/v1/auth/login",
            {"correo_electronico": "admin@smartwater.local", "password": "Admin2026!"},
        )
        token_admin = data.get("token")
        if status == 200 and token_admin and data.get("usuario", {}).get("rol") == "ADMINISTRADOR":
            passed += 1
            log("PASS", "CP-01 POST /api/v1/auth/login     | HTTP 200 | Rol=ADMINISTRADOR | JWT emitido")
        else:
            failed += 1
            log("FAIL", f"CP-01 POST /api/v1/auth/login     | HTTP {status} | Respuesta inesperada")

        # CP-02: Login con clave incorrecta
        status, _ = http_request(
            base_url,
            "POST",
            "/api/v1/auth/login",
            {"correo_electronico": "admin@smartwater.local", "password": "ClaveErronea999"},
        )
        if status == 401:
            passed += 1
            log("PASS", "CP-02 POST /api/v1/auth/login     | HTTP 401 | Credenciales invalidas rechazadas")
        else:
            failed += 1
            log("FAIL", f"CP-02 POST /api/v1/auth/login     | HTTP {status} | Se esperaba 401")

        # CP-03: Acceso a ruta protegida sin token
        status, _ = http_request(base_url, "GET", "/api/v1/medidores")
        if status == 401:
            passed += 1
            log("PASS", "CP-03 GET  /api/v1/medidores      | HTTP 401 | Acceso sin token bloqueado")
        else:
            failed += 1
            log("FAIL", f"CP-03 GET  /api/v1/medidores      | HTTP {status} | Se esperaba 401")

        # Obtener token de USUARIO_FINAL para CP-04 y CP-05
        _, data_usr = http_request(
            base_url,
            "POST",
            "/api/v1/auth/login",
            {"correo_electronico": "abonado01@smartwater.local", "password": "Abonado2026!"},
        )
        token_usuario = data_usr.get("token")

        # CP-04: Acceso denegado por rol (USUARIO_FINAL intenta crear medidor)
        status, _ = http_request(
            base_url,
            "POST",
            "/api/v1/medidores",
            {
                "id_abonado": 1,
                "id_tarifa": 1,
                "dev_eui": "70B3D57ED0060099",
                "codigo_medidor": "MED-NO-AUTH",
                "latitud_wgs84": -0.388,
                "longitud_wgs84": -78.521,
            },
            token=token_usuario,
        )
        if status == 403:
            passed += 1
            log("PASS", "CP-04 POST /api/v1/medidores      | HTTP 403 | Rol USUARIO_FINAL sin permisos")
        else:
            failed += 1
            log("FAIL", f"CP-04 POST /api/v1/medidores      | HTTP {status} | Se esperaba 403")

        # CP-05: Consulta filtrada para USUARIO_FINAL (solo ve su medidor propio)
        status, data_m_usr = http_request(base_url, "GET", "/api/v1/medidores", token=token_usuario)
        if status == 200 and data_m_usr.get("total") == 1:
            passed += 1
            log("PASS", "CP-05 GET  /api/v1/medidores      | HTTP 200 | Usuario piloto ve 1 medidor propio")
        else:
            failed += 1
            log("FAIL", f"CP-05 GET  /api/v1/medidores      | HTTP {status} | Total={data_m_usr.get('total')}")

        # CP-06: Consulta completa para ADMINISTRADOR (ve los 3 medidores)
        status, data_m_adm = http_request(base_url, "GET", "/api/v1/medidores", token=token_admin)
        if status == 200 and data_m_adm.get("total") == 3:
            passed += 1
            log("PASS", "CP-06 GET  /api/v1/medidores      | HTTP 200 | Administrador lista 3 medidores")
        else:
            failed += 1
            log("FAIL", f"CP-06 GET  /api/v1/medidores      | HTTP {status} | Total={data_m_adm.get('total')}")

        # CP-07: Registro de nuevo abonado AB-004 por ADMINISTRADOR
        status, data_ab = http_request(
            base_url,
            "POST",
            "/api/v1/abonados",
            {
                "codigo_abonado": "AB-004",
                "identificacion": "1710000006",
                "apellidos_nombres": "Salazar Quiroz María Fernanda",
                "sector_zona": "Sector Este",
                "direccion_referencia": "Calle Bolívar y 10 de Agosto, Casa 18",
                "telefono_contacto": "0995556677",
            },
            token=token_admin,
        )
        if status == 201 and data_ab.get("codigo_abonado") == "AB-004":
            passed += 1
            log("PASS", "CP-07 POST /api/v1/abonados       | HTTP 201 | Abonado AB-004 creado con exito")
        else:
            failed += 1
            log("FAIL", f"CP-07 POST /api/v1/abonados       | HTTP {status} | Respuesta={data_ab}")

    finally:
        total = passed + failed
        log("INFO", f"RESUMEN_PRUEBAS  | Total: {total} | Aprobadas: {passed} | Fallidas: {failed}")
        server.shutdown()
        server.server_close()

    with open(LOG_PATH, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"[INFO] Bitacora guardada en: {LOG_PATH}")
    if failed > 0:
        sys.exit(1)


if __name__ == "__main__":
    run_tests()
