-- ==============================================================================
-- UNIVERSIDAD DE LAS FUERZAS ARMADAS - ESPE
-- PROYECTO: EE-GP-0063-2026 (LoRaWAN Smart Water Metering System)
-- ACTIVIDAD 8: IMPLEMENTACIÓN DEL BACKEND IoT (SEMANA 2)
-- SCRIPT DE INICIALIZACIÓN: 01_init_schema_iot.sql
-- ==============================================================================

-- 1. Extensiones requeridas
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS timescaledb;

-- 2. Tabla: roles (Control de acceso basado en roles - RBAC)
CREATE TABLE IF NOT EXISTS roles (
    id_rol SERIAL PRIMARY KEY,
    nombre_rol VARCHAR(40) UNIQUE NOT NULL,
    descripcion VARCHAR(150),
    nivel_acceso SMALLINT NOT NULL DEFAULT 1,
    creado_en TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 3. Tabla: usuarios (Cuentas para API REST y Frontend Web/Móvil)
CREATE TABLE IF NOT EXISTS usuarios (
    id_usuario UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    id_rol INT NOT NULL REFERENCES roles(id_rol) ON UPDATE CASCADE,
    identificacion VARCHAR(13) UNIQUE NOT NULL,
    nombres_completos VARCHAR(120) NOT NULL,
    correo_electronico VARCHAR(100) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    activo BOOLEAN NOT NULL DEFAULT TRUE,
    creado_en TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 4. Tabla: abonados (Padrón de titulares / abonados)
CREATE TABLE IF NOT EXISTS abonados (
    id_abonado SERIAL PRIMARY KEY,
    id_usuario UUID UNIQUE REFERENCES usuarios(id_usuario) ON DELETE SET NULL,
    codigo_abonado VARCHAR(20) UNIQUE NOT NULL,
    identificacion VARCHAR(13) UNIQUE NOT NULL,
    apellidos_nombres VARCHAR(140) NOT NULL,
    sector_zona VARCHAR(80) NOT NULL,
    direccion_referencia VARCHAR(160) NOT NULL,
    telefono_contacto VARCHAR(20),
    estado_servicio VARCHAR(20) NOT NULL DEFAULT 'ACTIVO',
    creado_en TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 5. Tabla: parametros_tarifarios (Pliego de tarifas dinámico y configurable vía API)
CREATE TABLE IF NOT EXISTS parametros_tarifarios (
    id_tarifa SERIAL PRIMARY KEY,
    categoria VARCHAR(40) UNIQUE NOT NULL,
    rango_min_m3 NUMERIC(8,2) NOT NULL DEFAULT 0.00,
    rango_max_m3 NUMERIC(8,2) NOT NULL DEFAULT 15.00,
    cargo_fijo_usd NUMERIC(8,2) NOT NULL,
    costo_m3_exceso NUMERIC(8,2) NOT NULL,
    vigente BOOLEAN NOT NULL DEFAULT TRUE,
    actualizado_en TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 6. Tabla: medidores (Inventario de nodos IoT georreferenciados)
CREATE TABLE IF NOT EXISTS medidores (
    id_medidor SERIAL PRIMARY KEY,
    id_abonado INT NOT NULL REFERENCES abonados(id_abonado) ON DELETE RESTRICT,
    id_tarifa INT NOT NULL REFERENCES parametros_tarifarios(id_tarifa) ON UPDATE CASCADE,
    dev_eui CHAR(16) UNIQUE NOT NULL,
    codigo_medidor VARCHAR(40) UNIQUE NOT NULL,
    latitud_wgs84 DECIMAL(9,6) NOT NULL,
    longitud_wgs84 DECIMAL(9,6) NOT NULL,
    altitud_msnm NUMERIC(6,2) DEFAULT 2730.00,
    estado_operativo VARCHAR(20) NOT NULL DEFAULT 'OPERATIVO',
    fecha_registro DATE NOT NULL DEFAULT CURRENT_DATE
);

-- 7. Tabla: lecturas_medidor (Series de tiempo de consumo y telemetría de radio)
CREATE TABLE IF NOT EXISTS lecturas_medidor (
    tiempo_lectura TIMESTAMPTZ NOT NULL,
    id_medidor INT NOT NULL REFERENCES medidores(id_medidor) ON DELETE CASCADE,
    volumen_acum_m3 NUMERIC(12,4) NOT NULL CHECK (volumen_acum_m3 >= 0),
    caudal_l_min NUMERIC(8,3) NOT NULL DEFAULT 0.000,
    bateria_mv INTEGER,
    rssi_dbm SMALLINT,
    snr_db NUMERIC(5,2),
    fcnt_uplink INTEGER,
    payload_hex VARCHAR(64),
    PRIMARY KEY (tiempo_lectura, id_medidor)
);

-- Conversión a Hipertabla TimescaleDB particionada cada 7 días
SELECT create_hypertable('lecturas_medidor', 'tiempo_lectura', chunk_time_interval => INTERVAL '7 days', if_not_exists => TRUE);

-- Índices de consulta rápida para series temporales
CREATE INDEX IF NOT EXISTS idx_lecturas_medidor_tiempo ON lecturas_medidor (id_medidor, tiempo_lectura DESC);
CREATE INDEX IF NOT EXISTS idx_lecturas_tiempo_solo ON lecturas_medidor (tiempo_lectura DESC);

-- 8. Tabla: alertas (Eventos operativos, detección de fugas e inactividad)
CREATE TABLE IF NOT EXISTS alertas (
    id_alerta BIGSERIAL PRIMARY KEY,
    id_medidor INT NOT NULL REFERENCES medidores(id_medidor) ON DELETE CASCADE,
    tipo_alerta VARCHAR(40) NOT NULL, -- POSIBLE_FUGA, CONSUMO_EXCESIVO, NODO_INACTIVO, BATERIA_BAJA
    severidad VARCHAR(20) NOT NULL DEFAULT 'MEDIA', -- BAJA, MEDIA, ALTA, CRITICA
    mensaje VARCHAR(255) NOT NULL,
    valor_detectado NUMERIC(10,3),
    fecha_generacion TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    resuelta BOOLEAN NOT NULL DEFAULT FALSE,
    fecha_resolucion TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_alertas_medidor_estado ON alertas (id_medidor, resuelta, fecha_generacion DESC);

-- 9. Tabla: prefacturas (Motor de cálculo y consolidación mensual)
CREATE TABLE IF NOT EXISTS prefacturas (
    id_prefactura BIGSERIAL PRIMARY KEY,
    id_abonado INT NOT NULL REFERENCES abonados(id_abonado),
    id_medidor INT NOT NULL REFERENCES medidores(id_medidor),
    id_tarifa INT NOT NULL REFERENCES parametros_tarifarios(id_tarifa),
    periodo_anio_mes CHAR(7) NOT NULL, -- Formato: YYYY-MM
    lectura_ini_m3 NUMERIC(12,4) NOT NULL,
    lectura_fin_m3 NUMERIC(12,4) NOT NULL,
    consumo_m3 NUMERIC(10,4) NOT NULL,
    subtotal_base_usd NUMERIC(8,2) NOT NULL,
    subtotal_exceso_usd NUMERIC(8,2) NOT NULL DEFAULT 0.00,
    total_pagar_usd NUMERIC(8,2) NOT NULL,
    estado_pago VARCHAR(20) NOT NULL DEFAULT 'PENDIENTE',
    generada_en TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (id_medidor, periodo_anio_mes)
);
CREATE INDEX IF NOT EXISTS idx_prefacturas_periodo ON prefacturas (periodo_anio_mes, id_abonado);
