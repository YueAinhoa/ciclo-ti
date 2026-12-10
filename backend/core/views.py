from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, viewsets
from .models import (
    Dictamen,
    OrdenMantenimiento,
    Falla,
    IncidenteElectrico,
    Repuesto,
)
from .services import generar_orden_mantenimiento
from usuarios.models import Area, Usuario
from django.db import IntegrityError, connection, transaction
from django.utils import timezone
from .services import asignar_tecnico_orden
from .serializers import (
    CrearOrdenMantenimientoSerializer,
    OrdenMantenimientoSerializer,
    FallaSerializer,
    ResultadoSaludSerializer,
    RecomendacionEquipoSerializer,
    DictamenSerializer,
    DictamenHistorialSerializer,
    RevisarDictamenSerializer,
    IncidenteElectricoSerializer,
    RepuestoSerializer,
    SolicitudBajaSerializer,
    SolicitudCambioEquipoSerializer
)
from equipos.models import Equipo, Asignacion
from usuarios.models import PerfilPuesto
from usuarios.permissions import IsAdministradorTI, IsColaborador
from .services import (
    calcular_indice_salud,
    calcular_decision_sistema,
    recomendar_equipos,
    priorizar_ordenes_mantenimiento,
    iniciar_diagnostico_orden,
    finalizar_reparacion,
    revisar_dictamen
)

from .serializers import (
    ResultadoSaludSerializer,
    RecomendacionEquipoSerializer,
    IncidenteElectricoSerializer,
    RepuestoOrdenSerializer
)
from .models import (
    OrdenMantenimiento,
    Falla,
    IncidenteElectrico,
    RepuestoOrden,
    RevisionDictamen,
    HistorialEquipo,
    SolicitudBaja,
    SolicitudCambioEquipo
)


def _is_expected_unique_violation(error, constraint_name, sqlite_columns):
    cause = error.__cause__
    diagnostic = getattr(cause, 'diag', None)
    actual_constraint = getattr(diagnostic, 'constraint_name', None)
    if actual_constraint is not None:
        return actual_constraint == constraint_name

    return (
        connection.vendor == 'sqlite'
        and str(cause) == (
            f'UNIQUE constraint failed: {", ".join(sqlite_columns)}'
        )
    )


class DashboardResumenAPIView(APIView):
    permission_classes = [IsAdministradorTI]

    def get(self, request):
        return Response({
            'usuarios': Usuario.objects.count(),
            'equipos': Equipo.objects.count(),
            'asignaciones_vigentes': Asignacion.objects.filter(
                vigente=True
            ).count(),
            'areas': Area.objects.count(),
        })


class SaludEquipoAPIView(APIView):
    permission_classes = [IsAdministradorTI]

    def get(self, request, equipo_id):
        try:
            equipo = Equipo.objects.get(pk=equipo_id)
            resultado = calcular_indice_salud(equipo)

            serializer = ResultadoSaludSerializer(resultado)
            return Response(serializer.data)

        except Equipo.DoesNotExist:
            return Response(
                {'error': 'El equipo no existe.'},
                status=status.HTTP_404_NOT_FOUND
            )

        except ValueError as error:
            return Response(
                {'error': str(error)},
                status=status.HTTP_400_BAD_REQUEST
            )


class RecomendacionesEquiposAPIView(APIView):
    permission_classes = [IsAdministradorTI]

    def get(self, request):
        perfil_id = request.query_params.get('perfil')
        equipo_actual_id = request.query_params.get('equipo_actual')

        if not perfil_id:
            return Response(
                {'error': 'Debes indicar el ID del perfil.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            perfil = PerfilPuesto.objects.get(pk=perfil_id)

            equipo_actual = None
            if equipo_actual_id:
                equipo_actual = Equipo.objects.get(pk=equipo_actual_id)

            resultados = recomendar_equipos(perfil, equipo_actual)

            serializer = RecomendacionEquipoSerializer(
                resultados,
                many=True
            )

            return Response(serializer.data)

        except PerfilPuesto.DoesNotExist:
            return Response(
                {'error': 'El perfil indicado no existe.'},
                status=status.HTTP_404_NOT_FOUND
            )

        except Equipo.DoesNotExist:
            return Response(
                {'error': 'El equipo actual indicado no existe.'},
                status=status.HTTP_404_NOT_FOUND
            )

        except ValueError as error:
            return Response(
                {'error': str(error)},
                status=status.HTTP_400_BAD_REQUEST
            )

class OrdenesMantenimientoAPIView(APIView):
    permission_classes = [IsAdministradorTI]

    def get(self, request):
        ordenes = OrdenMantenimiento.objects.select_related(
            'equipo',
            'tecnico'
        ).order_by('-fecha_generacion')

        serializer = OrdenMantenimientoSerializer(
            ordenes,
            many=True
        )

        return Response(serializer.data)

    def post(self, request):
        serializer = CrearOrdenMantenimientoSerializer(
            data=request.data
        )

        if serializer.is_valid():
            datos = serializer.validated_data

            try:
                orden = generar_orden_mantenimiento(
                    equipo=datos['equipo'],
                    origen=datos['origen'],
                    descripcion=datos.get('descripcion', '')
                )

                respuesta = OrdenMantenimientoSerializer(orden)

                return Response(
                    respuesta.data,
                    status=status.HTTP_201_CREATED
                )

            except ValueError as error:
                return Response(
                    {'error': str(error)},
                    status=status.HTTP_400_BAD_REQUEST
                )

        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST
        )

class FallasAPIView(APIView):
    permission_classes = [IsAdministradorTI]

    def get(self, request):
        fallas = Falla.objects.select_related(
            'orden',
            'orden__equipo'
        ).all()

        serializer = FallaSerializer(fallas, many=True)

        return Response(serializer.data)

    def post(self, request):
        serializer = FallaSerializer(data=request.data)

        if serializer.is_valid():
            orden = serializer.validated_data['orden']

            if orden.estado != OrdenMantenimiento.Estado.EN_DIAGNOSTICO:
                return Response(
                    {
                        'error': 'Solo se pueden registrar fallas en órdenes en diagnóstico.'
                    },
                    status=status.HTTP_400_BAD_REQUEST
                )

            falla = serializer.save()

            respuesta = FallaSerializer(falla)

            return Response(
                respuesta.data,
                status=status.HTTP_201_CREATED
            )

        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST
        )
class PriorizacionOrdenesAPIView(APIView):
    permission_classes = [IsAdministradorTI]

    def get(self, request):
        try:
            resultados = priorizar_ordenes_mantenimiento()

            return Response(resultados)

        except (ValueError, TypeError, ZeroDivisionError) as error:
            return Response(
                {'error': str(error)},
                status=status.HTTP_400_BAD_REQUEST
            )
class AsignarTecnicoOrdenAPIView(APIView):
    permission_classes = [IsAdministradorTI]

    def post(self, request, orden_id):
        tecnico_id = request.data.get('tecnico_id')

        if not tecnico_id:
            return Response(
                {'error': 'Debes indicar el ID del técnico.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            orden = OrdenMantenimiento.objects.get(pk=orden_id)
            tecnico = Usuario.objects.get(pk=tecnico_id)

            orden = asignar_tecnico_orden(orden, tecnico)

            serializer = OrdenMantenimientoSerializer(orden)

            return Response(serializer.data)

        except OrdenMantenimiento.DoesNotExist:
            return Response(
                {'error': 'La orden no existe.'},
                status=status.HTTP_404_NOT_FOUND
            )

        except Usuario.DoesNotExist:
            return Response(
                {'error': 'El técnico indicado no existe.'},
                status=status.HTTP_404_NOT_FOUND
            )

        except ValueError as error:
            return Response(
                {'error': str(error)},
                status=status.HTTP_400_BAD_REQUEST
            )
class IniciarDiagnosticoOrdenAPIView(APIView):
    permission_classes = [IsAdministradorTI]

    def post(self, request, orden_id):
        try:
            orden = OrdenMantenimiento.objects.get(pk=orden_id)

            orden = iniciar_diagnostico_orden(orden)

            serializer = OrdenMantenimientoSerializer(orden)

            return Response(serializer.data)

        except OrdenMantenimiento.DoesNotExist:
            return Response(
                {'error': 'La orden no existe.'},
                status=status.HTTP_404_NOT_FOUND
            )

        except ValueError as error:
            return Response(
                {'error': str(error)},
                status=status.HTTP_400_BAD_REQUEST
            )
class IncidentesElectricosAPIView(APIView):
    permission_classes = [IsAdministradorTI]

    def get(self, request):
        incidentes = IncidenteElectrico.objects.select_related(
            'equipo'
        ).all()

        serializer = IncidenteElectricoSerializer(
            incidentes,
            many=True
        )

        return Response(serializer.data)

    def post(self, request):
        serializer = IncidenteElectricoSerializer(data=request.data)

        if serializer.is_valid():
            incidente = serializer.save()

            return Response(
                IncidenteElectricoSerializer(incidente).data,
                status=status.HTTP_201_CREATED
            )

        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST
        )
class RepuestosOrdenAPIView(APIView):
    permission_classes = [IsAdministradorTI]

    def get(self, request):
        repuestos = RepuestoOrden.objects.select_related(
            'orden',
            'repuesto'
        ).all()

        serializer = RepuestoOrdenSerializer(
            repuestos,
            many=True
        )

        return Response(serializer.data)

    def post(self, request):
        serializer = RepuestoOrdenSerializer(data=request.data)

        if serializer.is_valid():
            orden = serializer.validated_data['orden']

            if orden.estado != OrdenMantenimiento.Estado.EN_DIAGNOSTICO:
                return Response(
                    {
                        'error': 'Solo se pueden registrar repuestos en órdenes en diagnóstico.'
                    },
                    status=status.HTTP_400_BAD_REQUEST
                )

            repuesto = serializer.save()

            return Response(
                RepuestoOrdenSerializer(repuesto).data,
                status=status.HTTP_201_CREATED
            )

        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST
        )


class RepuestoViewSet(viewsets.ModelViewSet):
    queryset = Repuesto.objects.all()
    serializer_class = RepuestoSerializer
    permission_classes = [IsAdministradorTI]

    def perform_destroy(self, instance):
        instance.activo = False
        instance.save(update_fields=['activo'])


class DictamenOrdenAPIView(APIView):
    permission_classes = [IsAdministradorTI]

    def get(self, request, orden_id):
        try:
            orden = OrdenMantenimiento.objects.get(pk=orden_id)
            dictamen = Dictamen.objects.get(orden=orden)

            serializer = DictamenSerializer(dictamen)
            return Response(serializer.data)

        except OrdenMantenimiento.DoesNotExist:
            return Response(
                {'error': 'La orden no existe.'},
                status=status.HTTP_404_NOT_FOUND
            )

        except Dictamen.DoesNotExist:
            return Response(
                {'error': 'La orden todavía no tiene un dictamen.'},
                status=status.HTTP_404_NOT_FOUND
            )
    def post(self, request, orden_id):
        try:
            orden = OrdenMantenimiento.objects.get(pk=orden_id)

            if orden.estado != OrdenMantenimiento.Estado.EN_DIAGNOSTICO:
                return Response(
                    {'error': 'Solo se puede emitir un dictamen para órdenes en diagnóstico.'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            if Dictamen.objects.filter(orden=orden).exists():
                return Response(
                    {'error': 'Esta orden ya tiene un dictamen.'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            datos = request.data.copy()
            datos.pop('decision_sistema', None)
            datos.pop('orden_id', None)
            datos['orden_id'] = orden.id

            serializer = DictamenSerializer(data=datos)

            if serializer.is_valid():
                decision_sistema = calcular_decision_sistema(orden)

                with transaction.atomic():
                    dictamen = serializer.save(
                        orden=orden,
                        decision_sistema=decision_sistema
                    )

                    RevisionDictamen.objects.create(
                        dictamen=dictamen,
                        version=dictamen.version,
                        decision_sistema=dictamen.decision_sistema,
                        decision_tecnico=dictamen.decision_tecnico,
                        observacion=dictamen.observacion,
                        fecha_emision=dictamen.fecha_emision,
                        usuario=request.user,
                    )

                return Response(
                    DictamenSerializer(dictamen).data,
                    status=status.HTTP_201_CREATED
                )

            return Response(
                serializer.errors,
                status=status.HTTP_400_BAD_REQUEST
            )

        except OrdenMantenimiento.DoesNotExist:
            return Response(
                {'error': 'La orden no existe.'},
                status=status.HTTP_404_NOT_FOUND
            )

    def patch(self, request, orden_id):
        datos = {
            campo: request.data[campo]
            for campo in ('decision_tecnico', 'observacion')
            if campo in request.data
        }
        serializer = RevisarDictamenSerializer(data=datos)

        if not serializer.is_valid():
            return Response(
                serializer.errors,
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            dictamen = revisar_dictamen(
                orden_id=orden_id,
                decision_tecnico=serializer.validated_data[
                    'decision_tecnico'
                ],
                observacion=serializer.validated_data['observacion'],
                usuario=request.user,
            )

            return Response(DictamenSerializer(dictamen).data)

        except OrdenMantenimiento.DoesNotExist:
            return Response(
                {'error': 'La orden no existe.'},
                status=status.HTTP_404_NOT_FOUND
            )

        except Dictamen.DoesNotExist:
            return Response(
                {'error': 'La orden todavía no tiene un dictamen.'},
                status=status.HTTP_404_NOT_FOUND
            )

        except ValueError as error:
            return Response(
                {'error': str(error)},
                status=status.HTTP_400_BAD_REQUEST
            )


class DictamenesHistorialAPIView(APIView):
    permission_classes = [IsAdministradorTI]

    def get(self, request):
        dictamenes = (
            Dictamen.objects
            .select_related('orden__equipo')
            .prefetch_related('revisiones')
        )
        serializer = DictamenHistorialSerializer(dictamenes, many=True)
        return Response(serializer.data)


class FinalizarReparacionAPIView(APIView):
    permission_classes = [IsAdministradorTI]

    def post(self, request, orden_id):
        try:
            orden = OrdenMantenimiento.objects.get(pk=orden_id)

            orden = finalizar_reparacion(
                orden=orden,
                usuario=request.user
            )

            return Response(
                {
                    'mensaje': 'La reparación finalizó correctamente.',
                    'orden_id': orden.id,
                    'estado_orden': orden.estado,
                    'estado_equipo': orden.equipo.estado,
                    'ultima_fecha_mantenimiento': (
                        orden.equipo.ultima_fecha_mantenimiento
                    ),
                    'proxima_fecha_mantenimiento': (
                        orden.equipo.proxima_fecha_mantenimiento
                    )
                },
                status=status.HTTP_200_OK
            )

        except OrdenMantenimiento.DoesNotExist:
            return Response(
                {'error': 'La orden no existe.'},
                status=status.HTTP_404_NOT_FOUND
            )

        except ValueError as error:
            return Response(
                {'error': str(error)},
                status=status.HTTP_400_BAD_REQUEST
            )
class HistorialEquipoAPIView(APIView):
    permission_classes = [IsAdministradorTI]

    def get(self, request, equipo_id):
        if not Equipo.objects.filter(pk=equipo_id).exists():
            return Response(
                {'error': 'El equipo no existe.'},
                status=status.HTTP_404_NOT_FOUND
            )

        registros = HistorialEquipo.objects.filter(
            equipo_id=equipo_id
        ).select_related('equipo', 'usuario').order_by('-fecha_cambio')

        historial = [
            {
                'id': registro.id,
                'equipo': registro.equipo.codigo_inventario,
                'usuario': (
                    f'{registro.usuario.nombre} '
                    f'{registro.usuario.apellido}'
                ),
                'estado_anterior': registro.estado_anterior,
                'estado_nuevo': registro.estado_nuevo,
                'fecha_cambio': registro.fecha_cambio,
                'observacion': registro.observacion,
            }
            for registro in registros
        ]

        return Response(historial, status=status.HTTP_200_OK)
class SolicitudesBajaAPIView(APIView):
    permission_classes = [IsAdministradorTI]

    def get(self, request):
        solicitudes = SolicitudBaja.objects.select_related(
            'orden',
            'orden__equipo',
            'responsable_borrado'
        ).all()

        serializer = SolicitudBajaSerializer(
            solicitudes,
            many=True
        )
        return Response(serializer.data)

    def post(self, request):
        serializer = SolicitudBajaSerializer(data=request.data)

        if not serializer.is_valid():
            return Response(
                serializer.errors,
                status=status.HTTP_400_BAD_REQUEST
            )

        orden = serializer.validated_data['orden']

        if orden.estado != OrdenMantenimiento.Estado.EN_DIAGNOSTICO:
            return Response(
                {'error': 'La orden debe estar en diagnostico.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        if not Dictamen.objects.filter(
            orden=orden,
            decision_tecnico='SOLICITAR_BAJA'
        ).exists():
            return Response(
                {'error': 'La orden no tiene un dictamen de solicitud de baja.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        if SolicitudBaja.objects.filter(
            orden=orden,
            estado=SolicitudBaja.Estado.PENDIENTE
        ).exists():
            return Response(
                {'error': 'Ya existe una solicitud de baja pendiente para esta orden.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        es_reintento = SolicitudBaja.objects.filter(
            orden=orden,
            estado=SolicitudBaja.Estado.RECHAZADA
        ).exists()

        try:
            with transaction.atomic():
                solicitud = serializer.save()

                if not es_reintento:
                    equipo = orden.equipo
                    estado_anterior = equipo.estado
                    equipo.estado = Equipo.Estado.BAJA_SOLICITADA
                    equipo.save(update_fields=['estado'])

                    HistorialEquipo.objects.create(
                        equipo=equipo,
                        usuario=request.user,
                        estado_anterior=estado_anterior,
                        estado_nuevo=equipo.estado,
                        observacion=(
                            f'Solicitud de baja creada. Orden #{orden.id}.'
                        )
                    )
        except IntegrityError as error:
            if not _is_expected_unique_violation(
                error,
                'uniq_baja_pending_orden',
                ('core_solicitudbaja.orden_id',)
            ):
                raise
            return Response(
                {'error': 'Ya existe una solicitud de baja pendiente para esta orden.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        return Response(
            SolicitudBajaSerializer(solicitud).data,
            status=status.HTTP_201_CREATED
        )
class ResolverSolicitudBajaAPIView(APIView):
    permission_classes = [IsAdministradorTI]

    @transaction.atomic
    def post(self, request, solicitud_id):
        try:
            solicitud = SolicitudBaja.objects.select_for_update().select_related(
                'orden__equipo'
            ).get(pk=solicitud_id)

            if solicitud.estado != SolicitudBaja.Estado.PENDIENTE:
                return Response(
                    {'error': 'La solicitud ya fue resuelta.'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            decision = request.data.get('estado')
            observacion = request.data.get('observacion_admin', '')

            if decision not in [
                SolicitudBaja.Estado.APROBADA,
                SolicitudBaja.Estado.RECHAZADA
            ]:
                return Response(
                    {'error': 'La decisión debe ser APROBADA o RECHAZADA.'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            equipo = solicitud.orden.equipo
            orden = solicitud.orden

            if decision == SolicitudBaja.Estado.APROBADA:
                if equipo.contiene_datos:
                    datos_borrado = {
                        'metodo_borrado': request.data.get('metodo_borrado'),
                        'fecha_borrado': request.data.get('fecha_borrado'),
                        'responsable_borrado_id': request.data.get(
                            'responsable_borrado_id'
                        )
                    }

                    if not all(datos_borrado.values()):
                        return Response(
                            {'error': 'El equipo contiene datos. Debes registrar el método, fecha y responsable del borrado seguro.'},
                            status=status.HTTP_400_BAD_REQUEST
                        )

                    serializer = SolicitudBajaSerializer(
                        solicitud,
                        data=datos_borrado,
                        partial=True
                    )

                    if not serializer.is_valid():
                        return Response(
                            serializer.errors,
                            status=status.HTTP_400_BAD_REQUEST
                        )

                else:
                    serializer = None

            else:
                serializer = None

            with transaction.atomic():
                if serializer:
                    serializer.save()

                estado_anterior = equipo.estado

                solicitud.estado = decision
                solicitud.observacion_admin = observacion
                solicitud.fecha_resolucion = timezone.now()
                solicitud.save()

                if decision == SolicitudBaja.Estado.APROBADA:
                    Asignacion.objects.filter(
                        equipo=equipo,
                        vigente=True
                    ).update(
                        vigente=False,
                        fecha_fin=timezone.localdate()
                    )
                    equipo.estado = Equipo.Estado.DADO_DE_BAJA
                    orden.estado = OrdenMantenimiento.Estado.CERRADA
                    orden.fecha_cierre = timezone.now()

                else:
                    equipo.estado = Equipo.Estado.EN_MANTENIMIENTO
                    orden.estado = OrdenMantenimiento.Estado.EN_DIAGNOSTICO

                equipo.save(update_fields=['estado'])
                orden.save(update_fields=['estado', 'fecha_cierre'])

                HistorialEquipo.objects.create(
                    equipo=equipo,
                    usuario=request.user,
                    estado_anterior=estado_anterior,
                    estado_nuevo=equipo.estado,
                    observacion=f'Solicitud de baja {decision.lower()}. Orden #{orden.id}.'
                )

            return Response(
                {
                    'mensaje': 'Solicitud de baja resuelta correctamente.',
                    'solicitud_id': solicitud.id,
                    'estado_solicitud': solicitud.estado,
                    'estado_orden': orden.estado,
                    'estado_equipo': equipo.estado
                },
                status=status.HTTP_200_OK
            )

        except SolicitudBaja.DoesNotExist:
            return Response(
                {'error': 'La solicitud de baja no existe.'},
                status=status.HTTP_404_NOT_FOUND
            )

class SolicitudesCambioEquipoAPIView(APIView):

    def get_permissions(self):
        usuario = self.request.user

        if self.request.method == 'GET':
            return [IsAdministradorTI()]

        if (
            usuario.is_authenticated
            and usuario.rol
            and usuario.rol.nombre == 'Administrador TI'
        ):
            return [IsAdministradorTI()]

        return [IsColaborador()]

    def get(self, request):
        solicitudes = SolicitudCambioEquipo.objects.select_related(
            'solicitante',
            'equipo_actual',
            'area_destino',
            'perfil_destino',
            'equipo_seleccionado'
        ).all()

        serializer = SolicitudCambioEquipoSerializer(
            solicitudes,
            many=True
        )

        return Response(serializer.data)

    def post(self, request):
        datos = request.data.copy()

        es_administrador = (
            request.user.rol
            and request.user.rol.nombre == 'Administrador TI'
        )

        # El colaborador solo puede crear solicitudes a su nombre.
        if not es_administrador:
            datos['solicitante_id'] = request.user.id

        serializer = SolicitudCambioEquipoSerializer(data=datos)

        if not serializer.is_valid():
            return Response(
                serializer.errors,
                status=status.HTTP_400_BAD_REQUEST
            )

        datos_validados = serializer.validated_data
        solicitante = datos_validados['solicitante']
        equipo_actual = datos_validados['equipo_actual']
        orden = datos_validados.get('orden')

        # Verificar que el equipo esté asignado al solicitante.
        tiene_asignacion = Asignacion.objects.filter(
            colaborador=solicitante,
            equipo=equipo_actual,
            vigente=True
        ).exists()

        if not tiene_asignacion:
            return Response(
                {'error': 'El equipo seleccionado no está asignado al solicitante.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Validaciones para solicitudes vinculadas a mantenimiento.
        if orden is not None:

            if orden.equipo_id != equipo_actual.id:
                return Response(
                    {'error': 'La orden no corresponde al equipo actual.'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            if orden.estado != OrdenMantenimiento.Estado.EN_DIAGNOSTICO:
                return Response(
                    {'error': 'La orden debe estar en diagnóstico.'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            if (
                not hasattr(orden, 'dictamen')
                or orden.dictamen.decision_tecnico
                != Dictamen.Decision.REASIGNAR
            ):
                return Response(
                    {'error': 'La orden debe tener un dictamen REASIGNAR.'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            if equipo_actual.estado != Equipo.Estado.EN_MANTENIMIENTO:
                return Response(
                    {'error': 'El equipo actual debe estar en mantenimiento.'},
                    status=status.HTTP_400_BAD_REQUEST
                )

        # Validaciones para solicitudes independientes.
        else:
            if equipo_actual.estado != Equipo.Estado.ACTIVO:
                return Response(
                    {'error': 'El equipo actual debe estar activo.'},
                    status=status.HTTP_400_BAD_REQUEST
                )

        solicitudes_pendientes = SolicitudCambioEquipo.objects.filter(
            estado=SolicitudCambioEquipo.Estado.PENDIENTE
        )
        if orden is not None:
            solicitudes_pendientes = solicitudes_pendientes.filter(
                orden=orden
            )
            mensaje_duplicado = (
                'Ya existe una solicitud de cambio pendiente para esta orden.'
            )
        else:
            solicitudes_pendientes = solicitudes_pendientes.filter(
                orden__isnull=True,
                solicitante=solicitante,
                equipo_actual=equipo_actual
            )
            mensaje_duplicado = (
                'Ya existe una solicitud de cambio pendiente para este '
                'solicitante y equipo actual.'
            )

        if solicitudes_pendientes.exists():
            return Response(
                {'error': mensaje_duplicado},
                status=status.HTTP_400_BAD_REQUEST
            )

        equipo_seleccionado = datos_validados.get(
            'equipo_seleccionado'
        )

        if equipo_seleccionado is not None:

            if equipo_seleccionado.estado != Equipo.Estado.ACTIVO:
                return Response(
                    {'error': 'El equipo seleccionado debe estar activo.'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            if Asignacion.objects.filter(
                equipo=equipo_seleccionado,
                vigente=True
            ).exists():
                return Response(
                    {'error': 'El equipo seleccionado ya está asignado.'},
                    status=status.HTTP_400_BAD_REQUEST
                )

        constraint_name = (
            'uniq_cambio_pending_orden'
            if orden is not None
            else 'uniq_cambio_indep_pending'
        )
        sqlite_columns = (
            ('core_solicitudcambioequipo.orden_id',)
            if orden is not None
            else (
                'core_solicitudcambioequipo.solicitante_id',
                'core_solicitudcambioequipo.equipo_actual_id'
            )
        )

        try:
            with transaction.atomic():
                solicitud = serializer.save(
                    solicitante=solicitante,
                    estado=SolicitudCambioEquipo.Estado.PENDIENTE
                )
        except IntegrityError as error:
            if not _is_expected_unique_violation(
                error,
                constraint_name,
                sqlite_columns
            ):
                raise
            return Response(
                {'error': mensaje_duplicado},
                status=status.HTTP_400_BAD_REQUEST
            )

        return Response(
            SolicitudCambioEquipoSerializer(solicitud).data,
            status=status.HTTP_201_CREATED
        )
class ResolverSolicitudCambioEquipoAPIView(APIView):
    permission_classes = [IsAdministradorTI]

    def post(self, request, solicitud_id):
        try:
            with transaction.atomic():
                solicitud = SolicitudCambioEquipo.objects.select_for_update().select_related(
                    'solicitante',
                    'equipo_actual',
                    'perfil_destino',
                    'area_destino',
                    'equipo_seleccionado'
                ).get(pk=solicitud_id)

                if solicitud.estado != SolicitudCambioEquipo.Estado.PENDIENTE:
                    return Response(
                        {'error': 'La solicitud ya fue resuelta.'},
                        status=status.HTTP_400_BAD_REQUEST
                    )

                decision = request.data.get('estado')
                observacion = request.data.get('observacion_admin', '')

                if decision not in [
                    SolicitudCambioEquipo.Estado.APROBADA,
                    SolicitudCambioEquipo.Estado.RECHAZADA
                ]:
                    return Response(
                        {'error': 'La decisión debe ser APROBADA o RECHAZADA.'},
                        status=status.HTTP_400_BAD_REQUEST
                    )

                # PROCESO DE APROBACIÓN
                if decision == SolicitudCambioEquipo.Estado.APROBADA:

                    orden = solicitud.orden
                    equipo_actual = solicitud.equipo_actual

                    # Validaciones para solicitudes vinculadas a mantenimiento.
                    if orden is not None:

                        if orden.estado != OrdenMantenimiento.Estado.EN_DIAGNOSTICO:
                            return Response(
                                {'error': 'La orden debe estar en diagnóstico.'},
                                status=status.HTTP_400_BAD_REQUEST
                            )

                        if (
                            not hasattr(orden, 'dictamen')
                            or orden.dictamen.decision_tecnico != Dictamen.Decision.REASIGNAR
                        ):
                            return Response(
                                {'error': 'La orden no tiene un dictamen REASIGNAR.'},
                                status=status.HTTP_400_BAD_REQUEST
                            )

                        if equipo_actual.estado != Equipo.Estado.EN_MANTENIMIENTO:
                            return Response(
                                {'error': 'El equipo actual debe estar en mantenimiento.'},
                                status=status.HTTP_400_BAD_REQUEST
                            )

                    # Validaciones para solicitudes independientes.
                    else:

                        if equipo_actual.estado != Equipo.Estado.ACTIVO:
                            return Response(
                                {'error': 'El equipo actual debe estar activo.'},
                                status=status.HTTP_400_BAD_REQUEST
                            )

                    # Verificar el equipo nuevo.
                    equipo_nuevo = solicitud.equipo_seleccionado

                    if equipo_nuevo is None:
                        return Response(
                            {'error': 'Debes seleccionar un equipo para aprobar la solicitud.'},
                            status=status.HTTP_400_BAD_REQUEST
                        )

                    if equipo_nuevo.estado != Equipo.Estado.ACTIVO:
                        return Response(
                            {'error': 'El equipo seleccionado no está activo.'},
                            status=status.HTTP_400_BAD_REQUEST
                        )

                    if Asignacion.objects.filter(
                        equipo=equipo_nuevo,
                        vigente=True
                    ).exists():
                        return Response(
                            {'error': 'El equipo seleccionado ya tiene una asignación vigente.'},
                            status=status.HTTP_400_BAD_REQUEST
                        )

                    # Verificar que el equipo cumpla las recomendaciones.
                    recomendaciones = recomendar_equipos(
                        solicitud.perfil_destino,
                        equipo_actual=equipo_actual
                    )

                    if equipo_nuevo.id not in [
                        item['equipo_id'] for item in recomendaciones
                    ]:
                        return Response(
                            {'error': 'El equipo seleccionado no cumple los requisitos de recomendación.'},
                            status=status.HTTP_400_BAD_REQUEST
                        )

                    # Buscar la asignación vigente del equipo anterior.
                    asignacion_anterior = Asignacion.objects.filter(
                        equipo=equipo_actual,
                        colaborador=solicitud.solicitante,
                        vigente=True
                    ).first()

                    if asignacion_anterior is None:
                        return Response(
                            {'error': 'No existe una asignación vigente del equipo actual al colaborador.'},
                            status=status.HTTP_400_BAD_REQUEST
                        )

                    fecha_hoy = timezone.localdate()

                    # Cerrar la asignación anterior.
                    asignacion_anterior.vigente = False
                    asignacion_anterior.fecha_fin = fecha_hoy
                    asignacion_anterior.save(
                        update_fields=['vigente', 'fecha_fin']
                    )

                    # Devolver el equipo anterior al inventario.
                    estado_anterior = equipo_actual.estado
                    equipo_actual.estado = Equipo.Estado.ACTIVO
                    equipo_actual.save(update_fields=['estado'])

                    HistorialEquipo.objects.create(
                        equipo=equipo_actual,
                        usuario=request.user,
                        estado_anterior=estado_anterior,
                        estado_nuevo=Equipo.Estado.ACTIVO,
                        observacion=(
                            f'Finalización de asignación a {solicitud.solicitante}. '
                            f'Equipo reemplazado por {equipo_nuevo.codigo_inventario}. '
                            f'Solicitud de cambio #{solicitud.id} aprobada. '
                            f'Equipo devuelto al inventario disponible.'
                        )
                    )

                    # Crear la nueva asignación.
                    Asignacion.objects.create(
                        equipo=equipo_nuevo,
                        colaborador=solicitud.solicitante,
                        fecha_inicio=fecha_hoy,
                        vigente=True
                    )

                    # Registrar el historial del equipo nuevo.
                    HistorialEquipo.objects.create(
                        equipo=equipo_nuevo,
                        usuario=request.user,
                        estado_anterior=equipo_nuevo.estado,
                        estado_nuevo=equipo_nuevo.estado,
                        observacion=(
                            f'Equipo asignado a {solicitud.solicitante}. '
                            f'Solicitud de cambio #{solicitud.id} aprobada.'
                        )
                    )

                    # Actualizar el perfil y el área del colaborador.
                    solicitud.solicitante.perfil_puesto = solicitud.perfil_destino

                    if solicitud.area_destino:
                        solicitud.solicitante.area = solicitud.area_destino

                    solicitud.solicitante.save(
                        update_fields=['perfil_puesto', 'area']
                    )

                    # Cerrar la orden únicamente si existe.
                    if orden is not None:
                        orden.estado = OrdenMantenimiento.Estado.CERRADA
                        orden.fecha_cierre = timezone.now()
                        orden.save(
                            update_fields=['estado', 'fecha_cierre']
                        )

                # Registrar la resolución, tanto si se aprueba como si se rechaza.
                solicitud.estado = decision
                solicitud.observacion_admin = observacion
                solicitud.fecha_resolucion = timezone.now()

                solicitud.save(
                    update_fields=[
                        'estado',
                        'observacion_admin',
                        'fecha_resolucion'
                    ]
                )

            return Response(
                {
                    'mensaje': 'Solicitud de cambio resuelta correctamente.',
                    'solicitud_id': solicitud.id,
                    'estado_solicitud': solicitud.estado
                },
                status=status.HTTP_200_OK
            )

        except IntegrityError as error:
            if not _is_expected_unique_violation(
                error,
                'uq_asignacion_vigente_equipo',
                ('asignaciones.equipo_id',)
            ):
                raise
            return Response(
                {'error': 'El equipo seleccionado ya tiene una asignación vigente.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        except SolicitudCambioEquipo.DoesNotExist:
            return Response(
                {'error': 'La solicitud de cambio no existe.'},
                status=status.HTTP_404_NOT_FOUND
            )