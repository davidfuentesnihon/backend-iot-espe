# Smart Water Metering System – IoT Backend (Actividad 8)

> **Universidad de las Fuerzas Armadas – ESPE**  
> **Departamento de Eléctrica y Electrónica | Unidad de Vinculación con la Sociedad**  
> **Proyecto:** EE-GP-0063-2026 (*LoRaWAN-based Smart Water Metering System*)  
> **Responsable:** Aaron Fuentes (Actividades 8 y 9)  
> **Semana 2:** Configuración del entorno de servidor, orquestación de contenedores y diseño de base de datos de series temporales.

---

## 1. Arquitectura del Sistema y Enfoque Desacoplado

Para asegurar que el desarrollo del **Backend IoT (Actividad 8)** y el **Frontend IoT (Actividad 9)** avance de forma consistente y autónoma sin bloqueos frente a la calibración de hardware en campo (Actividades 5 y 6) ni el despliegue del gateway físico (Actividad 7), el sistema está diseñado bajo una arquitectura modular y parametrizable:

1. **Persistencia Híbrida:** PostgreSQL 16 con la extensión **TimescaleDB** para particionar automáticamente las lecturas de caudal y volumen acumulado cada 7 días en hipertablas.
2. **Cola de Eventos Asíncrona:** Broker **Eclipse Mosquitto 2.0** (puertos 1883 TCP y 9001 WebSockets) para recepción de tramas de telemetría.
3. **Parametrización Dinámica:** Las categorías tarifarias, umbrales de alerta y medidores están en base de datos y se gestionan mediante la API REST, permitiendo integrar cualquier pliego tarifario sin modificar código.
4. **Datos Semilla (Seeds):** Precarga de 3 medidores virtuales (`MED-PILOTO-01`, `02`, `03`) con coordenadas de referencia y 72 lecturas horarias para pruebas inmediatas de visualización y facturación.

---

## 2. Estructura del Repositorio

```text
backend-iot/
├── .env.example               # Plantilla de variables de entorno documentadas
├── .gitignore                 # Exclusión de archivos binarios, credenciales y volúmenes
├── docker-compose.yml         # Orquestación de TimescaleDB, Mosquitto y pgAdmin 4
├── README.md                  # Manual técnico y guía de despliegue
├── db/
│   └── init/
│       ├── 01_init_schema_iot.sql  # DDL: 8 tablas normalizadas + hipertabla TimescaleDB
│       └── 02_seed_data_iot.sql    # DML: Datos semilla para pruebas autónomas
├── mosquitto/
│   └── config/
│       └── mosquitto.conf     # Configuración de broker MQTT y WebSockets
├── scripts/
│   ├── init_local_db.py       # Script de verificación y validación de esquema
│   └── simulate_meter_uplink.py # Simulador de tramas LoRaWAN uplink
└── src/                       # Código fuente del servicio Backend (Semanas 3 a 6)
```

---

## 3. Modelo de Base de Datos (`smart_water_iot_db`)

El esquema consta de 8 entidades diseñadas para soportar alta transaccionalidad y consultas de series temporales:

| Tabla | Tipo de Entidad | Clave Primaria (PK) | Descripción |
| :--- | :--- | :--- | :--- |
| `roles` | Catálogo RBAC | `id_rol` (SERIAL) | Perfiles de acceso (Administrador, Operador Técnico, Usuario Final). |
| `usuarios` | Seguridad | `id_usuario` (UUID) | Cuentas para autenticación con tokens JWT y hashing bcrypt. |
| `abonados` | Maestro | `id_abonado` (SERIAL) | Padrón de titulares asociados a cada punto de consumo. |
| `parametros_tarifarios` | Configuración | `id_tarifa` (SERIAL) | Rangos de consumo base, exceso y costos editables por API. |
| `medidores` | Inventario IoT | `id_medidor` (SERIAL) | DevEUI, código de hardware y coordenadas GPS WGS84. |
| `lecturas_medidor` | Hipertabla | `(tiempo_lectura, id_medidor)` | Serie temporal particionada para volumen ($m^3$) y caudal ($L/min$). |
| `alertas` | Eventos | `id_alerta` (BIGSERIAL) | Notificaciones de fugas continuas, sobreconsumo o inactividad >24h. |
| `prefacturas` | Transaccional | `id_prefactura` (BIGSERIAL) | Consolidación de cierres mensuales y cálculo de valores a pagar. |

---

## 4. Guía de Puesta en Marcha (Despliegue Rápido)

### Prerrequisitos
- Docker Engine >= 24.0
- Docker Compose >= 2.20
- Git

### Pasos de Instalación

1. **Clonar el repositorio:**
   ```bash
   git clone <URL_DE_TU_REPOSITORIO_GITHUB>
   cd backend-iot
   ```

2. **Configurar las variables de entorno:**
   ```bash
   cp .env.example .env
   ```

3. **Iniciar los servicios con Docker Compose:**
   ```bash
   docker compose up -d
   ```
   *Nota: En el primer arranque, los scripts `01_init_schema_iot.sql` y `02_seed_data_iot.sql` se ejecutarán automáticamente en PostgreSQL/TimescaleDB.*

4. **Verificar el estado de los contenedores:**
   ```bash
   docker compose ps
   ```
   Los contenedores `iot_timescaledb`, `iot_mqtt_broker` e `iot_db_admin` deben reportar estado `Up (healthy)`.

5. **Acceder a la consola de administración (pgAdmin 4):**
   - URL: `http://localhost:5050`
   - Usuario: `admin@iot-smartwater.local` (o el configurado en `.env`)
   - Contraseña: `Admin2026_Secure!`

6. **Simular envío de tramas de telemetría:**
   ```bash
   python3 scripts/simulate_meter_uplink.py
   ```

---

## 5. Próximos Pasos (Semana 3)
- Conexión del servicio backend al broker MQTT (`iot_mqtt_broker`).
- Implementación del decodificador de payloads hexadecimales de los medidores.
- Inserción transaccional automatizada en la hipertabla `lecturas_medidor`.
