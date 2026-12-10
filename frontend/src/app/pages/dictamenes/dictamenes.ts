import { ChangeDetectorRef, Component, OnInit, inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { forkJoin } from 'rxjs';
import {
  Core,
  DatosDictamen,
  DecisionDictamen,
  DictamenHistorial,
  DictamenOrdenCompleto,
  OrdenMantenimiento,
  SolicitudVinculadaDictamen
} from '../../core/services/core';

type EstadoConsultaDictamen =
  | 'cargando'
  | 'sin-dictamen'
  | 'disponible'
  | 'error';

@Component({
  selector: 'app-dictamenes',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './dictamenes.html',
  styleUrl: '../gestion-repuestos-incidentes.scss'
})
export class Dictamenes implements OnInit {
  private core = inject(Core);
  private cdr = inject(ChangeDetectorRef);
  private consultaActual = 0;
  private consultaSolicitudesActual = 0;

  ordenes: OrdenMantenimiento[] = [];
  dictamenes: Record<number, DictamenOrdenCompleto> = {};
  historialDictamenes: DictamenHistorial[] = [];
  estadosConsulta: Record<number, EstadoConsultaDictamen> = {};
  erroresConsulta: Record<number, string> = {};
  solicitudesBaja: SolicitudVinculadaDictamen[] = [];
  solicitudesCambio: SolicitudVinculadaDictamen[] = [];

  ordenSeleccionadaId: number | null = null;
  decisionTecnica: DecisionDictamen = 'REPARAR';
  observacion = '';
  mensaje = '';
  tipoMensaje: 'exito' | 'error' = 'exito';
  cargandoOrdenes = false;
  cargandoHistorial = false;
  errorHistorial = '';
  cargandoSolicitudes = false;
  guardando = false;
  solicitudesCargadas = false;

  readonly decisiones: Array<{ valor: DecisionDictamen; etiqueta: string }> = [
    { valor: 'REPARAR', etiqueta: 'Reparar' },
    { valor: 'REASIGNAR', etiqueta: 'Reasignar' },
    { valor: 'SOLICITAR_BAJA', etiqueta: 'Solicitar baja' }
  ];

  ngOnInit(): void {
    this.cargarOrdenes();
    this.cargarHistorialDictamenes();
    this.cargarSolicitudesVinculadas();
  }

  cargarHistorialDictamenes(): void {
    this.cargandoHistorial = true;
    this.errorHistorial = '';

    this.core.obtenerHistorialDictamenes().subscribe({
      next: (dictamenes) => {
        this.historialDictamenes = dictamenes;
        this.cargandoHistorial = false;
        this.cdr.detectChanges();
      },
      error: (error) => {
        this.historialDictamenes = [];
        this.errorHistorial = this.extraerMensaje(
          error,
          'No se pudo cargar el historial de dictámenes.'
        );
        this.cargandoHistorial = false;
        this.cdr.detectChanges();
      }
    });
  }

  cargarOrdenes(): void {
    const consultaId = ++this.consultaActual;
    this.cargandoOrdenes = true;
    this.ordenSeleccionadaId = null;
    this.dictamenes = {};
    this.estadosConsulta = {};
    this.erroresConsulta = {};

    this.core.obtenerOrdenes().subscribe({
      next: (ordenes) => {
        this.ordenes = ordenes.filter(
          orden => orden.estado === 'EN_DIAGNOSTICO'
        );
        this.cargandoOrdenes = false;
        this.consultarDictamenes(consultaId);
        this.cdr.detectChanges();
      },
      error: (error) => {
        this.ordenes = [];
        this.cargandoOrdenes = false;
        this.mostrarError(error, 'No se pudieron cargar las órdenes.');
        this.cdr.detectChanges();
      }
    });
  }

  cargarSolicitudesVinculadas(): void {
    const consultaId = ++this.consultaSolicitudesActual;
    this.cargandoSolicitudes = true;
    this.solicitudesCargadas = false;

    forkJoin({
      bajas: this.core.obtenerSolicitudesBajaParaDictamen(),
      cambios: this.core.obtenerSolicitudesCambioParaDictamen()
    }).subscribe({
      next: ({ bajas, cambios }) => {
        if (consultaId !== this.consultaSolicitudesActual) {
          return;
        }

        this.solicitudesBaja = bajas;
        this.solicitudesCambio = cambios;
        this.solicitudesCargadas = true;
        this.cargandoSolicitudes = false;
        this.cdr.detectChanges();
      },
      error: (error) => {
        if (consultaId !== this.consultaSolicitudesActual) {
          return;
        }

        this.solicitudesBaja = [];
        this.solicitudesCambio = [];
        this.solicitudesCargadas = false;
        this.cargandoSolicitudes = false;
        this.mostrarError(
          error,
          'No se pudo validar si el dictamen puede revisarse.'
        );
        this.cdr.detectChanges();
      }
    });
  }

  seleccionarOrden(ordenId: number): void {
    this.ordenSeleccionadaId = Number(ordenId);
    this.decisionTecnica = 'REPARAR';
    this.observacion = '';
    this.limpiarMensaje();
  }

  get ordenSeleccionada(): OrdenMantenimiento | undefined {
    return this.ordenes.find(
      orden => orden.id === this.ordenSeleccionadaId
    );
  }

  get dictamenSeleccionado(): DictamenOrdenCompleto | undefined {
    if (this.ordenSeleccionadaId === null) {
      return undefined;
    }

    return this.dictamenes[this.ordenSeleccionadaId];
  }

  get puedeRevisarSeleccionado(): boolean {
    return this.ordenSeleccionadaId !== null &&
      !!this.dictamenSeleccionado &&
      this.solicitudesCargadas &&
      this.tieneSolicitudRechazadaSinPendiente(this.ordenSeleccionadaId);
  }

  crearDictamen(): void {
    const orden = this.ordenSeleccionada;
    if (!orden || this.estadosConsulta[orden.id] !== 'sin-dictamen') {
      this.mostrarMensaje(
        'Selecciona una orden en diagnóstico que todavía no tenga dictamen.',
        'error'
      );
      return;
    }

    const datos = this.obtenerDatosFormulario();
    if (!datos) {
      return;
    }

    this.guardando = true;
    this.core.crearDictamen(orden.id, datos).subscribe({
      next: (dictamen) => {
        this.dictamenes[orden.id] = dictamen;
        this.estadosConsulta[orden.id] = 'disponible';
        this.guardando = false;
        this.mostrarMensaje('Dictamen creado correctamente.', 'exito');
        this.cargarHistorialDictamenes();
        this.cdr.detectChanges();
      },
      error: (error) => {
        this.guardando = false;
        this.mostrarError(error, 'No se pudo crear el dictamen.');
        this.consultarDictamen(orden.id, this.consultaActual);
        this.cdr.detectChanges();
      }
    });
  }

  revisarDictamen(): void {
    const orden = this.ordenSeleccionada;
    if (!orden || !this.puedeRevisarSeleccionado) {
      this.mostrarMensaje(
        'El dictamen no puede revisarse: requiere una solicitud vinculada rechazada y ninguna pendiente.',
        'error'
      );
      return;
    }

    const datos = this.obtenerDatosFormulario();
    if (!datos) {
      return;
    }

    this.guardando = true;
    this.core.revisarDictamen(orden.id, datos).subscribe({
      next: (dictamen) => {
        this.dictamenes[orden.id] = dictamen;
        this.estadosConsulta[orden.id] = 'disponible';
        this.guardando = false;
        this.mostrarMensaje('Dictamen revisado correctamente.', 'exito');
        this.cargarHistorialDictamenes();
        this.cargarSolicitudesVinculadas();
        this.cdr.detectChanges();
      },
      error: (error) => {
        this.guardando = false;
        this.mostrarError(error, 'No se pudo revisar el dictamen.');
        this.cargarSolicitudesVinculadas();
        this.cdr.detectChanges();
      }
    });
  }

  puedeRevisarOrden(ordenId: number): boolean {
    return this.solicitudesCargadas &&
      !!this.dictamenes[ordenId] &&
      this.tieneSolicitudRechazadaSinPendiente(ordenId);
  }

  estadoDictamen(ordenId: number): string {
    const estado = this.estadosConsulta[ordenId];
    if (estado === 'cargando') {
      return 'Consultando...';
    }
    if (estado === 'sin-dictamen') {
      return 'Sin dictamen';
    }
    if (estado === 'disponible') {
      return this.puedeRevisarOrden(ordenId)
        ? 'Revisable'
        : 'Emitido';
    }
    if (estado === 'error') {
      return 'Error de consulta';
    }
    return 'Pendiente de consulta';
  }

  usuarioRevision(usuarioId: number | null): string {
    return usuarioId === null ? 'No disponible' : `Usuario #${usuarioId}`;
  }

  private consultarDictamenes(consultaId: number): void {
    for (const orden of this.ordenes) {
      this.estadosConsulta[orden.id] = 'cargando';
      this.consultarDictamen(orden.id, consultaId);
    }
  }

  private consultarDictamen(ordenId: number, consultaId: number): void {
    this.core.obtenerDictamen(ordenId).subscribe({
      next: (dictamen) => {
        if (consultaId !== this.consultaActual) {
          return;
        }

        this.dictamenes[ordenId] = dictamen;
        this.estadosConsulta[ordenId] = 'disponible';
        this.cdr.detectChanges();
      },
      error: (error) => {
        if (consultaId !== this.consultaActual) {
          return;
        }

        const noExiste =
          error.status === 404 &&
          error.error?.error === 'La orden todavía no tiene un dictamen.';
        if (noExiste) {
          this.estadosConsulta[ordenId] = 'sin-dictamen';
          this.cdr.detectChanges();
          return;
        }

        this.estadosConsulta[ordenId] = 'error';
        this.erroresConsulta[ordenId] = this.extraerMensaje(
          error,
          'No se pudo consultar el dictamen de esta orden.'
        );
        this.cdr.detectChanges();
      }
    });
  }

  private tieneSolicitudRechazadaSinPendiente(ordenId: number): boolean {
    const solicitudes = [
      ...this.solicitudesBaja,
      ...this.solicitudesCambio
    ].filter(solicitud => solicitud.orden_id === ordenId);

    return solicitudes.some(solicitud => solicitud.estado === 'RECHAZADA') &&
      !solicitudes.some(solicitud => solicitud.estado === 'PENDIENTE');
  }

  private obtenerDatosFormulario(): DatosDictamen | null {
    const observacion = this.observacion.trim();
    if (!observacion) {
      this.mostrarMensaje('La observación es obligatoria.', 'error');
      return null;
    }

    return {
      decision_tecnico: this.decisionTecnica,
      observacion
    };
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
