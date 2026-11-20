import datetime
import hashlib
import os
import sqlite3

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
db_path = os.path.join(BASE_DIR, "db", "smart_water_iot_local.sqlite")
if os.path.exists(db_path):
    os.remove(db_path)


def generar_hash_clave(clave: str, salt_hex: str) -> str:
    salt = bytes.fromhex(salt_hex)
    dk = hashlib.pbkdf2_hmac("sha256", clave.encode("utf-8"), salt, 100000)
    return f"pbkdf2_sha256$100000${salt.hex()}${dk.hex()}"


conn = sqlite3.connect(db_path)
cur = conn.cursor()

# Esquema compatible con SQLite equivalente a PostgreSQL + TimescaleDB
cur.executescript("""
CREATE TABLE roles (
    id_rol INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre_rol TEXT UNIQUE NOT NULL,
    descripcion TEXT,
    nivel_acceso INTEGER DEFAULT 1,
    creado_en TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE usuarios (
    id_usuario TEXT PRIMARY KEY,
    id_rol INTEGER NOT NULL,
    identificacion TEXT UNIQUE NOT NULL,
    nombres_completos TEXT NOT NULL,
    correo_electronico TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    activo INTEGER DEFAULT 1,
    creado_en TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (id_rol) REFERENCES roles(id_rol)
);

CREATE TABLE abonados (
    id_abonado INTEGER PRIMARY KEY AUTOINCREMENT,
    id_usuario TEXT UNIQUE,
    codigo_abonado TEXT UNIQUE NOT NULL,
    identificacion TEXT UNIQUE NOT NULL,
    apellidos_nombres TEXT NOT NULL,
    sector_zona TEXT NOT NULL,
    direccion_referencia TEXT NOT NULL,
    telefono_contacto TEXT,
    estado_servicio TEXT DEFAULT 'ACTIVO',
    creado_en TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (id_usuario) REFERENCES usuarios(id_usuario)
);

CREATE TABLE parametros_tarifarios (
    id_tarifa INTEGER PRIMARY KEY AUTOINCREMENT,
    categoria TEXT UNIQUE NOT NULL,
    rango_min_m3 REAL DEFAULT 0.00,
    rango_max_m3 REAL DEFAULT 15.00,
    cargo_fijo_usd REAL NOT NULL,
    costo_m3_exceso REAL NOT NULL,
    vigente INTEGER DEFAULT 1,
    actualizado_en TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE medidores (
    id_medidor INTEGER PRIMARY KEY AUTOINCREMENT,
    id_abonado INTEGER NOT NULL,
    id_tarifa INTEGER NOT NULL,
    dev_eui TEXT UNIQUE NOT NULL,
    codigo_medidor TEXT UNIQUE NOT NULL,
    latitud_wgs84 REAL NOT NULL,
    longitud_wgs84 REAL NOT NULL,
    altitud_msnm REAL DEFAULT 2730.00,
    estado_operativo TEXT DEFAULT 'OPERATIVO',
    fecha_registro DATE DEFAULT CURRENT_DATE,
    FOREIGN KEY (id_abonado) REFERENCES abonados(id_abonado),
    FOREIGN KEY (id_tarifa) REFERENCES parametros_tarifarios(id_tarifa)
);

CREATE TABLE lecturas_medidor (
    tiempo_lectura TIMESTAMP NOT NULL,
    id_medidor INTEGER NOT NULL,
    volumen_acum_m3 REAL NOT NULL,
    caudal_l_min REAL DEFAULT 0.000,
    bateria_mv INTEGER,
    rssi_dbm INTEGER,
    snr_db REAL,
    fcnt_uplink INTEGER,
    payload_hex TEXT,
    PRIMARY KEY (tiempo_lectura, id_medidor),
    FOREIGN KEY (id_medidor) REFERENCES medidores(id_medidor)
);

CREATE TABLE alertas (
    id_alerta INTEGER PRIMARY KEY AUTOINCREMENT,
    id_medidor INTEGER NOT NULL,
    tipo_alerta TEXT NOT NULL,
    severidad TEXT DEFAULT 'MEDIA',
    mensaje TEXT NOT NULL,
    valor_detectado REAL,
    fecha_generacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    resuelta INTEGER DEFAULT 0,
    fecha_resolucion TIMESTAMP,
    FOREIGN KEY (id_medidor) REFERENCES medidores(id_medidor)
);

CREATE TABLE prefacturas (
    id_prefactura INTEGER PRIMARY KEY AUTOINCREMENT,
    id_abonado INTEGER NOT NULL,
    id_medidor INTEGER NOT NULL,
    id_tarifa INTEGER NOT NULL,
    periodo_anio_mes TEXT NOT NULL,
    lectura_ini_m3 REAL NOT NULL,
    lectura_fin_m3 REAL NOT NULL,
    consumo_m3 REAL NOT NULL,
    subtotal_base_usd REAL NOT NULL,
    subtotal_exceso_usd REAL DEFAULT 0.00,
    total_pagar_usd REAL NOT NULL,
    estado_pago TEXT DEFAULT 'PENDIENTE',
    generada_en TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (id_medidor, periodo_anio_mes),
    FOREIGN KEY (id_abonado) REFERENCES abonados(id_abonado),
    FOREIGN KEY (id_medidor) REFERENCES medidores(id_medidor),
    FOREIGN KEY (id_tarifa) REFERENCES parametros_tarifarios(id_tarifa)
);
""")

# Hashes PBKDF2-HMAC-SHA256 para las cuentas de prueba de la Semana 4
hash_admin = generar_hash_clave("Admin2026!", "1a2b3c4d5e6f708192a3b4c5d6e7f801")
hash_tecnico = generar_hash_clave("Tecnico2026!", "2b3c4d5e6f708192a3b4c5d6e7f80102")
hash_abonado = generar_hash_clave("Abonado2026!", "3c4d5e6f708192a3b4c5d6e7f8010203")

cur.executescript("""
INSERT INTO roles (id_rol, nombre_rol, descripcion, nivel_acceso) VALUES
    (1, 'ADMINISTRADOR', 'Acceso total: gestión de usuarios, medidores, tarifas y facturación', 10),
    (2, 'OPERADOR_TECNICO', 'Monitoreo de red LoRaWAN, visualización de alertas y registro de lecturas', 5),
    (3, 'USUARIO_FINAL', 'Consulta ciudadana: visualización del consumo propio y facturas', 1);
""")

cur.executemany(
    """
    INSERT INTO usuarios (id_usuario, id_rol, identificacion, nombres_completos, correo_electronico, password_hash, activo)
    VALUES (?, ?, ?, ?, ?, ?, 1)
    """,
    [
        ("a0eebc99-9c0b-4ef8-bb6d-6bb9bd380a11", 1, "1710000001", "Administrador General IoT", "admin@smartwater.local", hash_admin),
        ("b0eebc99-9c0b-4ef8-bb6d-6bb9bd380a22", 2, "1710000002", "Técnico de Red LoRaWAN", "tecnico@smartwater.local", hash_tecnico),
        ("c0eebc99-9c0b-4ef8-bb6d-6bb9bd380a33", 3, "1710000003", "Abonado Piloto 01", "abonado01@smartwater.local", hash_abonado),
    ],
)

cur.executescript("""
INSERT INTO abonados (id_abonado, id_usuario, codigo_abonado, identificacion, apellidos_nombres, sector_zona, direccion_referencia, telefono_contacto) VALUES
    (1, 'c0eebc99-9c0b-4ef8-bb6d-6bb9bd380a33', 'AB-001', '1710000003', 'Mendoza Pérez Carlos Alberto', 'Sector Norte', 'Av. Principal y Callejón A, Lote 12', '0991112233'),
    (2, NULL, 'AB-002', '1710000004', 'Gómez Morales Silvia Patricia', 'Sector Centro', 'Calle Sucre e Interoceánica, Predio 45', '0994445566'),
    (3, NULL, 'AB-003', '1710000005', 'Restaurante El Piloto / Jaime Vera', 'Sector Sur', 'Panamericana Sur Km 18, Local Comercial 3', '0987778899');

INSERT INTO parametros_tarifarios (id_tarifa, categoria, rango_min_m3, rango_max_m3, cargo_fijo_usd, costo_m3_exceso, vigente) VALUES
    (1, 'RESIDENCIAL_BASE', 0.00, 15.00, 3.50, 0.25, 1),
    (2, 'RESIDENCIAL_EXCESO', 15.01, 30.00, 3.50, 0.40, 1),
    (3, 'COMERCIAL_ESTANDAR', 0.00, 15.00, 6.00, 0.55, 1),
    (4, 'OFICIAL_COMUNITARIA', 0.00, 25.00, 2.50, 0.20, 1);

INSERT INTO medidores (id_medidor, id_abonado, id_tarifa, dev_eui, codigo_medidor, latitud_wgs84, longitud_wgs84, altitud_msnm, estado_operativo) VALUES
    (1, 1, 1, '70B3D57ED0060001', 'MED-PILOTO-01', -0.388420, -78.521150, 2735.00, 'OPERATIVO'),
    (2, 2, 1, '70B3D57ED0060002', 'MED-PILOTO-02', -0.389610, -78.522840, 2728.50, 'OPERATIVO'),
    (3, 3, 3, '70B3D57ED0060003', 'MED-PILOTO-03', -0.391050, -78.524120, 2742.00, 'OPERATIVO');

INSERT INTO alertas (id_medidor, tipo_alerta, severidad, mensaje, valor_detectado, fecha_generacion, resuelta) VALUES
    (1, 'POSIBLE_FUGA', 'ALTA', 'Flujo continuo detectado durante más de 6 horas consecutivas (>0.8 L/min)', 1.250, datetime('now', '-3 hours'), 0),
    (3, 'CONSUMO_ELEVADO', 'MEDIA', 'Consumo atípico superior al 150% del promedio de la franja horaria comercial', 4.800, datetime('now', '-1 day'), 1);
""")

# Insertar 24 lecturas horarias iniciales por medidor
now = datetime.datetime.now(datetime.timezone.utc)
for m_id in [1, 2, 3]:
    for i in range(1, 25):
        t = (now - datetime.timedelta(hours=i)).isoformat()
        vol = round(12.5000 + (m_id * 5.0) + (24 - i) * 0.045, 4)
        flow = 0.0 if i % 6 == 0 else round(1.200 + (m_id * 0.40) + (i % 3) * 0.150, 3)
        bat = 3580 + (m_id * 20) - (24 - i)
        rssi = -105 + (m_id * 3)
        snr = round(7.50 + (m_id * 0.50), 2)
        fcnt = 100 + (24 - i)
        cur.execute(
            """
            INSERT INTO lecturas_medidor
            (tiempo_lectura, id_medidor, volumen_acum_m3, caudal_l_min, bateria_mv, rssi_dbm, snr_db, fcnt_uplink, payload_hex)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, '0102030405060708')
            """,
            (t, m_id, vol, flow, bat, rssi, snr, fcnt),
        )

conn.commit()

cur.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
tables = [r[0] for r in cur.fetchall() if r[0] != "sqlite_sequence"]
print(f"Created {len(tables)} tables: {tables}")
for t in tables:
    cur.execute(f"SELECT COUNT(*) FROM {t}")
    print(f"  {t}: {cur.fetchone()[0]} rows")
conn.close()
