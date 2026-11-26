
from rest_framework import serializers
from .models import OrdenMantenimiento
from equipos.models import Equipo
from .models import OrdenMantenimiento, Falla



class ResultadoSaludSerializer(serializers.Serializer):
    equipo = serializers.CharField()
    indice_salud = serializers.FloatField()
    nivel = serializers.CharField()
    recomendacion = serializers.CharField()
    detalle = serializers.DictField()
    alertas = serializers.DictField()


class RecomendacionEquipoSerializer(serializers.Serializer):
    equipo = serializers.CharField()
    equipo_id = serializers.IntegerField()
    indice_salud = serializers.FloatField()
    sobredimensionamiento = serializers.FloatField()
    ajuste = serializers.FloatField()
    puntaje = serializers.FloatField()
    explicacion = serializers.CharField()

class CrearOrdenMantenimientoSerializer(serializers.Serializer):
    equipo_id = serializers.PrimaryKeyRelatedField(
        queryset=Equipo.objects.all(),
        source='equipo'
    )
    origen = serializers.ChoiceField(
        choices=OrdenMantenimiento.Origen.choices
    )
    descripcion = serializers.CharField(
        required=False,
        allow_blank=True
    )


class OrdenMantenimientoSerializer(serializers.ModelSerializer):
    equipo = serializers.StringRelatedField()

    class Meta:
        model = OrdenMantenimiento
        fields = [
            'id',
            'equipo',
            'tecnico',
            'origen',
            'estado',
            'descripcion',
            'fecha_generacion',
            'fecha_asignacion',
            'fecha_cierre',
        ]
        read_only_fields = fields

class FallaSerializer(serializers.ModelSerializer):

    orden_id = serializers.PrimaryKeyRelatedField(
        queryset=OrdenMantenimiento.objects.all(),
        source='orden'
    )

    class Meta:
        model = Falla
        fields = [
            'id',
            'orden_id',
            'severidad',
            'descripcion',
            'fecha_falla',
        ]
        read_only_fields = ['id']