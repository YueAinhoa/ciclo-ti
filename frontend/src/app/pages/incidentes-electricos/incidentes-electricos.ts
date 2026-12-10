import { ChangeDetectorRef, Component, OnInit, inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import {
  Core,
  CrearIncidenteElectrico,
  IncidenteElectrico
} from '../../core/services/core';
import { Api } from '../../core/services/api';
import { Equipo } from '../../models/equipo.model';

@Component({
  selector: 'app-incidentes-electricos',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './incidentes-electricos.html',
  styleUrl: '../gestion-repuestos-incidentes.scss'
})
export class IncidentesElectricos implements OnInit {
  private core = inject(Core);
  private api = inject(Api);
  private cdr = inject(ChangeDetectorRef);

  incidentes: IncidenteElectrico[] = [];
  equipos: Equipo[] = [];
  nuevoIncidente: CrearIncidenteElectrico = {
    equipo_id: 0,
    fecha_incidente: this.fechaLocalActual(),
    descripcion: ''
  };

  mensaje = '';
  tipoMensaje: 'exito' | 'error' = 'exito';
  cargandoIncidentes = false;
  guardando = false;

  ngOnInit(): void {
    this.cargarEquipos();
    this.cargarIncidentes();
  }

  get equiposElegibles(): Equipo[] {
    return this.equipos.filter(
      equipo => equipo.estado.toLowerCase() !== 'dado de baja'
    );
  }

  cargarEquipos(): void {
    this.api.getAll<Equipo[]>('equipos').subscribe({
      next: (equipos) => {
        this.equipos = equipos;
        this.cdr.detectChanges();
      },
      error: (error) => {
        this.mostrarError(error, 'No se pudieron cargar los equipos.');
        this.cdr.detectChanges();
      }
    });
  }

  cargarIncidentes(): void {
    this.cargandoIncidentes = true;
    this.core.obtenerIncidentesElectricos().subscribe({
      next: (incidentes) => {
        this.incidentes = incidentes;
        this.cargandoIncidentes = false;
        this.cdr.detectChanges();
      },
      error: (error) => {
        this.mostrarError(error, 'No se pudieron cargar los incidentes eléctricos.');
        this.cargandoIncidentes = false;
        this.cdr.detectChanges();
      }
    });
  }

  registrarIncidente(): void {
    this.limpiarMensaje();

    const equipo = this.equiposElegibles.find(
      item => item.id === Number(this.nuevoIncidente.equipo_id)
    );
    if (!equipo) {
      this.mostrarMensaje(
        'Selecciona un equipo que no esté dado de baja.',
        'error'
      );
      return;
    }
    if (!this.nuevoIncidente.fecha_incidente) {
      this.mostrarMensaje('La fecha del incidente es obligatoria.', 'error');
      return;
    }

    const descripcion = this.nuevoIncidente.descripcion.trim();
    if (!descripcion) {
      this.mostrarMensaje('La descripción es obligatoria.', 'error');
      return;
    }

    const datos: CrearIncidenteElectrico = {
      equipo_id: equipo.id,
      fecha_incidente: this.nuevoIncidente.fecha_incidente,
      descripcion
    };

    this.guardando = true;
    this.core.crearIncidenteElectrico(datos).subscribe({
      next: () => {
        this.mostrarMensaje('Incidente eléctrico registrado correctamente.', 'exito');
        this.nuevoIncidente = {
          equipo_id: 0,
          fecha_incidente: this.fechaLocalActual(),
          descripcion: ''
        };
        this.guardando = false;
        this.cargarIncidentes();
        this.cdr.detectChanges();
      },
      error: (error) => {
        this.mostrarError(error, 'No se pudo registrar el incidente eléctrico.');
        this.guardando = false;
        this.cdr.detectChanges();
      }
    });
  }

  codigoEquipo(equipoId: number): string {
    return this.equipos.find(equipo => equipo.id === equipoId)?.codigo_inventario
      || `Equipo #${equipoId}`;
  }

  private fechaLocalActual(): string {
    const hoy = new Date();
    const ajusteZona = hoy.getTimezoneOffset() * 60000;
    return new Date(hoy.getTime() - ajusteZona).toISOString().substring(0, 10);
  }

  private mostrarError(error: any, fallback: string): void {
    const payload = error?.error;
    const fieldError = payload && typeof payload === 'object'
      ? Object.values(payload)[0]
      : null;
    const message = payload?.error
      || payload?.detail
      || (Array.isArray(fieldError) ? fieldError[0] : fieldError)
      || fallback;
    this.mostrarMensaje(String(message), 'error');
  }

  private mostrarMensaje(mensaje: string, tipo: 'exito' | 'error'): void {
    this.mensaje = mensaje;
    this.tipoMensaje = tipo;
  }

  private limpiarMensaje(): void {
    this.mensaje = '';
  }
}
