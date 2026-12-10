
import { ChangeDetectorRef, Component, OnInit, inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { Core, Falla, OrdenMantenimiento } from '../../core/services/core';

function fechaLocalActual(): string {
  const fecha = new Date();
  const anio = fecha.getFullYear();
  const mes = String(fecha.getMonth() + 1).padStart(2, '0');
  const dia = String(fecha.getDate()).padStart(2, '0');
  return `${anio}-${mes}-${dia}`;
}

@Component({
  selector: 'app-fallas',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './fallas.html',
  styleUrl: './fallas.scss'
})
export class Fallas implements OnInit {

  private core = inject(Core);
  private cdr = inject(ChangeDetectorRef);

  fallas: Falla[] = [];
  ordenes: OrdenMantenimiento[] = [];

  nuevaFalla = {
    orden_id: 0,
    severidad: 'LEVE',
    descripcion: '',
    fecha_falla: fechaLocalActual()
  };

  mensaje = '';
  tipoMensaje = '';
  cargando = false;
  cargandoOrdenes = false;
  ordenesCargadas = false;
  cargandoFallas = false;
  fallasCargadas = false;
  errorCargaOrdenes = '';
  errorCargaFallas = '';

  ngOnInit(): void {
    this.cargarOrdenes();
    this.cargarFallas();
  }

  // Consultar órdenes disponibles
  cargarOrdenes(): void {
    this.cargandoOrdenes = true;
    this.ordenesCargadas = false;
    this.errorCargaOrdenes = '';
    this.ordenes = [];

    this.core.obtenerOrdenes().subscribe({
      next: (respuesta) => {
        this.ordenes = respuesta.filter(
          orden => orden.estado === 'EN_DIAGNOSTICO'
        );
        this.ordenesCargadas = true;
        this.cargandoOrdenes = false;
        this.cdr.detectChanges();
      },
      error: (error) => {
        this.ordenes = [];
        this.ordenesCargadas = false;
        this.cargandoOrdenes = false;
        this.errorCargaOrdenes = this.extraerMensaje(
          error,
          'No se pudieron cargar las órdenes en diagnóstico.'
        );
        this.cdr.detectChanges();
      }
    });
  }

  // Consultar fallas registradas
  cargarFallas(): void {
    this.cargandoFallas = true;
    this.fallasCargadas = false;
    this.errorCargaFallas = '';
    this.fallas = [];

    this.core.obtenerFallas().subscribe({
      next: (respuesta) => {
        this.fallas = respuesta;
        this.fallasCargadas = true;
        this.cargandoFallas = false;
        this.cdr.detectChanges();
      },
      error: (error) => {
        this.fallas = [];
        this.fallasCargadas = false;
        this.cargandoFallas = false;
        this.errorCargaFallas = this.extraerMensaje(
          error,
          'No se pudieron cargar las fallas.'
        );
        this.cdr.detectChanges();
      }
    });
  }

  // Registrar una nueva falla
  registrarFalla(): void {

    if (!this.ordenesCargadas || this.ordenes.length === 0) {
      this.mensaje = !this.ordenesCargadas
        ? 'No se puede registrar una falla porque no se pudieron cargar las órdenes.'
        : 'No hay órdenes en diagnóstico disponibles para registrar una falla.';
      this.tipoMensaje = 'error';
      return;
    }

    if (
      !this.nuevaFalla.orden_id ||
      !this.ordenes.some(orden => orden.id === this.nuevaFalla.orden_id) ||
      !this.nuevaFalla.descripcion.trim() ||
      !this.nuevaFalla.fecha_falla
    ) {
      this.mensaje = 'Completa todos los campos.';
      this.tipoMensaje = 'error';
      return;
    }

    this.cargando = true;
    this.mensaje = '';

    this.core.crearFalla(this.nuevaFalla).subscribe({
      next: (respuesta) => {
        this.mensaje = 'Falla registrada correctamente.';
        this.tipoMensaje = 'exito';

        this.fallas.unshift(respuesta);

        this.nuevaFalla = {
          orden_id: 0,
          severidad: 'LEVE',
          descripcion: '',
          fecha_falla: fechaLocalActual()
        };

        this.cargando = false;
        this.cdr.detectChanges();
      },
      error: (error) => {
        this.mensaje = this.extraerMensaje(
          error,
          'No se pudo registrar la falla.'
        );
        this.tipoMensaje = 'error';
        this.cargando = false;
        this.cdr.detectChanges();
      }
    });
  }

  private extraerMensaje(error: any, fallback: string): string {
    const payload = error?.error;
    if (typeof payload === 'string') {
      return payload;
    }

    if (payload && typeof payload === 'object') {
      const message = payload.error || payload.detail;
      if (typeof message === 'string') {
        return message;
      }

      const fieldMessage = Object.values(payload)
        .flatMap(value => Array.isArray(value) ? value : [value])
        .find(value => typeof value === 'string');
      if (typeof fieldMessage === 'string') {
        return fieldMessage;
      }
    }

    return fallback;
  }
}
