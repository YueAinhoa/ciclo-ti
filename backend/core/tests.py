
import calendar
from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import patch
from usuarios.models import PerfilPuesto
from .services import recomendar_equipos
from usuarios.models import PerfilPuesto, Usuario, Rol, Area
from equipos.models import TipoEquipo, Equipo, Asignacion
from django.urls import reverse
from django.db import IntegrityError, transaction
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
    RevisionDictamen,
    HistorialEquipo,
    SolicitudBaja,
    SolicitudCambioEquipo,
)
from .services import (
    calcular_indice_salud,
    priorizar_ordenes_mantenimiento,
)


class DashboardResumenAPITests(TestCase):
    def setUp(self):
        self.rol_admin = Rol.objects.create(nombre='Administrador TI')
        rol_colaborador = Rol.objects.create(nombre='Colaborador')
        self.area = Area.objects.create(
            nombre='Tecnologia',
            descripcion='Area de tecnologia'
        )
        perfil = PerfilPuesto.objects.create(
            nombre='Desarrollo',
            ram_minima_gb=8,
            almacenamiento_minimo_gb=256,
            nivel_cpu_minimo=2
        )
        self.admin = Usuario.objects.create_user(
            correo='admin_dashboard@test.com',
            password='Prueba12345',
            nombre='Admin',
            apellido='Dashboard',
            rol=self.rol_admin,
            area=self.area,
            perfil_puesto=perfil
        )
        colaborador = Usuario.objects.create_user(
            correo='colaborador_dashboard@test.com',
            password='Prueba12345',
            nombre='Colaborador',
            apellido='Dashboard',
            rol=rol_colaborador,
            area=self.area,
            perfil_puesto=perfil
        )
        tipo = TipoEquipo.objects.create(
            nombre='Laptop',
            vida_util_meses=36,
            frecuencia_mantenimiento_dias=90
        )
        equipo = Equipo.objects.create(
            codigo_inventario='DASH-001',
            tipo_equipo=tipo,
            marca='Dell',
            modelo='Latitude',
            fecha_adquisicion=timezone.localdate(),
            costo_adquisicion=Decimal('1000.00'),
            estado=Equipo.Estado.ACTIVO,
            ram_gb=16,
            almacenamiento_gb=512,
            tipo_almacenamiento='SSD',
            nivel_cpu=3,
            salud_bateria=100,
            tiene_bateria=True,
            contiene_datos=False
        )
        Asignacion.objects.create(
            equipo=equipo,
            colaborador=colaborador,
            fecha_inicio=timezone.localdate(),
            vigente=True
        )
        Asignacion.objects.create(
            equipo=equipo,
            colaborador=colaborador,
            fecha_inicio=timezone.localdate(),
            fecha_fin=timezone.localdate(),
            vigente=False
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.admin)
        self.url = reverse('core-dashboard-resumen')

    def test_devuelve_conteos_actuales_y_solo_asignaciones_vigentes(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {
            'usuarios': 2,
            'equipos': 1,
            'asignaciones_vigentes': 1,
            'areas': 1,
        })

    def test_requiere_permiso_de_administrador_ti(self):
        colaborador = Usuario.objects.get(
            correo='colaborador_dashboard@test.com'
        )
        self.client.force_authenticate(user=colaborador)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 403)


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
        self.assertEqual(
            Asignacion.objects.filter(
                equipo=self.equipo_nuevo,
                vigente=True
            ).count(),
            1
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

    def test_conflicto_de_asignacion_revierte_aprobacion_de_cambio(self):
        create_assignment = Asignacion.objects.create

        def create_duplicate_assignment(*args, **kwargs):
            create_assignment(*args, **kwargs)
            create_assignment(*args, **kwargs)

        url = reverse(
            'resolver-solicitud-cambio-equipo',
            kwargs={'solicitud_id': self.solicitud.id}
        )
        with patch.object(
            Asignacion.objects,
            'create',
            side_effect=create_duplicate_assignment
        ):
            response = self.client.post(
                url,
                {
                    'estado': SolicitudCambioEquipo.Estado.APROBADA,
                    'observacion_admin': 'Reasignacion aprobada.'
                },
                format='json'
            )

        self.assertEqual(response.status_code, 400)
        self.assertIn('asignación vigente', response.data['error'])
        self.solicitud.refresh_from_db()
        self.equipo_anterior.refresh_from_db()
        self.equipo_nuevo.refresh_from_db()
        self.orden.refresh_from_db()
        self.asignacion_anterior.refresh_from_db()
        self.assertEqual(
            self.solicitud.estado,
            SolicitudCambioEquipo.Estado.PENDIENTE
        )
        self.assertEqual(
            self.equipo_anterior.estado,
            Equipo.Estado.EN_MANTENIMIENTO
        )
        self.assertEqual(
            self.equipo_nuevo.estado,
            Equipo.Estado.ACTIVO
        )
        self.assertTrue(self.asignacion_anterior.vigente)
        self.assertFalse(
            Asignacion.objects.filter(
                equipo=self.equipo_nuevo,
                vigente=True
            ).exists()
        )
        self.assertFalse(
            HistorialEquipo.objects.filter(equipo=self.equipo_anterior).exists()
        )
        self.assertEqual(
            self.orden.estado,
            OrdenMantenimiento.Estado.EN_DIAGNOSTICO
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


class DictamenOrdenAPITests(TestCase):

    def setUp(self):
        ConfiguracionMotorSalud.objects.create()

        self.rol_admin = Rol.objects.create(nombre='Administrador TI')
        self.area = Area.objects.create(
            nombre='Tecnologia',
            descripcion='Area de tecnologia'
        )
        self.perfil = PerfilPuesto.objects.create(
            nombre='Desarrollo',
            ram_minima_gb=8,
            almacenamiento_minimo_gb=256,
            nivel_cpu_minimo=2
        )
        self.admin = Usuario.objects.create_user(
            correo='admin_dictamen@test.com',
            password='Prueba12345',
            nombre='Admin',
            apellido='Prueba',
            rol=self.rol_admin,
            area=self.area,
            perfil_puesto=self.perfil
        )
        self.reviewer = Usuario.objects.create_user(
            correo='reviewer_dictamen@test.com',
            password='Prueba12345',
            nombre='Revisor',
            apellido='Prueba',
            rol=self.rol_admin,
            area=self.area,
            perfil_puesto=self.perfil
        )
        rol_colaborador = Rol.objects.create(nombre='Colaborador')
        self.colaborador = Usuario.objects.create_user(
            correo='colaborador_dictamen@test.com',
            password='Prueba12345',
            nombre='Colaborador',
            apellido='Prueba',
            rol=rol_colaborador,
            area=self.area,
            perfil_puesto=self.perfil
        )

        tipo = TipoEquipo.objects.create(
            nombre='Laptop',
            vida_util_meses=36,
            frecuencia_mantenimiento_dias=90
        )
        equipo = Equipo.objects.create(
            codigo_inventario='DICT-001',
            tipo_equipo=tipo,
            marca='Dell',
            modelo='Latitude',
            fecha_adquisicion=timezone.localdate(),
            costo_adquisicion=Decimal('1000.00'),
            estado=Equipo.Estado.EN_MANTENIMIENTO,
            ram_gb=16,
            almacenamiento_gb=512,
            tipo_almacenamiento='SSD',
            nivel_cpu=3,
            salud_bateria=100,
            tiene_bateria=True,
            contiene_datos=False
        )
        self.orden = OrdenMantenimiento.objects.create(
            equipo=equipo,
            origen=OrdenMantenimiento.Origen.REPORTE_FALLA,
            estado=OrdenMantenimiento.Estado.EN_DIAGNOSTICO,
            descripcion='Orden para prueba de dictamen'
        )

        self.client = APIClient()
        self.client.force_authenticate(user=self.admin)
        self.url = reverse(
            'core-dictamen-orden',
            kwargs={'orden_id': self.orden.id}
        )

    def test_crea_dictamen_y_calcula_decision_sistema(self):
        response = self.client.post(
            self.url,
            {
                'decision_tecnico': Dictamen.Decision.REPARAR,
                'decision_sistema': Dictamen.Decision.SOLICITAR_BAJA,
                'observacion': 'El equipo puede repararse.'
            },
            format='json'
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(
            response.data['decision_sistema'],
            Dictamen.Decision.REPARAR
        )
        self.assertEqual(
            response.data['decision_tecnico'],
            Dictamen.Decision.REPARAR
        )

        dictamen = Dictamen.objects.get(orden=self.orden)
        self.assertEqual(
            dictamen.decision_sistema,
            Dictamen.Decision.REPARAR
        )
        self.assertEqual(
            dictamen.observacion,
            'El equipo puede repararse.'
        )
        revision = RevisionDictamen.objects.get(
            dictamen=dictamen,
            version=1
        )
        self.assertEqual(revision.usuario, self.admin)
        self.assertEqual(
            revision.decision_sistema,
            Dictamen.Decision.REPARAR
        )
        self.assertEqual(response.data['versiones_anteriores'], [])

    def test_revisa_dictamen_despues_del_rechazo_de_baja(self):
        response = self.client.post(
            self.url,
            {
                'decision_tecnico': Dictamen.Decision.SOLICITAR_BAJA,
                'observacion': 'Se recomienda solicitar la baja.'
            },
            format='json'
        )
        self.assertEqual(response.status_code, 201)

        SolicitudBaja.objects.create(
            orden=self.orden,
            estado=SolicitudBaja.Estado.RECHAZADA,
            motivo='Solicitud de baja rechazada.',
            fecha_resolucion=timezone.now()
        )
        repuesto = Repuesto.objects.create(nombre='Repuesto dictamen')
        RepuestoOrden.objects.create(
            orden=self.orden,
            repuesto=repuesto,
            cantidad=1,
            costo_unitario=Decimal('500.00')
        )

        self.client.force_authenticate(user=self.reviewer)
        response = self.client.patch(
            self.url,
            {
                'decision_tecnico': Dictamen.Decision.REPARAR,
                'decision_sistema': Dictamen.Decision.REPARAR,
                'observacion': 'Se revisó el diagnóstico.'
            },
            format='json'
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.data['decision_sistema'],
            Dictamen.Decision.SOLICITAR_BAJA
        )
        self.assertEqual(
            response.data['decision_tecnico'],
            Dictamen.Decision.REPARAR
        )
        self.assertEqual(len(response.data['versiones_anteriores']), 1)
        self.assertEqual(
            response.data['versiones_anteriores'][0]['decision_tecnico'],
            Dictamen.Decision.SOLICITAR_BAJA
        )
        self.assertEqual(
            response.data['versiones_anteriores'][0]['usuario'],
            self.admin.id
        )

        dictamen = Dictamen.objects.get(orden=self.orden)
        revision_actual = RevisionDictamen.objects.get(
            dictamen=dictamen,
            version=2
        )
        self.assertEqual(revision_actual.usuario, self.reviewer)
        self.assertEqual(
            revision_actual.decision_sistema,
            Dictamen.Decision.SOLICITAR_BAJA
        )

        get_response = self.client.get(self.url)
        self.assertEqual(get_response.status_code, 200)
        self.assertEqual(
            get_response.data['versiones_anteriores'][0]['version'],
            1
        )

    def test_revisa_dictamen_despues_del_rechazo_de_cambio(self):
        response = self.client.post(
            self.url,
            {
                'decision_tecnico': Dictamen.Decision.REASIGNAR,
                'observacion': 'Se recomienda reasignar.'
            },
            format='json'
        )
        self.assertEqual(response.status_code, 201)

        SolicitudCambioEquipo.objects.create(
            orden=self.orden,
            solicitante=self.admin,
            equipo_actual=self.orden.equipo,
            perfil_destino=self.perfil,
            motivo='Solicitud de cambio rechazada.',
            estado=SolicitudCambioEquipo.Estado.RECHAZADA,
            fecha_resolucion=timezone.now()
        )

        self.client.force_authenticate(user=self.reviewer)
        response = self.client.patch(
            self.url,
            {
                'decision_tecnico': Dictamen.Decision.REPARAR,
                'observacion': 'El equipo se reparará.'
            },
            format='json'
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.data['versiones_anteriores'][0]['decision_tecnico'],
            Dictamen.Decision.REASIGNAR
        )
        self.assertEqual(
            response.data['decision_tecnico'],
            Dictamen.Decision.REPARAR
        )
        dictamen = Dictamen.objects.get(orden=self.orden)
        self.assertEqual(dictamen.version, 2)
        self.assertEqual(
            RevisionDictamen.objects.get(
                dictamen=dictamen,
                version=2
            ).usuario,
            self.reviewer
        )

    def test_rechaza_revision_sin_solicitud_rechazada(self):
        self.client.post(
            self.url,
            {
                'decision_tecnico': Dictamen.Decision.REPARAR,
                'observacion': 'Dictamen inicial.'
            },
            format='json'
        )

        response = self.client.patch(
            self.url,
            {
                'decision_tecnico': Dictamen.Decision.REASIGNAR,
                'observacion': 'Nueva revisión.'
            },
            format='json'
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            Dictamen.objects.get(orden=self.orden).version,
            1
        )

    def test_rechaza_revision_si_hay_una_solicitud_pendiente(self):
        self.client.post(
            self.url,
            {
                'decision_tecnico': Dictamen.Decision.REPARAR,
                'observacion': 'Dictamen inicial.'
            },
            format='json'
        )
        SolicitudBaja.objects.create(
            orden=self.orden,
            estado=SolicitudBaja.Estado.RECHAZADA,
            motivo='Solicitud anterior.',
            fecha_resolucion=timezone.now()
        )
        SolicitudCambioEquipo.objects.create(
            orden=self.orden,
            solicitante=self.admin,
            equipo_actual=self.orden.equipo,
            perfil_destino=self.perfil,
            motivo='Solicitud pendiente.',
            estado=SolicitudCambioEquipo.Estado.PENDIENTE
        )

        response = self.client.patch(
            self.url,
            {
                'decision_tecnico': Dictamen.Decision.REASIGNAR,
                'observacion': 'Nueva revisión.'
            },
            format='json'
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            Dictamen.objects.get(orden=self.orden).version,
            1
        )

    def test_rechaza_revision_a_usuario_sin_permiso_admin(self):
        self.client.post(
            self.url,
            {
                'decision_tecnico': Dictamen.Decision.REPARAR,
                'observacion': 'Dictamen inicial.'
            },
            format='json'
        )
        SolicitudBaja.objects.create(
            orden=self.orden,
            estado=SolicitudBaja.Estado.RECHAZADA,
            motivo='Solicitud rechazada.',
            fecha_resolucion=timezone.now()
        )
        self.client.force_authenticate(user=self.colaborador)

        response = self.client.patch(
            self.url,
            {
                'decision_tecnico': Dictamen.Decision.REASIGNAR,
                'observacion': 'Nueva revisión.'
            },
            format='json'
        )

        self.assertEqual(response.status_code, 403)

    def test_rechaza_orden_que_no_esta_en_diagnostico(self):
        self.orden.estado = OrdenMantenimiento.Estado.GENERADA
        self.orden.save(update_fields=['estado'])

        response = self.client.post(
            self.url,
            {
                'decision_tecnico': Dictamen.Decision.REPARAR,
                'observacion': 'El equipo puede repararse.'
            },
            format='json'
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(Dictamen.objects.filter(orden=self.orden).exists())

    def test_rechaza_dictamen_duplicado(self):
        Dictamen.objects.create(
            orden=self.orden,
            decision_sistema=Dictamen.Decision.REPARAR,
            decision_tecnico=Dictamen.Decision.REPARAR,
            observacion='Dictamen existente.'
        )

        response = self.client.post(
            self.url,
            {
                'decision_tecnico': Dictamen.Decision.REPARAR,
                'observacion': 'Segundo dictamen.'
            },
            format='json'
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Dictamen.objects.filter(orden=self.orden).count(), 1)

    def test_lista_dictamenes_de_orden_cerrada_con_revisiones(self):
        self.orden.estado = OrdenMantenimiento.Estado.CERRADA
        self.orden.save(update_fields=['estado'])
        dictamen = Dictamen.objects.create(
            orden=self.orden,
            decision_sistema=Dictamen.Decision.REPARAR,
            decision_tecnico=Dictamen.Decision.REASIGNAR,
            observacion='Dictamen vigente.',
            version=2
        )
        RevisionDictamen.objects.create(
            dictamen=dictamen,
            version=1,
            decision_sistema=Dictamen.Decision.REPARAR,
            decision_tecnico=Dictamen.Decision.REPARAR,
            observacion='Dictamen inicial.',
            fecha_emision=timezone.now(),
            usuario=self.admin
        )
        RevisionDictamen.objects.create(
            dictamen=dictamen,
            version=2,
            decision_sistema=Dictamen.Decision.REPARAR,
            decision_tecnico=Dictamen.Decision.REASIGNAR,
            observacion='Dictamen vigente.',
            fecha_emision=timezone.now(),
            usuario=self.reviewer
        )
        url = reverse('core-dictamenes-historial')

        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        historial = response.data[0]
        self.assertEqual(historial['orden']['id'], self.orden.id)
        self.assertEqual(
            historial['orden']['estado'],
            OrdenMantenimiento.Estado.CERRADA
        )
        self.assertEqual(
            historial['orden']['equipo'],
            str(self.orden.equipo)
        )
        self.assertEqual(
            historial['decision_tecnico'],
            Dictamen.Decision.REASIGNAR
        )
        self.assertEqual(len(historial['versiones_anteriores']), 1)
        self.assertEqual(historial['versiones_anteriores'][0]['version'], 1)

    def test_historial_dictamenes_requiere_administrador_ti(self):
        self.client.force_authenticate(user=self.colaborador)

        response = self.client.get(reverse('core-dictamenes-historial'))

        self.assertEqual(response.status_code, 403)

    def test_rechaza_orden_inexistente(self):
        url = reverse(
            'core-dictamen-orden',
            kwargs={'orden_id': self.orden.id + 999}
        )

        response = self.client.post(
            url,
            {
                'decision_tecnico': Dictamen.Decision.REPARAR,
                'observacion': 'Orden inexistente.'
            },
            format='json'
        )

        self.assertEqual(response.status_code, 404)


class SolicitudReintentosAPITests(TestCase):

    def setUp(self):
        self.area = Area.objects.create(
            nombre='Area de reintentos',
            descripcion='Area para pruebas de solicitudes'
        )
        self.perfil = PerfilPuesto.objects.create(
            nombre='Perfil reintentos',
            ram_minima_gb=8,
            almacenamiento_minimo_gb=256,
            nivel_cpu_minimo=2
        )
        self.rol_admin = Rol.objects.create(nombre='Administrador TI')
        self.rol_colaborador = Rol.objects.create(nombre='Colaborador')
        self.admin = Usuario.objects.create_user(
            correo='admin_reintentos@test.com',
            password='Prueba12345',
            nombre='Admin',
            apellido='Reintentos',
            rol=self.rol_admin,
            area=self.area,
            perfil_puesto=self.perfil
        )
        self.colaborador = Usuario.objects.create_user(
            correo='colaborador_reintentos@test.com',
            password='Prueba12345',
            nombre='Colaborador',
            apellido='Reintentos',
            rol=self.rol_colaborador,
            area=self.area,
            perfil_puesto=self.perfil
        )
        self.tipo = TipoEquipo.objects.create(
            nombre='Laptop reintentos',
            vida_util_meses=36,
            frecuencia_mantenimiento_dias=90
        )

        self.equipo_baja = self.crear_equipo(
            'RETRY-BAJA',
            Equipo.Estado.EN_MANTENIMIENTO
        )
        self.orden_baja = OrdenMantenimiento.objects.create(
            equipo=self.equipo_baja,
            origen=OrdenMantenimiento.Origen.REPORTE_FALLA,
            estado=OrdenMantenimiento.Estado.EN_DIAGNOSTICO,
            descripcion='Orden para reintento de baja'
        )
        Dictamen.objects.create(
            orden=self.orden_baja,
            decision_sistema=Dictamen.Decision.SOLICITAR_BAJA,
            decision_tecnico=Dictamen.Decision.SOLICITAR_BAJA,
            observacion='Se recomienda solicitar la baja.'
        )

        self.equipo_cambio = self.crear_equipo(
            'RETRY-CAMBIO',
            Equipo.Estado.EN_MANTENIMIENTO
        )
        Asignacion.objects.create(
            equipo=self.equipo_cambio,
            colaborador=self.colaborador,
            fecha_inicio=timezone.localdate(),
            vigente=True
        )
        self.orden_cambio = OrdenMantenimiento.objects.create(
            equipo=self.equipo_cambio,
            origen=OrdenMantenimiento.Origen.REPORTE_FALLA,
            estado=OrdenMantenimiento.Estado.EN_DIAGNOSTICO,
            descripcion='Orden para reintento de cambio'
        )
        Dictamen.objects.create(
            orden=self.orden_cambio,
            decision_sistema=Dictamen.Decision.REASIGNAR,
            decision_tecnico=Dictamen.Decision.REASIGNAR,
            observacion='Se recomienda reasignar.'
        )

        self.equipo_independiente = self.crear_equipo(
            'RETRY-INDEP',
            Equipo.Estado.ACTIVO
        )
        Asignacion.objects.create(
            equipo=self.equipo_independiente,
            colaborador=self.colaborador,
            fecha_inicio=timezone.localdate(),
            vigente=True
        )
        self.equipo_sin_asignar = self.crear_equipo(
            'RETRY-SIN-ASIGNAR',
            Equipo.Estado.ACTIVO
        )

        self.client = APIClient()
        self.client.force_authenticate(user=self.admin)
        self.baja_url = reverse('core-solicitudes-baja')
        self.cambio_url = reverse('solicitudes-cambio-equipo')

    def crear_equipo(self, codigo, estado):
        return Equipo.objects.create(
            codigo_inventario=codigo,
            tipo_equipo=self.tipo,
            marca='Dell',
            modelo='Latitude',
            fecha_adquisicion=timezone.localdate(),
            costo_adquisicion=Decimal('900.00'),
            estado=estado,
            ram_gb=16,
            almacenamiento_gb=512,
            tipo_almacenamiento='SSD',
            nivel_cpu=3,
            salud_bateria=100,
            tiene_bateria=True,
            contiene_datos=False
        )

    def datos_cambio(self, equipo_actual, orden=None, solicitante=None):
        datos = {
            'solicitante_id': (solicitante or self.colaborador).id,
            'equipo_actual_id': equipo_actual.id,
            'perfil_destino_id': self.perfil.id,
            'motivo': 'Solicitud de cambio de prueba.'
        }
        if orden is not None:
            datos['orden_id'] = orden.id
        return datos

    def resolver_baja(self, solicitud_id, decision):
        return self.client.post(
            reverse(
                'core-resolver-solicitud-baja',
                kwargs={'solicitud_id': solicitud_id}
            ),
            {
                'estado': decision,
                'observacion_admin': 'Resolución de prueba.'
            },
            format='json'
        )

    def resolver_cambio(self, solicitud_id, decision):
        return self.client.post(
            reverse(
                'resolver-solicitud-cambio-equipo',
                kwargs={'solicitud_id': solicitud_id}
            ),
            {
                'estado': decision,
                'observacion_admin': 'Resolución de prueba.'
            },
            format='json'
        )

    def test_permite_reintento_de_baja_y_conserva_solicitudes(self):
        primera = self.client.post(
            self.baja_url,
            {'orden_id': self.orden_baja.id, 'motivo': 'Primer intento.'},
            format='json'
        )
        self.assertEqual(primera.status_code, 201)
        primera_id = primera.data['id']

        rechazo = self.resolver_baja(
            primera_id,
            SolicitudBaja.Estado.RECHAZADA
        )
        self.assertEqual(rechazo.status_code, 200)
        self.equipo_baja.refresh_from_db()
        self.assertEqual(
            self.equipo_baja.estado,
            Equipo.Estado.EN_MANTENIMIENTO
        )
        historial_tras_rechazo = HistorialEquipo.objects.filter(
            equipo=self.equipo_baja
        ).count()

        segunda = self.client.post(
            self.baja_url,
            {'orden_id': self.orden_baja.id, 'motivo': 'Segundo intento.'},
            format='json'
        )
        self.assertEqual(segunda.status_code, 201)
        segunda_id = segunda.data['id']
        self.assertNotEqual(primera_id, segunda_id)
        self.equipo_baja.refresh_from_db()
        self.assertEqual(
            self.equipo_baja.estado,
            Equipo.Estado.EN_MANTENIMIENTO
        )
        self.assertEqual(
            HistorialEquipo.objects.filter(equipo=self.equipo_baja).count(),
            historial_tras_rechazo
        )

        intento_repetido = self.resolver_baja(
            primera_id,
            SolicitudBaja.Estado.RECHAZADA
        )
        self.assertEqual(intento_repetido.status_code, 400)
        self.assertEqual(
            SolicitudBaja.objects.get(pk=segunda_id).estado,
            SolicitudBaja.Estado.PENDIENTE
        )
        segundo_rechazo = self.resolver_baja(
            segunda_id,
            SolicitudBaja.Estado.RECHAZADA
        )
        self.assertEqual(segundo_rechazo.status_code, 200)
        self.assertEqual(segundo_rechazo.data['solicitud_id'], segunda_id)
        self.assertEqual(SolicitudBaja.objects.filter(orden=self.orden_baja).count(), 2)
        self.assertEqual(
            SolicitudBaja.objects.get(pk=primera_id).estado,
            SolicitudBaja.Estado.RECHAZADA
        )
        self.assertEqual(
            SolicitudBaja.objects.get(pk=segunda_id).estado,
            SolicitudBaja.Estado.RECHAZADA
        )

    def test_aprueba_el_segundo_intento_de_baja_y_conserva_historial(self):
        asignacion = Asignacion.objects.create(
            equipo=self.equipo_baja,
            colaborador=self.colaborador,
            fecha_inicio=timezone.localdate(),
            vigente=True
        )
        primera = self.client.post(
            self.baja_url,
            {'orden_id': self.orden_baja.id, 'motivo': 'Primer intento.'},
            format='json'
        )
        self.assertEqual(primera.status_code, 201)
        primera_id = primera.data['id']

        rechazo = self.resolver_baja(
            primera_id,
            SolicitudBaja.Estado.RECHAZADA
        )
        self.assertEqual(rechazo.status_code, 200)
        asignacion.refresh_from_db()
        self.assertTrue(asignacion.vigente)
        self.assertIsNone(asignacion.fecha_fin)

        segunda = self.client.post(
            self.baja_url,
            {'orden_id': self.orden_baja.id, 'motivo': 'Segundo intento.'},
            format='json'
        )
        self.assertEqual(segunda.status_code, 201)
        segunda_id = segunda.data['id']
        self.assertNotEqual(primera_id, segunda_id)

        aprobacion = self.resolver_baja(
            segunda_id,
            SolicitudBaja.Estado.APROBADA
        )
        self.assertEqual(aprobacion.status_code, 200)
        self.assertEqual(aprobacion.data['solicitud_id'], segunda_id)

        primera_solicitud = SolicitudBaja.objects.get(pk=primera_id)
        segunda_solicitud = SolicitudBaja.objects.get(pk=segunda_id)
        self.assertEqual(
            primera_solicitud.estado,
            SolicitudBaja.Estado.RECHAZADA
        )
        self.assertEqual(
            segunda_solicitud.estado,
            SolicitudBaja.Estado.APROBADA
        )

        self.equipo_baja.refresh_from_db()
        self.orden_baja.refresh_from_db()
        self.assertEqual(
            self.equipo_baja.estado,
            Equipo.Estado.DADO_DE_BAJA
        )
        self.assertEqual(
            self.orden_baja.estado,
            OrdenMantenimiento.Estado.CERRADA
        )
        asignacion.refresh_from_db()
        self.assertFalse(asignacion.vigente)
        self.assertEqual(asignacion.fecha_fin, timezone.localdate())

        historial = list(
            HistorialEquipo.objects.filter(
                equipo=self.equipo_baja
            ).order_by('id')
        )
        self.assertEqual(len(historial), 3)
        self.assertEqual(
            [
                (registro.estado_anterior, registro.estado_nuevo)
                for registro in historial
            ],
            [
                (
                    Equipo.Estado.EN_MANTENIMIENTO,
                    Equipo.Estado.BAJA_SOLICITADA
                ),
                (
                    Equipo.Estado.BAJA_SOLICITADA,
                    Equipo.Estado.EN_MANTENIMIENTO
                ),
                (
                    Equipo.Estado.EN_MANTENIMIENTO,
                    Equipo.Estado.DADO_DE_BAJA
                )
            ]
        )

    def test_permite_reintento_de_cambio_y_resuelve_por_id(self):
        primera = self.client.post(
            self.cambio_url,
            self.datos_cambio(self.equipo_cambio, self.orden_cambio),
            format='json'
        )
        self.assertEqual(primera.status_code, 201)
        primera_id = primera.data['id']

        rechazo = self.resolver_cambio(
            primera_id,
            SolicitudCambioEquipo.Estado.RECHAZADA
        )
        self.assertEqual(rechazo.status_code, 200)

        segunda = self.client.post(
            self.cambio_url,
            self.datos_cambio(self.equipo_cambio, self.orden_cambio),
            format='json'
        )
        self.assertEqual(segunda.status_code, 201)
        segunda_id = segunda.data['id']
        self.assertNotEqual(primera_id, segunda_id)

        intento_repetido = self.resolver_cambio(
            primera_id,
            SolicitudCambioEquipo.Estado.RECHAZADA
        )
        self.assertEqual(intento_repetido.status_code, 400)
        self.assertEqual(
            SolicitudCambioEquipo.objects.get(pk=segunda_id).estado,
            SolicitudCambioEquipo.Estado.PENDIENTE
        )
        segundo_rechazo = self.resolver_cambio(
            segunda_id,
            SolicitudCambioEquipo.Estado.RECHAZADA
        )
        self.assertEqual(segundo_rechazo.status_code, 200)
        self.assertEqual(segundo_rechazo.data['solicitud_id'], segunda_id)

        self.assertEqual(
            SolicitudCambioEquipo.objects.filter(
                orden=self.orden_cambio
            ).count(),
            2
        )
        self.assertEqual(
            SolicitudCambioEquipo.objects.get(pk=primera_id).estado,
            SolicitudCambioEquipo.Estado.RECHAZADA
        )
        self.assertEqual(
            SolicitudCambioEquipo.objects.get(pk=segunda_id).estado,
            SolicitudCambioEquipo.Estado.RECHAZADA
        )
        self.equipo_cambio.refresh_from_db()
        self.assertEqual(
            self.equipo_cambio.estado,
            Equipo.Estado.EN_MANTENIMIENTO
        )
        self.assertTrue(
            Asignacion.objects.get(
                equipo=self.equipo_cambio,
                colaborador=self.colaborador
            ).vigente
        )

    def test_rechaza_solicitudes_pendientes_duplicadas(self):
        baja = self.client.post(
            self.baja_url,
            {'orden_id': self.orden_baja.id, 'motivo': 'Primer intento.'},
            format='json'
        )
        duplicada_baja = self.client.post(
            self.baja_url,
            {'orden_id': self.orden_baja.id, 'motivo': 'Duplicada.'},
            format='json'
        )
        self.assertEqual(baja.status_code, 201)
        self.assertEqual(duplicada_baja.status_code, 400)
        self.assertIn('pendiente', duplicada_baja.data['error'])

        cambio = self.client.post(
            self.cambio_url,
            self.datos_cambio(self.equipo_cambio, self.orden_cambio),
            format='json'
        )
        duplicado_cambio = self.client.post(
            self.cambio_url,
            self.datos_cambio(self.equipo_cambio, self.orden_cambio),
            format='json'
        )
        self.assertEqual(cambio.status_code, 201)
        self.assertEqual(duplicado_cambio.status_code, 400)
        self.assertIn('pendiente', duplicado_cambio.data['error'])

        independiente = self.client.post(
            self.cambio_url,
            self.datos_cambio(self.equipo_independiente),
            format='json'
        )
        duplicado_independiente = self.client.post(
            self.cambio_url,
            self.datos_cambio(self.equipo_independiente),
            format='json'
        )
        self.assertEqual(independiente.status_code, 201)
        self.assertEqual(duplicado_independiente.status_code, 400)
        self.assertIn('solicitante y equipo actual', duplicado_independiente.data['error'])

    def test_restricciones_de_unicidad_en_base_de_datos(self):
        SolicitudBaja.objects.create(
            orden=self.orden_baja,
            motivo='Baja pendiente.'
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                SolicitudBaja.objects.create(
                    orden=self.orden_baja,
                    motivo='Baja duplicada.'
                )

        cambio_vinculado = {
            'orden': self.orden_cambio,
            'solicitante': self.colaborador,
            'equipo_actual': self.equipo_cambio,
            'perfil_destino': self.perfil,
            'motivo': 'Cambio vinculado pendiente.'
        }
        SolicitudCambioEquipo.objects.create(**cambio_vinculado)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                SolicitudCambioEquipo.objects.create(**cambio_vinculado)

        cambio_independiente = {
            'solicitante': self.colaborador,
            'equipo_actual': self.equipo_independiente,
            'perfil_destino': self.perfil,
            'motivo': 'Cambio independiente pendiente.'
        }
        SolicitudCambioEquipo.objects.create(**cambio_independiente)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                SolicitudCambioEquipo.objects.create(**cambio_independiente)

    def test_colaborador_puede_solicitar_cambio_pero_no_baja(self):
        self.client.force_authenticate(user=self.colaborador)
        respuesta_baja = self.client.post(
            self.baja_url,
            {'orden_id': self.orden_baja.id, 'motivo': 'No permitido.'},
            format='json'
        )
        self.assertEqual(respuesta_baja.status_code, 403)

        respuesta_cambio = self.client.post(
            self.cambio_url,
            self.datos_cambio(
                self.equipo_independiente,
                solicitante=self.admin
            ),
            format='json'
        )
        self.assertEqual(respuesta_cambio.status_code, 201)
        self.assertEqual(
            respuesta_cambio.data['solicitante_id'],
            self.colaborador.id
        )

    def test_conserva_validaciones_de_orden_y_asignacion(self):
        self.orden_baja.estado = OrdenMantenimiento.Estado.GENERADA
        self.orden_baja.save(update_fields=['estado'])
        baja_orden_invalida = self.client.post(
            self.baja_url,
            {'orden_id': self.orden_baja.id, 'motivo': 'Orden inválida.'},
            format='json'
        )
        self.assertEqual(baja_orden_invalida.status_code, 400)

        cambio_sin_asignacion = self.client.post(
            self.cambio_url,
            self.datos_cambio(self.equipo_sin_asignar),
            format='json'
        )
        self.assertEqual(cambio_sin_asignacion.status_code, 400)
        self.assertIn('equipo_actual_id', cambio_sin_asignacion.data)


class RepuestoCatalogoAPITests(TestCase):

    def setUp(self):
        self.rol_admin = Rol.objects.create(nombre='Administrador TI')
        self.rol_colaborador = Rol.objects.create(nombre='Colaborador')
        self.area = Area.objects.create(
            nombre='Area de repuestos',
            descripcion='Area de pruebas'
        )
        self.perfil = PerfilPuesto.objects.create(
            nombre='Perfil de repuestos',
            ram_minima_gb=8,
            almacenamiento_minimo_gb=256,
            nivel_cpu_minimo=2
        )
        self.admin = Usuario.objects.create_user(
            correo='admin_repuestos@test.com',
            password='Prueba12345',
            nombre='Admin',
            apellido='Repuestos',
            rol=self.rol_admin,
            area=self.area,
            perfil_puesto=self.perfil
        )
        self.colaborador = Usuario.objects.create_user(
            correo='colaborador_repuestos@test.com',
            password='Prueba12345',
            nombre='Colaborador',
            apellido='Repuestos',
            rol=self.rol_colaborador,
            area=self.area,
            perfil_puesto=self.perfil
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.admin)
        self.url = reverse('repuesto-list')

    def datos_equipo(self):
        tipo = TipoEquipo.objects.create(
            nombre='Laptop repuestos',
            vida_util_meses=36,
            frecuencia_mantenimiento_dias=90
        )
        equipo = Equipo.objects.create(
            codigo_inventario='REP-001',
            tipo_equipo=tipo,
            marca='Dell',
            modelo='Latitude',
            fecha_adquisicion=timezone.localdate(),
            costo_adquisicion=Decimal('1000.00'),
            estado=Equipo.Estado.EN_MANTENIMIENTO,
            ram_gb=16,
            almacenamiento_gb=512,
            tipo_almacenamiento='SSD',
            nivel_cpu=3,
            salud_bateria=100
        )
        return OrdenMantenimiento.objects.create(
            equipo=equipo,
            origen=OrdenMantenimiento.Origen.REPORTE_FALLA,
            estado=OrdenMantenimiento.Estado.EN_DIAGNOSTICO,
            descripcion='Orden para asociar repuestos'
        )

    def test_admin_puede_crear_consultar_y_editar_repuesto(self):
        response = self.client.post(
            self.url,
            {
                'nombre': 'SSD 1TB',
                'descripcion': 'Unidad de estado sólido.'
            },
            format='json'
        )

        self.assertEqual(response.status_code, 201, response.data)
        repuesto_id = response.data['id']
        self.assertTrue(response.data['activo'])

        listado = self.client.get(self.url)
        self.assertEqual(listado.status_code, 200)
        self.assertEqual(len(listado.data), 1)

        detalle_url = reverse(
            'repuesto-detail',
            kwargs={'pk': repuesto_id}
        )
        detalle = self.client.get(detalle_url)
        self.assertEqual(detalle.status_code, 200)
        self.assertEqual(detalle.data['nombre'], 'SSD 1TB')

        actualizado = self.client.patch(
            detalle_url,
            {
                'nombre': 'SSD 2TB',
                'descripcion': 'Unidad actualizada.'
            },
            format='json'
        )
        self.assertEqual(actualizado.status_code, 200)
        self.assertEqual(actualizado.data['nombre'], 'SSD 2TB')

        duplicado = self.client.post(
            self.url,
            {'nombre': 'SSD 2TB'},
            format='json'
        )
        self.assertEqual(duplicado.status_code, 400)
        self.assertIn('nombre', duplicado.data)

        vacio = self.client.post(
            self.url,
            {'nombre': '   '},
            format='json'
        )
        self.assertEqual(vacio.status_code, 400)
        self.assertIn('nombre', vacio.data)

    def test_delete_desactiva_y_conserva_repuesto_usado(self):
        repuesto = Repuesto.objects.create(nombre='Memoria RAM')
        orden = self.datos_equipo()
        uso = RepuestoOrden.objects.create(
            orden=orden,
            repuesto=repuesto,
            cantidad=1,
            costo_unitario=Decimal('50.00')
        )
        detalle_url = reverse(
            'repuesto-detail',
            kwargs={'pk': repuesto.pk}
        )

        response = self.client.delete(detalle_url)

        self.assertEqual(response.status_code, 204)
        repuesto.refresh_from_db()
        self.assertFalse(repuesto.activo)
        self.assertTrue(
            RepuestoOrden.objects.filter(pk=uso.pk, repuesto=repuesto).exists()
        )

    def test_repuesto_activo_sigue_asociandose_a_una_orden(self):
        repuesto_response = self.client.post(
            self.url,
            {'nombre': 'Bateria'},
            format='json'
        )
        self.assertEqual(repuesto_response.status_code, 201)
        orden = self.datos_equipo()

        uso_response = self.client.post(
            reverse('repuestos-orden'),
            {
                'orden_id': orden.pk,
                'repuesto_id': repuesto_response.data['id'],
                'cantidad': 2,
                'costo_unitario': '75.00'
            },
            format='json'
        )

        self.assertEqual(uso_response.status_code, 201, uso_response.data)
        self.assertTrue(
            RepuestoOrden.objects.filter(
                pk=uso_response.data['id'],
                orden=orden,
                repuesto_id=repuesto_response.data['id']
            ).exists()
        )

    def test_solo_administrador_ti_puede_gestionar_catalogo(self):
        repuesto = Repuesto.objects.create(nombre='Teclado')
        detalle_url = reverse(
            'repuesto-detail',
            kwargs={'pk': repuesto.pk}
        )
        self.client.force_authenticate(user=self.colaborador)

        responses = [
            self.client.get(self.url),
            self.client.post(
                self.url,
                {'nombre': 'Mouse'},
                format='json'
            ),
            self.client.get(detalle_url),
            self.client.patch(
                detalle_url,
                {'nombre': 'Teclado nuevo'},
                format='json'
            ),
            self.client.delete(detalle_url)
        ]

        self.assertEqual(
            [response.status_code for response in responses],
            [403, 403, 403, 403, 403]
        )
        repuesto.refresh_from_db()
        self.assertEqual(repuesto.nombre, 'Teclado')
        self.assertTrue(repuesto.activo)