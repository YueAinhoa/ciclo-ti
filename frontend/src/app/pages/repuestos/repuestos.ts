import { ChangeDetectorRef, Component, OnInit, inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import {
  Core,
  CrearRepuesto,
  CrearUsoRepuesto,
  OrdenMantenimiento,
  Repuesto,
  RepuestoOrden
} from '../../core/services/core';

@Component({
  selector: 'app-repuestos',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './repuestos.html',
  styleUrl: '../gestion-repuestos-incidentes.scss'
})
export class Repuestos implements OnInit {
  private core = inject(Core);
  private cdr = inject(ChangeDetectorRef);

  repuestos: Repuesto[] = [];
  ordenes: OrdenMantenimiento[] = [];
  ordenesEnDiagnostico: OrdenMantenimiento[] = [];
  usos: RepuestoOrden[] = [];

  nombre = '';
  descripcion = '';
  repuestoEditandoId: number | null = null;
  nuevoUso: CrearUsoRepuesto = {
    orden_id: 0,
    repuesto_id: 0,
    cantidad: 1,
    costo_unitario: 0
  };

  mensajeCatalogo = '';
  tipoMensajeCatalogo: 'exito' | 'error' = 'exito';
  mensajeUso = '';
  tipoMensajeUso: 'exito' | 'error' = 'exito';
  cargandoCatalogo = false;
  cargandoUsos = false;
  guardandoRepuesto = false;
  guardandoUso = false;

  ngOnInit(): void {
    this.cargarRepuestos();
    this.cargarOrdenes();
    this.cargarUsos();
  }

  get repuestosActivos(): Repuesto[] {
    return this.repuestos.filter(repuesto => repuesto.activo);
  }

  cargarRepuestos(): void {
    this.cargandoCatalogo = true;
    this.core.obtenerRepuestos().subscribe({
      next: (repuestos) => {
        this.repuestos = repuestos;
        this.cargandoCatalogo = false;
        this.cdr.detectChanges();
      },
      error: (error) => {
        this.mostrarErrorCatalogo(
          error,
          'No se pudo cargar el catálogo de repuestos.'
        );
        this.cargandoCatalogo = false;
        this.cdr.detectChanges();
      }
    });
  }

  cargarOrdenes(): void {
    this.core.obtenerOrdenes().subscribe({
      next: (ordenes) => {
        this.ordenes = ordenes;
        this.ordenesEnDiagnostico = ordenes.filter(
          orden => orden.estado === 'EN_DIAGNOSTICO'
        );
        this.cdr.detectChanges();
      },
      error: (error) => {
        this.mostrarErrorUso(error, 'No se pudieron cargar las órdenes.');
        this.cdr.detectChanges();
      }
    });
  }

  cargarUsos(): void {
    this.cargandoUsos = true;
    this.core.obtenerUsosRepuestos().subscribe({
      next: (usos) => {
        this.usos = usos;
        this.cargandoUsos = false;
        this.cdr.detectChanges();
      },
      error: (error) => {
        this.mostrarErrorUso(
          error,
          'No se pudieron cargar los usos de repuestos.'
        );
        this.cargandoUsos = false;
        this.cdr.detectChanges();
      }
    });
  }

  guardarRepuesto(): void {
    this.limpiarMensajeCatalogo();
    const nombre = this.nombre.trim();

    if (!nombre) {
      this.mostrarMensajeCatalogo(
        'El nombre del repuesto es obligatorio.',
        'error'
      );
      return;
    }
    if (nombre.length > 100) {
      this.mostrarMensajeCatalogo(
        'El nombre no puede superar 100 caracteres.',
        'error'
      );
      return;
    }

    const datos: CrearRepuesto = {
      nombre,
      descripcion: this.descripcion.trim()
    };

    this.guardandoRepuesto = true;
    const solicitud = this.repuestoEditandoId === null
      ? this.core.crearRepuesto(datos)
      : this.core.actualizarRepuesto(this.repuestoEditandoId, datos);

    solicitud.subscribe({
      next: () => {
        this.mostrarMensajeCatalogo(
          this.repuestoEditandoId === null
            ? 'Repuesto creado correctamente.'
            : 'Repuesto actualizado correctamente.',
          'exito'
        );
        this.cancelarEdicion();
        this.guardandoRepuesto = false;
        this.cargarRepuestos();
        this.cdr.detectChanges();
      },
      error: (error) => {
        this.mostrarErrorCatalogo(error, 'No se pudo guardar el repuesto.');
        this.guardandoRepuesto = false;
        this.cdr.detectChanges();
      }
    });
  }

  editarRepuesto(repuesto: Repuesto): void {
    this.repuestoEditandoId = repuesto.id;
    this.nombre = repuesto.nombre;
    this.descripcion = repuesto.descripcion;
    this.limpiarMensajeCatalogo();
  }

  cancelarEdicion(): void {
    this.repuestoEditandoId = null;
    this.nombre = '';
    this.descripcion = '';
  }

  desactivarRepuesto(repuesto: Repuesto): void {
    this.limpiarMensajeCatalogo();
    this.core.desactivarRepuesto(repuesto.id).subscribe({
      next: () => {
        this.mostrarMensajeCatalogo(
          'Repuesto desactivado correctamente.',
          'exito'
        );
        this.cargarRepuestos();
        this.cdr.detectChanges();
      },
      error: (error) => {
        this.mostrarErrorCatalogo(
          error,
          'No se pudo desactivar el repuesto.'
        );
        this.cdr.detectChanges();
      }
    });
  }

  registrarUso(): void {
    this.limpiarMensajeUso();

    const orden = this.ordenesEnDiagnostico.find(
      item => item.id === Number(this.nuevoUso.orden_id)
    );
    const repuesto = this.repuestosActivos.find(
      item => item.id === Number(this.nuevoUso.repuesto_id)
    );

    if (!orden) {
      this.mostrarMensajeUso(
        'Selecciona una orden que esté en diagnóstico.',
        'error'
      );
      return;
    }
    if (!repuesto) {
      this.mostrarMensajeUso('Selecciona un repuesto activo.', 'error');
      return;
    }
    if (
      !Number.isInteger(Number(this.nuevoUso.cantidad)) ||
      Number(this.nuevoUso.cantidad) <= 0
    ) {
      this.mostrarMensajeUso(
        'La cantidad debe ser un entero mayor que cero.',
        'error'
      );
      return;
    }
    if (
      !Number.isFinite(Number(this.nuevoUso.costo_unitario)) ||
      Number(this.nuevoUso.costo_unitario) < 0
    ) {
      this.mostrarMensajeUso(
        'El costo unitario debe ser mayor o igual a cero.',
        'error'
      );
      return;
    }

    const costoUnitario = Number(this.nuevoUso.costo_unitario);
    if (costoUnitario > 99999999.99) {
      this.mostrarMensajeUso(
        'El costo unitario no puede superar 99999999.99.',
        'error'
      );
      return;
    }

    const costoEnCentavos = costoUnitario * 100;
    const centavosRedondeados = Math.round(costoEnCentavos);
    const toleranciaNumerica =
      Number.EPSILON * Math.max(1, Math.abs(costoEnCentavos));
    if (Math.abs(costoEnCentavos - centavosRedondeados) > toleranciaNumerica) {
      this.mostrarMensajeUso(
        'El costo unitario admite como máximo dos decimales.',
        'error'
      );
      return;
    }

    const datos: CrearUsoRepuesto = {
      orden_id: orden.id,
      repuesto_id: repuesto.id,
      cantidad: Number(this.nuevoUso.cantidad),
      costo_unitario: costoUnitario
    };

    this.guardandoUso = true;
    this.core.crearUsoRepuesto(datos).subscribe({
      next: () => {
        this.mostrarMensajeUso(
          'Uso de repuesto registrado correctamente.',
          'exito'
        );
        this.nuevoUso = {
          orden_id: 0,
          repuesto_id: 0,
          cantidad: 1,
          costo_unitario: 0
        };
        this.guardandoUso = false;
        this.cargarUsos();
        this.cdr.detectChanges();
      },
      error: (error) => {
        this.mostrarErrorUso(
          error,
          'No se pudo registrar el uso del repuesto.'
        );
        this.guardandoUso = false;
        this.cdr.detectChanges();
      }
    });
  }

  etiquetaOrden(ordenId: number): string {
    const ordenRegistrada = this.ordenes.find(item => item.id === ordenId);
    return ordenRegistrada
      ? `Orden #${ordenId} - ${ordenRegistrada.equipo}`
      : `Orden #${ordenId}`;
  }

  nombreRepuesto(repuestoId: number): string {
    return this.repuestos.find(item => item.id === repuestoId)?.nombre
      || `Repuesto #${repuestoId}`;
  }

  private mostrarErrorCatalogo(error: any, fallback: string): void {
    this.mostrarMensajeCatalogo(this.extraerMensaje(error, fallback), 'error');
  }

  private mostrarErrorUso(error: any, fallback: string): void {
    this.mostrarMensajeUso(this.extraerMensaje(error, fallback), 'error');
  }

  private extraerMensaje(error: any, fallback: string): string {
    const payload = error?.error;
    if (typeof payload === 'string') {
      return payload;
    }

    const fieldError = payload && typeof payload === 'object'
      ? Object.values(payload)[0]
      : null;
    const message = payload?.error || payload?.detail
      || (Array.isArray(fieldError) ? fieldError[0] : fieldError);
    return typeof message === 'string' ? message : fallback;
  }

  private mostrarMensajeCatalogo(
    mensaje: string,
    tipo: 'exito' | 'error'
  ): void {
    this.mensajeCatalogo = mensaje;
    this.tipoMensajeCatalogo = tipo;
  }

  private mostrarMensajeUso(mensaje: string, tipo: 'exito' | 'error'): void {
    this.mensajeUso = mensaje;
    this.tipoMensajeUso = tipo;
  }

  private limpiarMensajeCatalogo(): void {
    this.mensajeCatalogo = '';
  }

  private limpiarMensajeUso(): void {
    this.mensajeUso = '';
  }
}
