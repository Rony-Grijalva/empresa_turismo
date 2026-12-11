from ninja.responses import Status
from ninja import Router, Query
from ninja.pagination import paginate
from config.permisos import SoloAdministradores
from ninja.errors import HttpError
from django.shortcuts import get_object_or_404
from django.contrib.auth import get_user_model
from uuid import UUID
from datetime import date, datetime, timedelta

from django.db import transaction

from operaciones import reglas
from operaciones.models import Reserva, Vehiculo, MensajeContacto, Servicio, Conductor
from operaciones.schemas import (
    ReservaOutSchema, ReservaEstadoUpdateSchema, ReservaInSchema, ReservaFilterSchema,
    VehiculoInSchema, VehiculoOutSchema, VehiculoFilterSchema,
    ConductorInSchema, ConductorOutSchema, ConductorFilterSchema,
    ServicioInSchema, ServicioOutSchema, ServicioFilterSchema,
    MensajeContactoOutSchema, MensajeContactoFilterSchema, MensajeLeidoUpdateSchema,
    BulkIdsSchema, BulkIntIdsSchema, AsignarRutaSchema,
    MantenimientoInSchema, CalculoCombustibleInSchema, CalculoCombustibleOutSchema
)

admin_router = Router(auth=SoloAdministradores())

def check_admin_or_superuser(request):
    """Verifica si el usuario es superuser o tiene rol ADMINISTRADOR"""
    if not (request.user.is_superuser or getattr(request.user, 'rol', '') == 'ADMIN'):
        raise HttpError(403, "No tienes permisos suficientes para realizar esta acción.")

# ==========================================
# DASHBOARD STATS
# ==========================================
@admin_router.get("/dashboard/stats/", tags=["Admin", "Dashboard"])
def get_dashboard_stats(request, month: int = None, year: int = None):
    from django.utils.timezone import now
    from django.db.models import Sum, F
    
    today = date.today()
    target_year = year if year else today.year
    target_month = month if month else today.month
    
    reservas_mes = Reserva.objects.filter(fecha_hora_inicio__year=target_year, fecha_hora_inicio__month=target_month)
    
    total_reservas = reservas_mes.count()
    ingresos = reservas_mes.filter(estado_reserva=Reserva.EstadoReserva.COMPLETADA).aggregate(total=Sum('tarifa_final'))['total'] or 0
    vehiculos_activos = Vehiculo.objects.filter(estado=Vehiculo.Estado.DISPONIBLE).count()
    mantenimientos_pendientes = Vehiculo.objects.filter(kilometraje_actual__gte=F('kilometraje_base') + F('frecuencia_mantenimiento_km')).count()
    
    return {
        "total_reservas": total_reservas,
        "ingresos_estimados": float(ingresos),
        "vehiculos_activos": vehiculos_activos,
        "mantenimientos_pendientes": mantenimientos_pendientes
    }

@admin_router.get("/dashboard/chart/", tags=["Admin", "Dashboard"])
def get_dashboard_chart(request, month: int = None, year: int = None):
    from django.db.models import Count
    from django.db.models.functions import TruncDate
    import calendar
    
    today = date.today()
    target_year = year if year else today.year
    target_month = month if month else today.month
    
    _, num_days = calendar.monthrange(target_year, target_month)
    start_date = date(target_year, target_month, 1)
    end_date = date(target_year, target_month, num_days)
    
    qs = Reserva.objects.filter(fecha_hora_inicio__date__range=[start_date, end_date])\
        .annotate(date=TruncDate('fecha_hora_inicio'))\
        .values('date')\
        .annotate(total=Count('id'))\
        .order_by('date')
        
    data_dict = {str(d['date'])[:10]: d['total'] for d in qs}
    
    chart_data = []
    for i in range(num_days):
        current_date = start_date + timedelta(days=i)
        chart_data.append({
            "name": current_date.strftime("%d/%m"),
            "reservas": data_dict.get(str(current_date), 0)
        })
        
    return chart_data

# ==========================================
# REPORTES
# ==========================================
@admin_router.get("/reportes/reservas-csv/", tags=["Admin", "Reportes"])
def export_reservas_csv(request):
    from django.http import HttpResponse
    import csv
    
    today = date.today()
    reservas = Reserva.objects.select_related('vehiculo', 'conductor').filter(
        fecha_hora_inicio__year=today.year, 
        fecha_hora_inicio__month=today.month
    ).order_by('-fecha_hora_inicio')
    
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = f'attachment; filename="reservas_{today.strftime("%Y_%m")}.csv"'
    
    writer = csv.writer(response)
    writer.writerow(['ID', 'Cliente', 'Teléfono', 'Fecha Servicio', 'Vehículo', 'Conductor', 'Estado', 'Tarifa'])
    
    for r in reservas:
        vehiculo_str = f"{r.vehiculo.placa} ({r.vehiculo.marca})" if r.vehiculo else "Sin asignar"
        conductor_str = r.conductor.nombre if r.conductor else "Sin asignar"
        writer.writerow([
            r.codigo_reserva,
            r.cliente_nombre,
            r.cliente_telefono or '',
            r.fecha_hora_inicio.strftime("%d/%m/%Y %H:%M"),
            vehiculo_str,
            conductor_str,
            r.estado_reserva,
            r.tarifa_final
        ])
        
    return response

# ==========================================
# RESERVAS
# ==========================================
@admin_router.get("/reservas/", tags=["Admin", "Reservas"], response=list[ReservaOutSchema])
@paginate
def admin_listar_reservas(request, filters: ReservaFilterSchema = Query(...)):
    qs = Reserva.objects.select_related('cliente', 'servicio').all().order_by('-fecha_hora_inicio', '-created_at')
    qs = filters.filter(qs)
    return qs

def _datos_validados(payload, reserva=None):
    """Valida todos los campos que el panel envía al crear o editar una reserva."""
    servicio = Servicio.objects.filter(id=payload.servicio_id).first()
    if not servicio:
        raise HttpError(400, "El servicio seleccionado no existe.")
    vehiculo, conductor = reglas.obtener_recursos(payload.vehiculo_id, payload.conductor_id)

    # Al editar se permite conservar fechas pasadas (p. ej. cerrar un servicio ya hecho),
    # pero no mover una reserva a una fecha pasada.
    fechas_cambian = reserva is None or (
        payload.fecha_hora_inicio != reserva.fecha_hora_inicio or payload.fecha_hora_fin != reserva.fecha_hora_fin)
    inicio, fin = reglas.validar_fechas(payload.fecha_hora_inicio, payload.fecha_hora_fin,
                                        permitir_pasado=not fechas_cambian)
    pasajeros = reglas.validar_pasajeros(payload.cantidad_pasajeros)
    origen, destino = reglas.validar_ruta(payload.origen, payload.destino)

    if reserva is None:
        reglas.validar_estado_inicial(payload.estado_reserva, vehiculo, conductor)
    else:
        reglas.validar_transicion(reserva.estado_reserva, payload.estado_reserva, vehiculo, conductor)

    if payload.estado_reserva in reglas.ESTADOS_QUE_OCUPAN:
        reglas.validar_recursos(vehiculo, conductor, inicio, fin, pasajeros,
                                excluir_id=reserva.id if reserva else None)

    return dict(
        cliente_nombre=reglas.texto_requerido(payload.cliente_nombre, "nombre del cliente", 200),
        cliente_correo=reglas.validar_correo(payload.cliente_correo),
        cliente_telefono=reglas.normalizar_telefono(payload.cliente_telefono),
        servicio=servicio,
        vehiculo=vehiculo,
        conductor=conductor,
        fecha_hora_inicio=inicio,
        fecha_hora_fin=fin,
        cantidad_pasajeros=pasajeros,
        origen=origen,
        destino=destino,
        tarifa_final=reglas.validar_tarifa(payload.tarifa_final),
        estado_reserva=payload.estado_reserva,
        estado_pago=reglas.validar_opcion(payload.estado_pago, Reserva.EstadoPago, "estado_pago") or Reserva.EstadoPago.PENDIENTE,
        metodo_pago_registro=reglas.validar_opcion(payload.metodo_pago_registro, Reserva.MetodoPago, "metodo_pago_registro"),
        notas=(payload.notas or "").strip() or None,
    )


def _registrar_kilometraje(vehiculo, kilometraje_final):
    if kilometraje_final is None or vehiculo is None:
        return
    if kilometraje_final < vehiculo.kilometraje_actual:
        raise HttpError(400, f"El kilometraje final ({kilometraje_final}) no puede ser menor al actual del vehículo ({vehiculo.kilometraje_actual}).")
    vehiculo.kilometraje_actual = kilometraje_final
    vehiculo.save(update_fields=['kilometraje_actual'])


@admin_router.post("/reservas/", tags=["Admin", "Reservas"], response={201: ReservaOutSchema})
def admin_crear_reserva(request, payload: ReservaInSchema):
    with transaction.atomic():
        datos = _datos_validados(payload)
        # Mismo formato de código que la web pública (MG-AAAA-NNNN).
        reserva = reglas.crear_con_codigo(cliente=request.user, **datos)
    return Status(201, reserva)

@admin_router.get("/calendario/", tags=["Admin", "Calendario"])
def admin_calendario_flota(request):
    reservas = Reserva.objects.filter(
        estado_reserva__in=[Reserva.EstadoReserva.PENDIENTE, Reserva.EstadoReserva.CONFIRMADA, Reserva.EstadoReserva.EN_CURSO]
    ).select_related('vehiculo')
    
    eventos = []
    for r in reservas:
        if r.vehiculo:
            eventos.append({
                "id": str(r.id),
                "title": f"[{r.codigo_reserva}] {r.cliente_nombre}",
                "start": r.fecha_hora_inicio.isoformat(),
                "end": r.fecha_hora_fin.isoformat(),
                "resourceId": str(r.vehiculo.id)
            })
    return eventos

@admin_router.get("/reservas/{reserva_id}/", tags=["Admin", "Reservas"], response={200: ReservaOutSchema})
def admin_obtener_reserva(request, reserva_id: UUID):
    return get_object_or_404(Reserva, id=reserva_id)

@admin_router.put("/reservas/{reserva_id}/estado", tags=["Admin", "Reservas"], response={200: ReservaOutSchema})
def admin_actualizar_estado_reserva(request, reserva_id: UUID, payload: ReservaEstadoUpdateSchema):
    with transaction.atomic():
        reserva = get_object_or_404(Reserva.objects.select_for_update(), id=reserva_id)
        nuevo = payload.estado_reserva
        reglas.validar_transicion(reserva.estado_reserva, nuevo, reserva.vehiculo, reserva.conductor)

        # Al (re)confirmar o iniciar, el horario podría haberse ocupado mientras tanto.
        if nuevo in (Reserva.EstadoReserva.CONFIRMADA, Reserva.EstadoReserva.EN_CURSO) and nuevo != reserva.estado_reserva:
            reglas.validar_recursos(reserva.vehiculo, reserva.conductor, reserva.fecha_hora_inicio,
                                    reserva.fecha_hora_fin, reserva.cantidad_pasajeros, excluir_id=reserva.id)

        if nuevo == Reserva.EstadoReserva.COMPLETADA:
            _registrar_kilometraje(reserva.vehiculo, payload.kilometraje_final)

        reserva.estado_reserva = nuevo
        reserva.save(update_fields=['estado_reserva', 'updated_at'])
    return Status(200, reserva)

@admin_router.put("/reservas/{reserva_id}/", tags=["Admin", "Reservas"], response={200: ReservaOutSchema})
def admin_actualizar_reserva(request, reserva_id: UUID, payload: ReservaInSchema):
    with transaction.atomic():
        reserva = get_object_or_404(Reserva.objects.select_for_update(), id=reserva_id)
        datos = _datos_validados(payload, reserva)
        for campo, valor in datos.items():
            setattr(reserva, campo, valor)
        if datos['estado_reserva'] == Reserva.EstadoReserva.COMPLETADA:
            _registrar_kilometraje(reserva.vehiculo, payload.kilometraje_final)
        reserva.save()
    return Status(200, reserva)


@admin_router.delete("/reservas/{reserva_id}/", tags=["Admin", "Reservas"])
def admin_eliminar_reserva(request, reserva_id: UUID):
    check_admin_or_superuser(request)
    reserva = get_object_or_404(Reserva, id=reserva_id)
    reserva.delete()
    return {"success": True, "message": "Reserva eliminada correctamente"}

# ==========================================
# RUTAS (ASIGNACIÓN)
# ==========================================
@admin_router.post("/rutas/asignar/", tags=["Admin", "Rutas"], response={200: ReservaOutSchema})
def asignar_ruta(request, payload: AsignarRutaSchema):
    """Asigna un vehículo y un conductor a una reserva (ruta) y la confirma si estaba pendiente."""
    with transaction.atomic():
        reserva = get_object_or_404(Reserva.objects.select_for_update(), id=payload.reserva_id)
        if reserva.estado_reserva not in (Reserva.EstadoReserva.PENDIENTE, Reserva.EstadoReserva.CONFIRMADA):
            raise HttpError(400, f"No se pueden asignar recursos a una reserva {reserva.estado_reserva}.")
        if not payload.vehiculo_id or not payload.conductor_id:
            raise HttpError(400, "Debes indicar vehículo y conductor (BR-07).")
        vehiculo, conductor = reglas.obtener_recursos(payload.vehiculo_id, payload.conductor_id)
        reglas.validar_recursos(vehiculo, conductor, reserva.fecha_hora_inicio, reserva.fecha_hora_fin,
                                reserva.cantidad_pasajeros, excluir_id=reserva.id)
        reserva.vehiculo = vehiculo
        reserva.conductor = conductor
        reserva.estado_reserva = Reserva.EstadoReserva.CONFIRMADA
        reserva.save()
    return Status(200, reserva)

@admin_router.post("/rutas/calcular-combustible/", tags=["Admin", "Rutas"], response={200: CalculoCombustibleOutSchema})
def calcular_combustible_endpoint(request, payload: CalculoCombustibleInSchema):
    from operaciones.services import calcular_costo_combustible
    costo = calcular_costo_combustible(
        distancia_km=payload.distancia_km,
        consumo_vehiculo_km_por_litro=payload.consumo_vehiculo_km_por_litro,
        precio_combustible_por_litro=payload.precio_combustible_por_litro
    )
    return Status(200, {"costo_estimado": costo})

# ==========================================
# MANTENIMIENTOS
# ==========================================
@admin_router.post("/mantenimientos/", tags=["Admin", "Mantenimientos"], response={201: dict})
def registrar_mantenimiento(request, payload: MantenimientoInSchema):
    from operaciones.models import Mantenimiento
    vehiculo = get_object_or_404(Vehiculo, id=payload.vehiculo_id)
    if payload.kilometraje_realizado < 0 or payload.costo < 0:
        raise HttpError(400, "El kilometraje y el costo no pueden ser negativos.")
    if payload.fecha > date.today():
        raise HttpError(400, "La fecha del mantenimiento no puede ser futura.")
    with transaction.atomic():
        mantenimiento = Mantenimiento.objects.create(**payload.dict())
        # El mantenimiento reinicia el contador de km para el próximo preventivo (BR-03).
        vehiculo.kilometraje_actual = max(vehiculo.kilometraje_actual, mantenimiento.kilometraje_realizado)
        vehiculo.kilometraje_base = mantenimiento.kilometraje_realizado
        vehiculo.save()
    return Status(201, {"success": True, "id": str(mantenimiento.id)})

# ==========================================
# REGISTRO DE COMBUSTIBLE
# ==========================================
from operaciones.schemas import RegistroCombustibleInSchema, RegistroCombustibleOutSchema
from typing import List

@admin_router.get("/combustible/", tags=["Admin", "Combustible"], response=List[RegistroCombustibleOutSchema])
@paginate
def listar_combustible(request, vehiculo_id: UUID = None, fecha_inicio: str = None, fecha_fin: str = None):
    from operaciones.models import RegistroCombustible
    qs = RegistroCombustible.objects.all()
    if vehiculo_id:
        qs = qs.filter(vehiculo_id=vehiculo_id)
    if fecha_inicio:
        qs = qs.filter(fecha__gte=fecha_inicio)
    if fecha_fin:
        qs = qs.filter(fecha__lte=fecha_fin)
    return qs

@admin_router.post("/combustible/", tags=["Admin", "Combustible"], response={201: RegistroCombustibleOutSchema})
def crear_combustible(request, payload: RegistroCombustibleInSchema):
    from operaciones.models import RegistroCombustible
    registro = RegistroCombustible.objects.create(**payload.dict())
    return Status(201, registro)

@admin_router.delete("/reservas/bulk/delete/", tags=["Admin", "Reservas", "Bulk"])
def bulk_delete_reservas(request, payload: BulkIdsSchema):
    check_admin_or_superuser(request)
    Reserva.objects.filter(id__in=payload.ids).delete()
    return {"success": True, "message": f"{len(payload.ids)} reservas eliminadas"}

# ==========================================
# VEHICULOS
# ==========================================
@admin_router.get("/vehiculos/", tags=["Admin", "Vehículos"], response=list[VehiculoOutSchema])
@paginate
def listar_vehiculos(request, filters: VehiculoFilterSchema = Query(...)):
    qs = Vehiculo.objects.all().order_by('placa')
    qs = filters.filter(qs)
    return qs

@admin_router.post("/vehiculos/", tags=["Admin", "Vehículos"], response={201: VehiculoOutSchema})
def crear_vehiculo(request, payload: VehiculoInSchema):
    vehiculo = Vehiculo.objects.create(**payload.dict())
    return Status(201, vehiculo)

@admin_router.get("/vehiculos/{vehiculo_id}/", tags=["Admin", "Vehículos"], response={200: VehiculoOutSchema})
def obtener_vehiculo(request, vehiculo_id: UUID):
    return get_object_or_404(Vehiculo, id=vehiculo_id)

@admin_router.put("/vehiculos/{vehiculo_id}/", tags=["Admin", "Vehículos"], response={200: VehiculoOutSchema})
def actualizar_vehiculo(request, vehiculo_id: UUID, payload: VehiculoInSchema):
    vehiculo = get_object_or_404(Vehiculo, id=vehiculo_id)
    for attr, value in payload.dict().items():
        setattr(vehiculo, attr, value)
    vehiculo.kilometraje_base = payload.kilometraje_base
    vehiculo.save()
    return Status(200, vehiculo)

@admin_router.delete("/vehiculos/{vehiculo_id}/", tags=["Admin", "Vehículos"])
def eliminar_vehiculo(request, vehiculo_id: UUID):
    check_admin_or_superuser(request)
    vehiculo = get_object_or_404(Vehiculo, id=vehiculo_id)
    vehiculo.delete()
    return {"success": True, "message": "Vehículo eliminado"}

@admin_router.delete("/vehiculos/bulk/delete/", tags=["Admin", "Vehículos", "Bulk"])
def bulk_delete_vehiculos(request, payload: BulkIdsSchema):
    check_admin_or_superuser(request)
    Vehiculo.objects.filter(id__in=payload.ids).delete()
    return {"success": True, "message": f"{len(payload.ids)} vehículos eliminados"}

# ==========================================
# CONDUCTORES
# ==========================================
@admin_router.get("/conductores/", tags=["Admin", "Conductores"], response=list[ConductorOutSchema])
@paginate
def listar_conductores(request, filters: ConductorFilterSchema = Query(...)):
    qs = Conductor.objects.all().order_by('nombre')
    qs = filters.filter(qs)
    return qs

@admin_router.post("/conductores/", tags=["Admin", "Conductores"], response={201: ConductorOutSchema})
def crear_conductor(request, payload: ConductorInSchema):
    conductor = Conductor.objects.create(**payload.dict())
    return Status(201, conductor)

@admin_router.get("/conductores/{conductor_id}/", tags=["Admin", "Conductores"], response={200: ConductorOutSchema})
def obtener_conductor(request, conductor_id: UUID):
    return get_object_or_404(Conductor, id=conductor_id)

@admin_router.put("/conductores/{conductor_id}/", tags=["Admin", "Conductores"], response={200: ConductorOutSchema})
def actualizar_conductor(request, conductor_id: UUID, payload: ConductorInSchema):
    conductor = get_object_or_404(Conductor, id=conductor_id)
    for attr, value in payload.dict().items():
        setattr(conductor, attr, value)
    conductor.save()
    return Status(200, conductor)

@admin_router.delete("/conductores/{conductor_id}/", tags=["Admin", "Conductores"])
def eliminar_conductor(request, conductor_id: UUID):
    check_admin_or_superuser(request)
    conductor = get_object_or_404(Conductor, id=conductor_id)
    conductor.delete()
    return {"success": True, "message": "Conductor eliminado"}

@admin_router.delete("/conductores/bulk/delete/", tags=["Admin", "Conductores", "Bulk"])
def bulk_delete_conductores(request, payload: BulkIdsSchema):
    check_admin_or_superuser(request)
    Conductor.objects.filter(id__in=payload.ids).delete()
    return {"success": True, "message": f"{len(payload.ids)} conductores eliminados"}

# ==========================================
# SERVICIOS
# ==========================================
@admin_router.get("/servicios/", tags=["Admin", "Servicios"], response=list[ServicioOutSchema])
@paginate
def listar_servicios_admin(request, filters: ServicioFilterSchema = Query(...)):
    qs = Servicio.objects.all().order_by('nombre')
    qs = filters.filter(qs)
    return qs

@admin_router.post("/servicios/", tags=["Admin", "Servicios"], response={201: ServicioOutSchema})
def crear_servicio(request, payload: ServicioInSchema):
    servicio = Servicio.objects.create(**payload.dict())
    return Status(201, servicio)

@admin_router.get("/servicios/{servicio_id}/", tags=["Admin", "Servicios"], response={200: ServicioOutSchema})
def obtener_servicio(request, servicio_id: UUID):
    return get_object_or_404(Servicio, id=servicio_id)

@admin_router.put("/servicios/{servicio_id}/", tags=["Admin", "Servicios"], response={200: ServicioOutSchema})
def actualizar_servicio(request, servicio_id: UUID, payload: ServicioInSchema):
    servicio = get_object_or_404(Servicio, id=servicio_id)
    for attr, value in payload.dict().items():
        setattr(servicio, attr, value)
    servicio.save()
    return Status(200, servicio)

@admin_router.delete("/servicios/{servicio_id}/", tags=["Admin", "Servicios"])
def eliminar_servicio(request, servicio_id: UUID):
    check_admin_or_superuser(request)
    servicio = get_object_or_404(Servicio, id=servicio_id)
    servicio.delete()
    return {"success": True, "message": "Servicio eliminado"}

@admin_router.delete("/servicios/bulk/delete/", tags=["Admin", "Servicios", "Bulk"])
def bulk_delete_servicios(request, payload: BulkIdsSchema):
    check_admin_or_superuser(request)
    Servicio.objects.filter(id__in=payload.ids).delete()
    return {"success": True, "message": f"{len(payload.ids)} servicios eliminados"}

# ==========================================
# MENSAJES DE CONTACTO
# ==========================================
@admin_router.get("/mensajes/", tags=["Admin", "Mensajes"], response=list[MensajeContactoOutSchema])
@paginate
def listar_mensajes(request, filters: MensajeContactoFilterSchema = Query(...)):
    qs = MensajeContacto.objects.all().order_by('-fecha_creacion')
    qs = filters.filter(qs)
    return qs

@admin_router.get("/mensajes/{mensaje_id}/", tags=["Admin", "Mensajes"], response={200: MensajeContactoOutSchema})
def obtener_mensaje(request, mensaje_id: int):
    return get_object_or_404(MensajeContacto, id=mensaje_id)

@admin_router.put("/mensajes/{mensaje_id}/leido", tags=["Admin", "Mensajes"], response={200: MensajeContactoOutSchema})
def actualizar_estado_mensaje(request, mensaje_id: int, payload: MensajeLeidoUpdateSchema):
    mensaje = get_object_or_404(MensajeContacto, id=mensaje_id)
    mensaje.leido = payload.leido
    mensaje.save()
    return Status(200, mensaje)

@admin_router.delete("/mensajes/{mensaje_id}/", tags=["Admin", "Mensajes"])
def eliminar_mensaje(request, mensaje_id: int):
    check_admin_or_superuser(request)
    mensaje = get_object_or_404(MensajeContacto, id=mensaje_id)
    mensaje.delete()  # Este es un hard delete porque MensajeContacto no usa BaseModel
    return {"success": True, "message": "Mensaje eliminado"}

@admin_router.post("/mensajes/bulk/read/", tags=["Admin", "Mensajes", "Bulk"])
def bulk_read_mensajes(request, payload: BulkIntIdsSchema):
    MensajeContacto.objects.filter(id__in=payload.ids).update(leido=True)
    return {"success": True, "message": f"{len(payload.ids)} mensajes marcados como leídos"}

@admin_router.delete("/mensajes/bulk/delete/", tags=["Admin", "Mensajes", "Bulk"])
def bulk_delete_mensajes(request, payload: BulkIntIdsSchema):
    check_admin_or_superuser(request)
    MensajeContacto.objects.filter(id__in=payload.ids).delete()
    return {"success": True, "message": f"{len(payload.ids)} mensajes eliminados"}

# ==========================================
# ENDPOINTS AUXILIARES PARA FORMULARIOS (Lookups)
# ==========================================
@admin_router.get("/lookups/servicios", tags=["Admin", "Lookups"])
def get_servicios_lookup(request):
    return [{"id": str(s.id), "nombre": s.nombre} for s in Servicio.objects.filter(activo=True)]

def _rango_lookup(inicio, fin):
    from django.utils.dateparse import parse_datetime
    from django.utils import timezone
    a, b = parse_datetime(inicio or ""), parse_datetime(fin or "")
    if not a or not b:
        return None
    a = timezone.make_aware(a) if timezone.is_naive(a) else a
    b = timezone.make_aware(b) if timezone.is_naive(b) else b
    return (a, b) if b > a else None


@admin_router.get("/lookups/vehiculos", tags=["Admin", "Lookups"])
def get_vehiculos_lookup(request, inicio: str = None, fin: str = None, reserva_id: UUID = None):
    """Vehículos que se pueden asignar. Con rango de fechas, excluye los que ya tienen
    otro servicio que se cruza (con margen de 30 min) y los que superan el límite de km."""
    vehiculos = Vehiculo.objects.exclude(estado=Vehiculo.Estado.MANTENIMIENTO)
    rango = _rango_lookup(inicio, fin)
    if rango:
        vehiculos = vehiculos.exclude(id__in=reglas.vehiculos_ocupados(*rango, excluir_id=reserva_id))
    return [{
        "id": str(v.id),
        "nombre": f"{v.placa} - {v.marca} {v.modelo} ({v.capacidad} asientos)",
        "estado": v.estado,
        "placa": v.placa,
        "marca": v.marca,
        "modelo": v.modelo,
        "capacidad": v.capacidad,
    } for v in vehiculos
        if (v.kilometraje_actual - v.kilometraje_base) <= reglas.LIMITE_KM_SIN_MANTENIMIENTO]

@admin_router.get("/lookups/conductores", tags=["Admin", "Lookups"])
def get_conductores_lookup(request, inicio: str = None, fin: str = None, reserva_id: UUID = None):
    """Conductores que se pueden asignar. Con rango de fechas, el criterio es el horario
    (un conductor ocupado hoy sí puede tomar un servicio de otro día)."""
    conductores = Conductor.objects.all()
    rango = _rango_lookup(inicio, fin)
    if rango:
        conductores = conductores.exclude(id__in=reglas.conductores_ocupados(*rango, excluir_id=reserva_id))
    else:
        conductores = conductores.exclude(estado=Conductor.Estado.NO_DISPONIBLE)
    return [{"id": str(c.id), "nombre": c.nombre} for c in conductores]

@admin_router.get("/lookups/clientes", tags=["Admin", "Lookups"])
def get_clientes_lookup(request):
    User = get_user_model()
    # Listamos clientes (generalmente no admins)
    return [{"id": str(u.id), "nombre": u.get_full_name() or u.email} for u in User.objects.all()]

# ==========================================
# PLANIFICACION DE VIAJE
# ==========================================
from operaciones.schemas import PlanificacionViajeInSchema, PlanificacionViajeOutSchema

@admin_router.get("/planificaciones/", tags=["Admin", "Planificacion"], response=List[PlanificacionViajeOutSchema])
@paginate
def listar_planificaciones(request, vehiculo_id: UUID = None):
    from operaciones.models import PlanificacionViaje
    qs = PlanificacionViaje.objects.all()
    if vehiculo_id:
        qs = qs.filter(vehiculo_id=vehiculo_id)
    return qs

@admin_router.post("/planificaciones/", tags=["Admin", "Planificacion"], response={201: PlanificacionViajeOutSchema})
def crear_planificacion(request, payload: PlanificacionViajeInSchema):
    from operaciones.models import PlanificacionViaje
    plan = PlanificacionViaje.objects.create(**payload.dict())
    return Status(201, plan)
