
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';
import { Api } from './api';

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
  estado: string;
  descripcion: string;
  fecha_generacion: string;
  fecha_asignacion: string | null;
  fecha_cierre: string | null;
}

export interface CrearOrden {
  equipo_id: number;
  origen: string;
  descripcion?: string;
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

  // Generar una orden de mantenimiento
  crearOrden(
    datos: CrearOrden
  ): Observable<OrdenMantenimiento> {
    return this.api.create<OrdenMantenimiento>(
      'core/ordenes',
      datos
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
}
