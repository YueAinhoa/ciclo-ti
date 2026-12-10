from datetime import date
from datetime import timedelta
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from usuarios.models import Area, PerfilPuesto, Rol, Usuario
from .models import Asignacion, Equipo, TipoEquipo


class EquipoEstadoYAsignacionTests(TestCase):

    def setUp(self):
        area = Area.objects.create(
            nombre='Area de equipos',
            descripcion='Area de pruebas'
        )
        perfil = PerfilPuesto.objects.create(
            nombre='Perfil de equipos',
            ram_minima_gb=8,
            almacenamiento_minimo_gb=256,
            nivel_cpu_minimo=2
        )
        rol = Rol.objects.create(nombre='Administrador TI')
        rol_colaborador = Rol.objects.create(nombre='Colaborador')
        self.admin = Usuario.objects.create_user(
            correo='admin_equipos@test.com',
            password='Prueba12345',
            nombre='Admin',
            apellido='Equipos',
            rol=rol,
            area=area,
            perfil_puesto=perfil
        )
        self.colaborador = Usuario.objects.create_user(
            correo='colaborador_equipos@test.com',
            password='Prueba12345',
            nombre='Colaborador',
            apellido='Equipos',
            rol=rol_colaborador,
            area=area,
            perfil_puesto=perfil
        )
        self.tipo = TipoEquipo.objects.create(
            nombre='Laptop API',
            vida_util_meses=36,
            frecuencia_mantenimiento_dias=90
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.admin)

    def datos_equipo(self, codigo):
        return {
            'codigo_inventario': codigo,
            'tipo_equipo': self.tipo.id,
            'marca': 'Dell',
            'modelo': 'Latitude',
            'fecha_adquisicion': date.today().isoformat(),
            'costo_adquisicion': '1000.00',
            'estado': Equipo.Estado.DADO_DE_BAJA,
            'ram_gb': 16,
            'almacenamiento_gb': 512,
            'tipo_almacenamiento': 'SSD',
            'nivel_cpu': 3,
            'salud_bateria': 100,
            'tiene_bateria': True,
            'contiene_datos': False
        }

    def crear_equipo(self, codigo):
        return Equipo.objects.create(
            codigo_inventario=codigo,
            tipo_equipo=self.tipo,
            marca='Dell',
            modelo='Latitude',
            fecha_adquisicion=timezone.localdate(),
            costo_adquisicion='1000.00',
            estado=Equipo.Estado.ACTIVO,
            ram_gb=16,
            almacenamiento_gb=512,
            tipo_almacenamiento='SSD',
            nivel_cpu=3,
            salud_bateria=100
        )

    def crear_asignacion(self, equipo):
        return Asignacion.objects.create(
            equipo=equipo,
            colaborador=self.colaborador,
            fecha_inicio=timezone.localdate(),
            vigente=True
        )

    def test_api_crea_equipo_siempre_como_activo(self):
        response = self.client.post(
            reverse('equipo-list'),
            self.datos_equipo('API-001'),
            format='json'
        )

        self.assertEqual(response.status_code, 201, response.data)
        equipo = Equipo.objects.get(codigo_inventario='API-001')
        self.assertEqual(equipo.estado, Equipo.Estado.ACTIVO)
        self.assertEqual(response.data['estado'], Equipo.Estado.ACTIVO)

    def test_api_rechaza_cambio_directo_de_estado(self):
        equipo = self.crear_equipo('API-002')
        response = self.client.patch(
            reverse('equipo-detail', kwargs={'pk': equipo.pk}),
            {'estado': Equipo.Estado.DADO_DE_BAJA},
            format='json'
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn('estado', response.data)
        equipo.refresh_from_db()
        self.assertEqual(equipo.estado, Equipo.Estado.ACTIVO)

    def test_serializer_rechaza_asignacion_vigente_duplicada(self):
        equipo = self.crear_equipo('API-003')
        self.crear_asignacion(equipo)

        response = self.client.post(
            reverse('asignacion-list'),
            {
                'equipo': equipo.pk,
                'colaborador': self.colaborador.pk,
                'fecha_inicio': timezone.localdate().isoformat(),
                'vigente': True
            },
            format='json'
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn('equipo', response.data)
        self.assertEqual(
            Asignacion.objects.filter(equipo=equipo, vigente=True).count(),
            1
        )

    def test_api_crea_asignacion_con_colaborador_activo(self):
        equipo = self.crear_equipo('API-005')
        response = self.client.post(
            reverse('asignacion-list'),
            {
                'equipo': equipo.pk,
                'colaborador': self.colaborador.pk,
                'fecha_inicio': timezone.localdate().isoformat()
            },
            format='json'
        )

        self.assertEqual(response.status_code, 201, response.data)
        self.assertTrue(response.data['vigente'])
        self.assertIsNone(response.data['fecha_fin'])

    def test_serializer_rechaza_colaborador_con_rol_incorrecto(self):
        equipo = self.crear_equipo('API-006')
        response = self.client.post(
            reverse('asignacion-list'),
            {
                'equipo': equipo.pk,
                'colaborador': self.admin.pk,
                'fecha_inicio': timezone.localdate().isoformat()
            },
            format='json'
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn('colaborador', response.data)

    def test_serializer_rechaza_colaborador_inactivo(self):
        self.colaborador.is_active = False
        self.colaborador.save(update_fields=['is_active'])
        equipo = self.crear_equipo('API-007')

        response = self.client.post(
            reverse('asignacion-list'),
            {
                'equipo': equipo.pk,
                'colaborador': self.colaborador.pk,
                'fecha_inicio': timezone.localdate().isoformat()
            },
            format='json'
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn('colaborador', response.data)

    def test_serializer_rechaza_equipo_en_mantenimiento(self):
        equipo = self.crear_equipo('API-015')
        equipo.estado = Equipo.Estado.EN_MANTENIMIENTO
        equipo.save(update_fields=['estado'])

        response = self.client.post(
            reverse('asignacion-list'),
            {
                'equipo': equipo.pk,
                'colaborador': self.colaborador.pk,
                'fecha_inicio': timezone.localdate().isoformat()
            },
            format='json'
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn('equipo', response.data)

    def test_serializer_rechaza_colaborador_con_otra_asignacion_vigente(self):
        equipo_actual = self.crear_equipo('API-008')
        equipo_nuevo = self.crear_equipo('API-009')
        self.crear_asignacion(equipo_actual)

        response = self.client.post(
            reverse('asignacion-list'),
            {
                'equipo': equipo_nuevo.pk,
                'colaborador': self.colaborador.pk,
                'fecha_inicio': timezone.localdate().isoformat()
            },
            format='json'
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn('colaborador', response.data)

    def test_lista_disponible_incluye_equipo_de_la_asignacion_editada(self):
        equipo_actual = self.crear_equipo('API-010')
        equipo_ocupado = self.crear_equipo('API-011')
        equipo_libre = self.crear_equipo('API-012')
        asignacion_actual = self.crear_asignacion(equipo_actual)
        self.crear_asignacion(equipo_ocupado)

        response = self.client.get(
            reverse('equipo-list'),
            {
                'tipo': self.tipo.pk,
                'disponibles': 'true',
                'asignacion_id': asignacion_actual.pk
            }
        )

        self.assertEqual(response.status_code, 200)
        ids = {equipo['id'] for equipo in response.data}
        self.assertIn(equipo_actual.pk, ids)
        self.assertIn(equipo_libre.pk, ids)
        self.assertNotIn(equipo_ocupado.pk, ids)

    def test_edicion_vigente_permite_conservar_su_equipo(self):
        equipo = self.crear_equipo('API-016')
        asignacion = self.crear_asignacion(equipo)

        response = self.client.patch(
            reverse('asignacion-detail', kwargs={'pk': asignacion.pk}),
            {'fecha_inicio': (timezone.localdate() - timedelta(days=1)).isoformat()},
            format='json'
        )

        self.assertEqual(response.status_code, 200, response.data)
        asignacion.refresh_from_db()
        self.assertEqual(asignacion.equipo, equipo)
        self.assertTrue(asignacion.vigente)

    def test_edicion_ordinaria_conserva_estado_y_fecha_fin_finalizados(self):
        equipo = self.crear_equipo('API-013')
        fecha_fin = timezone.localdate()
        asignacion = Asignacion.objects.create(
            equipo=equipo,
            colaborador=self.colaborador,
            fecha_inicio=fecha_fin - timedelta(days=2),
            fecha_fin=fecha_fin,
            vigente=False
        )

        response = self.client.patch(
            reverse('asignacion-detail', kwargs={'pk': asignacion.pk}),
            {'fecha_inicio': (fecha_fin - timedelta(days=3)).isoformat()},
            format='json'
        )

        self.assertEqual(response.status_code, 200, response.data)
        asignacion.refresh_from_db()
        self.assertFalse(asignacion.vigente)
        self.assertEqual(asignacion.fecha_fin, fecha_fin)

    def test_edicion_rechaza_reactivar_asignacion_finalizada(self):
        fecha_fin = timezone.localdate()
        equipo = self.crear_equipo('API-014')
        asignacion = Asignacion.objects.create(
            equipo=equipo,
            colaborador=self.colaborador,
            fecha_inicio=fecha_fin - timedelta(days=2),
            fecha_fin=fecha_fin,
            vigente=False
        )

        response = self.client.patch(
            reverse('asignacion-detail', kwargs={'pk': asignacion.pk}),
            {'vigente': True, 'fecha_fin': None},
            format='json'
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn('vigente', response.data)
        asignacion.refresh_from_db()
        self.assertFalse(asignacion.vigente)
        self.assertEqual(asignacion.fecha_fin, fecha_fin)

    def test_base_de_datos_impide_dos_asignaciones_vigentes(self):
        equipo = self.crear_equipo('API-004')
        self.crear_asignacion(equipo)

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Asignacion.objects.create(
                    equipo=equipo,
                    colaborador=self.colaborador,
                    fecha_inicio=timezone.localdate(),
                    vigente=True
                )
