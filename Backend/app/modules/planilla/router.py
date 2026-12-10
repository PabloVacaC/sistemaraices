from typing import List, Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.core.security import get_current_user
from app.models.entities import Usuario
from app.modules.planilla.schemas import (
    PlanillaMensualOut,
    PlanillaFilaOut,
    ActualizarDiasTrabajadosIn,
    DescuentoCreate,
    DescuentoOut,
    AnticipoRiderCreate,
    AnticipoRiderOut,
    CerrarPlanillaRequest,
    PlanillaCierreOut,
    AguinaldoAnualOut,
    AguinaldoBonoIn,
)
from app.modules.pagos.schemas import AnulacionRequest
from app.modules.planilla import service

router = APIRouter(prefix="/planilla", tags=["Módulo de Planilla y Salarios"])


# =========================================================================
# PLANILLA MENSUAL
# =========================================================================
@router.get("/periodo/{periodo_id}", response_model=PlanillaMensualOut)
def obtener_planilla_periodo(
    periodo_id: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    """Consulta o genera la planilla tabular completa (13 columnas de RF-9) para un período."""
    return service.obtener_o_generar_planilla(db, periodo_id)


@router.get("/aguinaldo/{anio}", response_model=AguinaldoAnualOut)
def obtener_planilla_aguinaldo(
    anio: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    """Calcula la Planilla de Aguinaldo anual (base 365 días, mínimo > 90 días, solo lectura)."""
    return service.calcular_aguinaldo_anual(db, anio)


@router.put("/aguinaldo/bono", response_model=AguinaldoAnualOut)
def asignar_bono_aguinaldo(
    datos: AguinaldoBonoIn,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    """Asigna o actualiza un monto voluntario/cortesía de aguinaldo para un trabajador con <= 90 días."""
    return service.guardar_bono_aguinaldo(db, datos, usuario_ci=current_user.ci)


@router.put("/dias-trabajados", response_model=PlanillaFilaOut)
def actualizar_dias_trabajados(
    datos: ActualizarDiasTrabajadosIn,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    """Permite ajustar los días trabajados en una planilla abierta y recalcula el total ganado."""
    return service.actualizar_dias_trabajados(db, datos, usuario_ci=current_user.ci)


@router.post("/periodo/{periodo_id}/trabajador/{trabajador_id}/limpiar")
def limpiar_fila_trabajador(
    periodo_id: int,
    trabajador_id: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    """Elimina todos los datos registrados en el período para un trabajador, restableciendo la fila a inicio de mes."""
    return service.limpiar_fila_trabajador(
        db=db,
        periodo_id=periodo_id,
        trabajador_id=trabajador_id,
        usuario_ci=current_user.ci,
    )


@router.post("/cerrar/{periodo_id}")
def cerrar_planilla(
    periodo_id: int,
    datos: CerrarPlanillaRequest,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    """Cierra formalmente una planilla mensual bloqueando modificaciones ordinarias posteriores."""
    return service.cerrar_planilla_periodo(db, periodo_id, datos, usuario_ci=current_user.ci)


@router.get("/cierre/{periodo_id}", response_model=Optional[PlanillaCierreOut])
def obtener_cierre_planilla_endpoint(
    periodo_id: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    """Obtiene el acta/formulario de cierre formal de una planilla mensual."""
    return service.obtener_cierre_planilla(db, periodo_id=periodo_id)


# =========================================================================
# DESCUENTOS SALARIALES DINÁMICOS (RF-29 A RF-32)
# =========================================================================
@router.get("/descuentos", response_model=List[DescuentoOut])
def listar_descuentos(
    periodo_id: int = Query(...),
    trabajador_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    """Consulta la lista de descuentos del período con filtro opcional por trabajador."""
    return service.listar_descuentos(db, periodo_id=periodo_id, trabajador_id=trabajador_id)


@router.post("/descuentos", response_model=DescuentoOut, status_code=status.HTTP_201_CREATED)
def registrar_descuento(
    datos: DescuentoCreate,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    """Registra una deducción salarial con comprobante oficial correlativo DESC-YYYYMM-XXXX."""
    return service.registrar_descuento(db, datos, usuario_ci=current_user.ci)


@router.post("/descuentos/{descuento_id}/anular", response_model=DescuentoOut)
def anular_descuento(
    descuento_id: int,
    datos: AnulacionRequest,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    """Anula de forma justificada un descuento salarial conservando el registro histórico."""
    return service.anular_descuento(
        db, descuento_id=descuento_id, motivo=datos.motivo, usuario_ci=current_user.ci
    )



# =========================================================================
# ANTICIPOS RIDER Y OTROS ANTICIPOS (spec.md)
# =========================================================================
@router.get("/anticipos-rider", response_model=List[AnticipoRiderOut])
def listar_anticipos_rider(
    periodo_id: int = Query(...),
    trabajador_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    """Consulta la lista de anticipos rider del período con filtro opcional por trabajador."""
    return service.listar_anticipos_rider(db, periodo_id=periodo_id, trabajador_id=trabajador_id)


@router.post("/anticipos-rider", response_model=AnticipoRiderOut, status_code=status.HTTP_201_CREATED)
def registrar_anticipo_rider(
    datos: AnticipoRiderCreate,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    """Registra un anticipo rider u otros anticipos con comprobante correlativo RID-YYYYMM-XXXX."""
    return service.registrar_anticipo_rider(db, datos, usuario_ci=current_user.ci)


@router.post("/anticipos-rider/{anticipo_rider_id}/anular", response_model=AnticipoRiderOut)
def anular_anticipo_rider(
    anticipo_rider_id: int,
    datos: AnulacionRequest,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    """Anula de forma justificada un anticipo rider conservando el registro histórico."""
    return service.anular_anticipo_rider(
        db, anticipo_rider_id=anticipo_rider_id, motivo=datos.motivo, usuario_ci=current_user.ci
    )
