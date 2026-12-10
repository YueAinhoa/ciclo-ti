import { ChangeDetectorRef, Component, OnInit, inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { RouterLink } from '@angular/router';
import { Core, DashboardResumen } from '../../core/services/core';

@Component({
  selector: 'app-dashboard',
  imports: [CommonModule, RouterLink],
  templateUrl: './dashboard.html',
  styleUrl: './dashboard.scss'
})
export class Dashboard implements OnInit {
  private core = inject(Core);
  private cdr = inject(ChangeDetectorRef);

  resumen: DashboardResumen | null = null;
  cargando = true;
  error = '';

  ngOnInit(): void {
    this.cargarResumen();
  }


  cargarResumen(): void {
    this.cargando = true;
    this.error = '';

    this.core.obtenerResumenDashboard().subscribe({
      next: (resumen) => {
        this.resumen = resumen;
        this.cargando = false;
        this.cdr.detectChanges();
      },
      error: () => {
        this.resumen = null;
        this.cargando = false;
        this.error = 'No se pudieron cargar los indicadores del dashboard.';
        this.cdr.detectChanges();
      }
    });
  }
}