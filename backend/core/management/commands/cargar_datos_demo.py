
from datetime import date, timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from django.db import transaction

from usuarios.models import Rol, Area, PerfilPuesto
from equipos.models import Equipo, TipoEquipo


class Command(BaseCommand):
    help = 'Crea datos ficticios de demostración para CicloTI'

    PASSWORD_DEMO = 'CicloTI.Demo2026!'

    TIPOS = [
        ('Servidor', 60, 90),
        ('Impresora', 60, 180),
        ('Monitor', 72, 365),
        ('Teclado', 36, 365),
        ('Mouse', 36, 365),
        ('Switch', 72, 180),
        ('Router', 60, 180),
        ('Punto de acceso WiFi', 60, 180),
        ('Proyector', 60, 180),
        ('Escáner', 60, 180),
        ('UPS', 60, 90),
        ('Teléfono IP', 60, 180),
        ('Tablet', 48, 180),
        ('Smartphone', 36, 180),
        ('Cámara de seguridad', 60, 180),
        ('NVR', 60, 180),
        ('Firewall', 60, 90),
        ('Disco externo', 48, 180),
        ('Almacenamiento NAS', 60, 90),
        ('Lector de código de barras', 48, 180),
        ('Plotter', 84, 180),
        ('Docking station', 48, 180),
        ('Webcam', 36, 365),
        ('Micrófono', 36, 365),
        ('Parlantes', 48, 365),
        ('Control de acceso', 60, 180),
        ('Sistema de videoconferencia', 60, 180),
        ('Estación de trabajo', 60, 180),
    ]

    USUARIOS = [
        ('Carlos', 'Mendoza', 'carlos.mendoza@cicloti.com',
         'Administrador TI', 'Tecnología', 'Administrador TI'),
        ('Valeria', 'Torres', 'valeria.torres@cicloti.com',
         'Administrador TI', 'Tecnología', 'Administrador TI'),

        ('Daniela', 'Vargas', 'daniela.vargas@cicloti.com',
         'Colaborador', 'Tecnología', 'Desarrollador'),
        ('Andrés', 'Castro', 'andres.castro@cicloti.com',
         'Colaborador', 'Tecnología', 'Desarrollador'),
        ('Camila', 'Rojas', 'camila.rojas@cicloti.com',
         'Colaborador', 'Tecnología', 'Desarrollador'),
        ('Mateo', 'Herrera', 'mateo.herrera@cicloti.com',
         'Colaborador', 'Tecnología', 'Desarrollador'),
        ('Sofía', 'Cevallos', 'sofia.cevallos@cicloti.com',
         'Colaborador', 'Soporte', 'Técnico de soporte'),
        ('Gabriel', 'Paredes', 'gabriel.paredes@cicloti.com',
         'Colaborador', 'Mantenimiento', 'Técnico de soporte'),

        ('Diego', 'Salazar', 'diego.salazar@cicloti.com',
         'Tecnico', 'Soporte', 'Técnico de soporte'),
        ('Paola', 'Jiménez', 'paola.jimenez@cicloti.com',
         'Tecnico', 'Soporte', 'Técnico de soporte'),
        ('Sebastián', 'Mora', 'sebastian.mora@cicloti.com',
         'Tecnico', 'Mantenimiento', 'Técnico de soporte'),
        ('Andrea', 'Vega', 'andrea.vega@cicloti.com',
         'Tecnico', 'Mantenimiento', 'Técnico de soporte'),
        ('Luis', 'Ortega', 'luis.ortega@cicloti.com',
         'Tecnico', 'Soporte', 'Técnico de soporte'),

        ('Fernanda', 'León', 'fernanda.leon@cicloti.com',
         'Usuario', 'Tecnología', 'Desarrollador'),
        ('Ricardo', 'Núñez', 'ricardo.nunez@cicloti.com',
         'Usuario', 'Soporte', 'Técnico de soporte'),
        ('María', 'Acosta', 'maria.acosta@cicloti.com',
         'Usuario', 'Mantenimiento', 'Técnico de soporte'),
    ]
       
    EQUIPOS = [
        # codigo, tipo, marca, modelo, antiguedad_dias, costo,
        # estado, RAM, almacenamiento, tipo_almacenamiento,
        # CPU, salud_bateria, tiene_bateria, contiene_datos

        # LAPTOPS
        ('DEMO-EQ-001', 'Laptop', 'Dell', 'Latitude 5440', 180, '1250.00', 'Activo', 16, 512, 'SSD', 5, 95, True, True),
        ('DEMO-EQ-002', 'Laptop', 'Lenovo', 'ThinkPad E14', 400, '1100.00', 'Activo', 16, 512, 'SSD', 4, 82, True, True),
        ('DEMO-EQ-003', 'Laptop', 'HP', 'ProBook 450 G9', 700, '980.00', 'Activo', 16, 512, 'SSD', 4, 65, True, True),
        ('DEMO-EQ-004', 'Laptop', 'ASUS', 'ExpertBook B1', 900, '850.00', 'En mantenimiento', 8, 256, 'SSD', 3, 40, True, False),
        ('DEMO-EQ-005', 'Laptop', 'Acer', 'TravelMate P2', 1100, '790.00', 'Activo', 8, 512, 'SSD', 3, 55, True, True),
        ('DEMO-EQ-006', 'Laptop', 'Dell', 'Inspiron 15', 1300, '750.00', 'Baja solicitada', 8, 256, 'SSD', 2, 25, True, True),
        ('DEMO-EQ-007', 'Laptop', 'Lenovo', 'IdeaPad 5', 250, '1050.00', 'Activo', 16, 512, 'SSD', 4, 98, True, False),
        ('DEMO-EQ-008', 'Laptop', 'HP', 'EliteBook 840', 550, '1450.00', 'Activo', 32, 512, 'SSD', 5, 88, True, True),
        ('DEMO-EQ-009', 'Laptop', 'Apple', 'MacBook Pro', 1500, '2100.00', 'Dado de baja', 16, 512, 'SSD', 5, 15, True, False),
        ('DEMO-EQ-010', 'Laptop', 'ASUS', 'VivoBook 15', 120, '900.00', 'Activo', 16, 512, 'SSD', 4, 100, True, False),

        # COMPUTADORAS DE ESCRITORIO
        ('DEMO-EQ-011', 'Computadora', 'Dell', 'OptiPlex 7010', 300, '1150.00', 'Activo', 16, 512, 'SSD', 5, 100, False, True),
        ('DEMO-EQ-012', 'Computadora', 'HP', 'ProDesk 600', 800, '950.00', 'Activo', 16, 512, 'SSD', 4, 100, False, True),
        ('DEMO-EQ-013', 'Computadora', 'Lenovo', 'ThinkCentre M70', 1200, '820.00', 'En mantenimiento', 8, 256, 'SSD', 3, 100, False, False),
        ('DEMO-EQ-014', 'Computadora', 'Dell', 'Precision 3660', 200, '1850.00', 'Activo', 32, 1024, 'SSD', 5, 100, False, True),
        ('DEMO-EQ-015', 'Computadora', 'Acer', 'Veriton X', 1600, '680.00', 'Baja solicitada', 8, 256, 'HDD', 2, 100, False, False),

        # SERVIDORES
        ('DEMO-EQ-016', 'Servidor', 'Dell', 'PowerEdge T350', 500, '3200.00', 'Activo', 64, 2048, 'SSD', 5, 100, False, True),
        ('DEMO-EQ-017', 'Servidor', 'HPE', 'ProLiant ML30', 1000, '2800.00', 'En mantenimiento', 32, 2048, 'SSD', 4, 100, False, True),

        # IMPRESORAS
        ('DEMO-EQ-018', 'Impresora', 'HP', 'LaserJet Pro M404', 600, '420.00', 'Activo', 0, 0, 'N/A', 0, 100, False, False),
        ('DEMO-EQ-019', 'Impresora', 'Epson', 'EcoTank L6270', 300, '390.00', 'Activo', 0, 0, 'N/A', 0, 100, False, False),

        # MONITOR
        ('DEMO-EQ-020', 'Monitor', 'LG', 'UltraGear 27', 450, '380.00', 'Activo', 0, 0, 'N/A', 0, 100, False, False),

        # REDES
        ('DEMO-EQ-021', 'Switch', 'Cisco', 'Catalyst 9200', 700, '1500.00', 'Activo', 0, 0, 'N/A', 0, 100, False, True),
        ('DEMO-EQ-022', 'Router', 'MikroTik', 'RB4011', 350, '450.00', 'En mantenimiento', 0, 0, 'N/A', 0, 100, False, False),

        # UPS
        ('DEMO-EQ-023', 'UPS', 'APC', 'Smart-UPS 1500', 950, '780.00', 'Activo', 0, 0, 'N/A', 0, 70, True, False),
    ]

    @transaction.atomic
    def handle(self, *args, **options):
        Usuario = get_user_model()

        self.stdout.write('Iniciando carga de datos de demostración...')

        roles = {
            nombre: Rol.objects.get(nombre=nombre)
            for nombre in ['Administrador TI', 'Colaborador', 'Tecnico', 'Usuario']
        }

        areas = {
            nombre: Area.objects.get(nombre=nombre)
            for nombre in ['Tecnología', 'Soporte', 'Mantenimiento']
        }

        perfiles = {
            perfil.nombre: perfil
            for perfil in PerfilPuesto.objects.all()
        }

        # 1. Crear tipos de equipos faltantes.
        tipos_creados = 0

        for nombre, vida, frecuencia in self.TIPOS:
            _, creado = TipoEquipo.objects.get_or_create(
                nombre=nombre,
                defaults={
                    'vida_util_meses': vida,
                    'frecuencia_mantenimiento_dias': frecuencia,
                }
            )
            if creado:
                tipos_creados += 1

        self.stdout.write(f'Tipos de equipo creados: {tipos_creados}')

        # 2. Crear usuarios faltantes.
        usuarios_creados = 0

        for nombre, apellido, correo, rol, area, perfil in self.USUARIOS:
            if Usuario.objects.filter(correo=correo).exists():
                continue

            Usuario.objects.create_user(
                correo=correo,
                password=self.PASSWORD_DEMO,
                nombre=nombre,
                apellido=apellido,
                rol=roles[rol],
                area=areas[area],
                perfil_puesto=perfiles[perfil],
                is_active=True,
                is_staff=(rol == 'Administrador TI'),
            )

            usuarios_creados += 1

        self.stdout.write(f'Usuarios creados: {usuarios_creados}')

        # 3. Crear equipos faltantes.
        equipos_creados = 0
        hoy = date.today()

        for registro in self.EQUIPOS:
            (
                codigo, tipo, marca, modelo, antiguedad,
                costo, estado, ram, almacenamiento, tipo_almacenamiento,
                cpu, bateria, tiene_bateria, contiene_datos
            ) = registro

            if Equipo.objects.filter(codigo_inventario=codigo).exists():
                continue

            tipo_equipo = TipoEquipo.objects.get(nombre=tipo)

            fecha_adquisicion = hoy - timedelta(days=antiguedad)

            Equipo.objects.create(
                codigo_inventario=codigo,
                tipo_equipo=tipo_equipo,
                marca=marca,
                modelo=modelo,
                fecha_adquisicion=fecha_adquisicion,
                costo_adquisicion=Decimal(costo),
                estado=estado,
                ram_gb=ram,
                almacenamiento_gb=almacenamiento,
                tipo_almacenamiento=tipo_almacenamiento,
                nivel_cpu=cpu,
                salud_bateria=bateria,
                tiene_bateria=tiene_bateria,
                ultima_fecha_mantenimiento=hoy - timedelta(days=45),
                proxima_fecha_mantenimiento=hoy + timedelta(days=45),
                contiene_datos=contiene_datos,
            )

            equipos_creados += 1

        self.stdout.write(f'Equipos creados: {equipos_creados}')

        self.stdout.write(self.style.SUCCESS(
            '\nCarga de demostración terminada.'
        ))

        self.stdout.write(
            f'Usuarios totales: {Usuario.objects.count()}'
        )
        self.stdout.write(
            f'Tipos totales: {TipoEquipo.objects.count()}'
        )
        self.stdout.write(
            f'Equipos totales: {Equipo.objects.count()}'
        )

        self.stdout.write(
            f'\nContraseña común de los usuarios de demostración: '
            f'{self.PASSWORD_DEMO}'
        )

