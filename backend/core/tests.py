
import calendar
from datetime import date, timedelta
from decimal import Decimal
from usuarios.models import PerfilPuesto
from .services import recomendar_equipos
from usuarios.models import PerfilPuesto, Usuario, Rol, Area
from equipos.models import TipoEquipo, Equipo, Asignacion
from django.urls import reverse
from rest_framework.test import APIClient
from core.serializers import IncidenteElectricoSerializer

from django.test import TestCase
from django.utils import timezone
from django.core.exceptions import ValidationError

from equipos.models import TipoEquipo, Equipo, Asignacion
from usuarios.models import Usuario, Rol, Area
from .models import (
    ConfiguracionMotorSalud,
    OrdenMantenimiento,
    Falla,
    Repuesto,
    RepuestoOrden,
    IncidenteElectrico,
    Dictamen,
    HistorialEquipo,
    SolicitudCambioEquipo,
)
from .services import (
    calcular_indice_salud,
    priorizar_ordenes_mantenimiento,
)


class MotorSaludTests(TestCase):

    def setUp(self):
        # Crear la configuración del Motor 1.
        ConfiguracionMotorSalud.objects.create()

        # Calcular una fecha de adquisición de hace 40 meses.
        hoy = timezone.localdate()
        mes = hoy.month - 1 - 40
        anio = hoy.year + mes // 12
        mes = mes % 12 + 1
        dia = min(hoy.day, calendar.monthrange(anio, mes)[1])
        fecha_adquisicion = date(anio, mes, dia)

        # Crear tipo de equipo.
        tipo = TipoEquipo.objects.create(
            nombre='Laptop',
            vida_util_meses=36,
            frecuencia_mantenimiento_dias=90
        )

        # Crear equipo de prueba.
        self.equipo = Equipo.objects.create(
            codigo_inventario='TEST-001',
            tipo_equipo=tipo,
            marca='Dell',
            modelo='Latitude',
            fecha_adquisicion=fecha_adquisicion,
            costo_adquisicion=Decimal('900.00'),
            estado='Activo',
            ram_gb=16,
            almacenamiento_gb=512,
            tipo_almacenamiento='SSD',
            nivel_cpu=3,
            salud_bateria=70,
            tiene_bateria=True,
            contiene_datos=False
        )

        # Crear una orden de mantenimiento cerrada.
        orden = OrdenMantenimiento.objects.create(
            equipo=self.equipo,
            origen='REPORTE_FALLA',
            estado='CERRADA',
            descripcion='Orden de prueba del Motor 1'
        )

        # Registrar una falla grave y dos leves.
        Falla.objects.create(
            orden=orden,
            severidad='GRAVE',
            descripcion='Falla grave de prueba',
            fecha_falla=hoy - timedelta(days=30)
        )

        for numero in range(2):
            Falla.objects.create(
                orden=orden,
                severidad='LEVE',
                descripcion=f'Falla leve {numero + 1}',
                fecha_falla=hoy - timedelta(days=20 + numero * 10)
            )

        # Registrar repuestos por un total de 180 dólares.
        repuesto = Repuesto.objects.create(
            nombre='Repuesto de prueba',
        )

        RepuestoOrden.objects.create(
            orden=orden,
            repuesto=repuesto,
            cantidad=1,
            costo_unitario=Decimal('180.00')
        )

        # Registrar un incidente eléctrico.
        IncidenteElectrico.objects.create(
            equipo=self.equipo,
            descripcion='Incidente eléctrico de prueba',
            fecha_incidente=hoy - timedelta(days=5)
        )

    def test_calcula_correctamente_indice_salud(self):
        resultado = calcular_indice_salud(self.equipo)

        self.assertEqual(resultado['indice_salud'], 34.5)
        self.assertEqual(resultado['nivel'], 'CRITICO')
        self.assertEqual(
            resultado['recomendacion'],
            'Evaluar la baja del equipo'
        )
        self.assertTrue(resultado['alertas']['alerta_vida_util'])
        self.assertFalse(
            resultado['alertas']['recomendar_baja_por_costo']
        )

    def test_equipo_sin_bateria_y_con_discoduro(self):
        self.equipo.tiene_bateria = False
        self.equipo.tipo_almacenamiento = 'HDD'
        self.equipo.save()

        resultado = calcular_indice_salud(self.equipo)

        self.assertEqual(
            resultado['detalle']['penalizacion_componentes'],
            5.0
        )

        self.assertEqual(resultado['indice_salud'], 32.5)

    def test_recomienda_baja_por_costo_de_reparacion(self):
        orden = OrdenMantenimiento.objects.filter(
            equipo=self.equipo
        ).first()

        repuesto = Repuesto.objects.get(
            nombre='Repuesto de prueba'
        )

        # El equipo cuesta $900.
        # Registramos reparaciones acumuladas por $450 (50 %).
        RepuestoOrden.objects.filter(orden=orden).update(
            costo_unitario=Decimal('450.00')
        )

        resultado = calcular_indice_salud(self.equipo)

        self.assertTrue(
            resultado['alertas']['recomendar_baja_por_costo']
        )

        self.assertEqual(
            resultado['detalle']['proporcion_reparaciones'],
            0.5
        )
    def test_clasificacion_saludable_y_en_vigilancia(self):
        config = ConfiguracionMotorSalud.objects.get(pk=1)

        # Desactivar temporalmente las demás penalizaciones.
        config.penalizacion_edad_maxima = Decimal('0')
        config.penalizacion_por_punto_falla = Decimal('0')
        config.penalizacion_fallas_maxima = Decimal('0')
        config.penalizacion_costo_maxima = Decimal('0')
        config.penalizacion_bateria_maxima = Decimal('0')
        config.penalizacion_hdd = Decimal('0')
        config.penalizacion_por_incidente = Decimal('0')
        config.penalizacion_electrica_maxima = Decimal('0')
        config.save()

        # Escenario 1: saludable, sin penalizaciones.
        resultado = calcular_indice_salud(self.equipo)

        self.assertEqual(resultado['indice_salud'], 100.0)
        self.assertEqual(resultado['nivel'], 'SALUDABLE')

        # Escenario 2: penalización de 50 puntos por antigüedad.
        config.penalizacion_edad_maxima = Decimal('50')
        config.save()

        resultado = calcular_indice_salud(self.equipo)

        self.assertEqual(resultado['indice_salud'], 50.0)
        self.assertEqual(resultado['nivel'], 'EN_VIGILANCIA')
    def test_validaciones_configuracion_motor_salud(self):
        config = ConfiguracionMotorSalud.objects.get(pk=1)

        # No se permite una proporción de costo igual a cero.
        config.proporcion_costo_limite = Decimal('0')

        with self.assertRaises(ValidationError):
            config.save()

        # No se permite un umbral de vigilancia
        # igual o superior al umbral saludable.
        config.refresh_from_db()
        config.umbral_vigilancia = Decimal('70')

        with self.assertRaises(ValidationError):
            config.save()

    def test_limites_de_clasificacion(self):
        config = ConfiguracionMotorSalud.objects.get(pk=1)

        # Desactivar todas las penalizaciones excepto antigüedad.
        config.penalizacion_por_punto_falla = Decimal('0')
        config.penalizacion_fallas_maxima = Decimal('0')
        config.penalizacion_costo_maxima = Decimal('0')
        config.penalizacion_bateria_maxima = Decimal('0')
        config.penalizacion_hdd = Decimal('0')
        config.penalizacion_por_incidente = Decimal('0')
        config.penalizacion_electrica_maxima = Decimal('0')

        # El equipo ya superó su vida útil: la penalización
        # de antigüedad se aplica completa.
        config.penalizacion_edad_maxima = Decimal('30')
        config.save()

        resultado = calcular_indice_salud(self.equipo)

        self.assertEqual(resultado['indice_salud'], 70.0)
        self.assertEqual(resultado['nivel'], 'SALUDABLE')

        # Ahora configuramos una penalización de 60 puntos.
        config.penalizacion_edad_maxima = Decimal('60')
        config.save()

        resultado = calcular_indice_salud(self.equipo)

        self.assertEqual(resultado['indice_salud'], 40.0)
        self.assertEqual(resultado['nivel'], 'EN_VIGILANCIA')

    def test_recomienda_equipos_que_cumplen_el_perfil(self):
        perfil = PerfilPuesto.objects.create(
            nombre='Desarrollo',
            ram_minima_gb=16,
            almacenamiento_minimo_gb=512,
            nivel_cpu_minimo=3
        )

        # Crear candidatos con adquisición reciente
        # para que tengan un índice de salud alto.
        candidatos = [
            {
                'codigo_inventario': 'TEST-021',
                'ram_gb': 16,
                'almacenamiento_gb': 512,
                'nivel_cpu': 3
            },
            {
                'codigo_inventario': 'TEST-033',
                'ram_gb': 16,
                'almacenamiento_gb': 512,
                'nivel_cpu': 3
            },
            {
                'codigo_inventario': 'TEST-007',
                'ram_gb': 32,
                'almacenamiento_gb': 512,
                'nivel_cpu': 4
            },
            {
                'codigo_inventario': 'TEST-002',
                'ram_gb': 8,
                'almacenamiento_gb': 512,
                'nivel_cpu': 3
            }
        ]

        for candidato in candidatos:
            Equipo.objects.create(
                codigo_inventario=candidato['codigo_inventario'],
                tipo_equipo=self.equipo.tipo_equipo,
                marca='Dell',
                modelo='Latitude',
                fecha_adquisicion=timezone.localdate(),
                costo_adquisicion=Decimal('900.00'),
                estado='Activo',
                ram_gb=candidato['ram_gb'],
                almacenamiento_gb=candidato['almacenamiento_gb'],
                tipo_almacenamiento='SSD',
                nivel_cpu=candidato['nivel_cpu'],
                salud_bateria=100,
                tiene_bateria=True,
                contiene_datos=False
            )

        resultado = recomendar_equipos(
            perfil,
            equipo_actual=self.equipo
        )

        codigos = [item['equipo'] for item in resultado]

        # Solo deben recomendarse tres equipos.
        self.assertEqual(len(resultado), 3)

        # Los equipos ideales deben aparecer primero.
        self.assertEqual(codigos[0], 'TEST-021')
        self.assertEqual(codigos[1], 'TEST-033')

        # El equipo con RAM insuficiente debe quedar excluido.
        self.assertNotIn('TEST-002', codigos)

        # El tercer candidato debe cumplir los requisitos.
        self.assertIn('TEST-007', codigos)

        # Los resultados deben estar ordenados por puntaje.
        puntajes = [item['puntaje'] for item in resultado]
        self.assertEqual(puntajes, sorted(puntajes, reverse=True))

    def test_excluye_equipos_con_asignacion_vigente(self):
        perfil = PerfilPuesto.objects.create(
            nombre='Desarrollo',
            ram_minima_gb=16,
            almacenamiento_minimo_gb=512,
            nivel_cpu_minimo=3
        )

        # Crear un equipo candidato.
        equipo_asignado = Equipo.objects.create(
            codigo_inventario='TEST-040',
            tipo_equipo=self.equipo.tipo_equipo,
            marca='Dell',
            modelo='Latitude',
            fecha_adquisicion=timezone.localdate(),
            costo_adquisicion=Decimal('900.00'),
            estado='Activo',
            ram_gb=16,
            almacenamiento_gb=512,
            tipo_almacenamiento='SSD',
            nivel_cpu=3,
            salud_bateria=100,
            tiene_bateria=True,
            contiene_datos=False
        )

        # Crear los catálogos necesarios para el usuario.
        rol = Rol.objects.create(nombre='Empleado')
        area = Area.objects.create(
            nombre='Desarrollo',
            descripcion='Área de desarrollo de software'
        )

        usuario = Usuario.objects.create_user(
            correo='empleado@test.com',
            password='Prueba12345',
            nombre='Usuario',
            apellido='Prueba',
            rol=rol,
            area=area,
            perfil_puesto=perfil
        )

        # Registrar una asignación vigente.
        Asignacion.objects.create(
            equipo=equipo_asignado,
            colaborador=usuario,
            fecha_inicio=timezone.localdate(),
            vigente=True
        )

        resultado = recomendar_equipos(
            perfil,
            equipo_actual=self.equipo
        )

        codigos = [item['equipo'] for item in resultado]

        # El equipo asignado no debe aparecer.
        self.assertNotIn('TEST-040', codigos)

    def test_excluye_equipos_inactivos(self):
        perfil = PerfilPuesto.objects.create(
            nombre='Desarrollo',
            ram_minima_gb=16,
            almacenamiento_minimo_gb=512,
            nivel_cpu_minimo=3
        )

        Equipo.objects.create(
            codigo_inventario='TEST-050',
            tipo_equipo=self.equipo.tipo_equipo,
            marca='Dell',
            modelo='Latitude',
            fecha_adquisicion=timezone.localdate(),
            costo_adquisicion=Decimal('900.00'),
            estado='En mantenimiento',
            ram_gb=16,
            almacenamiento_gb=512,
            tipo_almacenamiento='SSD',
            nivel_cpu=3,
            salud_bateria=100,
            tiene_bateria=True,
            contiene_datos=False
        )

        resultado = recomendar_equipos(
            perfil,
            equipo_actual=self.equipo
        )

        codigos = [item['equipo'] for item in resultado]

        self.assertNotIn('TEST-050', codigos)

    def test_excluye_equipos_con_salud_inferior_a_40(self):
        perfil = PerfilPuesto.objects.create(
            nombre='Desarrollo',
            ram_minima_gb=16,
            almacenamiento_minimo_gb=512,
            nivel_cpu_minimo=3
        )

        # Aumentar la penalización por antigüedad
        # para crear un equipo con salud inferior a 40.
        config = ConfiguracionMotorSalud.objects.get(pk=1)
        config.penalizacion_edad_maxima = Decimal('70')
        config.save()

        # Crear un equipo antiguo que cumpla
        # todos los requisitos técnicos del perfil.
        Equipo.objects.create(
            codigo_inventario='TEST-060',
            tipo_equipo=self.equipo.tipo_equipo,
            marca='Dell',
            modelo='Latitude',
            fecha_adquisicion=date(2020, 1, 1),
            costo_adquisicion=Decimal('900.00'),
            estado='Activo',
            ram_gb=16,
            almacenamiento_gb=512,
            tipo_almacenamiento='SSD',
            nivel_cpu=3,
            salud_bateria=100,
            tiene_bateria=True,
            contiene_datos=False
        )

        resultado = recomendar_equipos(
            perfil,
            equipo_actual=self.equipo
        )

        codigos = [item['equipo'] for item in resultado]

        self.assertNotIn('TEST-060', codigos)


class PriorizarOrdenesTests(TestCase):

    def setUp(self):
        ConfiguracionMotorSalud.objects.create()

        self.tipo = TipoEquipo.objects.create(
            nombre='Laptop',
            vida_util_meses=36,
            frecuencia_mantenimiento_dias=90
        )

    def crear_equipo(self, codigo):
        return Equipo.objects.create(
            codigo_inventario=codigo,
            tipo_equipo=self.tipo,
            marca='Dell',
            modelo='Latitude',
            fecha_adquisicion=timezone.localdate(),
            costo_adquisicion=Decimal('900.00'),
            estado='Activo',
            ram_gb=16,
            almacenamiento_gb=512,
            tipo_almacenamiento='SSD',
            nivel_cpu=3,
            salud_bateria=100,
            tiene_bateria=True,
            contiene_datos=False
        )

    def crear_orden(self, codigo, origen='PROGRAMADO',
                    estado='GENERADA', severidad=None):
        equipo = self.crear_equipo(codigo)

        orden = OrdenMantenimiento.objects.create(
            equipo=equipo,
            origen=origen,
            estado=estado,
            descripcion='Orden de prueba de priorización'
        )

        if severidad:
            Falla.objects.create(
                orden=orden,
                severidad=severidad,
                descripcion='Falla de prueba',
                fecha_falla=timezone.localdate()
            )

        return orden

    def test_falla_critica_genera_prioridad_urgente(self):
        self.crear_orden('PRI-001', severidad='CRITICA')

        resultado = priorizar_ordenes_mantenimiento()

        self.assertEqual(len(resultado), 1)
        self.assertEqual(resultado[0]['prioridad'], 'URGENTE')
        self.assertEqual(resultado[0]['severidad'], 'CRITICA')

    def test_falla_grave_genera_prioridad_alta(self):
        self.crear_orden('PRI-002', severidad='GRAVE')

        resultado = priorizar_ordenes_mantenimiento()

        self.assertEqual(resultado[0]['prioridad'], 'ALTA')
        self.assertEqual(resultado[0]['severidad'], 'GRAVE')

    def test_falla_leve_genera_prioridad_media(self):
        self.crear_orden('PRI-003', severidad='LEVE')

        resultado = priorizar_ordenes_mantenimiento()

        self.assertEqual(resultado[0]['prioridad'], 'MEDIA')
        self.assertEqual(resultado[0]['severidad'], 'LEVE')

    def test_alerta_sin_falla_genera_prioridad_media(self):
        self.crear_orden(
            'PRI-004',
            origen='ALERTA'
        )

        resultado = priorizar_ordenes_mantenimiento()

        self.assertEqual(resultado[0]['prioridad'], 'MEDIA')
        self.assertIsNone(resultado[0]['severidad'])

    def test_mantenimiento_programado_genera_prioridad_baja(self):
        self.crear_orden('PRI-005')

        resultado = priorizar_ordenes_mantenimiento()

        self.assertEqual(resultado[0]['prioridad'], 'BAJA')

    def test_excluye_ordenes_cerradas(self):
        self.crear_orden(
            'PRI-006',
            estado='CERRADA',
            severidad='CRITICA'
        )

        resultado = priorizar_ordenes_mantenimiento()

        self.assertEqual(len(resultado), 0)

    def test_devuelve_campos_requeridos(self):
        self.crear_orden('PRI-007', severidad='GRAVE')

        resultado = priorizar_ordenes_mantenimiento()

        campos = {
            'orden_id',
            'equipo',
            'origen',
            'estado',
            'fecha_generacion',
            'severidad',
            'indice_salud',
            'prioridad',
            'motivo'
        }

        self.assertEqual(set(resultado[0].keys()), campos)

    def test_ordenes_con_misma_prioridad_se_ordenan_por_antiguedad(self):
        orden_antigua = self.crear_orden('PRI-008')
        orden_reciente = self.crear_orden('PRI-009')

        OrdenMantenimiento.objects.filter(
            id=orden_antigua.id
        ).update(
            fecha_generacion=timezone.now().replace(year=2024)
        )

        OrdenMantenimiento.objects.filter(
            id=orden_reciente.id
        ).update(
            fecha_generacion=timezone.now().replace(year=2025)
        )

        resultado = priorizar_ordenes_mantenimiento()

        self.assertEqual(resultado[0]['orden_id'], orden_antigua.id)
        self.assertEqual(resultado[1]['orden_id'], orden_reciente.id)
class ReasignacionEquipoTests(TestCase):

    def setUp(self):
        ConfiguracionMotorSalud.objects.create()

        self.tipo = TipoEquipo.objects.create(
            nombre='Laptop',
            vida_util_meses=36,
            frecuencia_mantenimiento_dias=90
        )

        self.area = Area.objects.create(
            nombre='Tecnologia',
            descripcion='Area de tecnologia'
        )

        self.perfil = PerfilPuesto.objects.create(
            nombre='Desarrollo',
            ram_minima_gb=16,
            almacenamiento_minimo_gb=512,
            nivel_cpu_minimo=3
        )

        self.rol_admin = Rol.objects.create(
            nombre='Administrador TI'
        )

        self.rol_colaborador = Rol.objects.create(
            nombre='Colaborador'
        )

        self.admin = Usuario.objects.create_user(
            correo='admin_reasignacion@test.com',
            password='Prueba12345',
            nombre='Admin',
            apellido='Prueba',
            rol=self.rol_admin,
            area=self.area,
            perfil_puesto=self.perfil
        )

        self.colaborador = Usuario.objects.create_user(
            correo='colaborador_reasignacion@test.com',
            password='Prueba12345',
            nombre='Colaborador',
            apellido='Prueba',
            rol=self.rol_colaborador,
            area=self.area,
            perfil_puesto=self.perfil
        )

        self.equipo_anterior = Equipo.objects.create(
            codigo_inventario='REASIG-001',
            tipo_equipo=self.tipo,
            marca='Dell',
            modelo='Latitude anterior',
            fecha_adquisicion=timezone.localdate(),
            costo_adquisicion=Decimal('900.00'),
            estado=Equipo.Estado.EN_MANTENIMIENTO,
            ram_gb=8,
            almacenamiento_gb=256,
            tipo_almacenamiento='SSD',
            nivel_cpu=2,
            salud_bateria=100,
            tiene_bateria=True,
            contiene_datos=False
        )

        self.equipo_nuevo = Equipo.objects.create(
            codigo_inventario='REASIG-002',
            tipo_equipo=self.tipo,
            marca='Dell',
            modelo='Latitude nuevo',
            fecha_adquisicion=timezone.localdate(),
            costo_adquisicion=Decimal('1200.00'),
            estado=Equipo.Estado.ACTIVO,
            ram_gb=16,
            almacenamiento_gb=512,
            tipo_almacenamiento='SSD',
            nivel_cpu=3,
            salud_bateria=100,
            tiene_bateria=True,
            contiene_datos=False
        )

        self.asignacion_anterior = Asignacion.objects.create(
            equipo=self.equipo_anterior,
            colaborador=self.colaborador,
            fecha_inicio=timezone.localdate(),
            vigente=True
        )

        self.orden = OrdenMantenimiento.objects.create(
            equipo=self.equipo_anterior,
            origen=OrdenMantenimiento.Origen.REPORTE_FALLA,
            estado=OrdenMantenimiento.Estado.EN_DIAGNOSTICO,
            descripcion='Solicitud de reasignacion de prueba'
        )

        Dictamen.objects.create(
            orden=self.orden,
            decision_sistema=Dictamen.Decision.REASIGNAR,
            decision_tecnico=Dictamen.Decision.REASIGNAR,
            observacion='El equipo requiere reasignacion.'
        )

        self.solicitud = SolicitudCambioEquipo.objects.create(
            orden=self.orden,
            solicitante=self.colaborador,
            equipo_actual=self.equipo_anterior,
            area_destino=self.area,
            perfil_destino=self.perfil,
            equipo_seleccionado=self.equipo_nuevo,
            motivo='El equipo actual no cumple los requisitos del puesto.'
        )

        self.client = APIClient()
        self.client.force_authenticate(user=self.admin)

    def test_aprobar_reasignacion_devuelve_equipo_anterior_al_inventario(self):

        url = reverse(
            'resolver-solicitud-cambio-equipo',
            kwargs={'solicitud_id': self.solicitud.id}
        )

        response = self.client.post(
            url,
            {
                'estado': SolicitudCambioEquipo.Estado.APROBADA,
                'observacion_admin': 'Reasignacion aprobada.'
            },
            format='json'
        )

        self.assertEqual(response.status_code, 200)

        self.solicitud.refresh_from_db()
        self.equipo_anterior.refresh_from_db()
        self.equipo_nuevo.refresh_from_db()
        self.orden.refresh_from_db()
        self.asignacion_anterior.refresh_from_db()

        # La solicitud debe quedar aprobada.
        self.assertEqual(
            self.solicitud.estado,
            SolicitudCambioEquipo.Estado.APROBADA
        )

        # El equipo anterior debe regresar al inventario.
        self.assertEqual(
            self.equipo_anterior.estado,
            Equipo.Estado.ACTIVO
        )

        # La asignacion anterior debe quedar cerrada.
        self.assertFalse(self.asignacion_anterior.vigente)
        self.assertIsNotNone(self.asignacion_anterior.fecha_fin)

        # El equipo nuevo debe quedar asignado al colaborador.
        self.assertTrue(
            Asignacion.objects.filter(
                equipo=self.equipo_nuevo,
                colaborador=self.colaborador,
                vigente=True
            ).exists()
        )

        # La orden de mantenimiento debe quedar cerrada.
        self.assertEqual(
            self.orden.estado,
            OrdenMantenimiento.Estado.CERRADA
        )

        # El historial debe registrar el retorno al inventario.
        historial = HistorialEquipo.objects.filter(
            equipo=self.equipo_anterior
        ).latest('fecha_cambio')

        self.assertEqual(
            historial.estado_anterior,
            Equipo.Estado.EN_MANTENIMIENTO
        )

        self.assertEqual(
            historial.estado_nuevo,
            Equipo.Estado.ACTIVO
        )

        self.assertIn(
            'Equipo devuelto al inventario disponible.',
            historial.observacion
        )
    def test_no_permite_incidentes_en_equipos_dados_de_baja(self):

        # Cambiar el estado del equipo a dado de baja.
        self.equipo_nuevo.estado = Equipo.Estado.DADO_DE_BAJA
        self.equipo_nuevo.save(update_fields=['estado'])

        # Intentar registrar un incidente eléctrico.
        serializer = IncidenteElectricoSerializer(
            data={
                'equipo_id': self.equipo_nuevo.id,
                'descripcion': 'Prueba de incidente eléctrico.',
                'fecha_incidente': timezone.localdate().isoformat()
            }
        )

        # El registro debe ser rechazado.
        self.assertFalse(serializer.is_valid())

        self.assertIn('equipo_id', serializer.errors)