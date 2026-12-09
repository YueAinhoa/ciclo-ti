from django.urls import path
from .views import (
    SaludEquipoAPIView,
    RecomendacionesEquiposAPIView,
    OrdenesMantenimientoAPIView,
    FallasAPIView,
    PriorizacionOrdenesAPIView
)
urlpatterns = [
    path(
        'salud/<int:equipo_id>/',
        SaludEquipoAPIView.as_view(),
        name='core-salud-equipo'
    ),
    path(
        'recomendaciones/',
        RecomendacionesEquiposAPIView.as_view(),
        name='core-recomendaciones'
    ),
    path(
        'ordenes/',
        OrdenesMantenimientoAPIView.as_view(),
        name='core-ordenes'
    ),
    path(
        'fallas/',
        FallasAPIView.as_view(),
        name='core-fallas'
    ),
    path(
        'priorizacion/',
        PriorizacionOrdenesAPIView.as_view(),
        name='core-priorizacion'
    ),
]