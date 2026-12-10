from rest_framework import serializers
from .models import TipoEquipo, Equipo, Asignacion


class TipoEquipoSerializer(serializers.ModelSerializer):
    class Meta:
        model = TipoEquipo
        fields = '__all__'


class EquipoSerializer(serializers.ModelSerializer):
    estado = serializers.ChoiceField(
        choices=Equipo.Estado.choices,
        read_only=True
    )

    def validate(self, attrs):
        if (
            self.instance is not None
            and 'estado' in self.initial_data
            and self.initial_data['estado'] != self.instance.estado
        ):
            raise serializers.ValidationError({
                'estado': (
                    'El estado solo puede cambiarse mediante el flujo '
                    'correspondiente.'
                )
            })
        return attrs

    def validate_codigo_inventario(self, value):
        import re

        if not re.fullmatch(r'[A-Z]{3}-\d{3}', value):
            raise serializers.ValidationError(
                'El código debe tener el formato AAA-000, por ejemplo LAP-014.'
            )

        return value

    def validate_costo_adquisicion(self, value):
        if value <= 0:
            raise serializers.ValidationError(
                'El costo de adquisición debe ser mayor que cero.'
            )

        return value

    def validate_fecha_adquisicion(self, value):
        from datetime import date

        if value > date.today():
            raise serializers.ValidationError(
                'La fecha de adquisición no puede ser futura.'
            )

        return value

    def validate_salud_bateria(self, value):
        if not 0 <= value <= 100:
            raise serializers.ValidationError(
                'La salud de la batería debe estar entre 0 y 100.'
            )

        return value

    class Meta:
        model = Equipo
        fields = '__all__'


class AsignacionSerializer(serializers.ModelSerializer):

    def validate(self, data):
        equipo = data.get(
            'equipo',
            getattr(self.instance, 'equipo', None)
        )
        colaborador = data.get(
            'colaborador',
            getattr(self.instance, 'colaborador', None)
        )

        fecha_inicio = data.get(
            'fecha_inicio',
            getattr(self.instance, 'fecha_inicio', None)
        )

        fecha_fin = data.get(
            'fecha_fin',
            getattr(self.instance, 'fecha_fin', None)
        )

        vigente = data.get(
            'vigente',
            getattr(self.instance, 'vigente', True)
        )

        if self.instance:
            if vigente != self.instance.vigente:
                message = (
                    'No se puede reactivar una asignación finalizada '
                    'mediante una edición ordinaria.'
                    if not self.instance.vigente and vigente
                    else 'El estado de la asignación no se puede cambiar '
                    'mediante una edición ordinaria.'
                )
                raise serializers.ValidationError({'vigente': message})

            if fecha_fin != self.instance.fecha_fin:
                raise serializers.ValidationError({
                    'fecha_fin': (
                        'La fecha de finalización no se puede cambiar '
                        'mediante una edición ordinaria.'
                    )
                })
        elif not vigente or fecha_fin is not None:
            raise serializers.ValidationError({
                'vigente': 'Las nuevas asignaciones deben registrarse vigentes.'
            })

        if colaborador and (
            not colaborador.is_active
            or colaborador.rol.nombre != 'Colaborador'
        ):
            raise serializers.ValidationError({
                'colaborador': (
                    'El colaborador debe estar activo y tener el rol '
                    'Colaborador.'
                )
            })

        equipo_activo = equipo and equipo.estado == Equipo.Estado.ACTIVO
        es_equipo_historico_actual = (
            self.instance is not None
            and not self.instance.vigente
            and equipo is not None
            and equipo.pk == self.instance.equipo_id
        )
        if not equipo_activo and not es_equipo_historico_actual:
            raise serializers.ValidationError({
                'equipo': 'Solo se pueden asignar equipos en estado Activo.'
            })

        if vigente:
            asignaciones_existentes = Asignacion.objects.filter(vigente=True)
            if self.instance:
                asignaciones_existentes = asignaciones_existentes.exclude(
                    pk=self.instance.pk
                )

            if equipo and asignaciones_existentes.filter(equipo=equipo).exists():
                raise serializers.ValidationError({
                    'equipo': 'Este equipo ya tiene una asignación vigente.'
                })

            if (
                colaborador
                and asignaciones_existentes.filter(
                    colaborador=colaborador
                ).exists()
            ):
                raise serializers.ValidationError({
                    'colaborador': (
                        'Este colaborador ya tiene una asignación vigente.'
                    )
                })

        if fecha_inicio and fecha_fin and fecha_fin < fecha_inicio:
            raise serializers.ValidationError({
                'fecha_fin': 'La fecha de fin no puede ser anterior a la fecha de inicio.'
            })

        return data

    class Meta:
        model = Asignacion
        fields = '__all__'
        validators = []