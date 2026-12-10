
from decimal import Decimal
from equipos.models import Equipo, Asignacion
from usuarios.models import PerfilPuesto
from django.db import IntegrityError, transaction
from django.utils import timezone

from .models import (
    ConfiguracionMotorSalud,
    OrdenMantenimiento,
    Falla,
    IncidenteElectrico,
    RepuestoOrden,
    Dictamen,
    RevisionDictamen,
    HistorialEquipo,
    SolicitudBaja,
    SolicitudCambioEquipo,
)

def restar_un_anio(fecha):
    """
    Obtiene la fecha equivalente de hace un año.
    Maneja correctamente el 29 de febrero.
    """
    try:
        return fecha.replace(year=fecha.year - 1)
    except ValueError:
        return fecha.replace(year=fecha.year - 1, day=28)


def calcular_meses_transcurridos(fecha_inicio, fecha_fin):
    """
    Calcula los meses completos entre dos fechas.
    """
    meses = (
        (fecha_fin.year - fecha_inicio.year) * 12
        + fecha_fin.month - fecha_inicio.month
    )

    if fecha_fin.day < fecha_inicio.day:
        meses -= 1

    return max(0, meses)


def calcular_indice_salud(equipo):
    """
    Calcula el índice de salud de un equipo según
    los parámetros configurados para el Motor 1.
    """

    # Obtener la configuración del Motor 1
    config = ConfiguracionMotorSalud.obtener()

    hoy = timezone.localdate()
    fecha_limite = restar_un_anio(hoy)

    # 1. PENALIZACIÓN POR ANTIGÜEDAD

    meses_uso = calcular_meses_transcurridos(
        equipo.fecha_adquisicion,
        hoy
    )

    vida_util = equipo.tipo_equipo.vida_util_meses

    if vida_util <= 0:
        raise ValueError(
            'La vida útil del tipo de equipo debe ser mayor que cero.'
        )

    proporcion_vida_util = min(
        Decimal('1'),
        Decimal(meses_uso) / Decimal(vida_util)
    )

    penalizacion_edad = (
        config.penalizacion_edad_maxima * proporcion_vida_util
    )

    # 2. PENALIZACIÓN POR FALLAS

    fallas = Falla.objects.filter(
        orden__equipo=equipo,
        fecha_falla__gte=fecha_limite,
        fecha_falla__lte=hoy
    )

    puntos_severidad = {
        'LEVE': config.puntos_falla_leve,
        'GRAVE': config.puntos_falla_grave,
        'CRITICA': config.puntos_falla_critica
    }

    total_puntos_fallas = sum(
        (
            puntos_severidad.get(
                falla.severidad,
                Decimal('0')
            )
            for falla in fallas
        ),
        start=Decimal('0')
    )

    penalizacion_fallas = min(
        config.penalizacion_fallas_maxima,
        config.penalizacion_por_punto_falla * total_puntos_fallas
    )

    # 3. PENALIZACIÓN POR COSTO DE REPARACIONES

    repuestos = RepuestoOrden.objects.filter(
        orden__equipo=equipo
    )

    costo_reparaciones = sum(
        (
            Decimal(repuesto.cantidad) * repuesto.costo_unitario
            for repuesto in repuestos
        ),
        start=Decimal('0')
    )

    costo_adquisicion = equipo.costo_adquisicion

    if costo_adquisicion <= 0:
        raise ValueError(
            'El costo de adquisición debe ser mayor que cero.'
        )

    proporcion_reparaciones = (
        costo_reparaciones / costo_adquisicion
    )

    proporcion_costo_normalizada = (
        proporcion_reparaciones / config.proporcion_costo_limite
    )

    penalizacion_costo = (
        config.penalizacion_costo_maxima
        * min(Decimal('1'), proporcion_costo_normalizada)
    )

    # 4. PENALIZACIÓN POR COMPONENTES

    if equipo.tiene_bateria:
        salud_bateria = Decimal(str(equipo.salud_bateria))
    else:
        salud_bateria = Decimal('100')

    penalizacion_bateria = (
        config.penalizacion_bateria_maxima
        * (Decimal('1') - salud_bateria / Decimal('100'))
    )

    es_hdd = 'HDD' in equipo.tipo_almacenamiento.upper()

    penalizacion_almacenamiento = (
        config.penalizacion_hdd if es_hdd else Decimal('0')
    )

    penalizacion_componentes = (
        penalizacion_bateria
        + penalizacion_almacenamiento
    )

    # 5. PENALIZACIÓN POR INCIDENTES ELÉCTRICOS

    incidentes = IncidenteElectrico.objects.filter(
        equipo=equipo,
        fecha_incidente__gte=fecha_limite,
        fecha_incidente__lte=hoy
    )

    cantidad_incidentes = incidentes.count()

    penalizacion_electrica = min(
        config.penalizacion_electrica_maxima,
        config.penalizacion_por_incidente
        * Decimal(cantidad_incidentes)
    )

    # 6. CÁLCULO DEL ÍNDICE DE SALUD

    indice = max(
        Decimal('0'),
        Decimal('100')
        - penalizacion_edad
        - penalizacion_fallas
        - penalizacion_costo
        - penalizacion_componentes
        - penalizacion_electrica
    )

    indice = round(indice, 2)

    # 7. CLASIFICACIÓN Y RECOMENDACIÓN

    if indice >= config.umbral_saludable:
        nivel = 'SALUDABLE'
        recomendacion = 'Mantener el plan de mantenimiento vigente'

    elif indice >= config.umbral_vigilancia:
        nivel = 'EN_VIGILANCIA'
        recomendacion = 'Reforzar el mantenimiento y planificar el reemplazo'

    else:
        nivel = 'CRITICO'
        recomendacion = 'Evaluar la baja del equipo'

    # 8. REGLAS INDEPENDIENTES DEL ÍNDICE

    recomendar_baja_por_costo = (
        proporcion_reparaciones >= config.proporcion_costo_limite
    )

    alerta_vida_util = meses_uso >= vida_util

    return {
        'equipo': equipo.codigo_inventario,

        'indice_salud': float(indice),
        'nivel': nivel,
        'recomendacion': recomendacion,

        'detalle': {
            'meses_uso': meses_uso,
            'vida_util_meses': vida_util,

            'penalizacion_edad': float(round(penalizacion_edad, 2)),
            'total_puntos_fallas': float(total_puntos_fallas),
            'penalizacion_fallas': float(round(penalizacion_fallas, 2)),

            'costo_reparaciones': float(costo_reparaciones),
            'proporcion_reparaciones': float(
                round(proporcion_reparaciones, 4)
            ),
            'penalizacion_costo': float(round(penalizacion_costo, 2)),

            'salud_bateria': float(salud_bateria),
            'penalizacion_componentes': float(
                round(penalizacion_componentes, 2)
            ),

            'cantidad_incidentes_electricos': cantidad_incidentes,
            'penalizacion_electrica': float(
                round(penalizacion_electrica, 2)
            )
        },

        'alertas': {
            'recomendar_baja_por_costo': recomendar_baja_por_costo,
            'alerta_vida_util': alerta_vida_util
        }
    }


def recomendar_equipos(perfil, equipo_actual=None):
    """
    Motor 2: recomienda hasta tres equipos que cumplan
    los requisitos de un perfil de puesto.

    Los candidatos deben estar activos, disponibles
    y tener un índice de salud igual o superior a 40.
    """

    if perfil.ram_minima_gb <= 0 or perfil.nivel_cpu_minimo <= 0:
        raise ValueError(
            'Los requisitos mínimos de RAM y CPU deben ser mayores que cero.'
        )

    # Obtener los equipos que ya tienen una asignación vigente.
    equipos_asignados = Asignacion.objects.filter(
        vigente=True
    ).values_list('equipo_id', flat=True)

    # Filtrar candidatos disponibles.
    candidatos = Equipo.objects.filter(
        tipo_equipo__nombre__iexact='Laptop',
        estado=Equipo.Estado.ACTIVO,
        ram_gb__gte=perfil.ram_minima_gb,
        almacenamiento_gb__gte=perfil.almacenamiento_minimo_gb,
        nivel_cpu__gte=perfil.nivel_cpu_minimo
    ).exclude(
        id__in=equipos_asignados
    )

    if equipo_actual is not None:
        candidatos = candidatos.exclude(pk=equipo_actual.pk)

    recomendaciones = []

    for equipo in candidatos:
        # Calcular salud mediante el Motor 1.
        resultado_salud = calcular_indice_salud(equipo)
        salud = Decimal(str(resultado_salud['indice_salud']))

        # Descartar equipos con salud inferior a 40.
        if salud < Decimal('40'):
            continue

        # Calcular sobredimensionamiento.
        proporcion_ram = (
            Decimal(equipo.ram_gb) /
            Decimal(perfil.ram_minima_gb)
        )

        proporcion_cpu = (
            Decimal(equipo.nivel_cpu) /
            Decimal(perfil.nivel_cpu_minimo)
        )

        sobredimensionamiento = (
            proporcion_ram + proporcion_cpu
        ) / Decimal('2')

        # Calcular ajuste y puntaje final.
        ajuste = Decimal('100') / sobredimensionamiento

        puntaje = (
            Decimal('0.6') * ajuste
            + Decimal('0.4') * salud
        )

        recomendaciones.append({
            'equipo': equipo.codigo_inventario,
            'equipo_id': equipo.id,
            'indice_salud': float(salud),
            'sobredimensionamiento': float(
                round(sobredimensionamiento, 2)
            ),
            'ajuste': float(round(ajuste, 2)),
            'puntaje': float(round(puntaje, 2)),
            'explicacion': (
                f'Cumple los requisitos del perfil {perfil.nombre}: '
                f'{equipo.ram_gb} GB de RAM, '
                f'{equipo.almacenamiento_gb} GB de almacenamiento '
                f'y nivel CPU {equipo.nivel_cpu}. '
                f'Índice de salud: {salud}.'
            )
        })

    # Ordenar de mayor a menor puntaje.
    recomendaciones.sort(
        key=lambda item: (-item['puntaje'], item['equipo'])
    )

    # Devolver como máximo tres recomendaciones.
    return recomendaciones[:3]

def calcular_decision_sistema(orden):
    """
    Calcula la decisión recomendada por el sistema
    utilizando los motores de salud y recomendación.
    """

    equipo = orden.equipo

    # Motor 1: calcular la salud del equipo.
    resultado_salud = calcular_indice_salud(equipo)

    config = ConfiguracionMotorSalud.obtener()

    indice_salud = Decimal(
        str(resultado_salud['indice_salud'])
    )

    # Regla 1: recomendar solicitar la baja.
    if (
        resultado_salud['alertas']['recomendar_baja_por_costo']
        or indice_salud < Decimal(str(config.umbral_vigilancia))
    ):
        return Dictamen.Decision.SOLICITAR_BAJA

    # Buscar al custodio actual del equipo.
    asignacion = Asignacion.objects.filter(
        equipo=equipo,
        vigente=True
    ).select_related(
        'colaborador__perfil_puesto'
    ).first()

    # Regla 2: evaluar si el equipo cumple el perfil.
    if asignacion:
        perfil = asignacion.colaborador.perfil_puesto

        cumple_perfil = (
            equipo.ram_gb >= perfil.ram_minima_gb
            and equipo.almacenamiento_gb >= perfil.almacenamiento_minimo_gb
            and equipo.nivel_cpu >= perfil.nivel_cpu_minimo
        )

        if not cumple_perfil:
            recomendaciones = recomendar_equipos(
                perfil,
                equipo_actual=equipo
            )

            if recomendaciones:
                return Dictamen.Decision.REASIGNAR

    # Regla 3: si no se cumplen las anteriores, recomendar reparar.
    return Dictamen.Decision.REPARAR


def revisar_dictamen(orden_id, decision_tecnico, observacion, usuario):
    with transaction.atomic():
        orden = OrdenMantenimiento.objects.select_for_update().get(
            pk=orden_id
        )

        if orden.estado != OrdenMantenimiento.Estado.EN_DIAGNOSTICO:
            raise ValueError(
                'Solo se pueden revisar dictámenes de órdenes en diagnóstico.'
            )

        dictamen = Dictamen.objects.select_for_update().get(orden=orden)

        tiene_solicitud_rechazada = (
            SolicitudBaja.objects.filter(
                orden=orden,
                estado=SolicitudBaja.Estado.RECHAZADA
            ).exists()
            or SolicitudCambioEquipo.objects.filter(
                orden=orden,
                estado=SolicitudCambioEquipo.Estado.RECHAZADA
            ).exists()
        )

        if not tiene_solicitud_rechazada:
            raise ValueError(
                'El dictamen solo puede revisarse después del rechazo '
                'de una solicitud vinculada.'
            )

        tiene_solicitud_pendiente = (
            SolicitudBaja.objects.filter(
                orden=orden,
                estado=SolicitudBaja.Estado.PENDIENTE
            ).exists()
            or SolicitudCambioEquipo.objects.filter(
                orden=orden,
                estado=SolicitudCambioEquipo.Estado.PENDIENTE
            ).exists()
        )

        if tiene_solicitud_pendiente:
            raise ValueError(
                'No se puede revisar el dictamen mientras haya '
                'una solicitud pendiente.'
            )

        RevisionDictamen.objects.get_or_create(
            dictamen=dictamen,
            version=dictamen.version,
            defaults={
                'decision_sistema': dictamen.decision_sistema,
                'decision_tecnico': dictamen.decision_tecnico,
                'observacion': dictamen.observacion,
                'fecha_emision': dictamen.fecha_emision,
            }
        )

        decision_sistema = calcular_decision_sistema(orden)
        fecha_emision = timezone.now()
        nueva_version = dictamen.version + 1

        dictamen.decision_sistema = decision_sistema
        dictamen.decision_tecnico = decision_tecnico
        dictamen.observacion = observacion
        dictamen.fecha_emision = fecha_emision
        dictamen.version = nueva_version
        dictamen.save(update_fields=[
            'decision_sistema',
            'decision_tecnico',
            'observacion',
            'fecha_emision',
            'version',
        ])

        RevisionDictamen.objects.create(
            dictamen=dictamen,
            version=nueva_version,
            decision_sistema=decision_sistema,
            decision_tecnico=decision_tecnico,
            observacion=observacion,
            fecha_emision=fecha_emision,
            usuario=usuario,
        )

        return dictamen


def generar_orden_mantenimiento(equipo, origen, descripcion=''):
    """
    Genera una orden de mantenimiento para un equipo.

    Solo permite equipos activos y evita que un equipo
    tenga más de una orden abierta.
    """

    # Validar el origen de la orden.
    origenes_validos = [
        OrdenMantenimiento.Origen.PROGRAMADO,
        OrdenMantenimiento.Origen.ALERTA,
        OrdenMantenimiento.Origen.REPORTE_FALLA,
    ]

    if origen not in origenes_validos:
        raise ValueError('El origen de la orden no es válido.')

    # Verificar que el equipo esté activo.
    if equipo.estado != Equipo.Estado.ACTIVO:
        raise ValueError(
            'Solo se pueden generar órdenes para equipos activos.'
        )

    # Verificar si ya existe una orden abierta.
    orden_abierta = OrdenMantenimiento.objects.filter(
        equipo=equipo
    ).exclude(
        estado=OrdenMantenimiento.Estado.CERRADA
    ).exists()

    if orden_abierta:
        raise ValueError(
            'El equipo ya tiene una orden de mantenimiento abierta.'
        )

    # Crear la orden.
    try:
        with transaction.atomic():
            orden = OrdenMantenimiento.objects.create(
                equipo=equipo,
                origen=origen,
                estado=OrdenMantenimiento.Estado.GENERADA,
                descripcion=descripcion
            )

    except IntegrityError:
        raise ValueError(
            'No se pudo generar la orden porque el equipo '
            'ya tiene otra orden abierta.'
        )

    return orden


def priorizar_ordenes_mantenimiento():
    """
    Organiza las órdenes abiertas según su prioridad de atención.

    No modifica órdenes ni equipos.
    Utiliza el índice de salud calculado por el Motor 1.
    """

    # Consultar únicamente las órdenes que no estén cerradas.
    ordenes = OrdenMantenimiento.objects.filter(
        estado__in=[
            OrdenMantenimiento.Estado.GENERADA,
            OrdenMantenimiento.Estado.ASIGNADA,
            OrdenMantenimiento.Estado.EN_DIAGNOSTICO,
        ]
    ).select_related(
        'equipo',
        'equipo__tipo_equipo'
    ).prefetch_related(
        'fallas'
    )

    resultados = []

    # Valores para ordenar las prioridades.
    niveles_prioridad = {
        'URGENTE': 1,
        'ALTA': 2,
        'MEDIA': 3,
        'BAJA': 4,
    }

    # Valores para comparar las severidades.
    severidades = {
        'LEVE': 1,
        'GRAVE': 2,
        'CRITICA': 3,
    }

    for orden in ordenes:

        # Obtener la falla de mayor severidad.
        fallas = list(orden.fallas.all())

        falla_principal = max(
            fallas,
            key=lambda falla: severidades.get(
                falla.severidad, 0
            ),
            default=None
        )

        severidad = (
            falla_principal.severidad
            if falla_principal else None
        )

        # Calcular el índice de salud mediante el Motor 1.
        try:
            resultado_salud = calcular_indice_salud(
                orden.equipo
            )
            indice_salud = resultado_salud['indice_salud']
            error_salud = None

        except (ValueError, TypeError, ZeroDivisionError) as error:
            indice_salud = None
            error_salud = str(error)

        # Determinar la prioridad y su motivo.
        if severidad == 'CRITICA' or (
            indice_salud is not None and indice_salud < 40
        ):
            prioridad = 'URGENTE'

            if severidad == 'CRITICA':
                motivo = 'El equipo presenta una falla crítica.'
            else:
                motivo = 'El equipo tiene un índice de salud crítico.'

        elif severidad == 'GRAVE' or (
            indice_salud is not None and indice_salud < 70
        ):
            prioridad = 'ALTA'

            if severidad == 'GRAVE':
                motivo = 'El equipo presenta una falla grave.'
            else:
                motivo = 'El equipo tiene un índice de salud en vigilancia.'

        elif severidad == 'LEVE' or (
            orden.origen == OrdenMantenimiento.Origen.ALERTA
        ):
            prioridad = 'MEDIA'

            if severidad == 'LEVE':
                motivo = 'El equipo presenta una falla leve.'
            else:
                motivo = 'La orden fue generada por una alerta del sistema.'

        elif error_salud is not None:
            prioridad = 'BAJA'
            motivo = (
                'Mantenimiento sin condiciones de mayor riesgo. '
                'No fue posible calcular el índice de salud: '
                f'{error_salud}'
            )

        else:
            prioridad = 'BAJA'
            motivo = (
                'Mantenimiento programado sin condiciones '
                'de mayor riesgo.'
            )

        resultados.append({
            'orden_id': orden.id,
            'equipo': orden.equipo.codigo_inventario,
            'origen': orden.origen,
            'estado': orden.estado,
            'fecha_generacion': orden.fecha_generacion,
            'severidad': severidad,
            'indice_salud': indice_salud,
            'prioridad': prioridad,
            'motivo': motivo,
        })

    # Ordenar por prioridad y luego por antigüedad.
    resultados.sort(
        key=lambda item: (
            niveles_prioridad[item['prioridad']],
            item['fecha_generacion'],
            item['orden_id']
        )
    )

    return resultados
def asignar_tecnico_orden(orden, tecnico):
    """
    Asigna un técnico activo a una orden de mantenimiento
    y cambia el equipo a En mantenimiento.
    """

    if not tecnico.is_active or tecnico.rol.nombre != 'Tecnico':
        raise ValueError('El usuario seleccionado no es un técnico activo.')

    if orden.estado != OrdenMantenimiento.Estado.GENERADA:
        raise ValueError('Solo se pueden asignar órdenes generadas.')

    with transaction.atomic():
        orden = OrdenMantenimiento.objects.select_for_update().select_related(
            'equipo'
        ).get(pk=orden.pk)

        if orden.estado != OrdenMantenimiento.Estado.GENERADA:
            raise ValueError('Solo se pueden asignar órdenes generadas.')

        equipo = orden.equipo
        estado_anterior = equipo.estado

        orden.tecnico = tecnico
        orden.estado = OrdenMantenimiento.Estado.ASIGNADA
        orden.fecha_asignacion = timezone.now()

        orden.save(update_fields=[
            'tecnico',
            'estado',
            'fecha_asignacion'
        ])

        equipo.estado = Equipo.Estado.EN_MANTENIMIENTO
        equipo.save(update_fields=['estado'])

        HistorialEquipo.objects.create(
            equipo=equipo,
            usuario=tecnico,
            estado_anterior=estado_anterior,
            estado_nuevo=equipo.estado,
            observacion=f'Orden #{orden.id} asignada al técnico {tecnico.nombre} {tecnico.apellido}.'
        )

    return orden
def iniciar_diagnostico_orden(orden):
    """
    Cambia una orden asignada al estado EN_DIAGNOSTICO.
    """

    if orden.estado != OrdenMantenimiento.Estado.ASIGNADA:
        raise ValueError(
            'Solo se pueden iniciar diagnósticos de órdenes asignadas.'
        )

    if not orden.tecnico:
        raise ValueError(
            'La orden debe tener un técnico asignado.'
        )

    orden.estado = OrdenMantenimiento.Estado.EN_DIAGNOSTICO

    orden.save(update_fields=['estado'])

    return orden
def finalizar_reparacion(orden, usuario):
    """
    Finaliza una reparación y cierra la orden de mantenimiento.
    """

    with transaction.atomic():

        orden = OrdenMantenimiento.objects.select_for_update().select_related(
            'equipo',
            'equipo__tipo_equipo'
        ).get(pk=orden.pk)

        if orden.estado != OrdenMantenimiento.Estado.EN_DIAGNOSTICO:
            raise ValueError(
                'Solo se pueden finalizar órdenes que estén en diagnóstico.'
            )

        if not hasattr(orden, 'dictamen'):
            raise ValueError(
                'La orden debe tener un dictamen antes de finalizar la reparación.'
            )

        if orden.dictamen.decision_tecnico != Dictamen.Decision.REPARAR:
            raise ValueError(
                'Solo se pueden finalizar reparaciones con dictamen REPARAR.'
            )

        equipo = orden.equipo
        hoy = timezone.localdate()

        estado_anterior = equipo.estado

        equipo.estado = Equipo.Estado.ACTIVO
        equipo.ultima_fecha_mantenimiento = hoy
        equipo.proxima_fecha_mantenimiento = (
            hoy + timezone.timedelta(
                days=equipo.tipo_equipo.frecuencia_mantenimiento_dias
            )
        )

        equipo.save(update_fields=[
            'estado',
            'ultima_fecha_mantenimiento',
            'proxima_fecha_mantenimiento'
        ])

        HistorialEquipo.objects.create(
            equipo=equipo,
            usuario=usuario,
            estado_anterior=estado_anterior,
            estado_nuevo=equipo.estado,
            observacion=f'Reparación finalizada. Orden #{orden.id}.'
        )

        orden.estado = OrdenMantenimiento.Estado.CERRADA
        orden.fecha_cierre = timezone.now()
        orden.save(update_fields=['estado', 'fecha_cierre'])

        return orden