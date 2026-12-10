import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';
import { AuthService } from './auth.service';
import {
  Usuario,
  Rol,
  Permiso,
  Trabajador,
  Area,
  Bitacora,
  PeriodoSalarial,
  Anticipo,
  Liquidacion,
  PagoLiquidacion,
  ResumenSalarialTrabajador,
  ResumenTrabajadorPagosParciales,
  ComprobanteAnticipoDetallado,
  PagoParcialDirectoPayload,
  PanelResumenPagos,
  HistorialTrabajadorResponse,
  ProductoAlmacen,
  ProductoAlmacenDetalle,
  CompraAlmacen,
  MovimientoAlmacen,
  GastoMenor,
  ReporteAlmacenResumen,
  ReporteGastosResumen,
  ContabilidadReporteMensual,
  ContabilidadReporteAnual,
  PlanillaMensual,
  PlanillaFila,
  PlanillaCierre,
  CerrarPlanillaPayload,
  ActualizarDiasTrabajadosPayload,
  Descuento,
  DescuentoCreatePayload,
  AnticipoRider,
  AnticipoRiderCreatePayload,
  Animal,
  AnimalPerfil,
  PesajeGanado,
  HistorialArete,
  NacimientoGanado,
  CompraGanado,
  VentaGanado,
  BajaGanado,
  GanaderiaKPIs,
  AnimalCreatePayload,
  AnimalUpdatePayload,
  PesajeCreatePayload,
  NacimientoCreatePayload,
  CompraGanadoCreatePayload,
  VentaGanadoCreatePayload,
  BajaGanadoCreatePayload,
  Potrero,
  MovimientoGanado,
  MovimientoGanadoCreatePayload,
  MapaDistribucion,
  SanidadVacuna,
  SanidadMedicamento,
  SanidadSeguimiento,
  SanidadOperacionDetalle,
  SanidadOperacion,
  SanidadOperacionCreatePayload,
  AlertaRetiro,
  SanidadKPIs,
  HistorialSanitarioAnimal,
  AreaAgricola,
  CicloAgricola,
  ActividadPreparacion,
  ActividadManejo,
  CosechaRegistro,
  AgriculturaKPIs,
  AreaAgricolaCreatePayload,
  CicloAgricolaCreatePayload,
  SiembraUpdatePayload,
  ActividadManejoCreatePayload,
  CosechaCreatePayload,
} from '../models/types';

@Injectable({
  providedIn: 'root'
})
export class DataService {
  private http = inject(HttpClient);
  private auth = inject(AuthService);
  private readonly API_URL = (typeof window !== 'undefined' && window.location.port === '4200')
    ? 'http://localhost:8000/api'
    : '/api';

  // --- Usuarios & Roles ---
  getUsers(): Observable<Usuario[]> {
    return this.http.get<Usuario[]>(`${this.API_URL}/users/`, {
      headers: this.auth.getHeaders()
    });
  }

  getUserByCi(ci: string): Observable<Usuario> {
    return this.http.get<Usuario>(`${this.API_URL}/users/${ci}`, {
      headers: this.auth.getHeaders()
    });
  }

  createUser(payload: any): Observable<Usuario> {
    return this.http.post<Usuario>(`${this.API_URL}/users/`, payload, {
      headers: this.auth.getHeaders()
    });
  }

  updateUser(ci: string, payload: any): Observable<Usuario> {
    return this.http.put<Usuario>(`${this.API_URL}/users/${ci}`, payload, {
      headers: this.auth.getHeaders()
    });
  }

  toggleUserStatus(ci: string): Observable<Usuario> {
    return this.http.patch<Usuario>(`${this.API_URL}/users/${ci}/toggle-estado`, {}, {
      headers: this.auth.getHeaders()
    });
  }

  getRoles(): Observable<Rol[]> {
    return this.http.get<Rol[]>(`${this.API_URL}/users/roles/all`, {
      headers: this.auth.getHeaders()
    });
  }

  createRole(payload: any): Observable<Rol> {
    return this.http.post<Rol>(`${this.API_URL}/users/roles`, payload, {
      headers: this.auth.getHeaders()
    });
  }

  getPermisos(): Observable<Permiso[]> {
    return this.http.get<Permiso[]>(`${this.API_URL}/users/permisos/all`, {
      headers: this.auth.getHeaders()
    });
  }

  // --- Trabajadores & Áreas ---
  getTrabajadores(busqueda?: string, areaId?: number, soloActivos?: boolean): Observable<Trabajador[]> {
    let params: any = {};
    if (busqueda) params.busqueda = busqueda;
    if (areaId !== undefined && areaId !== null) params.area_id = areaId;
    if (soloActivos !== undefined && soloActivos !== null) params.solo_activos = soloActivos;

    return this.http.get<Trabajador[]>(`${this.API_URL}/trabajadores/`, {
      headers: this.auth.getHeaders(),
      params
    });
  }

  getTrabajadorById(id: number): Observable<Trabajador> {
    return this.http.get<Trabajador>(`${this.API_URL}/trabajadores/${id}`, {
      headers: this.auth.getHeaders()
    });
  }

  createTrabajador(payload: any): Observable<Trabajador> {
    return this.http.post<Trabajador>(`${this.API_URL}/trabajadores/`, payload, {
      headers: this.auth.getHeaders()
    });
  }

  updateTrabajador(id: number, payload: any): Observable<Trabajador> {
    return this.http.put<Trabajador>(`${this.API_URL}/trabajadores/${id}`, payload, {
      headers: this.auth.getHeaders()
    });
  }

  toggleTrabajadorStatus(id: number, fecha?: string): Observable<Trabajador> {
    const body = fecha ? { fecha } : {};
    return this.http.patch<Trabajador>(`${this.API_URL}/trabajadores/${id}/toggle-estado`, body, {
      headers: this.auth.getHeaders()
    });
  }

  getAreas(): Observable<Area[]> {
    return this.http.get<Area[]>(`${this.API_URL}/trabajadores/areas/all`, {
      headers: this.auth.getHeaders()
    });
  }

  createArea(payload: any): Observable<Area> {
    return this.http.post<Area>(`${this.API_URL}/trabajadores/areas`, payload, {
      headers: this.auth.getHeaders()
    });
  }

  // --- Bitácora ---
  getBitacora(limit: number = 50, modulo?: string, page: number = 1): Observable<Bitacora[]> {
    let params: any = { limit, page };
    if (modulo) params.modulo = modulo;
    return this.http.get<Bitacora[]>(`${this.API_URL}/bitacora/`, {
      headers: this.auth.getHeaders(),
      params
    });
  }

  // --- Pagos y Anticipos ---
  getPeriodos(incluirAguinaldo: boolean = false): Observable<PeriodoSalarial[]> {
    const params: any = {};
    if (incluirAguinaldo) params.incluir_aguinaldo = 'true';
    return this.http.get<PeriodoSalarial[]>(`${this.API_URL}/pagos/periodos`, {
      headers: this.auth.getHeaders(),
      params
    });
  }

  createPeriodo(payload: any): Observable<PeriodoSalarial> {
    return this.http.post<PeriodoSalarial>(`${this.API_URL}/pagos/periodos`, payload, {
      headers: this.auth.getHeaders()
    });
  }

  getPanelGeneralPagos(periodoId?: number): Observable<PanelResumenPagos> {
    let params: any = {};
    if (periodoId) params.periodo_id = periodoId;
    return this.http.get<PanelResumenPagos>(`${this.API_URL}/pagos/panel-general`, {
      headers: this.auth.getHeaders(),
      params
    });
  }

  getResumenSalarial(trabajadorId: number, periodoId: number): Observable<ResumenSalarialTrabajador> {
    return this.http.get<ResumenSalarialTrabajador>(
      `${this.API_URL}/pagos/trabajador/${trabajadorId}/resumen-salarial`,
      {
        headers: this.auth.getHeaders(),
        params: { periodo_id: periodoId }
      }
    );
  }

  getAnticipos(periodoId?: number, trabajadorId?: number, areaId?: number): Observable<Anticipo[]> {
    let params: any = {};
    if (periodoId) params.periodo_id = periodoId;
    if (trabajadorId) params.trabajador_id = trabajadorId;
    if (areaId) params.area_id = areaId;
    return this.http.get<Anticipo[]>(`${this.API_URL}/pagos/anticipos`, {
      headers: this.auth.getHeaders(),
      params
    });
  }

  createAnticipo(payload: any): Observable<Anticipo> {
    return this.http.post<Anticipo>(`${this.API_URL}/pagos/anticipos`, payload, {
      headers: this.auth.getHeaders()
    });
  }

  anularAnticipo(id: number, motivo: string): Observable<any> {
    return this.http.patch(`${this.API_URL}/pagos/anticipos/${id}/anular`, { motivo }, {
      headers: this.auth.getHeaders()
    });
  }

  getComprobanteAnticipoDetallado(anticipoId: number): Observable<ComprobanteAnticipoDetallado> {
    return this.http.get<ComprobanteAnticipoDetallado>(`${this.API_URL}/pagos/anticipos/${anticipoId}/comprobante`, {
      headers: this.auth.getHeaders()
    });
  }

  getResumenPagosParciales(periodoId: number): Observable<ResumenTrabajadorPagosParciales[]> {
    return this.http.get<ResumenTrabajadorPagosParciales[]>(`${this.API_URL}/pagos/pagos-parciales/resumen`, {
      headers: this.auth.getHeaders(),
      params: { periodo_id: periodoId }
    });
  }

  registrarPagoParcialDirecto(payload: PagoParcialDirectoPayload): Observable<PagoLiquidacion> {
    return this.http.post<PagoLiquidacion>(`${this.API_URL}/pagos/pagos-parciales/directo`, payload, {
      headers: this.auth.getHeaders()
    });
  }

  getLiquidaciones(periodoId?: number, trabajadorId?: number, estado?: string, areaId?: number): Observable<Liquidacion[]> {
    let params: any = {};
    if (periodoId) params.periodo_id = periodoId;
    if (trabajadorId) params.trabajador_id = trabajadorId;
    if (estado) params.estado = estado;
    if (areaId) params.area_id = areaId;
    return this.http.get<Liquidacion[]>(`${this.API_URL}/pagos/liquidaciones`, {
      headers: this.auth.getHeaders(),
      params
    });
  }

  createLiquidacion(payload: any): Observable<Liquidacion> {
    return this.http.post<Liquidacion>(`${this.API_URL}/pagos/liquidaciones`, payload, {
      headers: this.auth.getHeaders()
    });
  }

  createPagoLiquidacion(payload: any): Observable<PagoLiquidacion> {
    return this.http.post<PagoLiquidacion>(`${this.API_URL}/pagos/liquidaciones/pagos`, payload, {
      headers: this.auth.getHeaders()
    });
  }

  anularLiquidacion(id: number, motivo: string): Observable<any> {
    return this.http.patch(`${this.API_URL}/pagos/liquidaciones/${id}/anular`, { motivo }, {
      headers: this.auth.getHeaders()
    });
  }

  getHistorialTrabajador(trabajadorId: number): Observable<HistorialTrabajadorResponse> {
    return this.http.get<HistorialTrabajadorResponse>(`${this.API_URL}/pagos/historial/${trabajadorId}`, {
      headers: this.auth.getHeaders()
    });
  }

  // ==========================================
  // INVENTARIO: ALMACÉN
  // ==========================================

  getProductosAlmacen(
    busqueda?: string,
    estado_stock?: string,
    unidad_control?: string,
    page?: number,
    limit?: number
  ): Observable<ProductoAlmacen[]> {
    let params: any = {};
    if (busqueda) params.busqueda = busqueda;
    if (estado_stock && estado_stock !== 'TODOS') params.estado_stock = estado_stock;
    if (unidad_control) params.unidad_control = unidad_control;
    if (page) params.page = page;
    if (limit) params.limit = limit;
    return this.http.get<ProductoAlmacen[]>(`${this.API_URL}/inventario/almacen/productos`, {
      headers: this.auth.getHeaders(),
      params
    });
  }

  buscarProductosAlmacen(q: string): Observable<any[]> {
    return this.http.get<any[]>(`${this.API_URL}/inventario/almacen/productos/buscar`, {
      headers: this.auth.getHeaders(),
      params: { q }
    });
  }

  getProductoDetalle(id: number): Observable<ProductoAlmacenDetalle> {
    return this.http.get<ProductoAlmacenDetalle>(`${this.API_URL}/inventario/almacen/productos/${id}`, {
      headers: this.auth.getHeaders()
    });
  }

  crearProductoConPrimeraCompra(payload: any): Observable<ProductoAlmacen> {
    return this.http.post<ProductoAlmacen>(`${this.API_URL}/inventario/almacen/productos`, payload, {
      headers: this.auth.getHeaders()
    });
  }

  registrarCompraPosterior(payload: any): Observable<CompraAlmacen> {
    return this.http.post<CompraAlmacen>(`${this.API_URL}/inventario/almacen/compras`, payload, {
      headers: this.auth.getHeaders()
    });
  }

  registrarSalidaAlmacen(payload: any): Observable<MovimientoAlmacen> {
    return this.http.post<MovimientoAlmacen>(`${this.API_URL}/inventario/almacen/salidas`, payload, {
      headers: this.auth.getHeaders()
    });
  }

  registrarAjusteStock(payload: any): Observable<MovimientoAlmacen> {
    return this.http.post<MovimientoAlmacen>(`${this.API_URL}/inventario/almacen/ajustes`, payload, {
      headers: this.auth.getHeaders()
    });
  }

  anularMovimientoAlmacen(id: number, motivo: string): Observable<any> {
    return this.http.patch(`${this.API_URL}/inventario/almacen/movimientos/${id}/anular`, { motivo }, {
      headers: this.auth.getHeaders()
    });
  }

  getMovimientosAlmacen(paramsObj?: any): Observable<MovimientoAlmacen[]> {
    let params: any = {};
    if (paramsObj) {
      if (paramsObj.almacen_id) params.almacen_id = paramsObj.almacen_id;
      if (paramsObj.tipo_movimiento) params.tipo_movimiento = paramsObj.tipo_movimiento;
      if (paramsObj.trabajador_id) params.trabajador_id = paramsObj.trabajador_id;
      if (paramsObj.area_id) params.area_id = paramsObj.area_id;
      if (paramsObj.fecha_inicio) params.fecha_inicio = paramsObj.fecha_inicio;
      if (paramsObj.fecha_fin) params.fecha_fin = paramsObj.fecha_fin;
      if (paramsObj.page) params.page = paramsObj.page;
      if (paramsObj.limit) params.limit = paramsObj.limit;
    }
    return this.http.get<MovimientoAlmacen[]>(`${this.API_URL}/inventario/almacen/movimientos`, {
      headers: this.auth.getHeaders(),
      params
    });
  }

  getReporteAlmacen(): Observable<ReporteAlmacenResumen> {
    return this.http.get<ReporteAlmacenResumen>(`${this.API_URL}/inventario/almacen/reportes/resumen`, {
      headers: this.auth.getHeaders()
    });
  }

  // ==========================================
  // INVENTARIO: GASTOS MENORES
  // ==========================================

  getGastosMenores(paramsObj?: any): Observable<GastoMenor[]> {
    let params: any = {};
    if (paramsObj) {
      if (paramsObj.busqueda) params.busqueda = paramsObj.busqueda;
      if (paramsObj.area_id) params.area_id = paramsObj.area_id;
      if (paramsObj.trabajador_id) params.trabajador_id = paramsObj.trabajador_id;
      if (paramsObj.fecha_inicio) params.fecha_inicio = paramsObj.fecha_inicio;
      if (paramsObj.fecha_fin) params.fecha_fin = paramsObj.fecha_fin;
      if (paramsObj.estado) params.estado = paramsObj.estado;
      if (paramsObj.page) params.page = paramsObj.page;
      if (paramsObj.limit) params.limit = paramsObj.limit;
    }
    return this.http.get<GastoMenor[]>(`${this.API_URL}/inventario/gastos`, {
      headers: this.auth.getHeaders(),
      params
    });
  }

  crearGastoMenor(payload: any): Observable<GastoMenor> {
    return this.http.post<GastoMenor>(`${this.API_URL}/inventario/gastos`, payload, {
      headers: this.auth.getHeaders()
    });
  }

  actualizarGastoMenor(id: number, payload: any): Observable<GastoMenor> {
    return this.http.put<GastoMenor>(`${this.API_URL}/inventario/gastos/${id}`, payload, {
      headers: this.auth.getHeaders()
    });
  }

  anularGastoMenor(id: number, motivo: string): Observable<any> {
    return this.http.patch(`${this.API_URL}/inventario/gastos/${id}/anular`, { motivo }, {
      headers: this.auth.getHeaders()
    });
  }

  getReporteGastos(fecha_inicio?: string, fecha_fin?: string): Observable<ReporteGastosResumen> {
    let params: any = {};
    if (fecha_inicio) params.fecha_inicio = fecha_inicio;
    if (fecha_fin) params.fecha_fin = fecha_fin;
    return this.http.get<ReporteGastosResumen>(`${this.API_URL}/inventario/gastos/reportes/resumen`, {
      headers: this.auth.getHeaders(),
      params
    });
  }

  // --- Contabilidad y Finanzas ---
  getContabilidadAnios(): Observable<number[]> {
    return this.http.get<number[]>(`${this.API_URL}/contabilidad/anios-disponibles`, {
      headers: this.auth.getHeaders()
    });
  }

  getContabilidadMensual(mes: number, anio: number, areaId?: number): Observable<ContabilidadReporteMensual> {
    let params: any = { mes, anio };
    if (areaId) {
      params.area_id = areaId;
    }
    return this.http.get<ContabilidadReporteMensual>(`${this.API_URL}/contabilidad/mensual`, {
      headers: this.auth.getHeaders(),
      params
    });
  }

  getContabilidadAnual(anio: number, areaId?: number): Observable<ContabilidadReporteAnual> {
    let params: any = { anio };
    if (areaId) {
      params.area_id = areaId;
    }
    return this.http.get<ContabilidadReporteAnual>(`${this.API_URL}/contabilidad/anual`, {
      headers: this.auth.getHeaders(),
      params
    });
  }

  // --- Módulo de Planilla y Salarios ---
  getPlanillaPeriodo(periodoId: number): Observable<PlanillaMensual> {
    return this.http.get<PlanillaMensual>(`${this.API_URL}/planilla/periodo/${periodoId}`, {
      headers: this.auth.getHeaders()
    });
  }

  getPlanillaAguinaldo(anio: number): Observable<any> {
    return this.http.get<any>(`${this.API_URL}/planilla/aguinaldo/${anio}`, {
      headers: this.auth.getHeaders()
    });
  }

  guardarBonoAguinaldo(payload: { anio: number; trabajador_id: number; monto: number; observaciones?: string }): Observable<any> {
    return this.http.put<any>(`${this.API_URL}/planilla/aguinaldo/bono`, payload, {
      headers: this.auth.getHeaders()
    });
  }

  actualizarDiasTrabajados(payload: ActualizarDiasTrabajadosPayload): Observable<PlanillaFila> {
    return this.http.put<PlanillaFila>(`${this.API_URL}/planilla/dias-trabajados`, payload, {
      headers: this.auth.getHeaders()
    });
  }

  limpiarFilaTrabajador(periodoId: number, trabajadorId: number): Observable<any> {
    return this.http.post<any>(
      `${this.API_URL}/planilla/periodo/${periodoId}/trabajador/${trabajadorId}/limpiar`,
      {},
      { headers: this.auth.getHeaders() }
    );
  }

  cerrarPlanilla(periodoId: number, payload: CerrarPlanillaPayload): Observable<any> {
    return this.http.post<any>(`${this.API_URL}/planilla/cerrar/${periodoId}`, payload, {
      headers: this.auth.getHeaders()
    });
  }

  getCierrePlanilla(periodoId: number): Observable<PlanillaCierre | null> {
    return this.http.get<PlanillaCierre | null>(`${this.API_URL}/planilla/cierre/${periodoId}`, {
      headers: this.auth.getHeaders()
    });
  }

  getDescuentos(periodoId: number, trabajadorId?: number): Observable<Descuento[]> {
    let params: any = { periodo_id: periodoId };
    if (trabajadorId) {
      params.trabajador_id = trabajadorId;
    }
    return this.http.get<Descuento[]>(`${this.API_URL}/planilla/descuentos`, {
      headers: this.auth.getHeaders(),
      params
    });
  }

  crearDescuento(payload: DescuentoCreatePayload): Observable<Descuento> {
    return this.http.post<Descuento>(`${this.API_URL}/planilla/descuentos`, payload, {
      headers: this.auth.getHeaders()
    });
  }

  anularDescuento(descuentoId: number, motivo: string): Observable<Descuento> {
    return this.http.post<Descuento>(
      `${this.API_URL}/planilla/descuentos/${descuentoId}/anular`,
      { motivo },
      { headers: this.auth.getHeaders() }
    );
  }

  getAnticiposRider(periodoId: number, trabajadorId?: number): Observable<AnticipoRider[]> {
    let params: any = { periodo_id: periodoId };
    if (trabajadorId) {
      params.trabajador_id = trabajadorId;
    }
    return this.http.get<AnticipoRider[]>(`${this.API_URL}/planilla/anticipos-rider`, {
      headers: this.auth.getHeaders(),
      params
    });
  }

  crearAnticipoRider(payload: AnticipoRiderCreatePayload): Observable<AnticipoRider> {
    return this.http.post<AnticipoRider>(`${this.API_URL}/planilla/anticipos-rider`, payload, {
      headers: this.auth.getHeaders()
    });
  }

  anularAnticipoRider(anticipoRiderId: number, motivo: string): Observable<AnticipoRider> {
    return this.http.post<AnticipoRider>(
      `${this.API_URL}/planilla/anticipos-rider/${anticipoRiderId}/anular`,
      { motivo },
      { headers: this.auth.getHeaders() }
    );
  }

  // ==========================================
  // GANADERÍA - MÓDULO INTEGRAL (SPEC-001)
  // ==========================================

  getGanaderiaKPIs(): Observable<GanaderiaKPIs> {
    return this.http.get<GanaderiaKPIs>(`${this.API_URL}/ganaderia/kpis`, {
      headers: this.auth.getHeaders()
    });
  }

  getAnimales(params?: {
    procedencia?: string;
    estado?: string;
    sexo?: string;
    categoria?: string;
    search?: string;
    skip?: number;
    limit?: number;
  }): Observable<Animal[]> {
    let httpParams: any = {};
    if (params) {
      if (params.procedencia) httpParams.procedencia = params.procedencia;
      if (params.estado) httpParams.estado = params.estado;
      if (params.sexo) httpParams.sexo = params.sexo;
      if (params.categoria) httpParams.categoria = params.categoria;
      if (params.search) httpParams.search = params.search;
      if (params.skip !== undefined) httpParams.skip = params.skip;
      if (params.limit !== undefined) httpParams.limit = params.limit;
    }
    return this.http.get<Animal[]>(`${this.API_URL}/ganaderia/animales`, {
      headers: this.auth.getHeaders(),
      params: httpParams
    });
  }

  getAnimalPerfil(animalId: number): Observable<AnimalPerfil> {
    return this.http.get<AnimalPerfil>(`${this.API_URL}/ganaderia/animales/${animalId}`, {
      headers: this.auth.getHeaders()
    });
  }

  crearAnimal(payload: AnimalCreatePayload): Observable<Animal> {
    return this.http.post<Animal>(`${this.API_URL}/ganaderia/animales`, payload, {
      headers: this.auth.getHeaders()
    });
  }

  actualizarAnimal(animalId: number, payload: AnimalUpdatePayload): Observable<Animal> {
    return this.http.put<Animal>(`${this.API_URL}/ganaderia/animales/${animalId}`, payload, {
      headers: this.auth.getHeaders()
    });
  }

  registrarPesaje(animalId: number, payload: PesajeCreatePayload): Observable<PesajeGanado> {
    return this.http.post<PesajeGanado>(`${this.API_URL}/ganaderia/animales/${animalId}/pesajes`, payload, {
      headers: this.auth.getHeaders()
    });
  }

  eliminarPesaje(pesajeId: number): Observable<any> {
    return this.http.delete<any>(`${this.API_URL}/ganaderia/pesajes/${pesajeId}`, {
      headers: this.auth.getHeaders()
    });
  }

  getNacimientos(skip: number = 0, limit: number = 50): Observable<NacimientoGanado[]> {
    return this.http.get<NacimientoGanado[]>(`${this.API_URL}/ganaderia/nacimientos`, {
      headers: this.auth.getHeaders(),
      params: { skip, limit }
    });
  }

  crearNacimiento(payload: NacimientoCreatePayload): Observable<NacimientoGanado> {
    return this.http.post<NacimientoGanado>(`${this.API_URL}/ganaderia/nacimientos`, payload, {
      headers: this.auth.getHeaders()
    });
  }

  getComprasGanado(skip: number = 0, limit: number = 50): Observable<CompraGanado[]> {
    return this.http.get<CompraGanado[]>(`${this.API_URL}/ganaderia/compras`, {
      headers: this.auth.getHeaders(),
      params: { skip, limit }
    });
  }

  crearCompraGanado(payload: CompraGanadoCreatePayload): Observable<CompraGanado> {
    return this.http.post<CompraGanado>(`${this.API_URL}/ganaderia/compras`, payload, {
      headers: this.auth.getHeaders()
    });
  }

  getVentasGanado(skip: number = 0, limit: number = 50): Observable<VentaGanado[]> {
    return this.http.get<VentaGanado[]>(`${this.API_URL}/ganaderia/ventas`, {
      headers: this.auth.getHeaders(),
      params: { skip, limit }
    });
  }

  crearVentaGanado(payload: VentaGanadoCreatePayload): Observable<VentaGanado> {
    return this.http.post<VentaGanado>(`${this.API_URL}/ganaderia/ventas`, payload, {
      headers: this.auth.getHeaders()
    });
  }

  anularVentaGanado(ventaId: number, motivo: string): Observable<any> {
    return this.http.post<any>(`${this.API_URL}/ganaderia/ventas/${ventaId}/anular`, { motivo }, {
      headers: this.auth.getHeaders()
    });
  }

  getBajasGanado(skip: number = 0, limit: number = 50): Observable<BajaGanado[]> {
    return this.http.get<BajaGanado[]>(`${this.API_URL}/ganaderia/bajas`, {
      headers: this.auth.getHeaders(),
      params: { skip, limit }
    });
  }

  crearBajaGanado(payload: BajaGanadoCreatePayload): Observable<BajaGanado> {
    return this.http.post<BajaGanado>(`${this.API_URL}/ganaderia/bajas`, payload, {
      headers: this.auth.getHeaders()
    });
  }

  anularBajaGanado(bajaId: number, motivo: string): Observable<any> {
    return this.http.post<any>(`${this.API_URL}/ganaderia/bajas/${bajaId}/anular`, { motivo }, {
      headers: this.auth.getHeaders()
    });
  }

  // --- Potreros y Movimientos (SPEC-002) ---
  getPotreros(): Observable<Potrero[]> {
    return this.http.get<Potrero[]>(`${this.API_URL}/ganaderia/potreros`, {
      headers: this.auth.getHeaders()
    });
  }

  getPotrero(id: number): Observable<Potrero> {
    return this.http.get<Potrero>(`${this.API_URL}/ganaderia/potreros/${id}`, {
      headers: this.auth.getHeaders()
    });
  }

  crearPotrero(payload: any): Observable<Potrero> {
    return this.http.post<Potrero>(`${this.API_URL}/ganaderia/potreros`, payload, {
      headers: this.auth.getHeaders()
    });
  }

  actualizarPotrero(id: number, payload: any): Observable<Potrero> {
    return this.http.put<Potrero>(`${this.API_URL}/ganaderia/potreros/${id}`, payload, {
      headers: this.auth.getHeaders()
    });
  }

  desactivarPotrero(id: number): Observable<Potrero> {
    return this.http.patch<Potrero>(`${this.API_URL}/ganaderia/potreros/${id}/desactivar`, {}, {
      headers: this.auth.getHeaders()
    });
  }

  getMapaDistribucion(): Observable<MapaDistribucion> {
    return this.http.get<MapaDistribucion>(`${this.API_URL}/ganaderia/mapa-distribucion`, {
      headers: this.auth.getHeaders()
    });
  }

  crearMovimientoGanado(payload: MovimientoGanadoCreatePayload): Observable<MovimientoGanado> {
    return this.http.post<MovimientoGanado>(`${this.API_URL}/ganaderia/movimientos`, payload, {
      headers: this.auth.getHeaders()
    });
  }

  getMovimientosGanado(potreroId?: number, skip: number = 0, limit: number = 50): Observable<MovimientoGanado[]> {
    let params: any = { skip, limit };
    if (potreroId) {
      params.potrero_id = potreroId;
    }
    return this.http.get<MovimientoGanado[]>(`${this.API_URL}/ganaderia/movimientos`, {
      headers: this.auth.getHeaders(),
      params
    });
  }

  getMovimientoGanado(id: number): Observable<MovimientoGanado> {
    return this.http.get<MovimientoGanado>(`${this.API_URL}/ganaderia/movimientos/${id}`, {
      headers: this.auth.getHeaders()
    });
  }

  anularMovimientoGanado(id: number, motivo: string): Observable<MovimientoGanado> {
    return this.http.post<MovimientoGanado>(`${this.API_URL}/ganaderia/movimientos/${id}/anular`, { motivo }, {
      headers: this.auth.getHeaders()
    });
  }

  getHistorialMovimientosAnimal(animalId: number): Observable<any[]> {
    return this.http.get<any[]>(`${this.API_URL}/ganaderia/animales/${animalId}/historial-movimientos`, {
      headers: this.auth.getHeaders()
    });
  }

  // =========================================================================
  // SANIDAD, TRATAMIENTOS Y VACUNACIÓN (SPEC-003)
  // =========================================================================

  getSanidadKPIs(): Observable<SanidadKPIs> {
    return this.http.get<SanidadKPIs>(`${this.API_URL}/sanidad/kpis`, {
      headers: this.auth.getHeaders()
    });
  }

  getAlertasRetiro(): Observable<AlertaRetiro[]> {
    return this.http.get<AlertaRetiro[]>(`${this.API_URL}/sanidad/alertas-retiro`, {
      headers: this.auth.getHeaders()
    });
  }

  getVacunas(soloActivas: boolean = false): Observable<SanidadVacuna[]> {
    return this.http.get<SanidadVacuna[]>(`${this.API_URL}/sanidad/vacunas`, {
      headers: this.auth.getHeaders(),
      params: { solo_activas: soloActivas }
    });
  }

  crearVacuna(payload: Partial<SanidadVacuna>): Observable<SanidadVacuna> {
    return this.http.post<SanidadVacuna>(`${this.API_URL}/sanidad/vacunas`, payload, {
      headers: this.auth.getHeaders()
    });
  }

  actualizarVacuna(id: number, payload: Partial<SanidadVacuna>): Observable<SanidadVacuna> {
    return this.http.put<SanidadVacuna>(`${this.API_URL}/sanidad/vacunas/${id}`, payload, {
      headers: this.auth.getHeaders()
    });
  }

  alternarEstadoVacuna(id: number): Observable<SanidadVacuna> {
    return this.http.patch<SanidadVacuna>(`${this.API_URL}/sanidad/vacunas/${id}/estado`, {}, {
      headers: this.auth.getHeaders()
    });
  }

  getMedicamentos(soloActivos: boolean = false): Observable<SanidadMedicamento[]> {
    return this.http.get<SanidadMedicamento[]>(`${this.API_URL}/sanidad/medicamentos`, {
      headers: this.auth.getHeaders(),
      params: { solo_activos: soloActivos }
    });
  }

  crearMedicamento(payload: Partial<SanidadMedicamento>): Observable<SanidadMedicamento> {
    return this.http.post<SanidadMedicamento>(`${this.API_URL}/sanidad/medicamentos`, payload, {
      headers: this.auth.getHeaders()
    });
  }

  actualizarMedicamento(id: number, payload: Partial<SanidadMedicamento>): Observable<SanidadMedicamento> {
    return this.http.put<SanidadMedicamento>(`${this.API_URL}/sanidad/medicamentos/${id}`, payload, {
      headers: this.auth.getHeaders()
    });
  }

  alternarEstadoMedicamento(id: number): Observable<SanidadMedicamento> {
    return this.http.patch<SanidadMedicamento>(`${this.API_URL}/sanidad/medicamentos/${id}/estado`, {}, {
      headers: this.auth.getHeaders()
    });
  }

  getOperacionesSanitarias(params?: any): Observable<SanidadOperacion[]> {
    return this.http.get<SanidadOperacion[]>(`${this.API_URL}/sanidad/operaciones`, {
      headers: this.auth.getHeaders(),
      params
    });
  }

  getOperacionSanitaria(id: number): Observable<SanidadOperacion> {
    return this.http.get<SanidadOperacion>(`${this.API_URL}/sanidad/operaciones/${id}`, {
      headers: this.auth.getHeaders()
    });
  }

  crearOperacionSanitaria(payload: SanidadOperacionCreatePayload): Observable<SanidadOperacion> {
    return this.http.post<SanidadOperacion>(`${this.API_URL}/sanidad/operaciones`, payload, {
      headers: this.auth.getHeaders()
    });
  }

  anularOperacionSanitaria(id: number, motivo_anulacion: string): Observable<SanidadOperacion> {
    return this.http.patch<SanidadOperacion>(`${this.API_URL}/sanidad/operaciones/${id}/anular`, { motivo_anulacion }, {
      headers: this.auth.getHeaders()
    });
  }

  registrarSeguimientoClinico(detalleId: number, payload: any): Observable<SanidadSeguimiento> {
    return this.http.post<SanidadSeguimiento>(`${this.API_URL}/sanidad/detalles/${detalleId}/seguimiento`, payload, {
      headers: this.auth.getHeaders()
    });
  }

  getHistorialSanitarioAnimal(animalId: number): Observable<HistorialSanitarioAnimal> {
    return this.http.get<HistorialSanitarioAnimal>(`${this.API_URL}/sanidad/animales/${animalId}/historial`, {
      headers: this.auth.getHeaders()
    });
  }

  // ==========================================
  // GESTIÓN AGRÍCOLA (SPEC-004)
  // ==========================================

  getAgriculturaKPIs(): Observable<AgriculturaKPIs> {
    return this.http.get<AgriculturaKPIs>(`${this.API_URL}/agricultura/kpis`, {
      headers: this.auth.getHeaders()
    });
  }

  getAreasAgricolas(): Observable<AreaAgricola[]> {
    return this.http.get<AreaAgricola[]>(`${this.API_URL}/agricultura/areas`, {
      headers: this.auth.getHeaders()
    });
  }

  getAreaAgricolaById(id: number): Observable<AreaAgricola> {
    return this.http.get<AreaAgricola>(`${this.API_URL}/agricultura/areas/${id}`, {
      headers: this.auth.getHeaders()
    });
  }

  createAreaAgricola(payload: AreaAgricolaCreatePayload): Observable<AreaAgricola> {
    return this.http.post<AreaAgricola>(`${this.API_URL}/agricultura/areas`, payload, {
      headers: this.auth.getHeaders()
    });
  }

  updateAreaAgricola(id: number, payload: Partial<AreaAgricolaCreatePayload>): Observable<AreaAgricola> {
    return this.http.put<AreaAgricola>(`${this.API_URL}/agricultura/areas/${id}`, payload, {
      headers: this.auth.getHeaders()
    });
  }

  deleteAreaAgricola(id: number): Observable<any> {
    return this.http.delete<any>(`${this.API_URL}/agricultura/areas/${id}`, {
      headers: this.auth.getHeaders()
    });
  }

  getHistorialAreaAgricola(areaId: number): Observable<CicloAgricola[]> {
    return this.http.get<CicloAgricola[]>(`${this.API_URL}/agricultura/areas/${areaId}/historial`, {
      headers: this.auth.getHeaders()
    });
  }

  iniciarCicloAgricola(areaId: number, payload: CicloAgricolaCreatePayload): Observable<CicloAgricola> {
    return this.http.post<CicloAgricola>(`${this.API_URL}/agricultura/areas/${areaId}/ciclos`, payload, {
      headers: this.auth.getHeaders()
    });
  }

  getCicloAgricolaById(cicloId: number): Observable<CicloAgricola> {
    return this.http.get<CicloAgricola>(`${this.API_URL}/agricultura/ciclos/${cicloId}`, {
      headers: this.auth.getHeaders()
    });
  }

  cambiarFaseCicloAgricola(cicloId: number, fase: string): Observable<CicloAgricola> {
    return this.http.put<CicloAgricola>(`${this.API_URL}/agricultura/ciclos/${cicloId}/fase`, { fase }, {
      headers: this.auth.getHeaders()
    });
  }

  crearActividadPreparacion(cicloId: number, payload: any): Observable<ActividadPreparacion> {
    return this.http.post<ActividadPreparacion>(`${this.API_URL}/agricultura/ciclos/${cicloId}/preparacion`, payload, {
      headers: this.auth.getHeaders()
    });
  }

  actualizarActividadPreparacion(cicloId: number, actId: number, payload: any): Observable<ActividadPreparacion> {
    return this.http.put<ActividadPreparacion>(`${this.API_URL}/agricultura/ciclos/${cicloId}/preparacion/${actId}`, payload, {
      headers: this.auth.getHeaders()
    });
  }

  actualizarSiembra(cicloId: number, payload: SiembraUpdatePayload): Observable<CicloAgricola> {
    return this.http.put<CicloAgricola>(`${this.API_URL}/agricultura/ciclos/${cicloId}/siembra`, payload, {
      headers: this.auth.getHeaders()
    });
  }

  crearActividadManejo(cicloId: number, payload: ActividadManejoCreatePayload): Observable<ActividadManejo> {
    return this.http.post<ActividadManejo>(`${this.API_URL}/agricultura/ciclos/${cicloId}/manejo`, payload, {
      headers: this.auth.getHeaders()
    });
  }

  eliminarActividadManejo(cicloId: number, actId: number): Observable<any> {
    return this.http.delete<any>(`${this.API_URL}/agricultura/ciclos/${cicloId}/manejo/${actId}`, {
      headers: this.auth.getHeaders()
    });
  }

  registrarCosecha(cicloId: number, payload: CosechaCreatePayload): Observable<CosechaRegistro> {
    return this.http.post<CosechaRegistro>(`${this.API_URL}/agricultura/ciclos/${cicloId}/cosecha`, payload, {
      headers: this.auth.getHeaders()
    });
  }

  finalizarCicloAgricola(cicloId: number): Observable<CicloAgricola> {
    return this.http.post<CicloAgricola>(`${this.API_URL}/agricultura/ciclos/${cicloId}/finalizar`, {}, {
      headers: this.auth.getHeaders()
    });
  }
}
