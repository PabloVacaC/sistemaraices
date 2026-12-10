from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional
from pydantic import BaseModel, Field


# --- DESCUENTOS SALARIALES DINÁMICOS ---
class DescuentoCreate(BaseModel):
    trabajador_id: int
    periodo_id: int
    fecha: date = Field(default_factory=date.today)
    importe: Decimal = Field(..., gt=0, description="Monto en bolivianos del descuento")
    concepto: str = Field(..., min_length=2, max_length=150, description="Concepto o motivo del descuento")
    observaciones: Optional[str] = None


class DescuentoOut(BaseModel):
    id: int
    numero_comprobante: str
    trabajador_id: int
    trabajador_nombre: Optional[str] = None
    periodo_id: int
    fecha: date
    importe: Decimal
    concepto: str
    observaciones: Optional[str] = None
    estado: str
    usuario_id: Optional[str] = None
    usuario_nombre: Optional[str] = None
    fecha_creacion: datetime

    class Config:
        from_attributes = True


# --- ANTICIPOS RIDER Y OTROS ANTICIPOS (spec.md) ---
class AnticipoRiderCreate(BaseModel):
    trabajador_id: int
    periodo_id: int
    fecha_entrega: date = Field(default_factory=date.today)
    importe: Decimal = Field(..., gt=0, description="Monto en bolivianos del anticipo rider")
    metodo_pago: str = Field(default="EFECTIVO")
    observaciones: Optional[str] = None


class AnticipoRiderUpdateIn(BaseModel):
    importe: Decimal = Field(..., ge=0, description="Nuevo importe (0 para anular/dejar en cero)")
    observaciones: Optional[str] = None


class AnticipoRiderOut(BaseModel):
    id: int
    numero_comprobante: str
    trabajador_id: int
    trabajador_nombre: Optional[str] = None
    periodo_id: int
    fecha_solicitud: date
    fecha_entrega: date
    importe: Decimal
    metodo_pago: str
    estado: str
    es_periodo_siguiente: Optional[bool] = False
    observaciones: Optional[str] = None
    usuario_id: Optional[str] = None
    usuario_nombre: Optional[str] = None

    class Config:
        from_attributes = True


# --- AJUSTE MANUAL DE DÍAS TRABAJADOS ---
class ActualizarDiasTrabajadosIn(BaseModel):
    trabajador_id: int
    periodo_id: int
    dias_trabajados: int = Field(..., ge=0, le=62, description="Días trabajados computables (base 30, admite días extra/nocturnos hasta 62)")
    observaciones: Optional[str] = None


# --- EDICIÓN COMPLETA DE FILA DE PLANILLA ---
class ActualizarFilaPlanillaIn(BaseModel):
    periodo_id: int
    trabajador_id: int
    haber_basico: Optional[Decimal] = Field(None, gt=0, description="Haber básico mensual computable")
    dias_trabajados: Optional[int] = Field(None, ge=0, le=62, description="Días trabajados (base 30, admite días extra/nocturnos hasta 62)")
    pago_quincena: Optional[Decimal] = Field(None, ge=0, description="Nuevo monto de quincena o 0 para anular/eliminar")
    observaciones: Optional[str] = None


# --- FILA DE LA PLANILLA (13 COLUMNAS EXACTAS DE RF-9) ---
class PlanillaFilaOut(BaseModel):
    # Col 1: Numeración consecutiva visual
    nro: int
    # Identificadores del trabajador
    trabajador_id: int
    # Col 2: Nombre completo
    nombre_completo: str
    ci: Optional[str] = None
    # Col 3: Cargo
    cargo: str
    # Col 4: Área
    area: str
    # Col 5: Fecha de ingreso
    fecha_ingreso: date
    # Col 6: Haber básico histórico del período
    haber_basico: Decimal
    # Col 7: Días trabajados del período (0..30)
    dias_trabajados: int
    dias_manual: bool = False
    # Col 8: Total ganado = (Haber básico / 30) * Días trabajados
    total_ganado: Decimal
    # Col 9: Pago de quincena
    pago_quincena: Decimal
    pago_quincena_id: Optional[int] = None
    estado_quincena: str  # LIQUIDADA, PENDIENTE
    quincena_sugerida: Decimal
    supera_quincena: bool = False
    excedente_quincena: Decimal = Decimal("0.00")
    quincena_referencia: Decimal = Decimal("1000.00")
    anticipos_antes_dia_18: Decimal = Decimal("0.00")
    diferencia_quincena: Decimal = Decimal("0.00")
    # Columna: Anticipo Rider y Otros Anticipos (spec.md)
    pago_anticipos_rider: Decimal = Decimal("0.00")
    anticipos_rider_count: int = 0
    # Col 10: Pago de anticipos válidos del período
    pago_anticipos: Decimal
    anticipos_count: int = 0
    # Desglose de anticipos por ciclo salarial (spec.md)
    reposicion_ebert: Decimal = Decimal("0.00")
    reposicion_antes_sueldo: Decimal = Decimal("0.00")
    # Desglose de Descuentos
    total_descuentos: Decimal = Decimal("0.00")
    descuentos_count: int = 0
    # Col 11: Total de anticipos y descuentos = Pago Anticipos + Total Descuentos
    total_anticipos_descuentos: Decimal
    # Col 12: Anticipos para el período siguiente (días 1 al 5)
    anticipos_periodo_siguiente: Decimal = Decimal("0.00")
    # Col 13: Líquido pagable = Total ganado - Total anticipos y descuentos - Pago quincena
    liquido_pagable: Decimal
    # Campos de gestión y auditoría
    monto_pagado_total: Decimal = Decimal("0.00")
    saldo_pendiente_real: Decimal = Decimal("0.00")
    estado_liquidacion: str = "PENDIENTE"  # PENDIENTE, PARCIAL, LIQUIDADO
    liquidacion_id: Optional[int] = None
    liquidacion_comprobante: Optional[str] = None
    pago_liquidacion: Decimal = Decimal("0.00")
    fecha_liquidacion: Optional[date] = None
    liquidacion_metodo_pago: Optional[str] = None
    liquidacion_observaciones: Optional[str] = None
    liquidacion_ajustes: Decimal = Decimal("0.00")
    liquidacion_usuario_id: Optional[str] = None


class PlanillaResumenTotales(BaseModel):
    total_haber_basico: Decimal
    total_ganado: Decimal
    total_quincena: Decimal
    total_anticipos_rider: Decimal = Decimal("0.00")
    total_anticipos: Decimal
    total_descuentos: Decimal
    total_anticipos_descuentos: Decimal
    total_anticipos_periodo_siguiente: Decimal
    total_liquido_pagable: Decimal
    total_trabajadores: int
    trabajadores_liquidados: int
    trabajadores_pendientes: int
    # 8 Indicadores Clave de Ciclo Salarial (spec.md)
    reposicion_ebert: Decimal = Decimal("0.00")
    solicitud_quincena: Decimal = Decimal("0.00")
    reposicion_antes_sueldo: Decimal = Decimal("0.00")
    liquido_sueldo: Decimal = Decimal("0.00")
    solicitud_sueldo: Decimal = Decimal("0.00")
    solicitud_total_mes: Decimal = Decimal("0.00")
    total_saldo_pendiente: Decimal = Decimal("0.00")
    gastos_caja_chica: Decimal = Decimal("0.00")


class CierreItemRecibido(BaseModel):
    descripcion: str = ""
    monto: Decimal = Decimal("0.00")
    fecha: Optional[str] = None


class CierreItemOtroGasto(BaseModel):
    descripcion: str = ""
    monto: Decimal = Decimal("0.00")


class PlanillaCierreOut(BaseModel):
    id: int
    periodo_id: int
    entregado_quincena: Decimal = Decimal("0.00")
    solicitud_quincena: Decimal = Decimal("0.00")
    diferencia_quincena: Decimal = Decimal("0.00")
    entregado_sueldo: Decimal = Decimal("0.00")
    solicitud_sueldo: Decimal = Decimal("0.00")
    diferencia_sueldo: Decimal = Decimal("0.00")
    otros_gastos: Decimal = Decimal("0.00")
    otros_gastos_detalle: Optional[str] = None
    total_diferencia: Decimal = Decimal("0.00")
    # Rendición detallada v2
    recibido_items: List[CierreItemRecibido] = []
    total_recibido: Decimal = Decimal("0.00")
    planilla_quincena: Decimal = Decimal("0.00")
    planilla_anticipo_quincena: Decimal = Decimal("0.00")
    planilla_anticipo_sueldo: Decimal = Decimal("0.00")
    planilla_descuentos: Decimal = Decimal("0.00")
    planilla_sueldo: Decimal = Decimal("0.00")
    total_planilla: Decimal = Decimal("0.00")
    gastos_caja_chica: Decimal = Decimal("0.00")
    anticipo_mes_siguiente: Decimal = Decimal("0.00")
    otros_gastos_items: List[CierreItemOtroGasto] = []
    total_otros_gastos: Decimal = Decimal("0.00")
    total_gastos_mes: Decimal = Decimal("0.00")
    resultado_final: Decimal = Decimal("0.00")
    observaciones: Optional[str] = None
    usuario_ci: Optional[str] = None
    usuario_nombre: Optional[str] = None
    fecha_cierre: datetime

    class Config:
        from_attributes = True


class PlanillaMensualOut(BaseModel):
    periodo_id: int
    periodo_descripcion: str
    mes: int
    anio: int
    fecha_inicio: date
    fecha_fin: date
    fecha_pago_estimada: Optional[date] = None
    fecha_limite_pago: Optional[date] = None
    estado_periodo: str  # ABIERTO, CERRADO
    filas: List[PlanillaFilaOut]
    totales: PlanillaResumenTotales
    cierre: Optional[PlanillaCierreOut] = None


class CerrarPlanillaRequest(BaseModel):
    observaciones: Optional[str] = None
    confirmar_pendientes: bool = False
    recibido_items: List[CierreItemRecibido] = []
    otros_gastos_items: List[CierreItemOtroGasto] = []
    # Campos legacy opcionales
    entregado_quincena: Decimal = Decimal("0.00")
    solicitud_quincena: Decimal = Decimal("0.00")
    entregado_sueldo: Decimal = Decimal("0.00")
    solicitud_sueldo: Decimal = Decimal("0.00")
    otros_gastos: Decimal = Decimal("0.00")
    otros_gastos_detalle: Optional[str] = None


# =========================================================================
# PLANILLA DE AGUINALDO ANUAL (MES 13 — SOLO CÁLCULO, SIN CIERRE)
# =========================================================================
class AguinaldoFilaOut(BaseModel):
    nro: int
    trabajador_id: int
    nombre_completo: str
    ci: Optional[str] = None
    cargo: str
    area: str
    fecha_ingreso: date
    sueldo_base: Decimal
    dias_trabajados_anio: int
    base_dias: int = 365
    califica: bool
    monto_aguinaldo: Decimal
    es_bono_voluntario: bool = False
    observaciones_bono: Optional[str] = None


class AguinaldoAreaResumen(BaseModel):
    area: str
    cantidad_trabajadores: int
    cantidad_califican: int
    total_aguinaldo: Decimal


class AguinaldoTotalesOut(BaseModel):
    total_trabajadores: int
    total_califican: int
    total_no_califican: int
    total_sueldos_base: Decimal
    total_aguinaldo: Decimal
    total_bonos_voluntarios: Decimal = Decimal("0.00")
    cantidad_con_bono: int = 0
    resumen_por_area: List[AguinaldoAreaResumen] = []


class AguinaldoAnualOut(BaseModel):
    anio: int
    descripcion: str
    fecha_corte: date
    base_dias: int = 365
    minimo_dias_derecho: int = 90
    filas: List[AguinaldoFilaOut]
    totales: AguinaldoTotalesOut


class AguinaldoBonoIn(BaseModel):
    anio: int
    trabajador_id: int
    monto: Decimal = Field(..., ge=0, description="Monto voluntario/cortesía en Bs (0 para quitar)")
    observaciones: Optional[str] = None

