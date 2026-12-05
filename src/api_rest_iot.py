# PROYECTO EE-GP-0063-2026: ACTIVIDAD 8 - SEMANA 4
# SERVICIO API REST, AUTENTICACION JWT Y CONTROL DE ROLES
import base64
import hashlib
import hmac
import json
import os
import re
import sqlite3
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
import consumo_alertas_iot
import facturacion_iot

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.getenv(
    "SQLITE_DB_PATH",
    os.path.join(BASE_DIR, "db", "smart_water_iot_local.sqlite"),
)
JWT_SECRET = os.getenv("JWT_SECRET", "espe_iot_smartwater_secret_2026")
JWT_EXP_SECONDS = 8 * 3600
API_HOST = os.getenv("API_HOST", "0.0.0.0")
API_PORT = int(os.getenv("API_PORT", "8080"))


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("utf-8")


def generar_hash_clave(clave: str, salt_hex: str = None) -> str:
    salt = bytes.fromhex(salt_hex) if salt_hex else os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", clave.encode("utf-8"), salt, 100000)
    return f"pbkdf2_sha256$100000${salt.hex()}${dk.hex()}"


def verificar_clave(clave: str, hash_guardado: str) -> bool:
    try:
        partes = hash_guardado.split("$")
        if len(partes) != 4 or partes[0] != "pbkdf2_sha256":
            return False
        _, _, salt_hex, _ = partes
        return hmac.compare_digest(generar_hash_clave(clave, salt_hex), hash_guardado)
    except Exception:
        return False


def crear_token_jwt(payload: dict) -> str:
    header = _b64url(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    cuerpo = dict(
        payload,
        iat=int(time.time()),
        exp=int(time.time()) + JWT_EXP_SECONDS,
    )
    body = _b64url(json.dumps(cuerpo).encode())
    firma = hmac.new(
        JWT_SECRET.encode(), f"{header}.{body}".encode(), hashlib.sha256
    ).digest()
    return f"{header}.{body}.{_b64url(firma)}"


def verificar_token_jwt(token: str) -> dict:
    partes = token.split(".")
    if len(partes) != 3:
        raise ValueError("Formato de token invalido")
    firma_esp = _b64url(
        hmac.new(
            JWT_SECRET.encode(),
            f"{partes[0]}.{partes[1]}".encode(),
            hashlib.sha256,
        ).digest()
    )
    if not hmac.compare_digest(firma_esp, partes[2]):
        raise ValueError("Firma JWT invalida")
    pad = "=" * (-len(partes[1]) % 4)
    datos = json.loads(base64.urlsafe_b64decode(partes[1] + pad))
    if datos.get("exp", 0) < int(time.time()):
        raise ValueError("Token expirado")
    return datos


def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


class SmartWaterAPIHandler(BaseHTTPRequestHandler):
    server_version = "SmartWaterIoTAPI/1.0"

    def log_message(self, format, *args):
        # Silenciar salida por defecto para mantener limpia la consola en pruebas
        pass

    def _send_json(self, status_code: int, data: dict):
        body = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS")
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))

    def _autenticar(self, roles_permitidos=None):
        auth_header = self.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            self._send_json(
                401,
                {"error": "Unauthorized", "mensaje": "Token Bearer requerido en cabecera Authorization."},
            )
            return None
        token = auth_header[7:].strip()
        try:
            claims = verificar_token_jwt(token)
        except ValueError as exc:
            self._send_json(401, {"error": "Unauthorized", "mensaje": str(exc)})
            return None

        if roles_permitidos and claims.get("rol") not in roles_permitidos:
            self._send_json(
                403,
                {
                    "error": "Forbidden",
                    "mensaje": f"El rol {claims.get('rol')} no tiene permisos para esta operacion.",
                },
            )
            return None
        return claims


    def _puede_ver_medidor(self, conn, claims: dict, id_medidor: int) -> bool:
        if claims["rol"] in ("ADMINISTRADOR", "OPERADOR_TECNICO"):
            return True
        row = conn.execute(
            """
            SELECT m.id_medidor FROM medidores m
            JOIN abonados a ON m.id_abonado = a.id_abonado
            WHERE m.id_medidor = ? AND a.id_usuario = ?
            """,
            (id_medidor, claims["sub"]),
        ).fetchone()
        return row is not None

    def do_OPTIONS(self):
        self._send_json(200, {"status": "ok"})

    def do_GET(self):
        path = urlparse(self.path).path.rstrip("/")

        if path == "/api/v1/health":
            self._send_json(200, {"status": "ok", "servicio": "Smart Water IoT API REST v1.0 (Semanas 4, 5 y 6)"})
            return

        if path == "/api/v1/auth/perfil":
            claims = self._autenticar()
            if not claims:
                return
            self._send_json(
                200,
                {
                    "id_usuario": claims["sub"],
                    "correo_electronico": claims["correo"],
                    "nombres_completos": claims["nombres"],
                    "rol": claims["rol"],
                    "nivel_acceso": claims["nivel_acceso"],
                },
            )
            return

        if path == "/api/v1/roles":
            if not self._autenticar(roles_permitidos=["ADMINISTRADOR"]):
                return
            with get_db_connection() as conn:
                rows = conn.execute(
                    "SELECT id_rol, nombre_rol, descripcion, nivel_acceso, creado_en FROM roles ORDER BY nivel_acceso DESC"
                ).fetchall()
            self._send_json(200, {"total": len(rows), "roles": [dict(r) for r in rows]})
            return

        if path == "/api/v1/usuarios":
            if not self._autenticar(roles_permitidos=["ADMINISTRADOR"]):
                return
            with get_db_connection() as conn:
                rows = conn.execute(
                    """
                    SELECT u.id_usuario, u.identificacion, u.nombres_completos,
                           u.correo_electronico, u.activo, u.creado_en,
                           r.nombre_rol AS rol, r.nivel_acceso
                    FROM usuarios u
                    JOIN roles r ON u.id_rol = r.id_rol
                    ORDER BY u.creado_en ASC
                    """
                ).fetchall()
            self._send_json(200, {"total": len(rows), "usuarios": [dict(r) for r in rows]})
            return

        if path == "/api/v1/abonados":
            if not self._autenticar(roles_permitidos=["ADMINISTRADOR", "OPERADOR_TECNICO"]):
                return
            with get_db_connection() as conn:
                rows = conn.execute(
                    """
                    SELECT id_abonado, id_usuario, codigo_abonado, identificacion,
                           apellidos_nombres, sector_zona, direccion_referencia,
                           telefono_contacto, estado_servicio, creado_en
                    FROM abonados
                    ORDER BY id_abonado ASC
                    """
                ).fetchall()
            self._send_json(200, {"total": len(rows), "abonados": [dict(r) for r in rows]})
            return

        if path == "/api/v1/medidores":
            claims = self._autenticar(
                roles_permitidos=["ADMINISTRADOR", "OPERADOR_TECNICO", "USUARIO_FINAL"]
            )
            if not claims:
                return
            with get_db_connection() as conn:
                if claims["rol"] == "USUARIO_FINAL":
                    rows = conn.execute(
                        """
                        SELECT m.id_medidor, m.codigo_medidor, m.dev_eui, m.latitud_wgs84,
                               m.longitud_wgs84, m.altitud_msnm, m.estado_operativo,
                               a.codigo_abonado, a.apellidos_nombres, t.categoria AS tarifa
                        FROM medidores m
                        JOIN abonados a ON m.id_abonado = a.id_abonado
                        JOIN parametros_tarifarios t ON m.id_tarifa = t.id_tarifa
                        WHERE a.id_usuario = ?
                        ORDER BY m.id_medidor ASC
                        """,
                        (claims["sub"],),
                    ).fetchall()
                else:
                    rows = conn.execute(
                        """
                        SELECT m.id_medidor, m.codigo_medidor, m.dev_eui, m.latitud_wgs84,
                               m.longitud_wgs84, m.altitud_msnm, m.estado_operativo,
                               a.codigo_abonado, a.apellidos_nombres, t.categoria AS tarifa
                        FROM medidores m
                        JOIN abonados a ON m.id_abonado = a.id_abonado
                        JOIN parametros_tarifarios t ON m.id_tarifa = t.id_tarifa
                        ORDER BY m.id_medidor ASC
                        """
                    ).fetchall()
            self._send_json(200, {"total": len(rows), "medidores": [dict(r) for r in rows]})
            return


        qs = parse_qs(urlparse(self.path).query)

        # --- SEMANA 5: CONSUMO Y ALERTAS ---
        match_res = re.match(r"^/api/v1/consumo/medidores/(\d+)/resumen$", path)
        if match_res:
            claims = self._autenticar(roles_permitidos=["ADMINISTRADOR", "OPERADOR_TECNICO", "USUARIO_FINAL"])
            if not claims:
                return
            id_med = int(match_res.group(1))
            fecha_ref = qs.get("fecha_ref", [None])[0]
            with get_db_connection() as conn:
                if not self._puede_ver_medidor(conn, claims, id_med):
                    self._send_json(403, {"error": "Forbidden", "mensaje": "Acceso restringido a su medidor asignado."})
                    return
                resumen = consumo_alertas_iot.obtener_resumen_consumo(conn, id_med, fecha_ref)
                if not resumen:
                    self._send_json(404, {"error": "Not Found", "mensaje": "Medidor no encontrado."})
                    return
            self._send_json(200, resumen)
            return

        match_hist = re.match(r"^/api/v1/consumo/medidores/(\d+)/historico$", path)
        if match_hist:
            claims = self._autenticar(roles_permitidos=["ADMINISTRADOR", "OPERADOR_TECNICO", "USUARIO_FINAL"])
            if not claims:
                return
            id_med = int(match_hist.group(1))
            f_ini = qs.get("fecha_inicio", [None])[0]
            f_fin = qs.get("fecha_fin", [None])[0]
            with get_db_connection() as conn:
                if not self._puede_ver_medidor(conn, claims, id_med):
                    self._send_json(403, {"error": "Forbidden", "mensaje": "Acceso restringido a su medidor asignado."})
                    return
                lecturas = consumo_alertas_iot.obtener_historico_lecturas(conn, id_med, f_ini, f_fin)
            self._send_json(200, {"id_medidor": id_med, "total_registros": len(lecturas), "lecturas": lecturas})
            return

        if path == "/api/v1/alertas":
            claims = self._autenticar(roles_permitidos=["ADMINISTRADOR", "OPERADOR_TECNICO", "USUARIO_FINAL"])
            if not claims:
                return
            resuelta_param = qs.get("resuelta", [None])[0]
            with get_db_connection() as conn:
                query = """
                    SELECT al.id_alerta, al.id_medidor, m.codigo_medidor, al.tipo_alerta,
                           al.severidad, al.mensaje, al.valor_detectado, al.fecha_generacion, al.resuelta
                    FROM alertas al
                    JOIN medidores m ON al.id_medidor = m.id_medidor
                    JOIN abonados a ON m.id_abonado = a.id_abonado
                    WHERE 1=1
                """
                params = []
                if claims["rol"] == "USUARIO_FINAL":
                    query += " AND a.id_usuario = ?"
                    params.append(claims["sub"])
                if resuelta_param in ("0", "false", "False"):
                    query += " AND al.resuelta = 0"
                elif resuelta_param in ("1", "true", "True"):
                    query += " AND al.resuelta = 1"
                query += " ORDER BY al.id_alerta DESC"
                rows = conn.execute(query, params).fetchall()
            self._send_json(200, {"total": len(rows), "alertas": [dict(r) for r in rows]})
            return

        # --- SEMANA 6: FACTURACION ---
        if path == "/api/v1/facturacion/prefacturas":
            if not self._autenticar(roles_permitidos=["ADMINISTRADOR", "OPERADOR_TECNICO"]):
                return
            periodo = qs.get("periodo", [None])[0]
            with get_db_connection() as conn:
                query = """
                    SELECT p.id_prefactura, p.periodo_anio_mes, m.codigo_medidor, a.codigo_abonado,
                           t.categoria AS tarifa, p.lectura_ini_m3, p.lectura_fin_m3, p.consumo_m3,
                           p.subtotal_base_usd, p.subtotal_exceso_usd, p.total_pagar_usd, p.estado_pago
                    FROM prefacturas p
                    JOIN medidores m ON p.id_medidor = m.id_medidor
                    JOIN abonados a ON p.id_abonado = a.id_abonado
                    JOIN parametros_tarifarios t ON p.id_tarifa = t.id_tarifa
                    WHERE 1=1
                """
                params = []
                if periodo:
                    query += " AND p.periodo_anio_mes = ?"
                    params.append(periodo)
                query += " ORDER BY p.id_prefactura ASC"
                rows = conn.execute(query, params).fetchall()
            self._send_json(200, {"total": len(rows), "prefacturas": [dict(r) for r in rows]})
            return

        match_pf = re.match(r"^/api/v1/facturacion/medidores/(\d+)/prefacturas$", path)
        if match_pf:
            claims = self._autenticar(roles_permitidos=["ADMINISTRADOR", "OPERADOR_TECNICO", "USUARIO_FINAL"])
            if not claims:
                return
            id_med = int(match_pf.group(1))
            with get_db_connection() as conn:
                if not self._puede_ver_medidor(conn, claims, id_med):
                    self._send_json(403, {"error": "Forbidden", "mensaje": "Acceso restringido a su medidor asignado."})
                    return
                rows = conn.execute(
                    """
                    SELECT p.id_prefactura, p.periodo_anio_mes, p.lectura_ini_m3, p.lectura_fin_m3,
                           p.consumo_m3, p.subtotal_base_usd, p.subtotal_exceso_usd,
                           p.total_pagar_usd, p.estado_pago
                    FROM prefacturas p
                    WHERE p.id_medidor = ?
                    ORDER BY p.periodo_anio_mes DESC
                    """,
                    (id_med,),
                ).fetchall()
            self._send_json(200, {"id_medidor": id_med, "total": len(rows), "prefacturas": [dict(r) for r in rows]})
            return

        self._send_json(404, {"error": "Not Found", "mensaje": f"Ruta no encontrada: {path}"})

    def do_POST(self):
        path = urlparse(self.path).path.rstrip("/")
        try:
            body = self._read_json_body()
        except Exception:
            self._send_json(400, {"error": "Bad Request", "mensaje": "Cuerpo JSON invalido."})
            return

        if path == "/api/v1/auth/login":
            correo = (body.get("correo_electronico") or "").strip().lower()
            clave = body.get("password") or ""
            if not correo or not clave:
                self._send_json(
                    400, {"error": "Bad Request", "mensaje": "Debe enviar correo_electronico y password."}
                )
                return

            with get_db_connection() as conn:
                user = conn.execute(
                    """
                    SELECT u.id_usuario, u.nombres_completos, u.correo_electronico,
                           u.password_hash, u.activo, r.nombre_rol AS rol, r.nivel_acceso
                    FROM usuarios u
                    JOIN roles r ON u.id_rol = r.id_rol
                    WHERE LOWER(u.correo_electronico) = ?
                    """,
                    (correo,),
                ).fetchone()

            if not user or not user["activo"] or not verificar_clave(clave, user["password_hash"]):
                self._send_json(
                    401, {"error": "Unauthorized", "mensaje": "Credenciales invalidas o usuario inactivo."}
                )
                return

            token = crear_token_jwt(
                {
                    "sub": user["id_usuario"],
                    "correo": user["correo_electronico"],
                    "nombres": user["nombres_completos"],
                    "rol": user["rol"],
                    "nivel_acceso": user["nivel_acceso"],
                }
            )
            self._send_json(
                200,
                {
                    "token": token,
                    "token_type": "Bearer",
                    "expires_in": JWT_EXP_SECONDS,
                    "usuario": {
                        "id_usuario": user["id_usuario"],
                        "nombres_completos": user["nombres_completos"],
                        "correo_electronico": user["correo_electronico"],
                        "rol": user["rol"],
                        "nivel_acceso": user["nivel_acceso"],
                    },
                },
            )
            return

        if path == "/api/v1/usuarios":
            if not self._autenticar(roles_permitidos=["ADMINISTRADOR"]):
                return
            req_fields = ["id_rol", "identificacion", "nombres_completos", "correo_electronico", "password"]
            if any(not body.get(f) for f in req_fields):
                self._send_json(400, {"error": "Bad Request", "mensaje": f"Campos obligatorios: {req_fields}"})
                return
            new_id = str(uuid.uuid4())
            pwd_hash = generar_hash_clave(body["password"])
            try:
                with get_db_connection() as conn:
                    conn.execute(
                        """
                        INSERT INTO usuarios (id_usuario, id_rol, identificacion, nombres_completos, correo_electronico, password_hash, activo)
                        VALUES (?, ?, ?, ?, ?, ?, 1)
                        """,
                        (
                            new_id,
                            int(body["id_rol"]),
                            body["identificacion"].strip(),
                            body["nombres_completos"].strip(),
                            body["correo_electronico"].strip().lower(),
                            pwd_hash,
                        ),
                    )
                    conn.commit()
            except sqlite3.IntegrityError as exc:
                self._send_json(409, {"error": "Conflict", "mensaje": f"Error de integridad: {exc}"})
                return
            self._send_json(
                201,
                {
                    "mensaje": "Usuario registrado exitosamente.",
                    "id_usuario": new_id,
                    "correo_electronico": body["correo_electronico"].strip().lower(),
                },
            )
            return

        if path == "/api/v1/abonados":
            if not self._autenticar(roles_permitidos=["ADMINISTRADOR"]):
                return
            req_fields = ["codigo_abonado", "identificacion", "apellidos_nombres", "sector_zona", "direccion_referencia"]
            if any(not body.get(f) for f in req_fields):
                self._send_json(400, {"error": "Bad Request", "mensaje": f"Campos obligatorios: {req_fields}"})
                return
            try:
                with get_db_connection() as conn:
                    cur = conn.execute(
                        """
                        INSERT INTO abonados (id_usuario, codigo_abonado, identificacion, apellidos_nombres, sector_zona, direccion_referencia, telefono_contacto, estado_servicio)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            body.get("id_usuario"),
                            body["codigo_abonado"].strip(),
                            body["identificacion"].strip(),
                            body["apellidos_nombres"].strip(),
                            body["sector_zona"].strip(),
                            body["direccion_referencia"].strip(),
                            body.get("telefono_contacto", ""),
                            body.get("estado_servicio", "ACTIVO"),
                        ),
                    )
                    conn.commit()
                    new_id = cur.lastrowid
            except sqlite3.IntegrityError as exc:
                self._send_json(409, {"error": "Conflict", "mensaje": f"Abonado duplicado o invalido: {exc}"})
                return
            self._send_json(
                201,
                {
                    "mensaje": "Abonado registrado exitosamente.",
                    "id_abonado": new_id,
                    "codigo_abonado": body["codigo_abonado"].strip(),
                },
            )
            return

        if path == "/api/v1/medidores":
            if not self._autenticar(roles_permitidos=["ADMINISTRADOR"]):
                return
            req_fields = ["id_abonado", "id_tarifa", "dev_eui", "codigo_medidor", "latitud_wgs84", "longitud_wgs84"]
            if any(body.get(f) is None for f in req_fields):
                self._send_json(400, {"error": "Bad Request", "mensaje": f"Campos obligatorios: {req_fields}"})
                return
            try:
                with get_db_connection() as conn:
                    cur = conn.execute(
                        """
                        INSERT INTO medidores (id_abonado, id_tarifa, dev_eui, codigo_medidor, latitud_wgs84, longitud_wgs84, altitud_msnm, estado_operativo)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            int(body["id_abonado"]),
                            int(body["id_tarifa"]),
                            body["dev_eui"].strip().upper(),
                            body["codigo_medidor"].strip().upper(),
                            float(body["latitud_wgs84"]),
                            float(body["longitud_wgs84"]),
                            float(body.get("altitud_msnm", 2730.0)),
                            body.get("estado_operativo", "OPERATIVO"),
                        ),
                    )
                    conn.commit()
                    new_id = cur.lastrowid
            except sqlite3.IntegrityError as exc:
                self._send_json(409, {"error": "Conflict", "mensaje": f"Medidor duplicado o referencia invalida: {exc}"})
                return
            self._send_json(
                201,
                {
                    "mensaje": "Medidor inteligente registrado exitosamente.",
                    "id_medidor": new_id,
                    "codigo_medidor": body["codigo_medidor"].strip().upper(),
                },
            )
            return


        # --- SEMANA 5: EVALUAR ALERTAS ---
        if path == "/api/v1/alertas/evaluar":
            if not self._autenticar(roles_permitidos=["ADMINISTRADOR", "OPERADOR_TECNICO"]):
                return
            with get_db_connection() as conn:
                nuevas = consumo_alertas_iot.evaluar_reglas_alertas(
                    conn,
                    fecha_ref_iso=body.get("fecha_ref"),
                    dia_evaluar=body.get("dia_evaluar"),
                )
            self._send_json(200, {"alertas_generadas": len(nuevas), "detalle": nuevas})
            return

        # --- SEMANA 6: CIERRE MENSUAL ---
        if path == "/api/v1/facturacion/cierre-mensual":
            if not self._autenticar(roles_permitidos=["ADMINISTRADOR"]):
                return
            periodo = body.get("periodo_anio_mes")
            if not periodo or not re.match(r"^\d{4}-\d{2}$", periodo):
                self._send_json(400, {"error": "Bad Request", "mensaje": "Debe enviar periodo_anio_mes en formato AAAA-MM."})
                return
            try:
                with get_db_connection() as conn:
                    res = facturacion_iot.ejecutar_cierre_mensual(conn, periodo)
            except sqlite3.IntegrityError as exc:
                self._send_json(409, {"error": "Conflict", "mensaje": str(exc)})
                return
            self._send_json(201, res)
            return

        self._send_json(404, {"error": "Not Found", "mensaje": f"Ruta no encontrada: {path}"})

    def do_PUT(self):
        path = urlparse(self.path).path.rstrip("/")
        try:
            body = self._read_json_body()
        except Exception:
            self._send_json(400, {"error": "Bad Request", "mensaje": "Cuerpo JSON invalido."})
            return

        match_med = re.match(r"^/api/v1/medidores/(\d+)$", path)
        if match_med:
            if not self._autenticar(roles_permitidos=["ADMINISTRADOR"]):
                return
            id_medidor = int(match_med.group(1))
            allowed = ["id_tarifa", "latitud_wgs84", "longitud_wgs84", "altitud_msnm", "estado_operativo"]
            updates = {k: body[k] for k in allowed if k in body}
            if not updates:
                self._send_json(400, {"error": "Bad Request", "mensaje": "No se enviaron campos actualizables."})
                return
            set_clause = ", ".join(f"{k} = ?" for k in updates)
            params = list(updates.values()) + [id_medidor]
            with get_db_connection() as conn:
                cur = conn.execute(f"UPDATE medidores SET {set_clause} WHERE id_medidor = ?", params)
                conn.commit()
                if cur.rowcount == 0:
                    self._send_json(404, {"error": "Not Found", "mensaje": "Medidor no encontrado."})
                    return
            self._send_json(200, {"mensaje": "Medidor actualizado correctamente.", "id_medidor": id_medidor})
            return


        match_al = re.match(r"^/api/v1/alertas/(\d+)/resolver$", path)
        if match_al:
            if not self._autenticar(roles_permitidos=["ADMINISTRADOR", "OPERADOR_TECNICO"]):
                return
            id_al = int(match_al.group(1))
            with get_db_connection() as conn:
                cur = conn.execute("UPDATE alertas SET resuelta = 1 WHERE id_alerta = ?", (id_al,))
                conn.commit()
                if cur.rowcount == 0:
                    self._send_json(404, {"error": "Not Found", "mensaje": "Alerta no encontrada."})
                    return
            self._send_json(200, {"mensaje": "Alerta marcada como resuelta.", "id_alerta": id_al})
            return

        match_pf_est = re.match(r"^/api/v1/facturacion/prefacturas/(\d+)/estado$", path)
        if match_pf_est:
            if not self._autenticar(roles_permitidos=["ADMINISTRADOR"]):
                return
            id_pf = int(match_pf_est.group(1))
            estado = body.get("estado_pago", "").upper()
            if estado not in ("PENDIENTE", "PAGADA", "ANULADA"):
                self._send_json(400, {"error": "Bad Request", "mensaje": "Estado invalido (PENDIENTE, PAGADA o ANULADA)."})
                return
            with get_db_connection() as conn:
                cur = conn.execute("UPDATE prefacturas SET estado_pago = ? WHERE id_prefactura = ?", (estado, id_pf))
                conn.commit()
                if cur.rowcount == 0:
                    self._send_json(404, {"error": "Not Found", "mensaje": "Prefactura no encontrada."})
                    return
            self._send_json(200, {"mensaje": "Estado actualizado.", "id_prefactura": id_pf, "estado_pago": estado})
            return

        self._send_json(404, {"error": "Not Found", "mensaje": f"Ruta no encontrada: {path}"})

    def do_DELETE(self):
        path = urlparse(self.path).path.rstrip("/")
        match_usr = re.match(r"^/api/v1/usuarios/([a-zA-Z0-9\-]+)$", path)
        if match_usr:
            if not self._autenticar(roles_permitidos=["ADMINISTRADOR"]):
                return
            id_usuario = match_usr.group(1)
            with get_db_connection() as conn:
                cur = conn.execute("UPDATE usuarios SET activo = 0 WHERE id_usuario = ?", (id_usuario,))
                conn.commit()
                if cur.rowcount == 0:
                    self._send_json(404, {"error": "Not Found", "mensaje": "Usuario no encontrado."})
                    return
            self._send_json(200, {"mensaje": "Usuario desactivado correctamente.", "id_usuario": id_usuario})
            return

        self._send_json(404, {"error": "Not Found", "mensaje": f"Ruta no encontrada: {path}"})


def run_server(host=API_HOST, port=API_PORT):
    server = ThreadingHTTPServer((host, port), SmartWaterAPIHandler)
    print(f"[INFO] Smart Water IoT API REST escuchando en http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    run_server()
