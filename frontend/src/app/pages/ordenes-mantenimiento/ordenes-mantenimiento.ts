
import { Component, OnInit, ChangeDetectorRef } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { Observable } from 'rxjs';
import { Api } from '../../core/services/api';
import { Core, OrdenMantenimiento, CrearOrden } from '../../core/services/core';
import { Equipo } from '../../models/equipo.model';
import { Rol } from '../../models/rol.model';
import { Usuario } from '../../models/usuario.model';

type EstadoConsultaDictamen =
  | 'cargando'
  | 'reparar'
  | 'no-reparar'
  | 'sin-dictamen'
  | 'error';

@Component({
  selector: 'app-ordenes-mantenimiento',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './ordenes-mantenimiento.html',
  styleUrl: './ordenes-mantenimiento.scss'
})
export class OrdenesMantenimiento implements OnInit {

  equipos: Equipo[] = [];
  private equiposRegistrados: Equipo[] = [];
  ordenes: OrdenMantenimiento[] = [];
  tecnicos: Usuario[] = [];
  tecnicosSeleccionados: Record<number, number | null> = {};
  accionesEnCurso: Record<number, boolean> = {};
  estadoDictamenPorOrden: Record<number, EstadoConsultaDictamen> = {};
  errorDictamenPorOrden: Record<number, string> = {};

  equipo_id: number | null = null;
  origen = 'PROGRAMADO';
  descripcion = '';

  cargando = false;
  ordenesCargadas = false;
  guardando = false;
  cargandoTecnicos = false;

  errorMessage = '';
  errorOrdenes = '';
  successMessage = '';
  tecnicosError = '';
  private consultaDictamenActual = 0;

  constructor(
    private api: Api,
    private core: Core,
    private cdr: ChangeDetectorRef
  ) {}

  ngOnInit(): void {
    this.cargarEquipos();
    this.cargarOrdenes();
    this.cargarTecnicos();
  }

  cargarEquipos(): void {
    this.api.getAll<Equipo[]>('equipos').subscribe({
      next: (datos) => {
        this.equiposRegistrados = datos;
        this.actualizarEquiposDisponibles();
        this.cdr.detectChanges();
      },
      error: () => {
        this.equiposRegistrados = [];
        this.actualizarEquiposDisponibles();
        this.errorMessage = 'No se pudieron cargar los equipos.';
        this.cdr.detectChanges();
      }
    });
  }

  cargarOrdenes(): void {
    this.cargando = true;
    this.ordenesCargadas = false;
    this.errorOrdenes = '';
    this.ordenes = [];
    this.consultaDictamenActual += 1;
    this.estadoDictamenPorOrden = {};
    this.errorDictamenPorOrden = {};
    this.actualizarEquiposDisponibles();

    this.core.obtenerOrdenes().subscribe({
      next: (datos) => {
        this.ordenes = datos;
        this.ordenesCargadas = true;
        this.errorOrdenes = '';
        this.cargarDictamenes(datos);
        this.actualizarEquiposDisponibles();
        this.cargando = false;
        this.cdr.detectChanges();
      },
      error: () => {
        this.ordenes = [];
        this.ordenesCargadas = false;
        this.estadoDictamenPorOrden = {};
        this.errorDictamenPorOrden = {};
        this.errorOrdenes = 'No se pudieron cargar las órdenes de mantenimiento.';
        this.actualizarEquiposDisponibles();
        this.cargando = false;
        this.cdr.detectChanges();
      }
    });
  }

  cargarTecnicos(): void {
    this.cargandoTecnicos = true;
    this.tecnicosError = '';

    this.api.getAll<Rol[]>('roles').subscribe({
      next: (roles) => {
        const rolTecnico = roles.find(rol => rol.nombre === 'Tecnico');

        if (!rolTecnico) {
          this.tecnicos = [];
          this.tecnicosError = 'No está configurado el rol Tecnico.';
          this.cargandoTecnicos = false;
          this.cdr.detectChanges();
          return;
        }

        this.api.getAll<Usuario[]>('usuarios').subscribe({
          next: (usuarios) => {
            this.tecnicos = usuarios.filter(
              usuario => usuario.is_active && usuario.rol === rolTecnico.id
            );
            this.cargandoTecnicos = false;
            this.cdr.detectChanges();
          },
          error: () => {
            this.tecnicos = [];
            this.tecnicosError = 'No se pudieron cargar los técnicos.';
            this.cargandoTecnicos = false;
            this.cdr.detectChanges();
          }
        });
      },
      error: () => {
        this.tecnicos = [];
        this.tecnicosError = 'No se pudo consultar el catálogo de roles.';
        this.cargandoTecnicos = false;
        this.cdr.detectChanges();
      }
    });
  }

  guardarOrden(): void {
    this.errorMessage = '';
    this.successMessage = '';

    if (!this.ordenesCargadas) {
      this.errorMessage = 'Actualiza las órdenes antes de crear una nueva.';
      return;
    }

    if (this.equipo_id === null) {
      this.errorMessage = 'Selecciona un equipo.';
      return;
    }

    if (!this.equipos.some(equipo => equipo.id === this.equipo_id)) {
      this.errorMessage = 'Selecciona un equipo activo sin una orden abierta.';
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
        this.cargarEquipos();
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

  asignarTecnico(orden: OrdenMantenimiento): void {
    if (!this.validarOrdenesActualizadas()) {
      return;
    }

    if (orden.estado !== 'GENERADA' || orden.tecnico !== null) {
      this.errorMessage = 'Solo se pueden asignar órdenes generadas sin técnico.';
      return;
    }

    const tecnicoId = this.tecnicosSeleccionados[orden.id];
    if (!tecnicoId) {
      this.errorMessage = 'Selecciona un técnico activo.';
      return;
    }

    this.ejecutarAccionOrden(
      orden.id,
      this.core.asignarTecnico(orden.id, tecnicoId),
      'El técnico se asignó correctamente.'
    );
  }

  iniciarDiagnostico(orden: OrdenMantenimiento): void {
    if (!this.validarOrdenesActualizadas()) {
      return;
    }

    if (orden.estado !== 'ASIGNADA' || orden.tecnico === null) {
      this.errorMessage = 'Solo se puede iniciar el diagnóstico de una orden asignada a un técnico.';
      return;
    }

    this.ejecutarAccionOrden(
      orden.id,
      this.core.iniciarDiagnostico(orden.id),
      'El diagnóstico de la orden se inició correctamente.'
    );
  }

  finalizarReparacion(orden: OrdenMantenimiento): void {
    if (!this.validarOrdenesActualizadas()) {
      return;
    }

    if (
      orden.estado !== 'EN_DIAGNOSTICO' ||
      this.estadoDictamenPorOrden[orden.id] !== 'reparar'
    ) {
      this.errorMessage =
        'Solo se puede finalizar una orden en diagnóstico con dictamen técnico REPARAR.';
      return;
    }

    this.ejecutarAccionOrden(
      orden.id,
      this.core.finalizarReparacion(orden.id),
      'La reparación finalizó correctamente.'
    );
  }

  private cargarDictamenes(ordenes: OrdenMantenimiento[]): void {
    const consultaId = ++this.consultaDictamenActual;
    const ordenesEnDiagnostico = ordenes.filter(
      orden => orden.estado === 'EN_DIAGNOSTICO'
    );

    for (const orden of ordenesEnDiagnostico) {
      this.estadoDictamenPorOrden[orden.id] = 'cargando';
      this.core.obtenerDictamen(orden.id).subscribe({
        next: (dictamen) => {
          if (consultaId !== this.consultaDictamenActual) {
            return;
          }

          this.estadoDictamenPorOrden[orden.id] =
            dictamen.decision_tecnico === 'REPARAR'
              ? 'reparar'
              : 'no-reparar';
          this.cdr.detectChanges();
        },
        error: (error) => {
          if (consultaId !== this.consultaDictamenActual) {
            return;
          }

          const noExisteDictamen =
            error.status === 404 &&
            error.error?.error === 'La orden todavía no tiene un dictamen.';

          if (noExisteDictamen) {
            this.estadoDictamenPorOrden[orden.id] = 'sin-dictamen';
          } else {
            this.estadoDictamenPorOrden[orden.id] = 'error';
            this.errorDictamenPorOrden[orden.id] =
              error.error?.error ||
              error.error?.detail ||
              'No se pudo consultar el dictamen de esta orden.';
          }

          this.cdr.detectChanges();
        }
      });
    }
  }

  nombreTecnico(tecnicoId: number | null): string {
    if (tecnicoId === null) {
      return 'Sin asignar';
    }

    const tecnico = this.tecnicos.find(usuario => usuario.id === tecnicoId);
    return tecnico
      ? `${tecnico.nombre} ${tecnico.apellido}`
      : `Usuario #${tecnicoId}`;
  }

  private actualizarEquiposDisponibles(): void {
    if (!this.ordenesCargadas) {
      this.equipos = [];
      return;
    }

    const equiposConOrdenAbierta = new Set(
      this.ordenes
        .filter(orden => orden.estado !== 'CERRADA')
        .map(orden => orden.equipo)
    );

    this.equipos = this.equiposRegistrados.filter(
      equipo =>
        equipo.estado.toLowerCase() === 'activo' &&
        !equiposConOrdenAbierta.has(equipo.codigo_inventario)
    );
  }

  private validarOrdenesActualizadas(): boolean {
    if (this.cargando || !this.ordenesCargadas) {
      this.errorMessage = 'Actualiza las órdenes antes de ejecutar una acción.';
      return false;
    }

    return true;
  }

  private ejecutarAccionOrden<T>(
    ordenId: number,
    solicitud: Observable<T>,
    mensajeExito: string
  ): void {
    this.errorMessage = '';
    this.successMessage = '';
    this.accionesEnCurso[ordenId] = true;

    solicitud.subscribe({
      next: () => {
        this.accionesEnCurso[ordenId] = false;
        this.successMessage = mensajeExito;
        this.cargarOrdenes();
        this.cargarEquipos();
        this.cdr.detectChanges();
      },
      error: (error) => {
        this.accionesEnCurso[ordenId] = false;
        this.errorMessage =
          error.error?.error ||
          error.error?.detail ||
          error.error?.mensaje ||
          'No se pudo completar la acción de la orden.';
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
