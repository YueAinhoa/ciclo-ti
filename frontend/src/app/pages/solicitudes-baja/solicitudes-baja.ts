import { CommonModule } from '@angular/common';
import { ChangeDetectorRef, Component, OnInit, inject } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { forkJoin } from 'rxjs';
import { Api } from '../../core/services/api';
import {
  Core,
  CrearSolicitudBaja,
  EstadoSolicitudBaja,
  OrdenMantenimiento,
  ResolverSolicitudBaja,
  SolicitudBaja
} from '../../core/services/core';
import { Equipo } from '../../models/equipo.model';
import { Usuario } from '../../models/usuario.model';

@Component({
  selector: 'app-solicitudes-baja',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './solicitudes-baja.html',
  styleUrl: '../gestion-repuestos-incidentes.scss'
})
export class SolicitudesBaja implements OnInit {
  private readonly api = inject(Api);
  private readonly core = inject(Core);
  private readonly cdr = inject(ChangeDetectorRef);
  private consultaOrdenesActual = 0;

  solicitudes: SolicitudBaja[] = [];
  ordenes: OrdenMantenimiento[] = [];
  ordenesElegibles: OrdenMantenimiento[] = [];
  equipos: Equipo[] = [];
  usuarios: Usuario[] = [];

  decisiones: Record<number, 'APROBADA' | 'RECHAZADA'> = {};
  observacionesAdmin: Record<number, string> = {};
  metodosBorrado: Record<number, string> = {};
  fechasBorrado: Record<number, string> = {};
  responsablesBorrado: Record<number, number | null> = {};
  solicitudesResolviendo: Record<number, boolean> = {};

  ordenId: number | null = null;
  motivo = '';
  cargandoSolicitudes = false;
  cargandoCatalogos = false;
  cargandoOrdenesElegibles = false;
  catalogosCargados = false;
  guardando = false;
  mensaje = '';
  tipoMensaje: 'exito' | 'error' = 'exito';

  ngOnInit(): void {
    this.cargarSolicitudes();
    this.cargarCatalogos();
  }

  cargarSolicitudes(): void {
    this.cargandoSolicitudes = true;
    this.core.obtenerSolicitudesBaja().subscribe({
      next: (solicitudes) => {
        this.solicitudes = solicitudes;
        this.cargandoSolicitudes = false;
        this.cdr.detectChanges();
      },
      error: (error) => {
        this.solicitudes = [];
        this.cargandoSolicitudes = false;
        this.mostrarError(error, 'No se pudieron cargar las solicitudes de baja.');
        this.cdr.detectChanges();
      }
    });
  }

  cargarCatalogos(): void {
    const consultaId = ++this.consultaOrdenesActual;
    this.cargandoCatalogos = true;
    this.catalogosCargados = false;
    this.cargandoOrdenesElegibles = true;
    this.ordenesElegibles = [];

    forkJoin({
      ordenes: this.core.obtenerOrdenes(),
      equipos: this.api.getAll<Equipo[]>('equipos'),
      usuarios: this.api.getAll<Usuario[]>('usuarios')
    }).subscribe({
      next: ({ ordenes, equipos, usuarios }) => {
        if (consultaId !== this.consultaOrdenesActual) {
          return;
        }

        this.ordenes = ordenes;
        this.equipos = equipos;
        this.usuarios = usuarios;
        this.catalogosCargados = true;
        this.cargandoCatalogos = false;
        this.cargarOrdenesElegibles(consultaId);
        this.cdr.detectChanges();
      },
      error: (error) => {
        if (consultaId !== this.consultaOrdenesActual) {
          return;
        }

        this.cargandoCatalogos = false;
        this.cargandoOrdenesElegibles = false;
        this.catalogosCargados = false;
        this.mostrarError(
          error,
          'No se pudieron cargar órdenes, equipos y responsables; la aprobación queda bloqueada.'
        );
        this.cdr.detectChanges();
      }
    });
  }

  crearSolicitud(): void {
    this.limpiarMensaje();
    const orden = this.ordenesElegibles.find(item => item.id === this.ordenId);
    if (!orden || !this.motivo.trim()) {
      this.mostrarMensaje(
        'Selecciona una orden elegible y registra el motivo de la baja.',
        'error'
      );
      return;
    }

    const datos: CrearSolicitudBaja = {
      orden_id: orden.id,
      motivo: this.motivo.trim()
    };

    this.guardando = true;
    this.core.crearSolicitudBaja(datos).subscribe({
      next: () => {
        this.guardando = false;
        this.mostrarMensaje('La solicitud de baja se creó correctamente.', 'exito');
        this.ordenId = null;
        this.motivo = '';
        this.cargarSolicitudes();
        this.cargarCatalogos();
        this.cdr.detectChanges();
      },
      error: (error) => {
        this.guardando = false;
        this.mostrarError(error, 'No se pudo crear la solicitud de baja.');
        this.cdr.detectChanges();
      }
    });
  }

  seleccionarDecision(
    solicitud: SolicitudBaja,
    estado: 'APROBADA' | 'RECHAZADA'
  ): void {
    this.decisiones[solicitud.id] = estado;
  }

  puedeResolver(solicitud: SolicitudBaja): boolean {
    if (
      solicitud.estado !== 'PENDIENTE' ||
      this.solicitudesResolviendo[solicitud.id]
    ) {
      return false;
    }

    if ((this.decisiones[solicitud.id] || 'RECHAZADA') === 'RECHAZADA') {
      return true;
    }

    const contieneDatos = this.contieneDatosOrden(solicitud.orden_id);
    if (contieneDatos === null) {
      return false;
    }
    if (!contieneDatos) {
      return true;
    }

    const metodo = this.metodosBorrado[solicitud.id]?.trim() || '';
    const fecha = this.fechasBorrado[solicitud.id] || '';
    const responsableId = this.responsablesBorrado[solicitud.id];
    return metodo.length > 0 &&
      metodo.length <= 100 &&
      !!fecha &&
      responsableId !== null &&
      responsableId !== undefined &&
      this.usuarios.some(usuario => usuario.id === responsableId);
  }

  resolverSolicitud(solicitud: SolicitudBaja): void {
    this.limpiarMensaje();
    const estado = this.decisiones[solicitud.id] || 'RECHAZADA';
    if (!this.puedeResolver(solicitud)) {
      this.mostrarMensaje(
        this.contieneDatosOrden(solicitud.orden_id) === null
          ? 'No se pudo confirmar si el equipo contiene datos; actualiza los datos antes de aprobar.'
          : 'Completa los datos de borrado seguro requeridos antes de aprobar.',
        'error'
      );
      return;
    }

    const datos: ResolverSolicitudBaja = {
      estado,
      observacion_admin: this.observacionesAdmin[solicitud.id]?.trim() || ''
    };

    if (
      estado === 'APROBADA' &&
      this.contieneDatosOrden(solicitud.orden_id) === true
    ) {
      datos.metodo_borrado = this.metodosBorrado[solicitud.id].trim();
      datos.fecha_borrado = this.fechasBorrado[solicitud.id];
      datos.responsable_borrado_id =
        this.responsablesBorrado[solicitud.id] as number;
    }

    this.solicitudesResolviendo[solicitud.id] = true;
    this.core.resolverSolicitudBaja(solicitud.id, datos).subscribe({
      next: (resultado) => {
        this.solicitudesResolviendo[solicitud.id] = false;
        this.mostrarMensaje(resultado.mensaje, 'exito');
        this.cargarSolicitudes();
        this.cargarCatalogos();
        this.cdr.detectChanges();
      },
      error: (error) => {
        this.solicitudesResolviendo[solicitud.id] = false;
        this.mostrarError(error, 'No se pudo resolver la solicitud de baja.');
        this.cdr.detectChanges();
      }
    });
  }

  contieneDatosOrden(ordenId: number): boolean | null {
    if (!this.catalogosCargados) {
      return null;
    }

    const orden = this.ordenes.find(item => item.id === ordenId);
    if (!orden) {
      return null;
    }

    const equipo = this.equipoDeOrden(orden);
    return equipo ? equipo.contiene_datos : null;
  }

  equipoDeSolicitud(solicitud: SolicitudBaja): Equipo | undefined {
    const orden = this.ordenes.find(item => item.id === solicitud.orden_id);
    return this.equipoDeOrden(orden);
  }

  equipoDeOrden(orden: OrdenMantenimiento | undefined): Equipo | undefined {
    if (!orden) {
      return undefined;
    }

    return this.equipos.find(equipo =>
      orden.equipo.endsWith(equipo.codigo_inventario)
    );
  }

  nombreOrden(ordenId: number): string {
    const orden = this.ordenes.find(item => item.id === ordenId);
    return orden ? `Orden #${orden.id} · ${orden.equipo}` : `Orden #${ordenId}`;
  }

  nombreResponsable(usuarioId: number | null): string {
    if (usuarioId === null) {
      return 'Sin registrar';
    }
    const usuario = this.usuarios.find(item => item.id === usuarioId);
    return usuario
      ? `${usuario.nombre} ${usuario.apellido}${usuario.is_active ? '' : ' (inactivo)'}`
      : `Usuario #${usuarioId}`;
  }

  etiquetaEstado(estado: EstadoSolicitudBaja): string {
    const etiquetas: Record<EstadoSolicitudBaja, string> = {
      PENDIENTE: 'Pendiente',
      APROBADA: 'Aprobada',
      RECHAZADA: 'Rechazada'
    };
    return etiquetas[estado];
  }

  private cargarOrdenesElegibles(consultaId: number): void {
    const ordenesDiagnostico = this.ordenes.filter(
      orden => orden.estado === 'EN_DIAGNOSTICO'
    );
    if (ordenesDiagnostico.length === 0) {
      this.cargandoOrdenesElegibles = false;
      return;
    }

    let pendientes = ordenesDiagnostico.length;
    for (const orden of ordenesDiagnostico) {
      this.core.obtenerDictamen(orden.id).subscribe({
        next: (dictamen) => {
          if (
            consultaId === this.consultaOrdenesActual &&
            dictamen.decision_tecnico === 'SOLICITAR_BAJA'
          ) {
            this.ordenesElegibles = [...this.ordenesElegibles, orden];
          }
          pendientes -= 1;
          if (pendientes === 0 && consultaId === this.consultaOrdenesActual) {
            this.cargandoOrdenesElegibles = false;
          }
          this.cdr.detectChanges();
        },
        error: (error) => {
          if (
            consultaId === this.consultaOrdenesActual &&
            error.status !== 404
          ) {
            this.mostrarError(
              error,
              `No se pudo validar el dictamen de la orden #${orden.id}.`
            );
          }
          pendientes -= 1;
          if (pendientes === 0 && consultaId === this.consultaOrdenesActual) {
            this.cargandoOrdenesElegibles = false;
          }
          this.cdr.detectChanges();
        }
      });
    }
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
