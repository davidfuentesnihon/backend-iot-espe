# Smart Water Metering System – IoT Backend (Actividad 8)

> **Universidad de las Fuerzas Armadas – ESPE**  
> **Departamento de Eléctrica y Electrónica | Unidad de Vinculación con la Sociedad**  
> **Proyecto:** EE-GP-0063-2026  
> **Responsable:** Aaron Fuentes – Actividades 8 y 9  
> **Estado actual:** Semana 4 – Capa de servicios API REST, autenticación JWT HS256, control de acceso por roles, especificación OpenAPI 3.0 y colección de pruebas Postman.

---

## 1. Arquitectura del Sistema

El repositorio contiene la infraestructura de contenedores, el modelo de base de datos de series temporales, el servicio de ingesta de tramas LoRaWAN y la capa de servicios API REST con seguridad JWT:

1. **Persistencia de Datos (Semana 2):** PostgreSQL 16 con la extensión **TimescaleDB** para particionar automáticamente las lecturas de caudal y volumen acumulado cada 7 días en la hipertabla `lecturas_medidor`.
2. **Recepción e Ingesta de Tramas (Semana 3):** Broker **Eclipse Mosquitto 2.0** (puertos 1883 TCP / 9001 WebSockets) y módulo `src/ingesta_decodificador_iot.py` para decodificar tramas de 11 bytes (22 caracteres hexadecimales) y registrar la bitácora en `logs/ingesta_lorawan.log`.
3. **API REST y Seguridad JWT (Semana 4):** Servicio `src/api_rest_iot.py` que expone endpoints CRUD para usuarios, roles, abonados y medidores georreferenciados, con cifrado de contraseñas **PBKDF2-HMAC-SHA256**, tokens **JWT HS256** (vigencia de 8 horas) y control de acceso basado en roles (`ADMINISTRADOR`, `OPERADOR_TECNICO`, `USUARIO_FINAL`).
4. **Documentación y Pruebas (Semana 4):** Especificación OpenAPI 3.0 en `docs/openapi_semana4.json`, colección Postman en `docs/postman_collection_semana4.json` y bitácora automatizada en `logs/pruebas_api_semana4.log`.

---

## 2. Estructura del Repositorio

```text
backend-iot/
├── .env.example                            # Plantilla de variables de entorno
├── .gitignore                              # Exclusión de archivos temporales y credenciales
├── docker-compose.yml                      # Orquestación de TimescaleDB, Mosquitto y pgAdmin 4
├── README.md                               # Documentación técnica del proyecto
├── db/
│   ├── smart_water_iot_local.sqlite        # Base de datos local con las 8 tablas, hashes PBKDF2 y lecturas
│   └── init/
│       ├── 01_init_schema_iot.sql          # DDL: 8 tablas normalizadas + hipertabla TimescaleDB
│       └── 02_seed_data_iot.sql            # DML: Datos iniciales de roles, usuarios, tarifas y 3 medidores
├── docs/
│   ├── openapi_semana4.json                # Especificación OpenAPI 3.0 de la API REST (Semana 4)
│   └── postman_collection_semana4.json     # Colección de pruebas importable en Postman (Semana 4)
├── logs/
│   ├── ingesta_lorawan.log                 # Bitácora de recepción y guardado de tramas (Semana 3)
│   └── pruebas_api_semana4.log             # Bitácora de 7 casos de prueba API REST y JWT (Semana 4)
├── mosquitto/
│   └── config/
│       └── mosquitto.conf                  # Configuración del broker MQTT
├── scripts/
│   ├── init_local_db.py                    # Inicialización de BD local con hashes PBKDF2-SHA256
│   ├── simulate_meter_uplink.py            # Generador de tramas hexadecimales de 11 bytes
│   └── test_api_semana4.py                 # Suite automatizada de pruebas CP-01 a CP-07 (Semana 4)
└── src/
    ├── ingesta_decodificador_iot.py        # Servicio de ingesta y decodificador de tramas (Semana 3)
    └── api_rest_iot.py                     # Servidor API REST con autenticación JWT y roles (Semana 4)
```

---

## 3. Endpoints API REST y Credenciales de Prueba (Semana 4)

| Método | Ruta | Roles Autorizados | Descripción |
| :--- | :--- | :--- | :--- |
| **POST** | `/api/v1/auth/login` | Público | Valida credenciales PBKDF2-SHA256 y emite token JWT HS256 (8h). |
| **GET** | `/api/v1/auth/perfil` | Todos los roles | Devuelve el perfil y nivel de acceso del token activo. |
| **GET** | `/api/v1/roles` | `ADMINISTRADOR` | Lista el catálogo de roles del sistema. |
| **GET** | `/api/v1/usuarios` | `ADMINISTRADOR` | Lista usuarios registrados omitiendo los hashes de contraseña. |
| **POST** | `/api/v1/usuarios` | `ADMINISTRADOR` | Crea un usuario aplicando hash PBKDF2-SHA256. |
| **GET** | `/api/v1/abonados` | `ADMINISTRADOR`, `OPERADOR_TECNICO` | Consulta el padrón completo de abonados. |
| **POST** | `/api/v1/abonados` | `ADMINISTRADOR` | Registra un nuevo abonado validando unicidad. |
| **GET** | `/api/v1/medidores` | Todos los roles | Lista todos los medidores o solo el medidor propio para `USUARIO_FINAL`. |
| **POST** | `/api/v1/medidores` | `ADMINISTRADOR` | Registra un nuevo medidor georreferenciado. |
| **PUT** | `/api/v1/medidores/{id}` | `ADMINISTRADOR` | Actualiza tarifa, coordenadas o estado operativo del medidor. |

**Credenciales locales de prueba:**
- **Administrador (`nivel_acceso = 10`):** `admin@smartwater.local` / `Admin2026!`
- **Operador Técnico (`nivel_acceso = 5`):** `tecnico@smartwater.local` / `Tecnico2026!`
- **Usuario Piloto (`nivel_acceso = 1`):** `abonado01@smartwater.local` / `Abonado2026!`

---

## 4. Ejecución y Pruebas

1. **Inicializar la base de datos local con contraseñas cifradas:**
   ```bash
   python3 scripts/init_local_db.py
   ```

2. **Ejecutar la ingesta de tramas (Semana 3):**
   ```bash
   python3 src/ingesta_decodificador_iot.py
   ```

3. **Iniciar el servidor API REST (Semana 4):**
   ```bash
   python3 src/api_rest_iot.py
   ```

4. **Ejecutar la suite de pruebas automatizadas (CP-01 a CP-07):**
   ```bash
   python3 scripts/test_api_semana4.py
   cat logs/pruebas_api_semana4.log
   ```
