# Smart Water Metering System – IoT Backend (Actividad 8)

> **Universidad de las Fuerzas Armadas – ESPE**  
> **Departamento de Eléctrica y Electrónica | Unidad de Vinculación con la Sociedad**  
> **Proyecto:** EE-GP-0063-2026  
> **Responsable:** Aaron Fuentes – Actividades 8 y 9  
> **Estado actual:** Semana 3 – Servicio de ingesta, decodificación de tramas de 11 bytes y almacenamiento automático en base de datos.

---

## 1. Arquitectura del Sistema

El repositorio contiene la infraestructura de contenedores, el modelo de base de datos de series temporales y el servicio de ingesta y decodificación de lecturas de los medidores inteligentes:

1. **Persistencia de Datos:** PostgreSQL 16 con la extensión **TimescaleDB** para particionar automáticamente las lecturas de caudal y volumen acumulado cada 7 días en la hipertabla `lecturas_medidor`.
2. **Recepción de Mensajes:** Broker **Eclipse Mosquitto 2.0** en los puertos 1883 TCP y 9001 WebSockets para suscripción al tópico `medidores/+/up` y ruta HTTP POST `/api/v1/ingesta/uplink`.
3. **Decodificador de Tramas de 11 Bytes:** Módulo `src/ingesta_decodificador_iot.py` que desempaqueta tramas de 22 caracteres hexadecimales en formato Big-Endian para obtener volumen acumulado en $m^3$, caudal instantáneo en $L/min$, voltaje de batería en $mV$ y estado del medidor.
4. **Bitácora de Operación:** Registro automático de cada trama recibida y almacenada en `logs/ingesta_lorawan.log`.

---

## 2. Estructura del Repositorio

```text
backend-iot/
├── .env.example                      # Plantilla de variables de entorno
├── .gitignore                        # Exclusión de archivos temporales y credenciales
├── docker-compose.yml                # Orquestación de TimescaleDB, Mosquitto y pgAdmin 4
├── README.md                         # Documentación técnica del proyecto
├── db/
│   ├── smart_water_iot_local.sqlite  # Base de datos local con las 8 tablas y lecturas decodificadas
│   └── init/
│       ├── 01_init_schema_iot.sql    # DDL: 8 tablas normalizadas + hipertabla TimescaleDB
│       └── 02_seed_data_iot.sql      # DML: Datos iniciales de roles, usuarios, tarifas y 3 medidores
├── logs/
│   └── ingesta_lorawan.log           # Bitácora de recepción y guardado de tramas (Semana 3)
├── mosquitto/
│   └── config/
│       └── mosquitto.conf            # Configuración del broker MQTT
├── scripts/
│   ├── init_local_db.py              # Script de inicialización de la base de datos local
│   └── simulate_meter_uplink.py      # Generador de tramas hexadecimales de 11 bytes
└── src/
    └── ingesta_decodificador_iot.py  # Servicio de ingesta y decodificador de tramas (Semana 3)
```

---

## 3. Estructura de la Trama del Medidor (11 Bytes / 22 Caracteres Hex)

| Posición | Longitud | Variable | Tipo Binario | Conversión |
| :--- | :--- | :--- | :--- | :--- |
| **Byte 0** | 1 byte | Versión de protocolo | `uint8` | Valor fijo `0x01` |
| **Bytes 1 a 4** | 4 bytes | Volumen acumulado | `uint32` Big-Endian | `valor / 10000.0` ($m^3$) |
| **Bytes 5 a 6** | 2 bytes | Caudal instantáneo | `uint16` Big-Endian | `valor / 1000.0` ($L/min$) |
| **Bytes 7 a 8** | 2 bytes | Voltaje de batería | `uint16` Big-Endian | Valor directo ($mV$) |
| **Bytes 9 a 10** | 2 bytes | Estado del medidor | `uint16` Big-Endian | `0x0000` = Normal |

---

## 4. Ejecución y Pruebas

1. **Levantar los contenedores del entorno:**
   ```bash
   cp .env.example .env
   docker compose up -d
   ```

2. **Ejecutar el servicio de ingesta y decodificación de tramas (Semana 3):**
   ```bash
   python3 src/ingesta_decodificador_iot.py
   ```

3. **Consultar la bitácora generada:**
   ```bash
   cat logs/ingesta_lorawan.log
   ```
