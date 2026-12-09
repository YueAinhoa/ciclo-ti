from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from .models import OrdenMantenimiento, Falla
from .services import generar_orden_mantenimiento
from .serializers import (
    CrearOrdenMantenimientoSerializer,
    OrdenMantenimientoSerializer,
    FallaSerializer
)
from equipos.models import Equipo
from usuarios.models import PerfilPuesto
from usuarios.permissions import IsAdministradorTI

from .services import (
    calcular_indice_salud,
    recomendar_equipos,
    priorizar_ordenes_mantenimiento
)

from .serializers import (
    ResultadoSaludSerializer,
    RecomendacionEquipoSerializer
)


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
