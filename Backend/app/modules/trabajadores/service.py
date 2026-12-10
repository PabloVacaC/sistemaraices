from datetime import date
from typing import List, Optional
from sqlalchemy.orm import Session
from sqlalchemy import select, or_
from fastapi import HTTPException, status

from app.models.entities import (
    Trabajador,
    Area,
    ContactoEmergencia,
    PeriodoSalarial,
    PlanillaDetalle,
    Anticipo,
    AnticipoRider,
    Descuento,
    Liquidacion,
)
from app.modules.trabajadores.schemas import (
    TrabajadorCreate,
    TrabajadorUpdate,
    AreaCreate,
)
from app.modules.bitacora.service import registrar_bitacora


def listar_trabajadores(
    db: Session,
    busqueda: Optional[str] = None,
    area_id: Optional[int] = None,
    solo_activos: Optional[bool] = None,
) -> List[Trabajador]:
    stmt = select(Trabajador).order_by(Trabajador.apellidos, Trabajador.nombres)

    if area_id is not None:
        stmt = stmt.where(Trabajador.area_id == area_id)

    if solo_activos is not None:
        stmt = stmt.where(Trabajador.estado == solo_activos)

    if busqueda:
        pattern = f"%{busqueda.strip()}%"
        stmt = stmt.where(
            or_(
                Trabajador.nombres.ilike(pattern),
                Trabajador.apellidos.ilike(pattern),
                Trabajador.ci.ilike(pattern),
                Trabajador.cargo.ilike(pattern),
            )
        )

    return list(db.execute(stmt).scalars().unique().all())


def obtener_trabajador_por_id(db: Session, trabajador_id: int) -> Trabajador:
    stmt = select(Trabajador).where(Trabajador.id == trabajador_id)
    t = db.execute(stmt).scalars().first()
    if not t:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Trabajador con ID {trabajador_id} no encontrado",
        )
    return t


def crear_trabajador(
    db: Session, datos: TrabajadorCreate, admin_ci: Optional[str] = None
) -> Trabajador:
    # Si ingresó CI, verificar que no esté repetido
    if datos.ci and datos.ci.strip():
        existente = db.execute(
            select(Trabajador).where(Trabajador.ci == datos.ci.strip())
        ).scalars().first()
        if existente:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Ya existe un trabajador registrado con el CI {datos.ci}",
            )

    nuevo = Trabajador(
        ci=datos.ci.strip() if datos.ci else None,
        nombres=datos.nombres.strip(),
        apellidos=datos.apellidos.strip(),
        fotografia=datos.fotografia,
        celular=datos.celular,
        fecha_ingreso=datos.fecha_ingreso,
        cargo=datos.cargo.strip(),
        sueldoBase=datos.sueldoBase,
        estado=True,
        area_id=datos.area_id,
    )
    db.add(nuevo)
    db.commit()
    db.refresh(nuevo)

    # Agregar contactos de emergencia
    if datos.contactos:
        for c in datos.contactos:
            contacto = ContactoEmergencia(
                nombrecompleto=c.nombrecompleto,
                parentesco=c.parentesco,
                celular=c.celular,
                trabajador_id=nuevo.id,
            )
            db.add(contacto)
        db.commit()
        db.refresh(nuevo)

    registrar_bitacora(
        db=db,
        modulo="TRABAJADORES",
        accion="REGISTRAR",
        descripcion=f"Se registró el trabajador {nuevo.nombres} {nuevo.apellidos} (ID: {nuevo.id}, Cargo: {nuevo.cargo})",
        usuario_ci=admin_ci,
    )

    return nuevo


def actualizar_trabajador(
    db: Session, trabajador_id: int, datos: TrabajadorUpdate, admin_ci: Optional[str] = None
) -> Trabajador:
    t = obtener_trabajador_por_id(db, trabajador_id)

    if datos.ci is not None and datos.ci != t.ci:
        if datos.ci.strip():
            existente = db.execute(
                select(Trabajador).where(
                    Trabajador.ci == datos.ci.strip(), Trabajador.id != trabajador_id
                )
            ).scalars().first()
            if existente:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"El CI {datos.ci} ya pertenece a otro trabajador",
                )
            t.ci = datos.ci.strip()
        else:
            t.ci = None

    if datos.nombres is not None:
        t.nombres = datos.nombres.strip()
    if datos.apellidos is not None:
        t.apellidos = datos.apellidos.strip()
    if datos.fotografia is not None:
        t.fotografia = datos.fotografia
    if datos.celular is not None:
        t.celular = datos.celular
    if datos.fecha_ingreso is not None:
        t.fecha_ingreso = datos.fecha_ingreso
    if datos.cargo is not None:
        t.cargo = datos.cargo.strip()

    sueldo_cambio = False
    sueldo_anterior = t.sueldoBase
    fecha_vigencia_aplicada: Optional[date] = None
    planillas_actualizadas = 0

    if datos.sueldoBase is not None:
        if datos.sueldoBase != t.sueldoBase:
            sueldo_cambio = True
            fecha_vigencia_aplicada = datos.fecha_vigencia_sueldo or date.today()
        t.sueldoBase = datos.sueldoBase
    if datos.estado is not None:
        t.estado = datos.estado
    if datos.area_id is not None:
        t.area_id = datos.area_id

    # Si cambió el sueldo base, actualizar automáticamente las planillas ABIERTAS a partir de la fecha de vigencia
    if sueldo_cambio and fecha_vigencia_aplicada is not None:
        from decimal import Decimal
        from app.modules.planilla.service import calcular_total_ganado

        periodos_abiertos = (
            db.execute(
                select(PeriodoSalarial).where(
                    PeriodoSalarial.estado == "ABIERTO",
                    PeriodoSalarial.fecha_fin >= fecha_vigencia_aplicada,
                )
            )
            .scalars()
            .all()
        )
        for per in periodos_abiertos:
            # No modificar períodos donde el trabajador ya está completamente LIQUIDADO
            liq_cerrada = db.execute(
                select(Liquidacion.id).where(
                    Liquidacion.trabajador_id == t.id,
                    Liquidacion.periodo_id == per.id,
                    Liquidacion.estado == "LIQUIDADO",
                )
            ).first()
            if liq_cerrada:
                continue

            det = (
                db.execute(
                    select(PlanillaDetalle).where(
                        PlanillaDetalle.periodo_id == per.id,
                        PlanillaDetalle.trabajador_id == t.id,
                    )
                )
                .scalars()
                .first()
            )
            if not det:
                continue

            inicio_mes = date(per.anio, per.mes, 1)
            if fecha_vigencia_aplicada <= inicio_mes:
                # Aplica a todo el mes completo
                det.haber_basico = t.sueldoBase
                det.total_ganado = calcular_total_ganado(t.sueldoBase, det.dias_trabajados)
            else:
                # Cambio a mitad de mes: prorrateo exacto (días antes con sueldo anterior + días desde fecha con nuevo sueldo)
                dias_antes = min(det.dias_trabajados, max(0, fecha_vigencia_aplicada.day - 1))
                dias_despues = max(0, det.dias_trabajados - dias_antes)
                ganado_antes = (sueldo_anterior / Decimal("30")) * Decimal(dias_antes)
                ganado_despues = (t.sueldoBase / Decimal("30")) * Decimal(dias_despues)
                det.haber_basico = t.sueldoBase
                det.total_ganado = round(ganado_antes + ganado_despues, 2)
            planillas_actualizadas += 1

    # Actualizar contactos de emergencia si se enviaron
    if datos.contactos is not None:
        # Borrar los anteriores y recrear
        for old_c in list(t.contactos_emergencia):
            db.delete(old_c)
        db.flush()
        for c in datos.contactos:
            nuevo_contacto = ContactoEmergencia(
                nombrecompleto=c.nombrecompleto,
                parentesco=c.parentesco,
                celular=c.celular,
                trabajador_id=t.id,
            )
            db.add(nuevo_contacto)

    db.commit()
    db.refresh(t)

    desc_extra = ""
    if sueldo_cambio and fecha_vigencia_aplicada:
        desc_extra = (
            f" | Cambio de sueldo: Bs {sueldo_anterior} -> Bs {t.sueldoBase} "
            f"(vigente desde {fecha_vigencia_aplicada.isoformat()}, "
            f"{planillas_actualizadas} planilla(s) abierta(s) actualizada(s))"
        )

    registrar_bitacora(
        db=db,
        modulo="TRABAJADORES",
        accion="MODIFICAR",
        descripcion=f"Se actualizaron los datos del trabajador {t.nombres} {t.apellidos} (ID: {t.id}){desc_extra}",
        usuario_ci=admin_ci,
    )

    return t


def _trabajador_tiene_movimientos_en_periodo(db: Session, trabajador_id: int, periodo_id: int) -> bool:
    if db.execute(
        select(Anticipo.id).where(
            Anticipo.trabajador_id == trabajador_id,
            Anticipo.periodo_id == periodo_id,
            Anticipo.estado == "PAGADO",
        )
    ).first():
        return True
    if db.execute(
        select(AnticipoRider.id).where(
            AnticipoRider.trabajador_id == trabajador_id,
            AnticipoRider.periodo_id == periodo_id,
            AnticipoRider.estado == "PAGADO",
        )
    ).first():
        return True
    if db.execute(
        select(Descuento.id).where(
            Descuento.trabajador_id == trabajador_id,
            Descuento.periodo_id == periodo_id,
            Descuento.estado == "CONFIRMADO",
        )
    ).first():
        return True
    if db.execute(
        select(Liquidacion.id).where(
            Liquidacion.trabajador_id == trabajador_id,
            Liquidacion.periodo_id == periodo_id,
            Liquidacion.estado != "ANULADO",
        )
    ).first():
        return True
    return False


def toggle_estado_trabajador(
    db: Session,
    trabajador_id: int,
    fecha_cambio: Optional[date] = None,
    admin_ci: Optional[str] = None,
) -> Trabajador:
    from app.modules.planilla.service import (
        calcular_dias_trabajados_automaticos,
        calcular_total_ganado,
    )

    t = obtener_trabajador_por_id(db, trabajador_id)
    fecha_efectiva = fecha_cambio or date.today()

    if t.estado:
        # Inactivar trabajador
        t.estado = False
        t.fecha_inactividad = fecha_efectiva
    else:
        # Activar / Reactivar trabajador
        t.estado = True
        t.fecha_activacion = fecha_efectiva

    # Sincronizar planillas ABIERTAS:
    # - En el mes de la inactivación/activación: recalcular días si no fue editado manualmente
    # - En meses futuros donde le correspondan 0 días y no tenga pagos/anticipos: retirarlo
    periodos_abiertos = (
        db.execute(select(PeriodoSalarial).where(PeriodoSalarial.estado == "ABIERTO"))
        .scalars()
        .all()
    )
    for per in periodos_abiertos:
        det = (
            db.execute(
                select(PlanillaDetalle).where(
                    PlanillaDetalle.periodo_id == per.id,
                    PlanillaDetalle.trabajador_id == t.id,
                )
            )
            .scalars()
            .first()
        )
        dias_calc = calcular_dias_trabajados_automaticos(t, per)
        if det:
            tiene_mov = _trabajador_tiene_movimientos_en_periodo(db, t.id, per.id)
            if dias_calc == 0 and not det.dias_manual and not tiene_mov:
                db.delete(det)
            elif (
                not det.dias_manual
                and per.anio == fecha_efectiva.year
                and per.mes == fecha_efectiva.month
            ):
                det.dias_trabajados = dias_calc
                det.total_ganado = calcular_total_ganado(det.haber_basico, dias_calc)

    db.commit()
    db.refresh(t)

    estado_str = "Activado" if t.estado else "Inactivado"
    registrar_bitacora(
        db=db,
        modulo="TRABAJADORES",
        accion="CAMBIAR_ESTADO",
        descripcion=f"{estado_str} al trabajador {t.nombres} {t.apellidos} (ID: {t.id}) con fecha efectiva {fecha_efectiva.isoformat()}",
        usuario_ci=admin_ci,
    )

    return t


# Funciones de Áreas
def listar_areas(db: Session) -> List[Area]:
    stmt = select(Area).order_by(Area.nombre)
    return list(db.execute(stmt).scalars().all())


def crear_area(db: Session, datos: AreaCreate, admin_ci: Optional[str] = None) -> Area:
    existente = db.execute(select(Area).where(Area.nombre == datos.nombre.strip())).scalars().first()
    if existente:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"El área '{datos.nombre}' ya existe",
        )

    nueva = Area(
        nombre=datos.nombre.strip(),
        estado=datos.estado,
        descripcion=datos.descripcion,
    )
    db.add(nueva)
    db.commit()
    db.refresh(nueva)

    registrar_bitacora(
        db=db,
        modulo="AREAS",
        accion="CREAR",
        descripcion=f"Se creó el área de trabajo '{nueva.nombre}' (ID: {nueva.id})",
        usuario_ci=admin_ci,
    )

    return nueva
