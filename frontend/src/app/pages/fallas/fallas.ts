
import { Component, OnInit, inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { Core, Falla, OrdenMantenimiento } from '../../core/services/core';

@Component({
  selector: 'app-fallas',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './fallas.html',
  styleUrl: './fallas.scss'
})
export class Fallas implements OnInit {

  private core = inject(Core);

  fallas: Falla[] = [];
  ordenes: OrdenMantenimiento[] = [];

  nuevaFalla = {
    orden_id: 0,
    severidad: 'LEVE',
    descripcion: '',
    fecha_falla: new Date().toISOString().substring(0, 10)
  };

  mensaje = '';
  tipoMensaje = '';
  cargando = false;

  ngOnInit(): void {
    this.cargarOrdenes();
    this.cargarFallas();
  }

  // Consultar órdenes disponibles
  cargarOrdenes(): void {
    this.core.obtenerOrdenes().subscribe({
      next: (respuesta) => {
        this.ordenes = respuesta.filter(
          orden => orden.estado !== 'CERRADA'
        );
      },
      error: (error) => {
        console.error('Error al cargar órdenes:', error);
      }
    });
  }

  // Consultar fallas registradas
  cargarFallas(): void {
    this.core.obtenerFallas().subscribe({
      next: (respuesta) => {
        this.fallas = respuesta;
      },
      error: (error) => {
        console.error('Error al cargar fallas:', error);
        this.mensaje = 'No se pudieron cargar las fallas.';
        this.tipoMensaje = 'error';
      }
    });
  }

  // Registrar una nueva falla
  registrarFalla(): void {

    if (
      !this.nuevaFalla.orden_id ||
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
          fecha_falla: new Date().toISOString().substring(0, 10)
        };

        this.cargando = false;
      },
      error: (error) => {
        console.error('Error al registrar falla:', error);
        this.mensaje = 'No se pudo registrar la falla.';
        this.tipoMensaje = 'error';
        this.cargando = false;
      }
    });
  }
}
