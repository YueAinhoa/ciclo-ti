from rest_framework import serializers
from .models import OrdenMantenimiento, Falla, IncidenteElectrico
from equipos.models import Equipo, Asignacion
from usuarios.models import Usuario, Area, PerfilPuesto
class ResultadoSaludSerializer(serializers.Serializer):
    equipo = serializers.CharField()
    indice_salud = serializers.FloatField()
    nivel = serializers.CharField()
    recomendacion = serializers.CharField()
    detalle = serializers.DictField()
    alertas = serializers.DictField()
from .models import (
    OrdenMantenimiento,
    Falla,
    IncidenteElectrico,
    Repuesto,
    RepuestoOrden,
    Dictamen,
    RevisionDictamen,
    SolicitudBaja,
    SolicitudCambioEquipo
)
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
class IncidenteElectricoSerializer(serializers.ModelSerializer):

    equipo_id = serializers.PrimaryKeyRelatedField(
        queryset=Equipo.objects.all(),
        source='equipo'
    )

    class Meta:
        model = IncidenteElectrico
        fields = [
            'id',
            'equipo_id',
            'descripcion',
            'fecha_incidente',
        ]
        read_only_fields = ['id']

    def validate_equipo_id(self, equipo):
        if equipo.estado == Equipo.Estado.DADO_DE_BAJA:
            raise serializers.ValidationError(
                'No se pueden registrar incidentes en equipos dados de baja.'
            )

        return equipo


class RepuestoSerializer(serializers.ModelSerializer):
    class Meta:
        model = Repuesto
        fields = ['id', 'nombre', 'descripcion', 'activo']
        read_only_fields = ['id']


class RepuestoOrdenSerializer(serializers.ModelSerializer):

    orden_id = serializers.PrimaryKeyRelatedField(
        queryset=OrdenMantenimiento.objects.all(),
        source='orden'
    )

    repuesto_id = serializers.PrimaryKeyRelatedField(
        queryset=Repuesto.objects.filter(activo=True),
        source='repuesto'
    )

    subtotal = serializers.ReadOnlyField()

    class Meta:
        model = RepuestoOrden
        fields = [
            'id',
            'orden_id',
            'repuesto_id',
            'cantidad',
            'costo_unitario',
            'subtotal',
        ]
        read_only_fields = ['id', 'subtotal']

    def validate_cantidad(self, value):
        if value <= 0:
            raise serializers.ValidationError(
                'La cantidad debe ser mayor que cero.'
            )
        return value

    def validate_costo_unitario(self, value):
        if value < 0:
            raise serializers.ValidationError(
                'El costo unitario no puede ser negativo.'
            )
        return value
class RevisionDictamenSerializer(serializers.ModelSerializer):
    class Meta:
        model = RevisionDictamen
        fields = [
            'version',
            'decision_sistema',
            'decision_tecnico',
            'observacion',
            'fecha_emision',
            'usuario',
        ]
        read_only_fields = fields


class DictamenSerializer(serializers.ModelSerializer):

    orden_id = serializers.PrimaryKeyRelatedField(
        queryset=OrdenMantenimiento.objects.all(),
        source='orden'
    )
    versiones_anteriores = serializers.SerializerMethodField()

    class Meta:
        model = Dictamen
        fields = [
            'id',
            'orden_id',
            'decision_sistema',
            'decision_tecnico',
            'observacion',
            'fecha_emision',
            'version',
            'versiones_anteriores',
        ]
        read_only_fields = [
            'id',
            'fecha_emision',
            'decision_sistema',
            'version',
            'versiones_anteriores',
        ]

    def get_versiones_anteriores(self, obj):
        revisiones = [
            revision
            for revision in obj.revisiones.all()
            if revision.version < obj.version
        ]
        return RevisionDictamenSerializer(revisiones, many=True).data


class OrdenDictamenHistorialSerializer(serializers.ModelSerializer):
    equipo = serializers.StringRelatedField()

    class Meta:
        model = OrdenMantenimiento
        fields = ['id', 'equipo', 'estado']
        read_only_fields = fields


class DictamenHistorialSerializer(DictamenSerializer):
    orden = OrdenDictamenHistorialSerializer(read_only=True)

    class Meta(DictamenSerializer.Meta):
        fields = [*DictamenSerializer.Meta.fields, 'orden']
        read_only_fields = fields


class RevisarDictamenSerializer(serializers.Serializer):
    decision_tecnico = serializers.ChoiceField(
        choices=Dictamen.Decision.choices
    )
    observacion = serializers.CharField()


class SolicitudBajaSerializer(serializers.ModelSerializer):

    orden_id = serializers.PrimaryKeyRelatedField(
        queryset=OrdenMantenimiento.objects.all(),
        source='orden'
    )

    responsable_borrado_id = serializers.PrimaryKeyRelatedField(
        queryset=Usuario.objects.all(),
        source='responsable_borrado',
        required=False,
        allow_null=True
    )

    class Meta:
        model = SolicitudBaja
        fields = [
            'id',
            'orden_id',
            'estado',
            'motivo',
            'observacion_admin',
            'fecha_solicitud',
            'fecha_resolucion',
            'metodo_borrado',
            'fecha_borrado',
            'responsable_borrado_id',
        ]
        read_only_fields = [
            'id',
            'estado',
            'observacion_admin',
            'fecha_solicitud',
            'fecha_resolucion',
        ]
        validators = []


class SolicitudCambioEquipoSerializer(serializers.ModelSerializer):

    orden_id = serializers.PrimaryKeyRelatedField(
        queryset=OrdenMantenimiento.objects.all(),
        source='orden',
        required=False,
        allow_null=True
    )
    solicitante_id = serializers.PrimaryKeyRelatedField(
    queryset=Usuario.objects.filter(is_active=True),
    source='solicitante'
    )

    equipo_actual_id = serializers.PrimaryKeyRelatedField(
        queryset=Equipo.objects.all(),
        source='equipo_actual'
    )

    area_destino_id = serializers.PrimaryKeyRelatedField(
        queryset=Area.objects.all(),
        source='area_destino',
        required=False,
        allow_null=True
    )

    perfil_destino_id = serializers.PrimaryKeyRelatedField(
        queryset=PerfilPuesto.objects.all(),
        source='perfil_destino'
    )

    equipo_seleccionado_id = serializers.PrimaryKeyRelatedField(
        queryset=Equipo.objects.all(),
        source='equipo_seleccionado',
        required=False,
        allow_null=True
    )

    class Meta:
        model = SolicitudCambioEquipo
        fields = [
            'id',
            'orden_id',
            'solicitante_id',
            'equipo_actual_id',
            'area_destino_id',
            'perfil_destino_id',
            'equipo_seleccionado_id',
            'motivo',
            'estado',
            'observacion_admin',
            'fecha_solicitud',
            'fecha_resolucion',
        ]
        read_only_fields = [
        'id', 'estado', 'observacion_admin',
        'fecha_solicitud', 'fecha_resolucion',
        ]
        validators = []

    def validate(self, attrs):
        solicitante = attrs.get('solicitante')
        equipo_actual = attrs.get('equipo_actual')

        tiene_asignacion = Asignacion.objects.filter(
            colaborador=solicitante,
            equipo=equipo_actual,
            vigente=True
        ).exists()

        if not tiene_asignacion:
            raise serializers.ValidationError({
                'equipo_actual_id': (
                    'El equipo actual no esta asignado al colaborador seleccionado.'
                )
            })
        return attrs