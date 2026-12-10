import { CommonModule } from '@angular/common';
import { ChangeDetectorRef, Component, OnInit, inject } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { forkJoin } from 'rxjs';
import { Api } from '../../core/services/api';
import {
  Core,
  CrearSolicitudCambioEquipo,
  EstadoSolicitudCambioEquipo,
  OrdenMantenimiento,
  RecomendacionEquipo,
  ResolverSolicitudCambioEquipo,
  SolicitudCambioEquipo
} from '../../core/services/core';
import { Asignacion } from '../../models/asignacion.model';
import { Area } from '../../models/area.model';
import { Equipo } from '../../models/equipo.model';
import { PerfilPuesto } from '../../models/perfil-puesto.model';
import { Usuario } from '../../models/usuario.model';

type EstadoConsultaRecomendaciones = 'cargando' | 'disponible' | 'error';

@Component({
  selector: 'app-solicitudes-cambio-equipo',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './solicitudes-cambio-equipo.html',
  styleUrl: '../gestion-repuestos-incidentes.scss'
})
export class SolicitudesCambioEquipo implements OnInit {
  private readonly api = inject(Api);
  private readonly core = inject(Core);
  private readonly cdr = inject(ChangeDetectorRef);
  private consultaRecomendacionesActual = 0;
  private consultaRecomendacionesPendientesActual = 0;

  solicitudes: SolicitudCambioEquipo[] = [];
  usuarios: Usuario[] = [];
  equipos: Equipo[] = [];
  perfiles: PerfilPuesto[] = [];
  areas: Area[] = [];
  asignaciones: Asignacion[] = [];
  ordenes: OrdenMantenimiento[] = [];

  recomendacionesCrear: RecomendacionEquipo[] = [];
  recomendacionesPorSolicitud: Record<number, RecomendacionEquipo[]> = {};
  estadoRecomendacionesPorSolicitud: Record<number, EstadoConsultaRecomendaciones> = {};
  errorRecomendacionesPorSolicitud: Record<number, string> = {};
  decisionesResolucion: Record<number, 'APROBADA' | 'RECHAZADA'> = {};
  observacionesAdmin: Record<number, string> = {};
  solicitudesResolviendo: Record<number, boolean> = {};

  solicitanteId: number | null = null;
  equipoActualId: number | null = null;
  perfilDestinoId: number | null = null;
  ordenId: number | null = null;
  areaDestinoId: number | null = null;
  equipoSeleccionadoId: number | null = null;
  motivo = '';

  cargandoSolicitudes = false;
  cargandoCatalogos = false;
  catalogosCargados = false;
  cargandoRecomendacionesCrear = false;
  recomendacionesCrearCargadas = false;
  guardando = false;
  mensaje = '';
  tipoMensaje: 'exito' | 'error' = 'exito';

  ngOnInit(): void {
    this.cargarCatalogos();
    this.cargarSolicitudes();
  }

  cargarCatalogos(): void {
    this.cargandoCatalogos = true;
    this.catalogosCargados = false;

    forkJoin({
      usuarios: this.api.getAll<Usuario[]>('usuarios'),
      equipos: this.api.getAll<Equipo[]>('equipos'),
      perfiles: this.api.getAll<PerfilPuesto[]>('perfiles-puesto'),
      areas: this.api.getAll<Area[]>('areas'),
      asignaciones: this.api.getAll<Asignacion[]>('asignaciones'),
      ordenes: this.core.obtenerOrdenes()
    }).subscribe({
      next: (datos) => {
        this.usuarios = datos.usuarios;
        this.equipos = datos.equipos;
        this.perfiles = datos.perfiles;
        this.areas = datos.areas;
        this.asignaciones = datos.asignaciones;
        this.ordenes = datos.ordenes;
        this.cargandoCatalogos = false;
        this.catalogosCargados = true;
        this.cdr.detectChanges();
      },
      error: (error) => {
        this.cargandoCatalogos = false;
        this.catalogosCargados = false;
        this.mostrarError(error, 'No se pudieron cargar los datos para la solicitud.');
        this.cdr.detectChanges();
      }
    });
  }

  cargarSolicitudes(): void {
    this.cargandoSolicitudes = true;
    this.core.obtenerSolicitudesCambioEquipo().subscribe({
      next: (solicitudes) => {
        this.solicitudes = solicitudes;
        this.cargandoSolicitudes = false;
        this.cargarRecomendacionesPendientes();
        this.cdr.detectChanges();
      },
      error: (error) => {
        this.solicitudes = [];
        this.cargandoSolicitudes = false;
        this.mostrarError(error, 'No se pudieron cargar las solicitudes de cambio.');
        this.cdr.detectChanges();
      }
    });
  }

  cambiarSolicitante(): void {
    this.equipoActualId = null;
    this.ordenId = null;
    this.equipoSeleccionadoId = null;
    this.cargarRecomendacionesCrear();
  }

  cambiarEquipoActual(): void {
    this.ordenId = null;
    this.equipoSeleccionadoId = null;
    this.cargarRecomendacionesCrear();
  }

  cambiarPerfilDestino(): void {
    this.equipoSeleccionadoId = null;
    this.cargarRecomendacionesCrear();
  }

  cambiarOrden(): void {
    const equipo = this.equipoActual;
    if (this.ordenId !== null && !this.equipoPuedeVincularOrden(equipo)) {
      this.ordenId = null;
    }
  }

  crearSolicitud(): void {
    this.limpiarMensaje();
    const equipoActual = this.equipoActual;

    if (
      !this.catalogosCargados ||
      this.solicitanteId === null ||
      this.equipoActualId === null ||
      this.perfilDestinoId === null ||
      this.equipoSeleccionadoId === null ||
      !this.motivo.trim()
    ) {
      this.mostrarMensaje(
        'Completa solicitante, equipo actual, perfil, motivo y equipo de reemplazo.',
        'error'
      );
      return;
    }

    if (!this.asignacionVigente(this.solicitanteId, this.equipoActualId)) {
      this.mostrarMensaje('El equipo actual no tiene una asignación vigente al solicitante.', 'error');
      return;
    }

    if (!equipoActual || !this.estadoEquipoValidoParaSolicitud(equipoActual)) {
      this.mostrarMensaje(
        'El equipo actual debe estar activo o en mantenimiento, según el flujo asociado.',
        'error'
      );
      return;
    }

    if (
      this.ordenId !== null &&
      !this.ordenesCompatibles.some(orden => orden.id === this.ordenId)
    ) {
      this.mostrarMensaje('Selecciona una orden en diagnóstico correspondiente al equipo actual.', 'error');
      return;
    }

    const equipoSeleccionadoId = this.equipoSeleccionadoId;
    if (!this.reemplazoSeleccionadoValido) {
      this.mostrarMensaje(
        'Selecciona un equipo de reemplazo de las recomendaciones disponibles.',
        'error'
      );
      return;
    }

    const datos: CrearSolicitudCambioEquipo = {
      solicitante_id: this.solicitanteId,
      equipo_actual_id: this.equipoActualId,
      perfil_destino_id: this.perfilDestinoId,
      motivo: this.motivo.trim(),
      orden_id: this.ordenId,
      area_destino_id: this.areaDestinoId,
      equipo_seleccionado_id: equipoSeleccionadoId
    };

    if (this.ordenId !== null) {
      this.core.obtenerDictamen(this.ordenId).subscribe({
        next: (dictamen) => {
          if (dictamen.decision_tecnico !== 'REASIGNAR') {
            this.mostrarMensaje('La orden vinculada debe tener un dictamen técnico REASIGNAR.', 'error');
            this.cdr.detectChanges();
            return;
          }
          this.validarRecomendacionYCrear(datos);
          this.cdr.detectChanges();
        },
        error: (error) => {
          this.mostrarError(error, 'No se pudo validar el dictamen de la orden vinculada.');
          this.cdr.detectChanges();
        }
      });
      return;
    }

    this.validarRecomendacionYCrear(datos);
  }

  resolverSolicitud(solicitud: SolicitudCambioEquipo): void {
    this.limpiarMensaje();
    const estado = this.decisionesResolucion[solicitud.id] || 'RECHAZADA';

    if (solicitud.estado !== 'PENDIENTE') {
      this.mostrarMensaje('Solo se pueden resolver solicitudes pendientes.', 'error');
      return;
    }

    if (estado === 'APROBADA' && !this.puedeAprobar(solicitud)) {
      this.mostrarMensaje(
        'Para aprobar, la solicitud debe tener un reemplazo válido entre las recomendaciones actuales.',
        'error'
      );
      return;
    }

    if (estado === 'APROBADA') {
      this.core.obtenerRecomendaciones(
        solicitud.perfil_destino_id,
        solicitud.equipo_actual_id
      ).subscribe({
        next: (recomendaciones) => {
          const equipoValido = recomendaciones.some(
            item => item.equipo_id === solicitud.equipo_seleccionado_id
          );
          if (!equipoValido) {
            this.mostrarMensaje(
              'El reemplazo ya no está disponible entre las recomendaciones. Actualiza la lista antes de resolver.',
              'error'
            );
            this.cargarRecomendacionesPendientes();
            this.cdr.detectChanges();
            return;
          }
          this.enviarResolucion(solicitud, estado);
          this.cdr.detectChanges();
        },
        error: (error) => {
          this.mostrarError(error, 'No se pudieron validar las recomendaciones para aprobar.');
          this.cdr.detectChanges();
        }
      });
      return;
    }

    this.enviarResolucion(solicitud, estado);
  }

  get usuariosConAsignacion(): Usuario[] {
    return this.usuarios.filter(usuario =>
      usuario.is_active &&
      this.asignaciones.some(
        asignacion => asignacion.vigente && asignacion.colaborador === usuario.id
      )
    );
  }

  get equiposDelSolicitante(): Equipo[] {
    if (this.solicitanteId === null) {
      return [];
    }

    const idsAsignados = new Set(
      this.asignaciones
        .filter(asignacion =>
          asignacion.vigente && asignacion.colaborador === this.solicitanteId
        )
        .map(asignacion => asignacion.equipo)
    );

    return this.equipos.filter(equipo => idsAsignados.has(equipo.id));
  }

  get equipoActual(): Equipo | undefined {
    return this.equipos.find(equipo => equipo.id === this.equipoActualId);
  }

  get reemplazoSeleccionadoValido(): boolean {
    return this.recomendacionesCrearCargadas &&
      this.equipoSeleccionadoId !== null &&
      this.recomendacionesCrear.some(
        recomendacion => recomendacion.equipo_id === this.equipoSeleccionadoId
      );
  }

  get ordenesCompatibles(): OrdenMantenimiento[] {
    const equipo = this.equipoActual;
    if (!equipo) {
      return [];
    }

    return this.ordenes.filter(orden =>
      orden.estado === 'EN_DIAGNOSTICO' &&
      orden.equipo.endsWith(equipo.codigo_inventario)
    );
  }

  puedeAprobar(solicitud: SolicitudCambioEquipo): boolean {
    const equipoId = solicitud.equipo_seleccionado_id;
    if (
      solicitud.estado !== 'PENDIENTE' ||
      equipoId === null ||
      this.estadoRecomendacionesPorSolicitud[solicitud.id] !== 'disponible' ||
      !this.recomendacionesPorSolicitud[solicitud.id]?.some(
        recomendacion => recomendacion.equipo_id === equipoId
      )
    ) {
      return false;
    }

    const equipo = this.equipos.find(item => item.id === equipoId);
    return !!equipo &&
      equipo.estado.toLowerCase() === 'activo' &&
      !this.asignaciones.some(
        asignacion => asignacion.equipo === equipoId && asignacion.vigente
      );
  }

  nombreSolicitante(id: number): string {
    const usuario = this.usuarios.find(item => item.id === id);
    return usuario ? `${usuario.nombre} ${usuario.apellido}` : `Usuario #${id}`;
  }

  nombreEquipo(id: number | null): string {
    if (id === null) {
      return 'Sin seleccionar';
    }
    const equipo = this.equipos.find(item => item.id === id);
    return equipo
      ? `${equipo.codigo_inventario} - ${equipo.marca} ${equipo.modelo}`
      : `Equipo #${id}`;
  }

  nombrePerfil(id: number): string {
    return this.perfiles.find(item => item.id === id)?.nombre || `Perfil #${id}`;
  }

  nombreArea(id: number | null): string {
    if (id === null) {
      return 'Sin cambio';
    }
    return this.areas.find(item => item.id === id)?.nombre || `Área #${id}`;
  }

  nombreOrden(id: number | null): string {
    if (id === null) {
      return 'Sin orden relacionada';
    }
    const orden = this.ordenes.find(item => item.id === id);
    return orden ? `Orden #${orden.id}` : `Orden #${id}`;
  }

  etiquetaEstado(estado: EstadoSolicitudCambioEquipo): string {
    const etiquetas: Record<EstadoSolicitudCambioEquipo, string> = {
      PENDIENTE: 'Pendiente',
      APROBADA: 'Aprobada',
      RECHAZADA: 'Rechazada'
    };
    return etiquetas[estado];
  }

  private validarRecomendacionYCrear(datos: CrearSolicitudCambioEquipo): void {
    if (datos.equipo_seleccionado_id === null) {
      this.guardando = false;
      this.mostrarMensaje(
        'Selecciona un equipo de reemplazo recomendado antes de crear la solicitud.',
        'error'
      );
      return;
    }

    this.guardando = true;
    this.core.obtenerRecomendaciones(
      datos.perfil_destino_id,
      datos.equipo_actual_id
    ).subscribe({
      next: (recomendaciones) => {
        if (!recomendaciones.some(
          item => item.equipo_id === datos.equipo_seleccionado_id
        )) {
          this.guardando = false;
          this.mostrarMensaje(
            'El equipo de reemplazo seleccionado ya no pertenece a las recomendaciones disponibles.',
            'error'
          );
          this.cargarRecomendacionesCrear();
          this.cdr.detectChanges();
          return;
        }
        this.enviarSolicitud(datos);
        this.cdr.detectChanges();
      },
      error: (error) => {
        this.guardando = false;
        this.mostrarError(error, 'No se pudieron validar las recomendaciones actuales.');
        this.cdr.detectChanges();
      }
    });
  }

  private enviarSolicitud(datos: CrearSolicitudCambioEquipo): void {
    this.guardando = true;
    this.core.crearSolicitudCambioEquipo(datos).subscribe({
      next: () => {
        this.guardando = false;
        this.mostrarMensaje('La solicitud de cambio se creó correctamente.', 'exito');
        this.limpiarFormulario();
        this.cargarSolicitudes();
        this.cdr.detectChanges();
      },
      error: (error) => {
        this.guardando = false;
        this.mostrarError(error, 'No se pudo crear la solicitud de cambio.');
        this.cdr.detectChanges();
      }
    });
  }

  private enviarResolucion(
    solicitud: SolicitudCambioEquipo,
    estado: 'APROBADA' | 'RECHAZADA'
  ): void {
    const datos: ResolverSolicitudCambioEquipo = {
      estado,
      observacion_admin: this.observacionesAdmin[solicitud.id]?.trim() || ''
    };
    this.solicitudesResolviendo[solicitud.id] = true;

    this.core.resolverSolicitudCambioEquipo(solicitud.id, datos).subscribe({
      next: () => {
        this.solicitudesResolviendo[solicitud.id] = false;
        if (estado === 'APROBADA') {
          this.actualizarDatosDespuesDeAprobacion();
          this.cdr.detectChanges();
          return;
        }

        this.mostrarMensaje('La solicitud se rechazó correctamente.', 'exito');
        this.cargarSolicitudes();
        this.cdr.detectChanges();
      },
      error: (error) => {
        this.solicitudesResolviendo[solicitud.id] = false;
        this.mostrarError(error, 'No se pudo resolver la solicitud.');
        this.cdr.detectChanges();
      }
    });
  }

  private cargarRecomendacionesCrear(): void {
    const consultaId = ++this.consultaRecomendacionesActual;
    this.recomendacionesCrear = [];
    this.recomendacionesCrearCargadas = false;
    this.equipoSeleccionadoId = null;

    if (this.perfilDestinoId === null || this.equipoActualId === null) {
      this.cargandoRecomendacionesCrear = false;
      return;
    }

    this.cargandoRecomendacionesCrear = true;
    this.core.obtenerRecomendaciones(
      this.perfilDestinoId,
      this.equipoActualId
    ).subscribe({
      next: (recomendaciones) => {
        if (consultaId !== this.consultaRecomendacionesActual) {
          return;
        }
        this.recomendacionesCrear = recomendaciones;
        this.recomendacionesCrearCargadas = true;
        this.cargandoRecomendacionesCrear = false;
        this.cdr.detectChanges();
      },
      error: (error) => {
        if (consultaId !== this.consultaRecomendacionesActual) {
          return;
        }
        this.cargandoRecomendacionesCrear = false;
        this.recomendacionesCrearCargadas = false;
        this.mostrarError(error, 'No se pudieron consultar las recomendaciones.');
        this.cdr.detectChanges();
      }
    });
  }

  private cargarRecomendacionesPendientes(): void {
    const consultaId = ++this.consultaRecomendacionesPendientesActual;
    this.recomendacionesPorSolicitud = {};
    this.estadoRecomendacionesPorSolicitud = {};
    this.errorRecomendacionesPorSolicitud = {};

    for (const solicitud of this.solicitudes) {
      if (solicitud.estado !== 'PENDIENTE') {
        continue;
      }

      this.estadoRecomendacionesPorSolicitud[solicitud.id] = 'cargando';
      this.core.obtenerRecomendaciones(
        solicitud.perfil_destino_id,
        solicitud.equipo_actual_id
      ).subscribe({
        next: (recomendaciones) => {
          if (consultaId !== this.consultaRecomendacionesPendientesActual) {
            return;
          }
          this.recomendacionesPorSolicitud[solicitud.id] = recomendaciones;
          this.estadoRecomendacionesPorSolicitud[solicitud.id] = 'disponible';
          this.cdr.detectChanges();
        },
        error: (error) => {
          if (consultaId !== this.consultaRecomendacionesPendientesActual) {
            return;
          }
          this.estadoRecomendacionesPorSolicitud[solicitud.id] = 'error';
          this.errorRecomendacionesPorSolicitud[solicitud.id] =
            this.extraerMensaje(error, 'No se pudieron consultar las recomendaciones.');
          this.cdr.detectChanges();
        }
      });
    }
  }

  private actualizarDatosDespuesDeAprobacion(): void {
    this.cargandoSolicitudes = true;
    this.cargandoCatalogos = true;
    this.catalogosCargados = false;
    this.consultaRecomendacionesPendientesActual += 1;

    this.solicitudes = [];
    this.usuarios = [];
    this.equipos = [];
    this.perfiles = [];
    this.areas = [];
    this.asignaciones = [];
    this.ordenes = [];
    this.recomendacionesPorSolicitud = {};
    this.estadoRecomendacionesPorSolicitud = {};
    this.errorRecomendacionesPorSolicitud = {};
    this.limpiarFormulario();

    forkJoin({
      solicitudes: this.core.obtenerSolicitudesCambioEquipo(),
      usuarios: this.api.getAll<Usuario[]>('usuarios'),
      equipos: this.api.getAll<Equipo[]>('equipos'),
      perfiles: this.api.getAll<PerfilPuesto[]>('perfiles-puesto'),
      areas: this.api.getAll<Area[]>('areas'),
      asignaciones: this.api.getAll<Asignacion[]>('asignaciones'),
      ordenes: this.core.obtenerOrdenes()
    }).subscribe({
      next: (datos) => {
        this.solicitudes = datos.solicitudes;
        this.usuarios = datos.usuarios;
        this.equipos = datos.equipos;
        this.perfiles = datos.perfiles;
        this.areas = datos.areas;
        this.asignaciones = datos.asignaciones;
        this.ordenes = datos.ordenes;
        this.cargandoSolicitudes = false;
        this.cargandoCatalogos = false;
        this.catalogosCargados = true;
        this.mostrarMensaje(
          'La solicitud se aprobó y los datos relacionados se actualizaron.',
          'exito'
        );
        this.cargarRecomendacionesPendientes();
        this.cdr.detectChanges();
      },
      error: (error) => {
        this.solicitudes = [];
        this.usuarios = [];
        this.equipos = [];
        this.perfiles = [];
        this.areas = [];
        this.asignaciones = [];
        this.ordenes = [];
        this.cargandoSolicitudes = false;
        this.cargandoCatalogos = false;
        this.catalogosCargados = false;
        this.mostrarError(
          error,
          'La solicitud se aprobó, pero no se pudieron actualizar todos los datos relacionados.'
        );
        this.cdr.detectChanges();
      }
    });
  }

  private limpiarFormulario(): void {
    this.solicitanteId = null;
    this.equipoActualId = null;
    this.perfilDestinoId = null;
    this.ordenId = null;
    this.areaDestinoId = null;
    this.equipoSeleccionadoId = null;
    this.motivo = '';
    this.recomendacionesCrear = [];
    this.recomendacionesCrearCargadas = false;
  }

  private asignacionVigente(solicitanteId: number, equipoId: number): boolean {
    return this.asignaciones.some(asignacion =>
      asignacion.colaborador === solicitanteId &&
      asignacion.equipo === equipoId &&
      asignacion.vigente
    );
  }

  equipoPuedeVincularOrden(equipo: Equipo | undefined): boolean {
    return !!equipo &&
      equipo.estado.toLowerCase() === 'en mantenimiento';
  }

  private estadoEquipoValidoParaSolicitud(equipo: Equipo): boolean {
    return this.ordenId === null
      ? equipo.estado.toLowerCase() === 'activo'
      : this.equipoPuedeVincularOrden(equipo);
  }

  private mostrarError(error: any, fallback: string): void {
    this.mostrarMensaje(this.extraerMensaje(error, fallback), 'error');
  }

  private extraerMensaje(error: any, fallback: string): string {
    const payload = error?.error;
    if (typeof payload === 'string') {
      return payload;
    }

    const firstValue = payload && typeof payload === 'object'
      ? Object.values(payload)[0]
      : null;
    const message = payload?.error || payload?.detail
      || (Array.isArray(firstValue) ? firstValue[0] : firstValue);
    return typeof message === 'string' ? message : fallback;
  }

  private mostrarMensaje(mensaje: string, tipo: 'exito' | 'error'): void {
    this.mensaje = mensaje;
    this.tipoMensaje = tipo;
  }

  private limpiarMensaje(): void {
    this.mensaje = '';
  }
}
