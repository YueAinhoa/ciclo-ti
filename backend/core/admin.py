
from django.contrib import admin
from .models import ConfiguracionMotorSalud


@admin.register(ConfiguracionMotorSalud)
class ConfiguracionMotorSaludAdmin(admin.ModelAdmin):

    fieldsets = (
        ('Antigüedad', {
            'fields': ('penalizacion_edad_maxima',)
        }),
        ('Fallas', {
            'fields': (
                'puntos_falla_leve',
                'puntos_falla_grave',
                'puntos_falla_critica',
                'penalizacion_por_punto_falla',
                'penalizacion_fallas_maxima',
            )
        }),
        ('Costos de reparación', {
            'fields': (
                'penalizacion_costo_maxima',
                'proporcion_costo_limite',
            )
        }),
        ('Componentes', {
            'fields': (
                'penalizacion_bateria_maxima',
                'penalizacion_hdd',
            )
        }),
        ('Incidentes eléctricos', {
            'fields': (
                'penalizacion_por_incidente',
                'penalizacion_electrica_maxima',
            )
        }),
        ('Clasificación', {
            'fields': (
                'umbral_saludable',
                'umbral_vigilancia',
            )
        }),
    )

    def has_add_permission(self, request):
        return not ConfiguracionMotorSalud.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False
