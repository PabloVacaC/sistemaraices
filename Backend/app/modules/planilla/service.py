import json
from datetime import date, datetime, timezone, timedelta
from decimal import Decimal
from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session, selectinload
from sqlalchemy import select, func, and_, or_, desc, delete
from fastapi import HTTPException, status

from app.models.entities import (
    Trabajador,
    PeriodoSalarial,
    Anticipo,
    AnticipoRider,
    Liquidacion,
    PagoLiquidacion,
    Descuento,
    PlanillaDetalle,
    Usuario,
    PlanillaCierre,
    GastoMenor,
    AguinaldoBono,
)
from app.modules.pagos.service import (
    generar_numero_comprobante,
    IMPORTE_REFERENCIA_QUINCENA,
)
from app.modules.planilla.schemas import (
    DescuentoCreate,
    DescuentoOut,
    AnticipoRiderCreate,
    AnticipoRiderOut,
    ActualizarDiasTrabajadosIn,
    PlanillaFilaOut,
    PlanillaResumenTotales,
    PlanillaMensualOut,
    CerrarPlanillaRequest,
    PlanillaCierreOut,
    AguinaldoFilaOut,
    AguinaldoAreaResumen,
    AguinaldoTotalesOut,
    AguinaldoAnualOut,
    AguinaldoBonoIn,
)
from app.modules.bitacora.service import registrar_bitacora


# =========================================================================
# CÁLCULO DE DÍAS TRABAJADOS (RF-15 A RF-21, CL-1, CL-2, CL-3)
# =========================================================================
def calcular_dias_trabajados_automaticos(trabajador: Trabajador, periodo: PeriodoSalarial) -> int:
    """
    Calcula los días trabajados en base a 30 días comerciales estándar:
    - Mes completo: 30 días (RF-19, CL-2).
    - Ingreso en el mes: 30 - fecha_ingreso.dia + 1 (RF-18, CL-1).
    - Desactivación en el mes: días hasta fecha_inactividad (RF-20, CL-3).
    - Reactivación en el mes: días desde fecha_activacion hasta fin de mes base 30.
    - Fuera de vigencia o mes completo inactivo: 0 días.
    """
    inicio_mes = date(periodo.anio, periodo.mes, 1)
    fin_mes = periodo.fecha_fin

    # Si ingresó después del período actual
    if trabajador.fecha_ingreso > fin_mes:
        return 0

    f_ing = trabajador.fecha_ingreso
    f_inact = trabajador.fecha_inactividad
    f_act = getattr(trabajador, "fecha_activacion", None)

    def _dia_base_30(d: date) -> int:
        return min(30, d.day)

    def _en_este_mes(d: Optional[date]) -> bool:
        return bool(d and d.year == periodo.anio and d.month == periodo.mes)

    dia_inicio_ingreso = _dia_base_30(f_ing) if _en_este_mes(f_ing) else 1

    # CASO 1: Trabajador actualmente INACTIVO
    if not trabajador.estado:
        if not f_inact:
            return 0
        if f_inact < inicio_mes:
            return 0
        if _en_este_mes(f_inact):
            dia_inicio = dia_inicio_ingreso
            if f_act and f_act <= f_inact:
                if _en_este_mes(f_act):
                    dia_inicio = max(dia_inicio, _dia_base_30(f_act))
                elif f_act > fin_mes:
                    return 0
            dia_fin = _dia_base_30(f_inact)
            if dia_fin < dia_inicio:
                return 0
            return max(1, min(30, dia_fin - dia_inicio + 1))
        # Inactivado en un mes posterior al período consultado
        if f_act and f_act <= f_inact:
            if f_act > fin_mes:
                return 0
            if _en_este_mes(f_act):
                dia_inicio = max(dia_inicio_ingreso, _dia_base_30(f_act))
                return max(1, min(30, 30 - dia_inicio + 1))
        return max(1, min(30, 30 - dia_inicio_ingreso + 1))

    # CASO 2: Trabajador actualmente ACTIVO
    if f_inact and f_act and f_act >= f_inact:
        # Mes completo estrictamente entre inactivación y reactivación
        if f_inact < inicio_mes and f_act > fin_mes:
            return 0
        # Inactivación y reactivación dentro del mismo mes
        if _en_este_mes(f_inact) and _en_este_mes(f_act):
            if f_act == f_inact:
                return max(1, min(30, 30 - dia_inicio_ingreso + 1))
            tramo1 = max(0, _dia_base_30(f_inact) - dia_inicio_ingreso + 1)
            tramo2 = max(0, 30 - _dia_base_30(f_act) + 1)
            return max(1, min(30, tramo1 + tramo2))
        # Reactivado en este mes (inactivado en mes anterior)
        if _en_este_mes(f_act) and f_inact < inicio_mes:
            dia_inicio = max(dia_inicio_ingreso, _dia_base_30(f_act))
            return max(1, min(30, 30 - dia_inicio + 1))
        # Inactivado en este mes y reactivado en un mes posterior
        if _en_este_mes(f_inact) and f_act > fin_mes:
            dia_fin = _dia_base_30(f_inact)
            if dia_fin < dia_inicio_ingreso:
                return 0
            return max(1, min(30, dia_fin - dia_inicio_ingreso + 1))
    elif f_act and not f_inact:
        # Reactivado sin fecha de inactivación previa registrada
        if f_act > fin_mes:
            return 0
        if _en_este_mes(f_act):
            dia_inicio = max(dia_inicio_ingreso, _dia_base_30(f_act))
            return max(1, min(30, 30 - dia_inicio + 1))

    # Mes de ingreso normal
    if _en_este_mes(f_ing):
        return max(1, min(30, 30 - dia_inicio_ingreso + 1))

    # Mes completo normal
    return 30


def calcular_total_ganado(haber_basico: Decimal, dias_trabajados: int) -> Decimal:
    """
    Fórmula RF-17: Total ganado = (Haber básico / 30) × Días trabajados.
    - 30 días exactos devuelve el haber básico sin redondeos.
    - Más de 30 días (ej. turnos nocturnos / días extra) suma cada día adicional al valor diario (haber_basico / 30).
    """
    if dias_trabajados == 30:
        return haber_basico
    if dias_trabajados <= 0:
        return Decimal("0.00")

    val = (haber_basico / Decimal("30")) * Decimal(dias_trabajados)
    return round(val, 2)


# =========================================================================
# GESTIÓN Y CARGA DE LA PLANILLA MENSUAL
# =========================================================================
def obtener_o_generar_planilla(db: Session, periodo_id: int) -> PlanillaMensualOut:
    """
    Genera o consulta la planilla tabular completa (13 columnas de RF-9)
    optimizada con O(1) consultas agrupadas, garantizando persistencia y
    conservación de importes históricos.
    """
    periodo = db.execute(
        select(PeriodoSalarial).where(PeriodoSalarial.id == periodo_id)
    ).scalars().first()
    if not periodo:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Período salarial con ID {periodo_id} no encontrado.",
        )

    # 1. Cargar detalles históricos guardados en PlanillaDetalle
    stmt_det = select(PlanillaDetalle).where(PlanillaDetalle.periodo_id == periodo_id)
    detalles_guardados = {
        d.trabajador_id: d
        for d in db.execute(stmt_det).scalars().unique().all()
    }

    # 2. Cargar todos los anticipos del período
    stmt_ants = select(Anticipo).where(
        Anticipo.periodo_id == periodo_id,
        Anticipo.estado == "PAGADO",
    ).order_by(Anticipo.fecha_entrega)
    anticipos_todos = list(db.execute(stmt_ants).scalars().unique().all())

    anticipos_por_trab = {}
    for a in anticipos_todos:
        anticipos_por_trab.setdefault(a.trabajador_id, []).append(a)

    # 2.1 Cargar anticipos rider del período (spec.md)
    stmt_riders = select(AnticipoRider).where(
        AnticipoRider.periodo_id == periodo_id,
        AnticipoRider.estado == "PAGADO",
    ).order_by(AnticipoRider.fecha_entrega)
    anticipos_rider_todos = list(db.execute(stmt_riders).scalars().unique().all())

    anticipos_rider_por_trab = {}
    for ar in anticipos_rider_todos:
        anticipos_rider_por_trab.setdefault(ar.trabajador_id, []).append(ar)

    # 3. Cargar descuentos del período
    stmt_desc = select(Descuento).where(
        Descuento.periodo_id == periodo_id,
        Descuento.estado == "CONFIRMADO",
    ).order_by(Descuento.fecha)
    descuentos_todos = list(db.execute(stmt_desc).scalars().unique().all())
    descuentos_por_trab = {}
    for d in descuentos_todos:
        descuentos_por_trab.setdefault(d.trabajador_id, []).append(d)

    # 4. Cargar liquidaciones y pagos salariales
    stmt_liqs = (
        select(Liquidacion)
        .options(selectinload(Liquidacion.pagos))
        .where(
            Liquidacion.periodo_id == periodo_id,
            Liquidacion.estado != "ANULADO",
        )
    )
    liquidaciones_todos = list(db.execute(stmt_liqs).scalars().unique().all())
    liquidaciones_por_trab = {l.trabajador_id: l for l in liquidaciones_todos}

    # 5. Cargar trabajadores activos, inactivados durante/después de este mes,
    # o con registro histórico/movimientos en este período (RF-12)
    inicio_mes = date(periodo.anio, periodo.mes, 1)
    ids_con_registro = (
        set(detalles_guardados.keys())
        | set(anticipos_por_trab.keys())
        | set(anticipos_rider_por_trab.keys())
        | set(descuentos_por_trab.keys())
        | set(liquidaciones_por_trab.keys())
    )
    condiciones_trab = [
        Trabajador.estado.is_(True),
        and_(
            Trabajador.fecha_inactividad.isnot(None),
            Trabajador.fecha_inactividad >= inicio_mes,
        ),
    ]
    if ids_con_registro:
        condiciones_trab.append(Trabajador.id.in_(ids_con_registro))

    stmt_trab = (
        select(Trabajador)
        .options(selectinload(Trabajador.area))
        .where(or_(*condiciones_trab))
        .order_by(Trabajador.apellidos, Trabajador.nombres)
    )
    trabajadores = list(db.execute(stmt_trab).scalars().unique().all())

    dia_18 = date(periodo.anio, periodo.mes, 18)
    filas_out: List[PlanillaFilaOut] = []

    # Variables de totales acumulados
    tot_haber = Decimal("0.00")
    tot_ganado = Decimal("0.00")
    tot_quincena = Decimal("0.00")
    tot_anticipos_rider = Decimal("0.00")
    tot_anticipos = Decimal("0.00")
    tot_descuentos = Decimal("0.00")
    tot_ant_desc = Decimal("0.00")
    tot_ant_sig = Decimal("0.00")
    tot_liquido = Decimal("0.00")
    tot_reposicion_ebert = Decimal("0.00")
    tot_reposicion_antes_sueldo = Decimal("0.00")
    tot_saldo_pendiente = Decimal("0.00")
    count_liquidados = 0
    count_pendientes = 0

    # Construir filas de la planilla
    nro_consecutivo = 1
    nuevos_detalles_creados = False
    for t in trabajadores:
        # Si ingresó después del fin del período, no incluirlo
        if t.fecha_ingreso > periodo.fecha_fin:
            continue

        # Anticipos, riders, descuentos y liquidación del período para este trabajador
        ants_t = anticipos_por_trab.get(t.id, [])
        riders_t = anticipos_rider_por_trab.get(t.id, [])
        descs_t = descuentos_por_trab.get(t.id, [])
        liq = liquidaciones_por_trab.get(t.id)
        tiene_movimientos = bool(ants_t or riders_t or descs_t or liq)

        det = detalles_guardados.get(t.id)
        dias_auto = calcular_dias_trabajados_automaticos(t, periodo)

        # Haber básico histórico (RF-6, RF-21)
        if det:
            # Si en un período ABIERTO ya no corresponde (0 días por inactivación previa)
            # y no tiene movimientos ni días manuales, quitarlo de esta planilla futura
            if (
                periodo.estado == "ABIERTO"
                and not det.dias_manual
                and dias_auto == 0
                and not tiene_movimientos
            ):
                db.delete(det)
                continue
            haber_basico = det.haber_basico
            dias = det.dias_trabajados
            dias_manual = det.dias_manual
            total_ganado = det.total_ganado
        else:
            # Solo incluir si trabajó al menos 1 día en este período o tiene movimientos
            if dias_auto <= 0 and not tiene_movimientos:
                continue
            haber_basico = t.sueldoBase
            dias = dias_auto
            dias_manual = False
            total_ganado = calcular_total_ganado(haber_basico, dias)

            # Persistir automáticamente el detalle inicial en la BD
            nuevo_det = PlanillaDetalle(
                periodo_id=periodo_id,
                trabajador_id=t.id,
                haber_basico=haber_basico,
                dias_trabajados=dias,
                dias_manual=False,
                total_ganado=total_ganado,
            )
            db.add(nuevo_det)
            detalles_guardados[t.id] = nuevo_det
            nuevos_detalles_creados = True

        # Anticipos del período
        monto_anticipos = sum((a.importe for a in ants_t), Decimal("0.00"))

        # Anticipos rider y otros anticipos (spec.md)
        monto_anticipos_rider = sum((ar.importe for ar in riders_t), Decimal("0.00"))

        # Anticipos antes del corte de quincena (Día 18)
        ants_pre_18 = sum(
            (a.importe for a in ants_t if a.fecha_entrega <= dia_18),
            Decimal("0.00"),
        )
        quincena_sugerida = max(Decimal("0.00"), IMPORTE_REFERENCIA_QUINCENA - ants_pre_18)
        supera_quincena = ants_pre_18 > IMPORTE_REFERENCIA_QUINCENA
        excedente_quincena = (ants_pre_18 - IMPORTE_REFERENCIA_QUINCENA) if supera_quincena else Decimal("0.00")
        diferencia_quincena = max(Decimal("0.00"), IMPORTE_REFERENCIA_QUINCENA - ants_pre_18)

        # Desglose de anticipos según ciclos Ebert y Antes del Sueldo (spec.md)
        ants_ebert = sum(
            (a.importe for a in ants_t if 5 <= a.fecha_entrega.day <= 18),
            Decimal("0.00"),
        )
        ants_antes_sueldo = sum(
            (a.importe for a in ants_t if a.fecha_entrega.day > 18 or a.fecha_entrega.day < 5),
            Decimal("0.00"),
        )

        # Anticipos para el período siguiente (deprecado / no utilizado)
        monto_anticipos_sig = Decimal("0.00")

        # Descuentos del período (RF-29 a RF-32)
        monto_descuentos = sum((d.importe for d in descs_t), Decimal("0.00"))

        # Liquidación y Pagos
        pagos_confirmados = [p for p in liq.pagos if p.estado == "CONFIRMADO"] if liq else []

        pagos_quincena = [
            p for p in pagos_confirmados
            if getattr(p, "tipo_pago", "") in ("PAGO_QUINCENA", "REVISION_QUINCENA")
        ]
        monto_quincena = sum((p.monto for p in pagos_quincena), Decimal("0.00"))
        estado_quincena = "LIQUIDADA" if (pagos_quincena or (liq and liq.estado == "LIQUIDADO")) else "PENDIENTE"

        total_pagado = sum((p.monto for p in pagos_confirmados), Decimal("0.00"))

        pagos_liquidacion = [
            p for p in pagos_confirmados
            if getattr(p, "tipo_pago", "") not in ("PAGO_QUINCENA", "REVISION_QUINCENA")
        ]
        monto_pago_liquidacion = sum((p.monto for p in pagos_liquidacion), Decimal("0.00"))
        ultimo_pago_liq = pagos_liquidacion[-1] if pagos_liquidacion else None
        fecha_liq = liq.fecha_liquidacion if liq else None
        metodo_pago_liq = ultimo_pago_liq.metodo_pago if ultimo_pago_liq else "EFECTIVO"
        obs_liq = liq.observaciones if liq else None
        ajustes_liq = liq.ajustes if liq else Decimal("0.00")
        usuario_id_liq = ultimo_pago_liq.usuario_id if (ultimo_pago_liq and ultimo_pago_liq.usuario_id) else (liq.usuario_id if liq else None)

        # Col 11: Total anticipos y descuentos (spec.md)
        # Total Ant. y Desc. = Pago Anticipos + Anticipo Rider y Otros Anticipos + Pago Quincena + Total Descuentos
        total_anticipos_descuentos = (
            monto_anticipos + monto_anticipos_rider + monto_quincena + monto_descuentos
        )

        # Col 12: Líquido Pagable (spec.md)
        # Líquido pagable = Total Ganado − Total Ant. y Desc.
        liquido_pagable = total_ganado - total_anticipos_descuentos

        # Anticipo para el período siguiente: excedente entregado al liquidar el sueldo (spec.md)
        sueldo_correspondiente = liquido_pagable + ajustes_liq
        if monto_pago_liquidacion > max(Decimal("0.00"), sueldo_correspondiente):
            monto_anticipos_sig = monto_pago_liquidacion - max(Decimal("0.00"), sueldo_correspondiente)
        else:
            monto_anticipos_sig = Decimal("0.00")

        # Saldo pendiente real de liquidar sueldo restante
        saldo_pendiente_real = max(
            Decimal("0.00"),
            liquido_pagable + (liq.ajustes if liq else Decimal("0.00")) - monto_pago_liquidacion,
        ) if liquido_pagable > 0 else Decimal("0.00")

        if liq:
            neto_real = liquido_pagable + (liq.ajustes or Decimal("0.00"))
            saldo_real = max(Decimal("0.00"), neto_real - monto_pago_liquidacion)
            liq.monto_neto = neto_real
            liq.total_anticipos = monto_anticipos + monto_anticipos_rider
            liq.monto_pagado = total_pagado
            liq.saldo_pendiente = saldo_real
            if saldo_real <= 0 and (monto_pago_liquidacion > 0 or neto_real <= 0):
                liq.estado = "LIQUIDADO"
            elif total_pagado > 0:
                liq.estado = "PARCIAL"
            else:
                liq.estado = "PENDIENTE"
            estado_liq = liq.estado
            saldo_pendiente_real = saldo_real
        else:
            estado_liq = "LIQUIDADO" if (monto_pago_liquidacion >= liquido_pagable and liquido_pagable > 0) else "PENDIENTE"

        if estado_liq == "LIQUIDADO":
            count_liquidados += 1
        else:
            count_pendientes += 1

        # Acumuladores de totales
        tot_haber += haber_basico
        tot_ganado += total_ganado
        tot_quincena += monto_quincena
        tot_anticipos_rider += monto_anticipos_rider
        tot_anticipos += monto_anticipos
        tot_descuentos += monto_descuentos
        tot_ant_desc += total_anticipos_descuentos
        tot_ant_sig += monto_anticipos_sig
        if liquido_pagable > 0:
            tot_liquido += liquido_pagable
        tot_reposicion_ebert += ants_ebert
        tot_reposicion_antes_sueldo += ants_antes_sueldo
        tot_saldo_pendiente += saldo_pendiente_real

        nombre_completo = f"{t.nombres} {t.apellidos}".strip()
        area_nombre = t.area.nombre if t.area else "Sin Área"

        fila = PlanillaFilaOut(
            nro=nro_consecutivo,
            trabajador_id=t.id,
            nombre_completo=nombre_completo,
            ci=t.ci,
            cargo=t.cargo,
            area=area_nombre,
            fecha_ingreso=t.fecha_ingreso,
            haber_basico=haber_basico,
            dias_trabajados=dias,
            dias_manual=dias_manual,
            total_ganado=total_ganado,
            pago_quincena=monto_quincena,
            estado_quincena=estado_quincena,
            quincena_sugerida=quincena_sugerida,
            supera_quincena=supera_quincena,
            excedente_quincena=excedente_quincena,
            quincena_referencia=IMPORTE_REFERENCIA_QUINCENA,
            anticipos_antes_dia_18=ants_pre_18,
            diferencia_quincena=diferencia_quincena,
            pago_anticipos_rider=monto_anticipos_rider,
            anticipos_rider_count=len(riders_t),
            pago_anticipos=monto_anticipos,
            anticipos_count=len(ants_t),
            reposicion_ebert=ants_ebert,
            reposicion_antes_sueldo=ants_antes_sueldo,
            total_descuentos=monto_descuentos,
            descuentos_count=len(descs_t),
            total_anticipos_descuentos=total_anticipos_descuentos,
            anticipos_periodo_siguiente=monto_anticipos_sig,
            liquido_pagable=liquido_pagable,
            monto_pagado_total=total_pagado,
            saldo_pendiente_real=saldo_pendiente_real,
            estado_liquidacion=estado_liq,
            liquidacion_id=liq.id if liq else None,
            liquidacion_comprobante=liq.numero_comprobante if liq else None,
            pago_liquidacion=monto_pago_liquidacion,
            fecha_liquidacion=fecha_liq,
            liquidacion_metodo_pago=metodo_pago_liq,
            liquidacion_observaciones=obs_liq,
            liquidacion_ajustes=ajustes_liq,
            liquidacion_usuario_id=usuario_id_liq,
        )
        filas_out.append(fila)
        nro_consecutivo += 1

    db.commit()

    tot_solicitud_quincena = tot_reposicion_ebert + tot_quincena
    tot_liquido_sueldo = tot_liquido
    tot_solicitud_sueldo = tot_reposicion_antes_sueldo + tot_liquido_sueldo
    tot_solicitud_total = tot_solicitud_quincena + tot_solicitud_sueldo

    # Gastos de Caja Chica (Gastos Menores del mismo mes/período, excluyendo anulados)
    tot_gastos_caja_chica = db.scalar(
        select(func.coalesce(func.sum(GastoMenor.importe_total), Decimal("0.00"))).where(
            GastoMenor.estado != "ANULADO",
            GastoMenor.fecha_gasto >= periodo.fecha_inicio,
            GastoMenor.fecha_gasto <= periodo.fecha_fin,
        )
    ) or Decimal("0.00")

    totales_resumen = PlanillaResumenTotales(
        total_haber_basico=tot_haber,
        total_ganado=tot_ganado,
        total_quincena=tot_quincena,
        total_anticipos_rider=tot_anticipos_rider,
        total_anticipos=tot_anticipos,
        total_descuentos=tot_descuentos,
        total_anticipos_descuentos=tot_ant_desc,
        total_anticipos_periodo_siguiente=tot_ant_sig,
        total_liquido_pagable=tot_liquido,
        total_trabajadores=len(filas_out),
        trabajadores_liquidados=count_liquidados,
        trabajadores_pendientes=count_pendientes,
        reposicion_ebert=tot_reposicion_ebert,
        solicitud_quincena=tot_solicitud_quincena,
        reposicion_antes_sueldo=tot_reposicion_antes_sueldo,
        liquido_sueldo=tot_liquido_sueldo,
        solicitud_sueldo=tot_solicitud_sueldo,
        solicitud_total_mes=tot_solicitud_total,
        total_saldo_pendiente=tot_saldo_pendiente,
        gastos_caja_chica=tot_gastos_caja_chica,
    )

    cierre_obj = db.execute(
        select(PlanillaCierre).where(PlanillaCierre.periodo_id == periodo.id)
    ).scalars().first()
    cierre_out = PlanillaCierreOut.model_validate(cierre_obj) if cierre_obj else None

    return PlanillaMensualOut(
        periodo_id=periodo.id,
        periodo_descripcion=periodo.descripcion,
        mes=periodo.mes,
        anio=periodo.anio,
        fecha_inicio=periodo.fecha_inicio,
        fecha_fin=periodo.fecha_fin,
        fecha_pago_estimada=periodo.fecha_pago_estimada,
        fecha_limite_pago=periodo.fecha_limite_pago,
        estado_periodo=periodo.estado,
        filas=filas_out,
        totales=totales_resumen,
        cierre=cierre_out,
    )


# =========================================================================
# ACTUALIZACIÓN DE DÍAS TRABAJADOS (RF-16)
# =========================================================================
def actualizar_dias_trabajados(
    db: Session, datos: ActualizarDiasTrabajadosIn, usuario_ci: Optional[str] = None
) -> PlanillaFilaOut:
    """Modifica manualmente los días trabajados en una planilla abierta y recalcula."""
    periodo = db.execute(
        select(PeriodoSalarial).where(PeriodoSalarial.id == datos.periodo_id)
    ).scalars().first()
    if not periodo:
        raise HTTPException(status_code=404, detail="Período no encontrado.")

    if periodo.estado == "CERRADO":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La planilla de este período está CERRADA. No se admiten modificaciones ordinarias.",
        )

    trabajador = db.execute(
        select(Trabajador).where(Trabajador.id == datos.trabajador_id)
    ).scalars().first()
    if not trabajador:
        raise HTTPException(status_code=404, detail="Trabajador no encontrado.")

    # Verificar si el trabajador ya fue completamente liquidado en este período
    liq_desc = db.execute(
        select(Liquidacion).where(
            Liquidacion.trabajador_id == datos.trabajador_id,
            Liquidacion.periodo_id == datos.periodo_id,
            Liquidacion.estado == "LIQUIDADO",
        )
    ).scalars().first()
    if liq_desc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El período ya ha sido completamente LIQUIDADO para este trabajador. No se admiten modificaciones salariales en períodos liquidados.",
        )

    # Verificar si el trabajador ya fue completamente liquidado en este período
    liq_desc = db.execute(
        select(Liquidacion).where(
            Liquidacion.trabajador_id == datos.trabajador_id,
            Liquidacion.periodo_id == datos.periodo_id,
            Liquidacion.estado == "LIQUIDADO",
        )
    ).scalars().first()
    if liq_desc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El período ya ha sido completamente LIQUIDADO para este trabajador. No se admiten nuevos descuentos.",
        )

    det = db.execute(
        select(PlanillaDetalle).where(
            PlanillaDetalle.periodo_id == datos.periodo_id,
            PlanillaDetalle.trabajador_id == datos.trabajador_id,
        )
    ).scalars().first()

    haber = det.haber_basico if det else trabajador.sueldoBase
    nuevo_total_ganado = calcular_total_ganado(haber, datos.dias_trabajados)

    if det:
        det.dias_trabajados = datos.dias_trabajados
        det.dias_manual = True
        det.total_ganado = nuevo_total_ganado
        if datos.observaciones:
            det.observaciones = datos.observaciones
    else:
        det = PlanillaDetalle(
            periodo_id=datos.periodo_id,
            trabajador_id=datos.trabajador_id,
            haber_basico=haber,
            dias_trabajados=datos.dias_trabajados,
            dias_manual=True,
            total_ganado=nuevo_total_ganado,
            observaciones=datos.observaciones,
        )
        db.add(det)

    db.commit()
    db.refresh(det)

    registrar_bitacora(
        db=db,
        modulo="PLANILLA",
        accion="MODIFICAR_DIAS",
        descripcion=(
            f"Se ajustaron los días trabajados a {datos.dias_trabajados} (Total ganado: Bs {nuevo_total_ganado}) "
            f"para {trabajador.nombres} {trabajador.apellidos} en {periodo.descripcion}"
        ),
        usuario_ci=usuario_ci,
    )

    # Devolver la planilla actualizada del trabajador
    planilla_completa = obtener_o_generar_planilla(db, datos.periodo_id)
    for f in planilla_completa.filas:
        if f.trabajador_id == datos.trabajador_id:
            return f

    raise HTTPException(status_code=500, detail="Error al recuperar fila de planilla.")


# =========================================================================
# GESTIÓN INTERACTIVA DE DESCUENTOS (RF-29 A RF-32)
# =========================================================================
def listar_descuentos(
    db: Session, periodo_id: int, trabajador_id: Optional[int] = None
) -> List[DescuentoOut]:
    """Lista los descuentos de un período con filtro opcional por trabajador."""
    stmt = select(Descuento).where(
        Descuento.periodo_id == periodo_id,
        Descuento.estado == "CONFIRMADO",
    )
    if trabajador_id:
        stmt = stmt.where(Descuento.trabajador_id == trabajador_id)
    stmt = stmt.order_by(desc(Descuento.fecha), desc(Descuento.id))

    descs = list(db.execute(stmt).scalars().unique().all())
    return [
        DescuentoOut(
            id=d.id,
            numero_comprobante=d.numero_comprobante,
            trabajador_id=d.trabajador_id,
            trabajador_nombre=f"{d.trabajador.nombres} {d.trabajador.apellidos}" if d.trabajador else None,
            periodo_id=d.periodo_id,
            fecha=d.fecha,
            importe=d.importe,
            concepto=d.concepto,
            observaciones=d.observaciones,
            estado=d.estado,
            usuario_id=d.usuario_id,
            usuario_nombre=d.usuario_nombre,
            fecha_creacion=d.fecha_creacion,
        )
        for d in descs
    ]


def registrar_descuento(
    db: Session, datos: DescuentoCreate, usuario_ci: Optional[str] = None
) -> DescuentoOut:
    """Registra una deducción salarial independiente (RF-29) con comprobante DESC-YYYYMM-XXXX."""
    periodo = db.execute(
        select(PeriodoSalarial).where(PeriodoSalarial.id == datos.periodo_id)
    ).scalars().first()
    if not periodo:
        raise HTTPException(status_code=404, detail="Período no encontrado.")
    if periodo.estado == "CERRADO":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La planilla de este período se encuentra CERRADA. No se admiten nuevos descuentos.",
        )

    if not (periodo.fecha_inicio <= datos.fecha <= periodo.fecha_fin):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"La fecha del descuento ({datos.fecha}) no corresponde al período {periodo.descripcion}. "
                f"Debe estar entre {periodo.fecha_inicio} y {periodo.fecha_fin}."
            ),
        )

    trabajador = db.execute(
        select(Trabajador).where(Trabajador.id == datos.trabajador_id)
    ).scalars().first()
    if not trabajador:
        raise HTTPException(status_code=404, detail="Trabajador no encontrado.")

    # Verificar si el trabajador ya fue completamente liquidado en este período
    liq_desc = db.execute(
        select(Liquidacion).where(
            Liquidacion.trabajador_id == datos.trabajador_id,
            Liquidacion.periodo_id == datos.periodo_id,
            Liquidacion.estado == "LIQUIDADO",
        )
    ).scalars().first()
    if liq_desc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El período ya ha sido completamente LIQUIDADO para este trabajador. No se admiten nuevos descuentos.",
        )

    nro_comprobante = generar_numero_comprobante(db, "DESC")

    nuevo_desc = Descuento(
        numero_comprobante=nro_comprobante,
        trabajador_id=datos.trabajador_id,
        periodo_id=datos.periodo_id,
        fecha=datos.fecha,
        importe=datos.importe,
        concepto=datos.concepto.strip(),
        observaciones=datos.observaciones,
        estado="CONFIRMADO",
        usuario_id=usuario_ci,
    )
    db.add(nuevo_desc)
    db.commit()
    db.refresh(nuevo_desc)

    registrar_bitacora(
        db=db,
        modulo="DESCUENTOS",
        accion="REGISTRAR",
        descripcion=(
            f"Se registró descuento {nro_comprobante} por Bs {datos.importe} "
            f"({datos.concepto}) para {trabajador.nombres} {trabajador.apellidos}"
        ),
        usuario_ci=usuario_ci,
    )

    return DescuentoOut(
        id=nuevo_desc.id,
        numero_comprobante=nuevo_desc.numero_comprobante,
        trabajador_id=nuevo_desc.trabajador_id,
        trabajador_nombre=f"{trabajador.nombres} {trabajador.apellidos}",
        periodo_id=nuevo_desc.periodo_id,
        fecha=nuevo_desc.fecha,
        importe=nuevo_desc.importe,
        concepto=nuevo_desc.concepto,
        observaciones=nuevo_desc.observaciones,
        estado=nuevo_desc.estado,
        usuario_id=nuevo_desc.usuario_id,
        usuario_nombre=nuevo_desc.usuario_nombre,
        fecha_creacion=nuevo_desc.fecha_creacion,
    )


def anular_descuento(
    db: Session, descuento_id: int, motivo: str, usuario_ci: Optional[str] = None
) -> DescuentoOut:
    """Anulación justificada de descuento salarial (RF-74)."""
    desc_obj = db.execute(
        select(Descuento).where(Descuento.id == descuento_id)
    ).scalars().first()
    if not desc_obj:
        raise HTTPException(status_code=404, detail="Descuento no encontrado.")

    periodo = desc_obj.periodo
    if periodo and periodo.estado == "CERRADO":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No se pueden anular movimientos de una planilla CERRADA.",
        )

    if desc_obj.estado == "ANULADO":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Este descuento ya se encuentra anulado.",
        )

    desc_obj.estado = "ANULADO"
    desc_obj.motivo_anulacion = motivo.strip()
    db.commit()
    db.refresh(desc_obj)

    registrar_bitacora(
        db=db,
        modulo="DESCUENTOS",
        accion="ANULAR",
        descripcion=f"Se anuló el descuento {desc_obj.numero_comprobante}. Motivo: {motivo}",
        usuario_ci=usuario_ci,
    )

    return DescuentoOut(
        id=desc_obj.id,
        numero_comprobante=desc_obj.numero_comprobante,
        trabajador_id=desc_obj.trabajador_id,
        trabajador_nombre=f"{desc_obj.trabajador.nombres} {desc_obj.trabajador.apellidos}" if desc_obj.trabajador else None,
        periodo_id=desc_obj.periodo_id,
        fecha=desc_obj.fecha,
        importe=desc_obj.importe,
        concepto=desc_obj.concepto,
        observaciones=desc_obj.observaciones,
        estado=desc_obj.estado,
        usuario_id=desc_obj.usuario_id,
        usuario_nombre=desc_obj.usuario_nombre,
        fecha_creacion=desc_obj.fecha_creacion,
    )


# =========================================================================
# CIERRE FORMAL DE PLANILLA MENSUAL (RF-7, RF-8, RF-76, CL-15, CL-16)
# =========================================================================
def cerrar_planilla_periodo(
    db: Session, periodo_id: int, req: CerrarPlanillaRequest, usuario_ci: Optional[str] = None
) -> Dict[str, Any]:
    """Cierra formalmente una planilla mensual bloqueando modificaciones ordinarias."""
    periodo = db.execute(
        select(PeriodoSalarial).where(PeriodoSalarial.id == periodo_id)
    ).scalars().first()
    if not periodo:
        raise HTTPException(status_code=404, detail="Período no encontrado.")

    if periodo.estado == "CERRADO":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La planilla de este período ya se encuentra CERRADA.",
        )

    # Validar pendientes
    resumen = obtener_o_generar_planilla(db, periodo_id)
    pendientes = resumen.totales.trabajadores_pendientes

    if pendientes > 0 and not req.confirmar_pendientes:
        return {
            "requiere_confirmacion": True,
            "mensaje": f"Existen {pendientes} trabajadores con saldo salarial o liquidación pendiente en esta planilla. ¿Deseas confirmar el cierre de todas formas?",
            "trabajadores_pendientes": pendientes,
            "periodo_id": periodo_id,
        }

    # Proceder al cierre formal con rendición detallada v2 (dinero recibido + planilla + caja chica + otros gastos)
    recibido_items_clean = [
        {
            "descripcion": (it.descripcion or "").strip() or f"Entrega #{idx + 1}",
            "monto": float(it.monto),
            "fecha": it.fecha or None,
        }
        for idx, it in enumerate(req.recibido_items)
        if it.monto is not None and Decimal(str(it.monto)) != Decimal("0.00")
    ]
    tot_recibido = sum((Decimal(str(it["monto"])) for it in recibido_items_clean), Decimal("0.00"))

    # Bloque PLANILLA (fijo automático desde la planilla del período; Descuentos solo informativo)
    p_quincena = resumen.totales.total_quincena
    p_ant_quincena = resumen.totales.reposicion_ebert
    p_ant_sueldo = resumen.totales.reposicion_antes_sueldo
    p_descuentos = resumen.totales.total_descuentos
    p_sueldo = resumen.totales.liquido_sueldo
    tot_planilla = p_quincena + p_ant_quincena + p_ant_sueldo + p_sueldo

    # Bloque GASTOS CAJA CHICA (automático desde Gastos Menores del mes)
    gastos_caja_chica = resumen.totales.gastos_caja_chica

    # Bloque OTROS GASTOS (Anticipo para mes siguiente automático + ítems manuales opcionales)
    ant_mes_sig = resumen.totales.total_anticipos_periodo_siguiente
    otros_items_clean = [
        {
            "descripcion": (it.descripcion or "").strip() or "Otro gasto",
            "monto": float(it.monto),
        }
        for it in req.otros_gastos_items
        if (it.descripcion and it.descripcion.strip()) or (it.monto is not None and Decimal(str(it.monto)) != Decimal("0.00"))
    ]
    tot_otros_manuales = sum((Decimal(str(it["monto"])) for it in otros_items_clean), Decimal("0.00"))
    tot_otros_gastos = ant_mes_sig + tot_otros_manuales

    # Totales finales
    tot_gastos_mes = tot_planilla + gastos_caja_chica + tot_otros_gastos
    resultado_final = tot_recibido - tot_gastos_mes

    usuario_nombre = None
    if usuario_ci:
        u = db.execute(select(Usuario).where(Usuario.ci == usuario_ci)).scalars().first()
        if u:
            usuario_nombre = f"{u.nombre} {u.apellido}".strip()

    cierre = db.execute(
        select(PlanillaCierre).where(PlanillaCierre.periodo_id == periodo_id)
    ).scalars().first()
    if not cierre:
        cierre = PlanillaCierre(periodo_id=periodo_id)
        db.add(cierre)

    # Guardar campos detallados v2
    cierre.recibido_items_json = json.dumps(recibido_items_clean, ensure_ascii=False)
    cierre.total_recibido = tot_recibido
    cierre.planilla_quincena = p_quincena
    cierre.planilla_anticipo_quincena = p_ant_quincena
    cierre.planilla_anticipo_sueldo = p_ant_sueldo
    cierre.planilla_descuentos = p_descuentos
    cierre.planilla_sueldo = p_sueldo
    cierre.total_planilla = tot_planilla
    cierre.gastos_caja_chica = gastos_caja_chica
    cierre.anticipo_mes_siguiente = ant_mes_sig
    cierre.otros_gastos_items_json = json.dumps(otros_items_clean, ensure_ascii=False)
    cierre.total_otros_gastos = tot_otros_gastos
    cierre.total_gastos_mes = tot_gastos_mes
    cierre.resultado_final = resultado_final

    # Sincronizar también columnas legacy para compatibilidad
    cierre.entregado_quincena = p_quincena + p_ant_quincena
    cierre.solicitud_quincena = resumen.totales.solicitud_quincena
    cierre.diferencia_quincena = Decimal("0.00")
    cierre.entregado_sueldo = p_sueldo
    cierre.solicitud_sueldo = resumen.totales.solicitud_sueldo
    cierre.diferencia_sueldo = Decimal("0.00")
    cierre.otros_gastos = tot_otros_gastos
    cierre.otros_gastos_detalle = ", ".join(it["descripcion"] for it in otros_items_clean)[:255] if otros_items_clean else None
    cierre.total_diferencia = resultado_final
    cierre.observaciones = req.observaciones
    cierre.usuario_ci = usuario_ci
    cierre.usuario_nombre = usuario_nombre
    cierre.fecha_cierre = datetime.now(timezone(timedelta(hours=-4)))

    periodo.estado = "CERRADO"
    db.commit()
    db.refresh(periodo)
    db.refresh(cierre)

    registrar_bitacora(
        db=db,
        modulo="PLANILLA",
        accion="CERRAR_PLANILLA",
        descripcion=(
            f"Se cerró formalmente la planilla {periodo.descripcion} (ID: {periodo.id}). "
            f"Total Recibido: Bs {tot_recibido} ({len(recibido_items_clean)} entregas) | "
            f"Total Planilla: Bs {tot_planilla} | Caja Chica: Bs {gastos_caja_chica} | "
            f"Otros Gastos: Bs {tot_otros_gastos} | Total Gastos Mes: Bs {tot_gastos_mes} | "
            f"Resultado Final: Bs {resultado_final}. "
            f"Observaciones: {req.observaciones or 'Cierre mensual ordinario'}"
        ),
        usuario_ci=usuario_ci,
    )

    return {
        "success": True,
        "mensaje": f"Planilla {periodo.descripcion} cerrada exitosamente. Los registros han quedado bloqueados.",
        "periodo_id": periodo.id,
        "estado": periodo.estado,
        "cierre": PlanillaCierreOut.model_validate(cierre).model_dump(),
    }


def obtener_cierre_planilla(db: Session, periodo_id: int) -> Optional[PlanillaCierreOut]:
    """Obtiene el acta/formulario de cierre formal de una planilla mensual."""
    cierre = db.execute(
        select(PlanillaCierre).where(PlanillaCierre.periodo_id == periodo_id)
    ).scalars().first()
    if not cierre:
        return None
    return PlanillaCierreOut.model_validate(cierre)


# =========================================================================
# PLANILLA DE AGUINALDO ANUAL (MES 13 — SOLO CÁLCULO, SIN CIERRE)
# =========================================================================
def calcular_aguinaldo_anual(db: Session, anio: int) -> AguinaldoAnualOut:
    """
    Calcula la Planilla de Aguinaldo para un año específico (corte al 31 de diciembre).
    Reglas:
    - Solo trabajadores activos con fecha_ingreso <= 31/12/{anio}.
    - Si ingresó antes o el 01/01/{anio} -> 365 días trabajados en el año.
    - Si ingresó durante {anio} -> (31/12/{anio} - fecha_ingreso).days + 1 (máximo 365).
    - Condición legal: días > 90 -> (Sueldo Base / 365) * días (si días == 365 -> Sueldo Base exacto).
    - Si días <= 90 -> Bs 0.00.
    """
    inicio_anio = date(anio, 1, 1)
    fecha_corte = date(anio, 12, 31)

    stmt = (
        select(Trabajador)
        .options(selectinload(Trabajador.area))
        .where(
            Trabajador.estado.is_(True),
            Trabajador.fecha_ingreso <= fecha_corte,
        )
        .order_by(Trabajador.apellidos, Trabajador.nombres)
    )
    trabajadores = list(db.execute(stmt).scalars().unique().all())

    # Cargar bonos voluntarios / cortesías asignados para este año
    bonos_rows = list(
        db.execute(select(AguinaldoBono).where(AguinaldoBono.anio == anio)).scalars().all()
    )
    bonos_por_trab = {b.trabajador_id: b for b in bonos_rows}

    filas: List[AguinaldoFilaOut] = []
    tot_sueldos = Decimal("0.00")
    tot_aguinaldo = Decimal("0.00")
    tot_bonos_voluntarios = Decimal("0.00")
    count_con_bono = 0
    count_califican = 0
    count_no_califican = 0
    resumen_areas: Dict[str, Dict[str, Any]] = {}

    for idx, t in enumerate(trabajadores, start=1):
        if t.fecha_ingreso <= inicio_anio:
            dias_anio = 365
        else:
            dias_anio = min(365, max(0, (fecha_corte - t.fecha_ingreso).days + 1))

        califica = dias_anio > 90
        es_bono = False
        obs_bono = None
        if califica:
            count_califican += 1
            if dias_anio >= 365:
                monto_ag = t.sueldoBase
            else:
                monto_ag = round((t.sueldoBase / Decimal("365")) * Decimal(dias_anio), 2)
        else:
            count_no_califican += 1
            bono = bonos_por_trab.get(t.id)
            if bono and bono.monto > Decimal("0.00"):
                monto_ag = bono.monto
                es_bono = True
                obs_bono = bono.observaciones
                tot_bonos_voluntarios += monto_ag
                count_con_bono += 1
            else:
                monto_ag = Decimal("0.00")

        tot_sueldos += t.sueldoBase
        tot_aguinaldo += monto_ag

        area_nombre = t.area.nombre if t.area else "Sin Área"
        if area_nombre not in resumen_areas:
            resumen_areas[area_nombre] = {
                "cantidad_trabajadores": 0,
                "cantidad_califican": 0,
                "total_aguinaldo": Decimal("0.00"),
            }
        resumen_areas[area_nombre]["cantidad_trabajadores"] += 1
        if califica:
            resumen_areas[area_nombre]["cantidad_califican"] += 1
        resumen_areas[area_nombre]["total_aguinaldo"] += monto_ag

        filas.append(
            AguinaldoFilaOut(
                nro=idx,
                trabajador_id=t.id,
                nombre_completo=f"{t.nombres} {t.apellidos}".strip(),
                ci=t.ci,
                cargo=t.cargo,
                area=area_nombre,
                fecha_ingreso=t.fecha_ingreso,
                sueldo_base=t.sueldoBase,
                dias_trabajados_anio=dias_anio,
                base_dias=365,
                califica=califica,
                monto_aguinaldo=monto_ag,
                es_bono_voluntario=es_bono,
                observaciones_bono=obs_bono,
            )
        )

    areas_out = [
        AguinaldoAreaResumen(
            area=area_nom,
            cantidad_trabajadores=info["cantidad_trabajadores"],
            cantidad_califican=info["cantidad_califican"],
            total_aguinaldo=info["total_aguinaldo"],
        )
        for area_nom, info in sorted(resumen_areas.items())
    ]

    return AguinaldoAnualOut(
        anio=anio,
        descripcion=f"Aguinaldo {anio}",
        fecha_corte=fecha_corte,
        base_dias=365,
        minimo_dias_derecho=90,
        filas=filas,
        totales=AguinaldoTotalesOut(
            total_trabajadores=len(filas),
            total_califican=count_califican,
            total_no_califican=count_no_califican,
            total_sueldos_base=tot_sueldos,
            total_aguinaldo=tot_aguinaldo,
            total_bonos_voluntarios=tot_bonos_voluntarios,
            cantidad_con_bono=count_con_bono,
            resumen_por_area=areas_out,
        ),
    )


def guardar_bono_aguinaldo(
    db: Session, datos: AguinaldoBonoIn, usuario_ci: Optional[str] = None
) -> AguinaldoAnualOut:
    """Asigna o actualiza un monto voluntario/cortesía de aguinaldo para un trabajador con <= 90 días."""
    t = db.execute(select(Trabajador).where(Trabajador.id == datos.trabajador_id)).scalars().first()
    if not t:
        raise HTTPException(status_code=404, detail="Trabajador no encontrado.")

    existente = db.execute(
        select(AguinaldoBono).where(
            AguinaldoBono.anio == datos.anio,
            AguinaldoBono.trabajador_id == datos.trabajador_id,
        )
    ).scalars().first()

    if datos.monto <= Decimal("0.00"):
        if existente:
            db.delete(existente)
            db.commit()
            registrar_bitacora(
                db=db,
                modulo="PLANILLA",
                accion="BONO_AGUINALDO",
                descripcion=f"Se retiró el bono voluntario de Aguinaldo {datos.anio} para {t.nombres} {t.apellidos}",
                usuario_ci=usuario_ci,
            )
    else:
        if existente:
            existente.monto = datos.monto
            existente.observaciones = (datos.observaciones or "").strip() or None
            existente.usuario_ci = usuario_ci
        else:
            db.add(
                AguinaldoBono(
                    anio=datos.anio,
                    trabajador_id=datos.trabajador_id,
                    monto=datos.monto,
                    observaciones=(datos.observaciones or "").strip() or None,
                    usuario_ci=usuario_ci,
                )
            )
        db.commit()
        registrar_bitacora(
            db=db,
            modulo="PLANILLA",
            accion="BONO_AGUINALDO",
            descripcion=(
                f"Se asignó bono voluntario de Bs {datos.monto} en Aguinaldo {datos.anio} "
                f"para {t.nombres} {t.apellidos} (Motivo: {datos.observaciones or 'Cortesía navideña'})"
            ),
            usuario_ci=usuario_ci,
        )

    return calcular_aguinaldo_anual(db, datos.anio)


# =========================================================================
# GESTIÓN DE ANTICIPOS RIDER Y OTROS ANTICIPOS (spec.md)
# =========================================================================
def listar_anticipos_rider(
    db: Session, periodo_id: int, trabajador_id: Optional[int] = None
) -> List[AnticipoRiderOut]:
    """Lista los anticipos rider del período con filtro opcional por trabajador."""
    stmt = select(AnticipoRider).where(
        AnticipoRider.periodo_id == periodo_id,
        AnticipoRider.estado == "PAGADO",
    )
    if trabajador_id:
        stmt = stmt.where(AnticipoRider.trabajador_id == trabajador_id)
    stmt = stmt.order_by(desc(AnticipoRider.fecha_entrega), desc(AnticipoRider.id))

    riders = list(db.execute(stmt).scalars().unique().all())
    return [
        AnticipoRiderOut(
            id=r.id,
            numero_comprobante=r.numero_comprobante,
            trabajador_id=r.trabajador_id,
            trabajador_nombre=f"{r.trabajador.nombres} {r.trabajador.apellidos}" if r.trabajador else None,
            periodo_id=r.periodo_id,
            fecha_solicitud=r.fecha_solicitud,
            fecha_entrega=r.fecha_entrega,
            importe=r.importe,
            metodo_pago=r.metodo_pago,
            estado=r.estado,
            es_periodo_siguiente=r.es_periodo_siguiente,
            observaciones=r.observaciones,
            usuario_id=r.usuario_id,
            usuario_nombre=r.usuario_nombre,
        )
        for r in riders
    ]


def registrar_anticipo_rider(
    db: Session, datos: AnticipoRiderCreate, usuario_ci: Optional[str] = None
) -> AnticipoRiderOut:
    """Registra un anticipo rider u otros anticipos con comprobante correlativo RID-YYYYMM-XXXX."""
    periodo = db.execute(
        select(PeriodoSalarial).where(PeriodoSalarial.id == datos.periodo_id)
    ).scalars().first()
    if not periodo:
        raise HTTPException(status_code=404, detail="Período no encontrado.")
    if periodo.estado == "CERRADO":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La planilla de este período se encuentra CERRADA. No se admiten nuevos anticipos rider.",
        )

    if not (periodo.fecha_inicio <= datos.fecha_entrega <= periodo.fecha_fin):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"La fecha del anticipo rider ({datos.fecha_entrega}) no corresponde al período {periodo.descripcion}. "
                f"Debe estar entre {periodo.fecha_inicio} y {periodo.fecha_fin}."
            ),
        )

    trabajador = db.execute(
        select(Trabajador).where(Trabajador.id == datos.trabajador_id)
    ).scalars().first()
    if not trabajador:
        raise HTTPException(status_code=404, detail="Trabajador no encontrado.")

    # Verificar si el trabajador ya fue completamente liquidado en este período
    liq_desc = db.execute(
        select(Liquidacion).where(
            Liquidacion.trabajador_id == datos.trabajador_id,
            Liquidacion.periodo_id == datos.periodo_id,
            Liquidacion.estado == "LIQUIDADO",
        )
    ).scalars().first()
    if liq_desc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El período ya ha sido completamente LIQUIDADO para este trabajador. No se pueden registrar más anticipos rider porque el sueldo ya ha sido completamente LIQUIDADO.",
        )

    # Verificar si el trabajador ya fue completamente liquidado en este período
    liq_desc = db.execute(
        select(Liquidacion).where(
            Liquidacion.trabajador_id == datos.trabajador_id,
            Liquidacion.periodo_id == datos.periodo_id,
            Liquidacion.estado == "LIQUIDADO",
        )
    ).scalars().first()
    if liq_desc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El período ya ha sido completamente LIQUIDADO para este trabajador. No se admiten nuevos descuentos.",
        )

    nro_comprobante = generar_numero_comprobante(db, "RID")

    nuevo_rider = AnticipoRider(
        numero_comprobante=nro_comprobante,
        trabajador_id=datos.trabajador_id,
        periodo_id=datos.periodo_id,
        fecha_solicitud=date.today(),
        fecha_entrega=datos.fecha_entrega,
        importe=datos.importe,
        metodo_pago=datos.metodo_pago.upper() if datos.metodo_pago else "EFECTIVO",
        es_periodo_siguiente=False,
        estado="PAGADO",
        observaciones=datos.observaciones,
        usuario_id=usuario_ci,
    )
    db.add(nuevo_rider)
    db.commit()
    db.refresh(nuevo_rider)

    registrar_bitacora(
        db=db,
        modulo="ANTICIPOS_RIDER",
        accion="REGISTRAR",
        descripcion=(
            f"Se registró anticipo rider {nro_comprobante} por Bs {datos.importe} "
            f"para {trabajador.nombres} {trabajador.apellidos}"
        ),
        usuario_ci=usuario_ci,
    )

    return AnticipoRiderOut(
        id=nuevo_rider.id,
        numero_comprobante=nuevo_rider.numero_comprobante,
        trabajador_id=nuevo_rider.trabajador_id,
        trabajador_nombre=f"{trabajador.nombres} {trabajador.apellidos}",
        periodo_id=nuevo_rider.periodo_id,
        fecha_solicitud=nuevo_rider.fecha_solicitud,
        fecha_entrega=nuevo_rider.fecha_entrega,
        importe=nuevo_rider.importe,
        metodo_pago=nuevo_rider.metodo_pago,
        estado=nuevo_rider.estado,
        es_periodo_siguiente=nuevo_rider.es_periodo_siguiente,
        observaciones=nuevo_rider.observaciones,
        usuario_id=nuevo_rider.usuario_id,
        usuario_nombre=nuevo_rider.usuario_nombre,
    )


def anular_anticipo_rider(
    db: Session, anticipo_rider_id: int, motivo: str, usuario_ci: Optional[str] = None
) -> AnticipoRiderOut:
    """Anula un anticipo rider justificadamente."""
    rider_obj = db.execute(
        select(AnticipoRider).where(AnticipoRider.id == anticipo_rider_id)
    ).scalars().first()
    if not rider_obj:
        raise HTTPException(status_code=404, detail="Anticipo rider no encontrado.")

    periodo = rider_obj.periodo
    if periodo and periodo.estado == "CERRADO":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No se pueden anular movimientos de una planilla CERRADA.",
        )

    if rider_obj.estado == "ANULADO":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Este anticipo rider ya se encuentra anulado.",
        )

    rider_obj.estado = "ANULADO"
    rider_obj.motivo_anulacion = motivo.strip()
    db.commit()
    db.refresh(rider_obj)

    registrar_bitacora(
        db=db,
        modulo="ANTICIPOS_RIDER",
        accion="ANULAR",
        descripcion=f"Se anuló el anticipo rider {rider_obj.numero_comprobante}. Motivo: {motivo}",
        usuario_ci=usuario_ci,
    )

    return AnticipoRiderOut(
        id=rider_obj.id,
        numero_comprobante=rider_obj.numero_comprobante,
        trabajador_id=rider_obj.trabajador_id,
        trabajador_nombre=f"{rider_obj.trabajador.nombres} {rider_obj.trabajador.apellidos}" if rider_obj.trabajador else None,
        periodo_id=rider_obj.periodo_id,
        fecha_solicitud=rider_obj.fecha_solicitud,
        fecha_entrega=rider_obj.fecha_entrega,
        importe=rider_obj.importe,
        metodo_pago=rider_obj.metodo_pago,
        estado=rider_obj.estado,
        es_periodo_siguiente=rider_obj.es_periodo_siguiente,
        observaciones=rider_obj.observaciones,
        usuario_id=rider_obj.usuario_id,
        usuario_nombre=rider_obj.usuario_nombre,
    )


def limpiar_fila_trabajador(
    db: Session,
    periodo_id: int,
    trabajador_id: int,
    usuario_ci: Optional[str] = None,
) -> dict:
    """
    Elimina todos los datos registrados en el período (quincena, anticipos, anticipos rider,
    descuentos, liquidaciones y ajustes manuales de días) para un trabajador,
    restableciendo su fila de planilla exactamente al estado limpio de inicio de mes.
    """
    periodo = db.execute(
        select(PeriodoSalarial).where(PeriodoSalarial.id == periodo_id)
    ).scalars().first()
    if not periodo:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Período salarial con ID {periodo_id} no encontrado.",
        )

    if periodo.estado == "CERRADO":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"No se puede limpiar la fila porque la planilla de {periodo.descripcion} ya está CERRADA.",
        )

    trabajador = db.execute(
        select(Trabajador).where(Trabajador.id == trabajador_id)
    ).scalars().first()
    if not trabajador:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Trabajador con ID {trabajador_id} no encontrado.",
        )

    # 1. Eliminar Pagos de Liquidación asociados a liquidaciones de este trabajador en este período
    liq_ids = db.execute(
        select(Liquidacion.id).where(
            Liquidacion.periodo_id == periodo_id,
            Liquidacion.trabajador_id == trabajador_id,
        )
    ).scalars().all()

    if liq_ids:
        db.execute(
            delete(PagoLiquidacion).where(PagoLiquidacion.liquidacion_id.in_(liq_ids))
        )

    # 2. Eliminar Liquidaciones
    db.execute(
        delete(Liquidacion).where(
            Liquidacion.periodo_id == periodo_id,
            Liquidacion.trabajador_id == trabajador_id,
        )
    )

    # 3. Eliminar Anticipos ordinarios
    db.execute(
        delete(Anticipo).where(
            Anticipo.periodo_id == periodo_id,
            Anticipo.trabajador_id == trabajador_id,
        )
    )

    # 4. Eliminar Anticipos Rider
    db.execute(
        delete(AnticipoRider).where(
            AnticipoRider.periodo_id == periodo_id,
            AnticipoRider.trabajador_id == trabajador_id,
        )
    )

    # 5. Eliminar Descuentos
    db.execute(
        delete(Descuento).where(
            Descuento.periodo_id == periodo_id,
            Descuento.trabajador_id == trabajador_id,
        )
    )

    # 6. Eliminar PlanillaDetalle para reiniciar a cálculo automático inicial
    db.execute(
        delete(PlanillaDetalle).where(
            PlanillaDetalle.periodo_id == periodo_id,
            PlanillaDetalle.trabajador_id == trabajador_id,
        )
    )

    nombre_completo = f"{trabajador.nombres} {trabajador.apellidos}".strip()
    registrar_bitacora(
        db=db,
        modulo="PLANILLA",
        accion="LIMPIAR_FILA",
        descripcion=(
            f"Se limpiaron y eliminaron todos los datos del mes (quincenas, anticipos, anticipos rider, "
            f"descuentos y liquidación) para el trabajador {nombre_completo} (CI: {trabajador.ci or 'S/N'}) "
            f"en el período {periodo.descripcion} (ID: {periodo_id}). La fila se restableció a inicio de mes."
        ),
        usuario_ci=usuario_ci,
        commit=False,
    )

    db.commit()

    return {
        "ok": True,
        "message": f"Fila de {nombre_completo} restablecida a inicio de mes exitosamente.",
        "periodo_id": periodo_id,
        "trabajador_id": trabajador_id,
    }
