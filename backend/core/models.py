
from django.db import models
from django.db.models import Q
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator, MaxValueValidator

class OrdenMantenimiento(models.Model):

    class Origen(models.TextChoices):
        PROGRAMADO = 'PROGRAMADO', 'Programado'
        ALERTA = 'ALERTA', 'Alerta del sistema'
        REPORTE_FALLA = 'REPORTE_FALLA', 'Falla reportada'

    class Estado(models.TextChoices):
        GENERADA = 'GENERADA', 'Generada'
        ASIGNADA = 'ASIGNADA', 'Asignada'
        EN_DIAGNOSTICO = 'EN_DIAGNOSTICO', 'En diagnóstico'
        CERRADA = 'CERRADA', 'Cerrada'

    equipo = models.ForeignKey(
        'equipos.Equipo',
        on_delete=models.PROTECT,
        related_name='ordenes_mantenimiento'
    )

    tecnico = models.ForeignKey(
        'usuarios.Usuario',
        on_delete=models.PROTECT,
        related_name='ordenes_asignadas',
        null=True,
        blank=True
    )

    origen = models.CharField(
        max_length=20,
        choices=Origen.choices
    )

    estado = models.CharField(
        max_length=20,
        choices=Estado.choices,
        default=Estado.GENERADA
    )

    descripcion = models.TextField(
        blank=True
    )

    fecha_generacion = models.DateTimeField(
        auto_now_add=True
    )

    fecha_asignacion = models.DateTimeField(
        null=True,
        blank=True
    )

    fecha_cierre = models.DateTimeField(
        null=True,
        blank=True
    )

    class Meta:
        verbose_name = 'orden de mantenimiento'
        verbose_name_plural = 'Órdenes de mantenimiento'
        ordering = ['-fecha_generacion']

        constraints = [
            models.UniqueConstraint(
                fields=['equipo'],
                condition=~Q(estado='CERRADA'),
                name='uq_orden_abierta_equipo'
            )
        ]

    def __str__(self):
        return (
            f'Orden #{self.id} - '
            f'{self.equipo.codigo_inventario}'
        )


class Falla(models.Model):

    class Severidad(models.TextChoices):
        LEVE = 'LEVE', 'Leve'
        GRAVE = 'GRAVE', 'Grave'
        CRITICA = 'CRITICA', 'Crítica'

    orden = models.ForeignKey(
        OrdenMantenimiento,
        on_delete=models.CASCADE,
        related_name='fallas'
    )

    severidad = models.CharField(
        max_length=10,
        choices=Severidad.choices
    )

    descripcion = models.TextField()

    fecha_falla = models.DateField()

    class Meta:
        verbose_name = 'falla'
        verbose_name_plural = 'Fallas'
        ordering = ['-fecha_falla']

    def __str__(self):
        return (
            f'{self.get_severidad_display()} - '
            f'Orden #{self.orden_id}'
        )


class IncidenteElectrico(models.Model):

    equipo = models.ForeignKey(
        'equipos.Equipo',
        on_delete=models.PROTECT,
        related_name='incidentes_electricos'
    )

    descripcion = models.TextField()

    fecha_incidente = models.DateField()

    class Meta:
        verbose_name = 'incidente eléctrico'
        verbose_name_plural = 'Incidentes eléctricos'
        ordering = ['-fecha_incidente']

    def __str__(self):
        return (
            f'Incidente eléctrico - '
            f'{self.equipo.codigo_inventario}'
        )


class Repuesto(models.Model):

    nombre = models.CharField(
        max_length=100,
        unique=True
    )

    descripcion = models.TextField(
        blank=True
    )

    activo = models.BooleanField(
        default=True
    )

    class Meta:
        verbose_name = 'repuesto'
        verbose_name_plural = 'Repuestos'
        ordering = ['nombre']

    def __str__(self):
        return self.nombre


class RepuestoOrden(models.Model):

    orden = models.ForeignKey(
        OrdenMantenimiento,
        on_delete=models.CASCADE,
        related_name='repuestos_utilizados'
    )

    repuesto = models.ForeignKey(
        Repuesto,
        on_delete=models.PROTECT,
        related_name='usos'
    )

    cantidad = models.PositiveIntegerField()

    costo_unitario = models.DecimalField(
        max_digits=10,
        decimal_places=2
    )

    class Meta:
        verbose_name = 'repuesto utilizado'
        verbose_name_plural = 'Repuestos utilizados'
        constraints = [
            models.CheckConstraint(
                condition=models.Q(cantidad__gt=0),
                name='ck_repuesto_cantidad_positiva'
            ),
            models.CheckConstraint(
                condition=models.Q(costo_unitario__gte=0),
                name='ck_repuesto_costo_no_negativo'
            )
        ]

    def __str__(self):
        return f'{self.repuesto.nombre} - Orden #{self.orden_id}'

    @property
    def subtotal(self):
        return self.cantidad * self.costo_unitario

class Dictamen(models.Model):

    class Decision(models.TextChoices):
        REPARAR = 'REPARAR', 'Reparar'
        REASIGNAR = 'REASIGNAR', 'Reasignar'
        SOLICITAR_BAJA = 'SOLICITAR_BAJA', 'Solicitar baja'

    orden = models.OneToOneField(
        OrdenMantenimiento,
        on_delete=models.PROTECT,
        related_name='dictamen'
    )

    decision_sistema = models.CharField(
        max_length=20,
        choices=Decision.choices
    )

    decision_tecnico = models.CharField(
        max_length=20,
        choices=Decision.choices
    )

    observacion = models.TextField()

    fecha_emision = models.DateTimeField(
        auto_now_add=True
    )

    version = models.PositiveIntegerField(
        default=1,
        editable=False
    )

    class Meta:
        verbose_name = 'dictamen'
        verbose_name_plural = 'Dictámenes'
        ordering = ['-fecha_emision']

    def __str__(self):
        return (
            f'Dictamen de orden #{self.orden_id}: '
            f'{self.get_decision_tecnico_display()}'
        )


class RevisionDictamen(models.Model):
    dictamen = models.ForeignKey(
        Dictamen,
        on_delete=models.PROTECT,
        related_name='revisiones'
    )

    version = models.PositiveIntegerField()

    decision_sistema = models.CharField(
        max_length=20,
        choices=Dictamen.Decision.choices
    )

    decision_tecnico = models.CharField(
        max_length=20,
        choices=Dictamen.Decision.choices
    )

    observacion = models.TextField()

    fecha_emision = models.DateTimeField()

    usuario = models.ForeignKey(
        'usuarios.Usuario',
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='revisiones_dictamen'
    )

    class Meta:
        verbose_name = 'revisión de dictamen'
        verbose_name_plural = 'Revisiones de dictámenes'
        ordering = ['version']
        constraints = [
            models.UniqueConstraint(
                fields=['dictamen', 'version'],
                name='uq_revision_dictamen_version'
            )
        ]

    def __str__(self):
        return f'Dictamen #{self.dictamen_id} - versión {self.version}'


class SolicitudBaja(models.Model):

    class Estado(models.TextChoices):
        PENDIENTE = 'PENDIENTE', 'Pendiente'
        APROBADA = 'APROBADA', 'Aprobada'
        RECHAZADA = 'RECHAZADA', 'Rechazada'

    orden = models.ForeignKey(
        OrdenMantenimiento,
        on_delete=models.PROTECT,
        related_name='solicitudes_baja'
    )

    estado = models.CharField(
        max_length=10,
        choices=Estado.choices,
        default=Estado.PENDIENTE
    )

    motivo = models.TextField()

    observacion_admin = models.TextField(blank=True)

    fecha_solicitud = models.DateTimeField(auto_now_add=True)

    fecha_resolucion = models.DateTimeField(
        null=True,
        blank=True
    )

    # Información del borrado seguro de datos
    metodo_borrado = models.CharField(
        max_length=100,
        blank=True
    )

    fecha_borrado = models.DateField(
        null=True,
        blank=True
    )

    responsable_borrado = models.ForeignKey(
        'usuarios.Usuario',
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='borrados_seguros'
    )

    class Meta:
        verbose_name = 'solicitud de baja'
        verbose_name_plural = 'Solicitudes de baja'
        ordering = ['-fecha_solicitud']
        constraints = [
            models.UniqueConstraint(
                fields=['orden'],
                condition=Q(estado='PENDIENTE'),
                name='uniq_baja_pending_orden'
            )
        ]

    def __str__(self):
        return f'Solicitud de baja - Orden #{self.orden_id}'

class HistorialEquipo(models.Model):

    equipo = models.ForeignKey(
        'equipos.Equipo',
        on_delete=models.PROTECT,
        related_name='historial_estados'
    )

    usuario = models.ForeignKey(
        'usuarios.Usuario',
        on_delete=models.PROTECT,
        related_name='cambios_estado_equipos'
    )

    estado_anterior = models.CharField(
        max_length=30,
        blank=True
    )

    estado_nuevo = models.CharField(
        max_length=30
    )

    fecha_cambio = models.DateTimeField(
        auto_now_add=True
    )

    observacion = models.TextField(
        blank=True
    )

    class Meta:
        verbose_name = 'historial de equipo'
        verbose_name_plural = 'Historial de equipos'
        ordering = ['-fecha_cambio']

    def __str__(self):
        return (
            f'{self.equipo.codigo_inventario}: '
            f'{self.estado_anterior} → {self.estado_nuevo}'
        )


class SolicitudCambioEquipo(models.Model):

    class Estado(models.TextChoices):
        PENDIENTE = 'PENDIENTE', 'Pendiente'
        APROBADA = 'APROBADA', 'Aprobada'
        RECHAZADA = 'RECHAZADA', 'Rechazada'
    orden = models.ForeignKey(
        OrdenMantenimiento,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='solicitudes_cambio_equipo'
    )

    solicitante = models.ForeignKey(
        'usuarios.Usuario',
        on_delete=models.PROTECT,
        related_name='solicitudes_cambio_equipo'
    )

    equipo_actual = models.ForeignKey(
        'equipos.Equipo',
        on_delete=models.PROTECT,
        related_name='solicitudes_como_equipo_actual'
    )

    area_destino = models.ForeignKey(
        'usuarios.Area',
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='solicitudes_cambio_equipo'
    )

    perfil_destino = models.ForeignKey(
        'usuarios.PerfilPuesto',
        on_delete=models.PROTECT,
        related_name='solicitudes_cambio_equipo'
    )

    equipo_seleccionado = models.ForeignKey(
        'equipos.Equipo',
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='solicitudes_como_equipo_seleccionado'
    )

    motivo = models.TextField()

    estado = models.CharField(
        max_length=10,
        choices=Estado.choices,
        default=Estado.PENDIENTE
    )

    observacion_admin = models.TextField(blank=True)

    fecha_solicitud = models.DateTimeField(auto_now_add=True)

    fecha_resolucion = models.DateTimeField(
        null=True,
        blank=True
    )

    class Meta:
        verbose_name = 'solicitud de cambio de equipo'
        verbose_name_plural = 'Solicitudes de cambio de equipo'
        ordering = ['-fecha_solicitud']
        constraints = [
            models.UniqueConstraint(
                fields=['orden'],
                condition=Q(estado='PENDIENTE', orden__isnull=False),
                name='uniq_cambio_pending_orden'
            ),
            models.UniqueConstraint(
                fields=['solicitante', 'equipo_actual'],
                condition=Q(estado='PENDIENTE', orden__isnull=True),
                name='uniq_cambio_indep_pending'
            )
        ]

    def __str__(self):
        return f'Solicitud de cambio de equipo #{self.id}'



class ConfiguracionMotorSalud(models.Model):
    """
    Parámetros configurables del Motor 1: índice de salud del equipo.
    Se utiliza un único registro de configuración.
    """

    # Penalización por antigüedad
    penalizacion_edad_maxima = models.DecimalField(
        max_digits=6, decimal_places=2, default=30.00,
        validators=[MinValueValidator(0)]
    )

    # Penalización por fallas
    puntos_falla_leve = models.DecimalField(
        max_digits=6, decimal_places=2, default=1.00,
        validators=[MinValueValidator(0)]
    )
    puntos_falla_grave = models.DecimalField(
        max_digits=6, decimal_places=2, default=3.00,
        validators=[MinValueValidator(0)]
    )
    puntos_falla_critica = models.DecimalField(
        max_digits=6, decimal_places=2, default=5.00,
        validators=[MinValueValidator(0)]
    )
    penalizacion_por_punto_falla = models.DecimalField(
        max_digits=6, decimal_places=2, default=4.00,
        validators=[MinValueValidator(0)]
    )
    penalizacion_fallas_maxima = models.DecimalField(
        max_digits=6, decimal_places=2, default=25.00,
        validators=[MinValueValidator(0)]
    )

    # Penalización por costo de reparaciones
    penalizacion_costo_maxima = models.DecimalField(
        max_digits=6, decimal_places=2, default=25.00,
        validators=[MinValueValidator(0)]
    )
    proporcion_costo_limite = models.DecimalField(
        max_digits=6, decimal_places=2, default=0.50,
        validators=[MinValueValidator(0.01)]
    )

    # Penalización por componentes
    penalizacion_bateria_maxima = models.DecimalField(
        max_digits=6, decimal_places=2, default=10.00,
        validators=[MinValueValidator(0)]
    )
    penalizacion_hdd = models.DecimalField(
        max_digits=6, decimal_places=2, default=5.00,
        validators=[MinValueValidator(0)]
    )

    # Penalización por incidentes eléctricos
    penalizacion_por_incidente = models.DecimalField(
        max_digits=6, decimal_places=2, default=2.50,
        validators=[MinValueValidator(0)]
    )
    penalizacion_electrica_maxima = models.DecimalField(
        max_digits=6, decimal_places=2, default=5.00,
        validators=[MinValueValidator(0)]
    )

    # Umbrales de clasificación
    umbral_saludable = models.DecimalField(
        max_digits=6, decimal_places=2, default=70.00,
        validators=[MinValueValidator(0), MaxValueValidator(100)]
    )
    umbral_vigilancia = models.DecimalField(
        max_digits=6, decimal_places=2, default=40.00,
        validators=[MinValueValidator(0), MaxValueValidator(100)]
    )

    class Meta:
        verbose_name = 'configuración del Motor 1'
        verbose_name_plural = 'Configuración del Motor 1'

    def clean(self):
        super().clean()

        if self.umbral_vigilancia >= self.umbral_saludable:
            raise ValidationError({
                'umbral_vigilancia':
                    'Debe ser inferior al umbral saludable.'
            })

    def save(self, *args, **kwargs):
        self.full_clean()
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def obtener(cls):
        configuracion, _ = cls.objects.get_or_create(pk=1)
        return configuracion

    def __str__(self):
        return 'Configuración del índice de salud'
