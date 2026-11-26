
import { Component, OnInit, ChangeDetectorRef } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { Api } from '../../core/services/api';
import { Core, OrdenMantenimiento, CrearOrden } from '../../core/services/core';
import { Equipo } from '../../models/equipo.model';

@Component({
  selector: 'app-ordenes-mantenimiento',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './ordenes-mantenimiento.html',
  styleUrl: './ordenes-mantenimiento.scss'
})
export class OrdenesMantenimiento implements OnInit {

  equipos: Equipo[] = [];
  ordenes: OrdenMantenimiento[] = [];

  equipo_id: number | null = null;
  origen = 'PROGRAMADO';
  descripcion = '';

  cargando = false;
  guardando = false;

  errorMessage = '';
  successMessage = '';

  constructor(
    private api: Api,
    private core: Core,
    private cdr: ChangeDetectorRef
  ) {}

  ngOnInit(): void {
    this.cargarEquipos();
    this.cargarOrdenes();
  }

  cargarEquipos(): void {
    this.api.getAll<Equipo[]>('equipos').subscribe({
      next: (datos) => {
        this.equipos = datos.filter(
          equipo => equipo.estado.toLowerCase() === 'activo'
        );
        this.cdr.detectChanges();
      },
      error: () => {
        this.errorMessage = 'No se pudieron cargar los equipos.';
        this.cdr.detectChanges();
      }
    });
  }

  cargarOrdenes(): void {
    this.cargando = true;

    this.core.obtenerOrdenes().subscribe({
      next: (datos) => {
        this.ordenes = datos;
        this.cargando = false;
        this.cdr.detectChanges();
      },
      error: () => {
        this.errorMessage = 'No se pudieron cargar las órdenes de mantenimiento.';
        this.cargando = false;
        this.cdr.detectChanges();
      }
    });
  }

  guardarOrden(): void {
    this.errorMessage = '';
    this.successMessage = '';

    if (this.equipo_id === null) {
      this.errorMessage = 'Selecciona un equipo.';
      return;
    }

    const datos: CrearOrden = {
      equipo_id: this.equipo_id,
      origen: this.origen,
      descripcion: this.descripcion
    };

    this.guardando = true;

    this.core.crearOrden(datos).subscribe({
      next: () => {
        this.successMessage = 'La orden de mantenimiento se generó correctamente.';
        this.equipo_id = null;
        this.origen = 'PROGRAMADO';
        this.descripcion = '';
        this.guardando = false;

        this.cargarOrdenes();
        this.cdr.detectChanges();
      },
      error: (error) => {
        this.errorMessage =
          error.error?.error ||
          error.error?.detail ||
          'No se pudo generar la orden de mantenimiento.';

        this.guardando = false;
        this.cdr.detectChanges();
      }
    });
  }

  nombreOrigen(origen: string): string {
    const nombres: Record<string, string> = {
      PROGRAMADO: 'Programado',
      ALERTA: 'Alerta',
      REPORTE_FALLA: 'Reporte de falla'
    };

    return nombres[origen] || origen;
  }

  nombreEstado(estado: string): string {
    const nombres: Record<string, string> = {
      GENERADA: 'Generada',
      ASIGNADA: 'Asignada',
      EN_DIAGNOSTICO: 'En diagnóstico',
      CERRADA: 'Cerrada'
    };

    return nombres[estado] || estado;
  }
}
