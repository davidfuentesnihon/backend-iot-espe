-- ==============================================================================
-- UNIVERSIDAD DE LAS FUERZAS ARMADAS - ESPE
-- PROYECTO: EE-GP-0063-2026 (LoRaWAN Smart Water Metering System)
-- ACTIVIDAD 8: IMPLEMENTACIÓN DEL BACKEND IoT (SEMANA 2)
-- SCRIPT DE SEMILLAS: 02_seed_data_iot.sql (Datos de prueba para trabajo autónomo)
-- ==============================================================================

-- 1. Insertar Roles del Sistema (RBAC)
INSERT INTO roles (id_rol, nombre_rol, descripcion, nivel_acceso) VALUES
    (1, 'ADMINISTRADOR', 'Acceso total: gestión de usuarios, medidores, tarifas y facturación', 10),
    (2, 'OPERADOR_TECNICO', 'Monitoreo de red LoRaWAN, visualización de alertas y registro de lecturas', 5),
    (3, 'USUARIO_FINAL', 'Consulta ciudadana: visualización del consumo propio y facturas', 1)
ON CONFLICT (id_rol) DO UPDATE 
    SET nombre_rol = EXCLUDED.nombre_rol, descripcion = EXCLUDED.descripcion;

-- 2. Insertar Usuario Administrador de Prueba (password: Admin2026! - bcrypt hash)
INSERT INTO usuarios (id_usuario, id_rol, identificacion, nombres_completos, correo_electronico, password_hash, activo) VALUES
    ('a0eebc99-9c0b-4ef8-bb6d-6bb9bd380a11', 1, '1710000001', 'Administrador General IoT', 'admin@smartwater.local', '$2b$10$wT0lXbW6eH5zS9jL0mN4IuXqA1mG5iC8vE2yB7kP9oR3tU1vW4xY.', TRUE),
    ('b0eebc99-9c0b-4ef8-bb6d-6bb9bd380a22', 2, '1710000002', 'Técnico de Red LoRaWAN', 'tecnico@smartwater.local', '$2b$10$wT0lXbW6eH5zS9jL0mN4IuXqA1mG5iC8vE2yB7kP9oR3tU1vW4xY.', TRUE),
    ('c0eebc99-9c0b-4ef8-bb6d-6bb9bd380a33', 3, '1710000003', 'Abonado Piloto 01', 'abonado01@smartwater.local', '$2b$10$wT0lXbW6eH5zS9jL0mN4IuXqA1mG5iC8vE2yB7kP9oR3tU1vW4xY.', TRUE)
ON CONFLICT (identificacion) DO NOTHING;

-- 3. Insertar Padrón Base de Abonados Piloto
INSERT INTO abonados (id_abonado, id_usuario, codigo_abonado, identificacion, apellidos_nombres, sector_zona, direccion_referencia, telefono_contacto) VALUES
    (1, 'c0eebc99-9c0b-4ef8-bb6d-6bb9bd380a33', 'AB-001', '1710000003', 'Mendoza Pérez Carlos Alberto', 'Sector Norte', 'Av. Principal y Callejón A, Lote 12', '0991112233'),
    (2, NULL, 'AB-002', '1710000004', 'Gómez Morales Silvia Patricia', 'Sector Centro', 'Calle Sucre e Interoceánica, Predio 45', '0994445566'),
    (3, NULL, 'AB-003', '1710000005', 'Restaurante El Piloto / Jaime Vera', 'Sector Sur', 'Panamericana Sur Km 18, Local Comercial 3', '0987778899')
ON CONFLICT (id_abonado) DO NOTHING;

-- 4. Insertar Pliego Tarifario Configurable
INSERT INTO parametros_tarifarios (id_tarifa, categoria, rango_min_m3, rango_max_m3, cargo_fijo_usd, costo_m3_exceso, vigente) VALUES
    (1, 'RESIDENCIAL_BASE', 0.00, 15.00, 3.50, 0.25, TRUE),
    (2, 'RESIDENCIAL_EXCESO', 15.01, 30.00, 3.50, 0.40, TRUE),
    (3, 'COMERCIAL_ESTANDAR', 0.00, 15.00, 6.00, 0.55, TRUE),
    (4, 'OFICIAL_COMUNITARIA', 0.00, 25.00, 2.50, 0.20, TRUE)
ON CONFLICT (id_tarifa) DO UPDATE
    SET categoria = EXCLUDED.categoria, cargo_fijo_usd = EXCLUDED.cargo_fijo_usd, costo_m3_exceso = EXCLUDED.costo_m3_exceso;

-- 5. Insertar 3 Medidores Inteligentes Piloto Georreferenciados
INSERT INTO medidores (id_medidor, id_abonado, id_tarifa, dev_eui, codigo_medidor, latitud_wgs84, longitud_wgs84, altitud_msnm, estado_operativo) VALUES
    (1, 1, 1, '70B3D57ED0060001', 'MED-PILOTO-01', -0.388420, -78.521150, 2735.00, 'OPERATIVO'),
    (2, 2, 1, '70B3D57ED0060002', 'MED-PILOTO-02', -0.389610, -78.522840, 2728.50, 'OPERATIVO'),
    (3, 3, 3, '70B3D57ED0060003', 'MED-PILOTO-03', -0.391050, -78.524120, 2742.00, 'OPERATIVO')
ON CONFLICT (id_medidor) DO NOTHING;

-- 6. Insertar Lecturas de Prueba (Serie de Tiempo) para Validar Gráficas y Agregaciones
-- Genera 24 lecturas horarias para cada uno de los 3 medidores durante el día anterior
INSERT INTO lecturas_medidor (tiempo_lectura, id_medidor, volumen_acum_m3, caudal_l_min, bateria_mv, rssi_dbm, snr_db, fcnt_uplink, payload_hex)
SELECT
    NOW() - (i || ' hours')::INTERVAL AS tiempo_lectura,
    m.id_medidor,
    ROUND((12.5000 + (m.id_medidor * 5.0) + (24 - i) * 0.045)::NUMERIC, 4) AS volumen_acum_m3,
    ROUND((CASE WHEN i % 6 = 0 THEN 0.000 ELSE (1.200 + (m.id_medidor * 0.40) + (i % 3) * 0.150) END)::NUMERIC, 3) AS caudal_l_min,
    3580 + (m.id_medidor * 20) - (24 - i) AS bateria_mv,
    -105 + (m.id_medidor * 3) AS rssi_dbm,
    7.50 + (m.id_medidor * 0.50) AS snr_db,
    (100 + (24 - i)) AS fcnt_uplink,
    '0102030405060708' AS payload_hex
FROM medidores m
CROSS JOIN generate_series(1, 24) AS i
ON CONFLICT (tiempo_lectura, id_medidor) DO NOTHING;

-- 7. Insertar Alerta de Prueba (Regla de negocio simulada)
INSERT INTO alertas (id_medidor, tipo_alerta, severidad, mensaje, valor_detectado, fecha_generacion, resuelta) VALUES
    (1, 'POSIBLE_FUGA', 'ALTA', 'Flujo continuo detectado durante más de 6 horas consecutivas (>0.8 L/min)', 1.250, NOW() - INTERVAL '3 hours', FALSE),
    (3, 'CONSUMO_ELEVADO', 'MEDIA', 'Consumo atípico superior al 150% del promedio de la franja horaria comercial', 4.800, NOW() - INTERVAL '1 day', TRUE)
ON CONFLICT DO NOTHING;
