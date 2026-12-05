# PROYECTO EE-GP-0063-2026: ACTIVIDAD 8 - SEMANA 5
# LOGICA DE AGREGACION DE CONSUMO Y MOTOR DE ALERTAS
from datetime import datetime, timedelta, timezone


def calcular_consumo_periodo(conn, id_medidor: int, inicio_iso: str, fin_iso: str) -> dict:
    row = conn.execute(
        """
        SELECT MIN(volumen_acum_m3) AS vmin,
               MAX(volumen_acum_m3) AS vmax,
               AVG(caudal_l_min) AS caudal_prom,
               MAX(caudal_l_min) AS caudal_max,
               COUNT(*) AS total_lecturas
        FROM lecturas_medidor
        WHERE id_medidor = ?
          AND tiempo_lectura >= ?
          AND tiempo_lectura <= ?
        """,
        (id_medidor, inicio_iso, fin_iso),
    ).fetchone()
    total = row["total_lecturas"] or 0
    if total < 2 or row["vmin"] is None:
        return {
            "lecturas": total,
            "volumen_ini_m3": round(row["vmin"], 4) if row["vmin"] is not None else 0.0,
            "volumen_fin_m3": round(row["vmax"], 4) if row["vmax"] is not None else 0.0,
            "consumo_m3": 0.0,
            "caudal_prom_l_min": round(row["caudal_prom"] or 0.0, 3),
            "caudal_max_l_min": round(row["caudal_max"] or 0.0, 3),
        }
    consumo = round(row["vmax"] - row["vmin"], 4)
    return {
        "lecturas": total,
        "volumen_ini_m3": round(row["vmin"], 4),
        "volumen_fin_m3": round(row["vmax"], 4),
        "consumo_m3": max(0.0, consumo),
        "caudal_prom_l_min": round(row["caudal_prom"] or 0.0, 3),
        "caudal_max_l_min": round(row["caudal_max"] or 0.0, 3),
    }


def obtener_resumen_consumo(conn, id_medidor: int, fecha_ref_iso: str = None) -> dict:
    med = conn.execute(
        "SELECT id_medidor, codigo_medidor, dev_eui FROM medidores WHERE id_medidor = ?",
        (id_medidor,),
    ).fetchone()
    if not med:
        return None

    if fecha_ref_iso:
        ref_dt = datetime.fromisoformat(fecha_ref_iso.replace("Z", "+00:00"))
    else:
        last_row = conn.execute(
            "SELECT MAX(tiempo_lectura) AS ultima FROM lecturas_medidor WHERE id_medidor = ?",
            (id_medidor,),
        ).fetchone()
        ref_dt = (
            datetime.fromisoformat(last_row["ultima"].replace("Z", "+00:00"))
            if last_row and last_row["ultima"]
            else datetime.now(timezone.utc)
        )

    dia_ref = (ref_dt - timedelta(days=1)).strftime("%Y-%m-%d")
    diario = calcular_consumo_periodo(
        conn, id_medidor, f"{dia_ref}T00:00:00+00:00", f"{dia_ref}T23:59:59+00:00"
    )
    sem_ini = (ref_dt - timedelta(days=6)).strftime("%Y-%m-%dT00:00:00+00:00")
    semanal = calcular_consumo_periodo(conn, id_medidor, sem_ini, ref_dt.isoformat())
    mes_pref = ref_dt.strftime("%Y-%m")
    mensual = calcular_consumo_periodo(
        conn, id_medidor, f"{mes_pref}-01T00:00:00+00:00", f"{mes_pref}-31T23:59:59+00:00"
    )

    return {
        "id_medidor": med["id_medidor"],
        "codigo_medidor": med["codigo_medidor"],
        "dev_eui": med["dev_eui"],
        "fecha_referencia": ref_dt.isoformat(),
        "agregacion": {
            "diario": diario,
            "semanal": semanal,
            "mensual": mensual,
        },
    }


def obtener_historico_lecturas(conn, id_medidor: int, fecha_inicio: str = None, fecha_fin: str = None) -> list:
    query = """
        SELECT tiempo_lectura, volumen_acum_m3, caudal_l_min, bateria_mv, rssi_dbm, snr_db
        FROM lecturas_medidor
        WHERE id_medidor = ?
    """
    params = [id_medidor]
    if fecha_inicio:
        query += " AND tiempo_lectura >= ?"
        params.append(fecha_inicio)
    if fecha_fin:
        query += " AND tiempo_lectura <= ?"
        params.append(fecha_fin)
    query += " ORDER BY tiempo_lectura ASC"
    return [dict(r) for r in conn.execute(query, params).fetchall()]


def _registrar_alerta_si_no_activa(conn, id_medidor: int, tipo: str, severidad: str, mensaje: str, valor: float, fecha_iso: str) -> dict:
    existe = conn.execute(
        "SELECT id_alerta FROM alertas WHERE id_medidor = ? AND tipo_alerta = ? AND resuelta = 0",
        (id_medidor, tipo),
    ).fetchone()
    if existe:
        return None
    cur = conn.execute(
        """
        INSERT INTO alertas (id_medidor, tipo_alerta, severidad, mensaje, valor_detectado, fecha_generacion, resuelta)
        VALUES (?, ?, ?, ?, ?, ?, 0)
        """,
        (id_medidor, tipo, severidad, mensaje, valor, fecha_iso),
    )
    return {
        "id_alerta": cur.lastrowid,
        "id_medidor": id_medidor,
        "tipo_alerta": tipo,
        "severidad": severidad,
        "valor_detectado": valor,
        "mensaje": mensaje,
    }


def evaluar_reglas_alertas(conn, fecha_ref_iso: str = None, dia_evaluar: str = None) -> list:
    ref_dt = (
        datetime.fromisoformat(fecha_ref_iso.replace("Z", "+00:00"))
        if fecha_ref_iso
        else datetime.now(timezone.utc)
    )
    dia_eval = dia_evaluar or (ref_dt - timedelta(days=1)).strftime("%Y-%m-%d")
    generadas = []

    medidores = conn.execute(
        "SELECT id_medidor, codigo_medidor FROM medidores WHERE estado_operativo = 'OPERATIVO' ORDER BY id_medidor"
    ).fetchall()

    for med in medidores:
        id_med = med["id_medidor"]
        cod = med["codigo_medidor"]

        # Regla 1: Fuga nocturna (>= 3 lecturas entre 00:00 y 04:00 con caudal >= 0.50 L/min)
        row_fuga = conn.execute(
            """
            SELECT COUNT(*) AS n, AVG(caudal_l_min) AS avg_q
            FROM lecturas_medidor
            WHERE id_medidor = ?
              AND substr(tiempo_lectura, 1, 10) = ?
              AND CAST(substr(tiempo_lectura, 12, 2) AS INTEGER) BETWEEN 0 AND 4
              AND caudal_l_min >= 0.50
            """,
            (id_med, dia_eval),
        ).fetchone()
        if row_fuga["n"] >= 3:
            al = _registrar_alerta_si_no_activa(
                conn, id_med, "FUGA_NOCTURNA", "ALTA",
                f"Flujo continuo nocturno detectado en {cod} ({row_fuga['n']} horas consecutivas)",
                round(row_fuga["avg_q"], 3), ref_dt.isoformat(),
            )
            if al:
                generadas.append(al)

        # Regla 2: Consumo anomalo diario (> 2.000 m3 en 24h)
        c_dia = calcular_consumo_periodo(
            conn, id_med, f"{dia_eval}T00:00:00+00:00", f"{dia_eval}T23:59:59+00:00"
        )
        if c_dia["consumo_m3"] > 2.0:
            al = _registrar_alerta_si_no_activa(
                conn, id_med, "CONSUMO_ANOMALO", "MEDIA",
                f"Consumo diario atipico en {cod}: {c_dia['consumo_m3']:.3f} m3 supera umbral de 2.000 m3",
                c_dia["consumo_m3"], ref_dt.isoformat(),
            )
            if al:
                generadas.append(al)

        # Regla 3 y 4: Inactividad > 24 h y Bateria baja < 3200 mV
        ult = conn.execute(
            """
            SELECT tiempo_lectura, bateria_mv
            FROM lecturas_medidor
            WHERE id_medidor = ?
            ORDER BY tiempo_lectura DESC
            LIMIT 1
            """,
            (id_med,),
        ).fetchone()
        if ult:
            dt_ult = datetime.fromisoformat(ult["tiempo_lectura"].replace("Z", "+00:00"))
            horas_inact = (ref_dt - dt_ult).total_seconds() / 3600.0
            if horas_inact > 24.0:
                al = _registrar_alerta_si_no_activa(
                    conn, id_med, "INACTIVIDAD_NODO", "CRITICA",
                    f"Nodo {cod} sin transmision durante {horas_inact:.1f} horas",
                    round(horas_inact, 1), ref_dt.isoformat(),
                )
                if al:
                    generadas.append(al)
            if ult["bateria_mv"] is not None and ult["bateria_mv"] < 3200:
                al = _registrar_alerta_si_no_activa(
                    conn, id_med, "BATERIA_BAJA", "MEDIA",
                    f"Voltaje de bateria bajo en {cod}: {ult['bateria_mv']} mV",
                    float(ult["bateria_mv"]), ref_dt.isoformat(),
                )
                if al:
                    generadas.append(al)

    conn.commit()
    return generadas
