
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';
import { Api } from './api';

export interface DashboardResumen {
  usuarios: number;
  equipos: number;
  asignaciones_vigentes: number;
  areas: number;
}

export interface ResultadoSalud {
  equipo: string;
  indice_salud: number;
  nivel: string;
  recomendacion: string;
  detalle: {
    meses_uso: number;
    vida_util_meses: number;
    penalizacion_edad: number;
    total_puntos_fallas: number;
    penalizacion_fallas: number;
    costo_reparaciones: number;
    proporcion_reparaciones: number;
    penalizacion_costo: number;
    salud_bateria: number;
    penalizacion_componentes: number;
    cantidad_incidentes_electricos: number;
    penalizacion_electrica: number;
  };
  alertas: {
    recomendar_baja_por_costo: boolean;
    alerta_vida_util: boolean;
  };
}

export interface RecomendacionEquipo {
  equipo: string;
  equipo_id: number;
  indice_salud: number;
  sobredimensionamiento: number;
  ajuste: number;
  puntaje: number;
  explicacion: string;
}

export interface OrdenMantenimiento {
  id: number;
  equipo: string;
  tecnico: number | null;
  origen: string;
  estado: EstadoOrdenMantenimiento;
  descripcion: string;
  fecha_generacion: string;
  fecha_asignacion: string | null;
  fecha_cierre: string | null;
}

export type EstadoOrdenMantenimiento =
  | 'GENERADA'
  | 'ASIGNADA'
  | 'EN_DIAGNOSTICO'
  | 'CERRADA';

export interface CrearOrden {
  equipo_id: number;
  origen: string;
  descripcion?: string;
}

export interface DictamenOrden {
  id: number;
  orden_id: number;
  decision_sistema: string;
  decision_tecnico: string;
  observacion: string;
  fecha_emision: string;
  version: number;
}

export type DecisionDictamen =
  | 'REPARAR'
  | 'REASIGNAR'
  | 'SOLICITAR_BAJA';

export interface RevisionDictamen {
  version: number;
  decision_sistema: DecisionDictamen;
  decision_tecnico: DecisionDictamen;
  observacion: string;
  fecha_emision: string;
  usuario: number | null;
}

export interface DatosDictamen {
  decision_tecnico: DecisionDictamen;
  observacion: string;
}

export interface DictamenOrdenCompleto extends DictamenOrden {
  decision_sistema: DecisionDictamen;
  decision_tecnico: DecisionDictamen;
  versiones_anteriores: RevisionDictamen[];
}

export interface DictamenHistorial extends DictamenOrdenCompleto {
  orden: {
    id: number;
    equipo: string;
    estado: EstadoOrdenMantenimiento;
  };
}

export type EstadoSolicitudVinculada =
  | 'PENDIENTE'
  | 'APROBADA'
  | 'RECHAZADA';

export interface SolicitudVinculadaDictamen {
  id: number;
  orden_id: number | null;
  estado: EstadoSolicitudVinculada;
}

export type EstadoSolicitudCambioEquipo =
  | 'PENDIENTE'
  | 'APROBADA'
  | 'RECHAZADA';

export interface SolicitudCambioEquipo {
  id: number;
  orden_id: number | null;
  solicitante_id: number;
  equipo_actual_id: number;
  area_destino_id: number | null;
  perfil_destino_id: number;
  equipo_seleccionado_id: number | null;
  motivo: string;
  estado: EstadoSolicitudCambioEquipo;
  observacion_admin: string;
  fecha_solicitud: string;
  fecha_resolucion: string | null;
}

export interface CrearSolicitudCambioEquipo {
  orden_id: number | null;
  solicitante_id: number;
  equipo_actual_id: number;
  area_destino_id: number | null;
  perfil_destino_id: number;
  equipo_seleccionado_id: number | null;
  motivo: string;
}

export interface ResolverSolicitudCambioEquipo {
  estado: Exclude<EstadoSolicitudCambioEquipo, 'PENDIENTE'>;
  observacion_admin: string;
}

export type EstadoSolicitudBaja =
  | 'PENDIENTE'
  | 'APROBADA'
  | 'RECHAZADA';

export interface SolicitudBaja {
  id: number;
  orden_id: number;
  estado: EstadoSolicitudBaja;
  motivo: string;
  observacion_admin: string;
  fecha_solicitud: string;
  fecha_resolucion: string | null;
  metodo_borrado: string;
  fecha_borrado: string | null;
  responsable_borrado_id: number | null;
}

export interface CrearSolicitudBaja {
  orden_id: number;
  motivo: string;
}

export interface ResolverSolicitudBaja {
  estado: Exclude<EstadoSolicitudBaja, 'PENDIENTE'>;
  observacion_admin: string;
  metodo_borrado?: string;
  fecha_borrado?: string;
  responsable_borrado_id?: number;
}

export interface ResultadoResolucionSolicitudBaja {
  mensaje: string;
  solicitud_id: number;
  estado_solicitud: EstadoSolicitudBaja;
  estado_orden: EstadoOrdenMantenimiento;
  estado_equipo: string;
}

export interface ResultadoFinalizacionReparacion {
  mensaje: string;
  orden_id: number;
  estado_orden: EstadoOrdenMantenimiento;
  estado_equipo: string;
  ultima_fecha_mantenimiento: string;
  proxima_fecha_mantenimiento: string;
}

export interface Falla {
  id: number;
  orden_id: number;
  severidad: string;
  descripcion: string;
  fecha_falla: string;
}

export interface CrearFalla {
  orden_id: number;
  severidad: string;
  descripcion: string;
  fecha_falla: string;
}

export interface Repuesto {
  id: number;
  nombre: string;
  descripcion: string;
  activo: boolean;
}

export interface CrearRepuesto {
  nombre: string;
  descripcion: string;
}

export interface RepuestoOrden {
  id: number;
  orden_id: number;
  repuesto_id: number;
  cantidad: number;
  costo_unitario: string;
  subtotal: string;
}

export interface CrearUsoRepuesto {
  orden_id: number;
  repuesto_id: number;
  cantidad: number;
  costo_unitario: number;
}

export interface IncidenteElectrico {
  id: number;
  equipo_id: number;
  descripcion: string;
  fecha_incidente: string;
}

export interface CrearIncidenteElectrico {
  equipo_id: number;
  descripcion: string;
  fecha_incidente: string;
}

@Injectable({
  providedIn: 'root'
})
export class Core {

  private api = inject(Api);

  // Consultar índice de salud de un equipo
  obtenerSalud(equipoId: number): Observable<ResultadoSalud> {
    return this.api.getById<ResultadoSalud>(
      'core/salud',
      equipoId
    );
  }

  // Obtener recomendaciones según el perfil
  obtenerRecomendaciones(
    perfilId: number,
    equipoActualId?: number
  ): Observable<RecomendacionEquipo[]> {

    const params: Record<string, string> = {
      perfil: String(perfilId)
    };

    if (equipoActualId) {
      params['equipo_actual'] = String(equipoActualId);
    }

    return this.api.getFiltered<RecomendacionEquipo[]>(
      'core/recomendaciones',
      params
    );
  }

  // Consultar órdenes de mantenimiento
  obtenerOrdenes(): Observable<OrdenMantenimiento[]> {
    return this.api.getAll<OrdenMantenimiento[]>(
      'core/ordenes'
    );
  }

  obtenerResumenDashboard(): Observable<DashboardResumen> {
    return this.api.getAll<DashboardResumen>(
      'core/dashboard/resumen'
    );
  }

  // Generar una orden de mantenimiento
  crearOrden(
    datos: CrearOrden
  ): Observable<OrdenMantenimiento> {
    return this.api.create<OrdenMantenimiento>(
      'core/ordenes',
      datos
    );
  }

  obtenerDictamen(ordenId: number): Observable<DictamenOrdenCompleto> {
    return this.api.getAll<DictamenOrdenCompleto>(
      `core/ordenes/${ordenId}/dictamen`
    );
  }

  obtenerHistorialDictamenes(): Observable<DictamenHistorial[]> {
    return this.api.getAll<DictamenHistorial[]>('core/dictamenes');
  }

  crearDictamen(
    ordenId: number,
    datos: DatosDictamen
  ): Observable<DictamenOrdenCompleto> {
    return this.api.create<DictamenOrdenCompleto>(
      `core/ordenes/${ordenId}/dictamen`,
      datos
    );
  }

  revisarDictamen(
    ordenId: number,
    datos: DatosDictamen
  ): Observable<DictamenOrdenCompleto> {
    return this.api.patch<DictamenOrdenCompleto>(
      `core/ordenes/${ordenId}/dictamen`,
      datos
    );
  }

  obtenerSolicitudesBajaParaDictamen(): Observable<SolicitudVinculadaDictamen[]> {
    return this.api.getAll<SolicitudVinculadaDictamen[]>(
      'core/solicitudes-baja'
    );
  }

  obtenerSolicitudesCambioParaDictamen(): Observable<SolicitudVinculadaDictamen[]> {
    return this.api.getAll<SolicitudVinculadaDictamen[]>(
      'core/solicitudes-cambio-equipo'
    );
  }

  obtenerSolicitudesBaja(): Observable<SolicitudBaja[]> {
    return this.api.getAll<SolicitudBaja[]>('core/solicitudes-baja');
  }

  crearSolicitudBaja(datos: CrearSolicitudBaja): Observable<SolicitudBaja> {
    return this.api.create<SolicitudBaja>('core/solicitudes-baja', datos);
  }

  resolverSolicitudBaja(
    solicitudId: number,
    datos: ResolverSolicitudBaja
  ): Observable<ResultadoResolucionSolicitudBaja> {
    return this.api.create<ResultadoResolucionSolicitudBaja>(
      `core/solicitudes-baja/${solicitudId}/resolver`,
      datos
    );
  }

  obtenerSolicitudesCambioEquipo(): Observable<SolicitudCambioEquipo[]> {
    return this.api.getAll<SolicitudCambioEquipo[]>(
      'core/solicitudes-cambio-equipo'
    );
  }

  crearSolicitudCambioEquipo(
    datos: CrearSolicitudCambioEquipo
  ): Observable<SolicitudCambioEquipo> {
    return this.api.create<SolicitudCambioEquipo>(
      'core/solicitudes-cambio-equipo',
      datos
    );
  }

  resolverSolicitudCambioEquipo(
    solicitudId: number,
    datos: ResolverSolicitudCambioEquipo
  ): Observable<SolicitudCambioEquipo> {
    return this.api.create<SolicitudCambioEquipo>(
      `core/solicitudes-cambio-equipo/${solicitudId}/resolver`,
      datos
    );
  }

  asignarTecnico(
    ordenId: number,
    tecnicoId: number
  ): Observable<OrdenMantenimiento> {
    return this.api.create<OrdenMantenimiento>(
      `core/ordenes/${ordenId}/asignar-tecnico`,
      { tecnico_id: tecnicoId }
    );
  }

  iniciarDiagnostico(
    ordenId: number
  ): Observable<OrdenMantenimiento> {
    return this.api.create<OrdenMantenimiento>(
      `core/ordenes/${ordenId}/iniciar-diagnostico`,
      {}
    );
  }

  finalizarReparacion(
    ordenId: number
  ): Observable<ResultadoFinalizacionReparacion> {
    return this.api.create<ResultadoFinalizacionReparacion>(
      `core/ordenes/${ordenId}/finalizar-reparacion`,
      {}
    );
  }

  // Consultar todas las fallas registradas
  obtenerFallas(): Observable<Falla[]> {
    return this.api.getAll<Falla[]>(
      'core/fallas'
    );
  }

  // Registrar una nueva falla
  crearFalla(datos: CrearFalla): Observable<Falla> {
    return this.api.create<Falla>(
      'core/fallas',
      datos
    );
  }

  obtenerRepuestos(): Observable<Repuesto[]> {
    return this.api.getAll<Repuesto[]>('core/repuestos');
  }

  crearRepuesto(datos: CrearRepuesto): Observable<Repuesto> {
    return this.api.create<Repuesto>('core/repuestos', datos);
  }

  actualizarRepuesto(
    repuestoId: number,
    datos: CrearRepuesto
  ): Observable<Repuesto> {
    return this.api.partialUpdate<Repuesto>(
      'core/repuestos',
      repuestoId,
      datos
    );
  }

  desactivarRepuesto(repuestoId: number): Observable<void> {
    return this.api.delete('core/repuestos', repuestoId);
  }

  obtenerUsosRepuestos(): Observable<RepuestoOrden[]> {
    return this.api.getAll<RepuestoOrden[]>('core/repuestos-orden');
  }

  crearUsoRepuesto(datos: CrearUsoRepuesto): Observable<RepuestoOrden> {
    return this.api.create<RepuestoOrden>('core/repuestos-orden', datos);
  }

  obtenerIncidentesElectricos(): Observable<IncidenteElectrico[]> {
    return this.api.getAll<IncidenteElectrico[]>('core/incidentes-electricos');
  }

  crearIncidenteElectrico(
    datos: CrearIncidenteElectrico
  ): Observable<IncidenteElectrico> {
    return this.api.create<IncidenteElectrico>(
      'core/incidentes-electricos',
      datos
    );
  }
}
