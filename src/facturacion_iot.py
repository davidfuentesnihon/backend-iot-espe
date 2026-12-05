# PROYECTO EE-GP-0063-2026: ACTIVIDAD 8 - SEMANA 6
# MOTOR DE PRE-FACTURACION JAAPU Y CIERRE MENSUAL (BACKEND IoT v1.0)
from decimal import Decimal, ROUND_HALF_UP
import sqlite3
from consumo_alertas_iot import calcular_consumo_periodo


def calcular_prefactura_decimal(
    consumo_m3: float, rango_max_m3: float, cargo_fijo_usd: float, costo_m3_exceso: float
) -> dict:
    cons = Decimal(str(consumo_m3))
    rmax = Decimal(str(rango_max_m3))
    fijo = Decimal(str(cargo_fijo_usd)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    tarifa_exc = Decimal(str(costo_m3_exceso))

    exceso_m3 = max(Decimal("0.0000"), cons - rmax)
    sub_exceso = (exceso_m3 * tarifa_exc).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    total = (fijo + sub_exceso).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    return {
        "exceso_m3": float(exceso_m3.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)),
        "subtotal_base_usd": float(fijo),
        "subtotal_exceso_usd": float(sub_exceso),
        "total_pagar_usd": float(total),
    }


def ejecutar_cierre_mensual(conn, periodo_anio_mes: str) -> dict:
    # Verificar si ya existen prefacturas para el periodo solicitado
    existentes = conn.execute(
        "SELECT COUNT(*) AS n FROM prefacturas WHERE periodo_anio_mes = ?",
        (periodo_anio_mes,),
    ).fetchone()["n"]
    if existentes > 0:
        raise sqlite3.IntegrityError(
            f"El cierre mensual para el periodo {periodo_anio_mes} ya fue generado."
        )

    medidores = conn.execute(
        """
        SELECT m.id_medidor, m.id_abonado, m.id_tarifa, m.codigo_medidor,
               a.codigo_abonado, a.apellidos_nombres,
               t.categoria, t.rango_max_m3, t.cargo_fijo_usd, t.costo_m3_exceso
        FROM medidores m
        JOIN abonados a ON m.id_abonado = a.id_abonado
        JOIN parametros_tarifarios t ON m.id_tarifa = t.id_tarifa
        WHERE m.estado_operativo = 'OPERATIVO'
        ORDER BY m.id_medidor ASC
        """
    ).fetchall()

    emitidas = []
    monto_total = Decimal("0.00")
    consumo_total = Decimal("0.0000")

    for med in medidores:
        c_mes = calcular_consumo_periodo(
            conn,
            med["id_medidor"],
            f"{periodo_anio_mes}-01T00:00:00+00:00",
            f"{periodo_anio_mes}-31T23:59:59+00:00",
        )
        calc = calcular_prefactura_decimal(
            c_mes["consumo_m3"],
            med["rango_max_m3"],
            med["cargo_fijo_usd"],
            med["costo_m3_exceso"],
        )
        cur = conn.execute(
            """
            INSERT INTO prefacturas (
                id_abonado, id_medidor, id_tarifa, periodo_anio_mes,
                lectura_ini_m3, lectura_fin_m3, consumo_m3,
                subtotal_base_usd, subtotal_exceso_usd, total_pagar_usd, estado_pago
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'PENDIENTE')
            """,
            (
                med["id_abonado"],
                med["id_medidor"],
                med["id_tarifa"],
                periodo_anio_mes,
                c_mes["volumen_ini_m3"],
                c_mes["volumen_fin_m3"],
                c_mes["consumo_m3"],
                calc["subtotal_base_usd"],
                calc["subtotal_exceso_usd"],
                calc["total_pagar_usd"],
            ),
        )
        monto_total += Decimal(str(calc["total_pagar_usd"]))
        consumo_total += Decimal(str(c_mes["consumo_m3"]))
        emitidas.append(
            {
                "id_prefactura": cur.lastrowid,
                "codigo_medidor": med["codigo_medidor"],
                "codigo_abonado": med["codigo_abonado"],
                "categoria_tarifa": med["categoria"],
                "periodo_anio_mes": periodo_anio_mes,
                "lectura_ini_m3": c_mes["volumen_ini_m3"],
                "lectura_fin_m3": c_mes["volumen_fin_m3"],
                "consumo_m3": c_mes["consumo_m3"],
                "exceso_m3": calc["exceso_m3"],
                "subtotal_base_usd": calc["subtotal_base_usd"],
                "subtotal_exceso_usd": calc["subtotal_exceso_usd"],
                "total_pagar_usd": calc["total_pagar_usd"],
                "estado_pago": "PENDIENTE",
            }
        )

    conn.commit()
    return {
        "periodo_anio_mes": periodo_anio_mes,
        "total_prefacturas": len(emitidas),
        "consumo_total_m3": float(consumo_total.quantize(Decimal("0.0001"))),
        "monto_total_usd": float(monto_total.quantize(Decimal("0.01"))),
        "prefacturas": emitidas,
    }
