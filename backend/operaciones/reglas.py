"""
Reglas de negocio de reservas (fuente única de validación).

Todas las rutas que crean o modifican reservas (web pública, panel, asignación
de rutas y cambios de estado) usan estas funciones, para que una regla no se
pueda saltar entrando por otro endpoint.

Referencias del Documento Visión:
  - CU-03  Validaciones del formulario de reserva.
  - CU-05  Código correlativo anual MG-AAAA-NNNN con reintentos.
  - CU-16  Transiciones de estado válidas.
  - CU-17  Fecha no pasada y tarifa válida.
  - CU-20  Sin cruces de horario (margen de 30 minutos) para vehículo y conductor.
  - BR-02  Aforo del vehículo.  BR-03  Bloqueo por mantenimiento.  BR-07  Confirmar exige recursos.
"""
import re
from datetime import date, timedelta

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone
from ninja.errors import HttpError

from operaciones.models import Reserva, Vehiculo, Conductor

E = Reserva.EstadoReserva

# Margen mínimo entre dos servicios del mismo vehículo o conductor (CU-20).
MARGEN_ENTRE_SERVICIOS = timedelta(minutes=30)

# Estados en los que una reserva "ocupa" su vehículo y su conductor.
ESTADOS_QUE_OCUPAN = [E.PENDIENTE, E.CONFIRMADA, E.EN_CURSO]

# Kilómetros recorridos desde el último mantenimiento a partir de los cuales
# el vehículo no puede asignarse (BR-03).
LIMITE_KM_SIN_MANTENIMIENTO = 10000

MAX_PASAJEROS = 100

# Transiciones permitidas (CU-16). Un estado final no puede cambiar.
TRANSICIONES = {
    E.PENDIENTE: {E.CONFIRMADA, E.RECHAZADA, E.CANCELADA},
    E.CONFIRMADA: {E.EN_CURSO, E.CANCELADA, E.PENDIENTE},
    E.EN_CURSO: {E.COMPLETADA},
    E.COMPLETADA: set(),
    E.RECHAZADA: set(),
    E.CANCELADA: set(),
}

_RE_CORREO = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_RE_TELEFONO = re.compile(r"^(\+?51)?9\d{8}$")


# ─────────────────────────────────────────────────────────────────────────────
# Validaciones de datos
# ─────────────────────────────────────────────────────────────────────────────

def texto_requerido(valor, campo, maximo=255):
    valor = (valor or "").strip()
    if not valor:
        raise HttpError(400, f"El campo '{campo}' es obligatorio.")
    if len(valor) > maximo:
        raise HttpError(400, f"El campo '{campo}' no puede superar {maximo} caracteres.")
    return valor


def validar_correo(correo):
    correo = (correo or "").strip()
    if not _RE_CORREO.match(correo):
        raise HttpError(400, "El correo electrónico no es válido.")
    return correo


def normalizar_telefono(telefono, obligatorio=False):
    """Acepta 9 dígitos que empiezan en 9 (celular peruano), con o sin +51."""
    limpio = re.sub(r"[\s\-()]", "", telefono or "")
    if not limpio:
        if obligatorio:
            raise HttpError(400, "El teléfono es obligatorio.")
        return None
    if not _RE_TELEFONO.match(limpio):
        raise HttpError(400, "El teléfono debe tener 9 dígitos y empezar con 9 (ej. 987654321).")
    return limpio[-9:]


def validar_fechas(inicio, fin, permitir_pasado=False):
    if timezone.is_naive(inicio):
        inicio = timezone.make_aware(inicio)
    if timezone.is_naive(fin):
        fin = timezone.make_aware(fin)
    if fin <= inicio:
        raise HttpError(400, "La fecha y hora de fin debe ser posterior a la de inicio.")
    if not permitir_pasado and inicio < timezone.now():
        raise HttpError(400, "La fecha y hora de inicio no puede estar en el pasado.")
    if fin - inicio > timedelta(days=30):
        raise HttpError(400, "Un servicio no puede durar más de 30 días.")
    return inicio, fin


def validar_ruta(origen, destino):
    origen = texto_requerido(origen, "origen")
    destino = texto_requerido(destino, "destino")
    if origen.casefold() == destino.casefold():
        raise HttpError(400, "El origen y el destino no pueden ser iguales.")
    return origen, destino


def validar_pasajeros(cantidad):
    if cantidad is None or cantidad < 1:
        raise HttpError(400, "La cantidad de pasajeros debe ser al menos 1.")
    if cantidad > MAX_PASAJEROS:
        raise HttpError(400, f"La cantidad de pasajeros no puede superar {MAX_PASAJEROS}.")
    return cantidad


def validar_tarifa(tarifa):
    if tarifa is None or tarifa < 0:
        raise HttpError(400, "La tarifa no puede ser negativa.")
    return tarifa


def validar_opcion(valor, opciones, campo):
    if valor is None or valor == "":
        return None
    if valor not in opciones.values:
        raise HttpError(400, f"Valor no válido para '{campo}': {valor}.")
    return valor


# ─────────────────────────────────────────────────────────────────────────────
# Disponibilidad de recursos
# ─────────────────────────────────────────────────────────────────────────────

def _reservas_que_cruzan(inicio, fin, excluir_id=None):
    """Reservas activas cuyo horario (más el margen) se cruza con [inicio, fin]."""
    qs = Reserva.objects.filter(
        estado_reserva__in=ESTADOS_QUE_OCUPAN,
        fecha_hora_inicio__lt=fin + MARGEN_ENTRE_SERVICIOS,
        fecha_hora_fin__gt=inicio - MARGEN_ENTRE_SERVICIOS,
    )
    if excluir_id:
        qs = qs.exclude(id=excluir_id)
    return qs


def vehiculos_ocupados(inicio, fin, excluir_id=None):
    return _reservas_que_cruzan(inicio, fin, excluir_id).filter(
        vehiculo__isnull=False).values_list("vehiculo_id", flat=True)


def conductores_ocupados(inicio, fin, excluir_id=None):
    return _reservas_que_cruzan(inicio, fin, excluir_id).filter(
        conductor__isnull=False).values_list("conductor_id", flat=True)


def validar_recursos(vehiculo, conductor, inicio, fin, pasajeros, excluir_id=None):
    """Comprueba que vehículo y conductor puedan atender el servicio en ese horario."""
    if vehiculo is not None:
        if vehiculo.estado == Vehiculo.Estado.MANTENIMIENTO:
            raise HttpError(400, f"El vehículo {vehiculo.placa} está en mantenimiento y no puede asignarse.")
        if (vehiculo.kilometraje_actual - vehiculo.kilometraje_base) > LIMITE_KM_SIN_MANTENIMIENTO:
            raise HttpError(400, f"El vehículo {vehiculo.placa} requiere mantenimiento preventivo y no puede asignarse (BR-03).")
        if vehiculo.capacidad and pasajeros > vehiculo.capacidad:
            raise HttpError(400, f"La cantidad de pasajeros ({pasajeros}) supera el aforo del vehículo {vehiculo.placa} ({vehiculo.capacidad} asientos).")
        cruce = _reservas_que_cruzan(inicio, fin, excluir_id).filter(vehiculo=vehiculo).first()
        if cruce:
            raise HttpError(409, f"El vehículo {vehiculo.placa} ya está asignado a la reserva {cruce.codigo_reserva} en ese horario (se exige un margen de 30 minutos entre servicios).")

    if conductor is not None:
        cruce = _reservas_que_cruzan(inicio, fin, excluir_id).filter(conductor=conductor).first()
        if cruce:
            raise HttpError(409, f"El conductor {conductor.nombre} ya está asignado a la reserva {cruce.codigo_reserva} en ese horario (se exige un margen de 30 minutos entre servicios).")


def obtener_recursos(vehiculo_id, conductor_id):
    vehiculo = conductor = None
    if vehiculo_id:
        vehiculo = Vehiculo.objects.filter(id=vehiculo_id).first()
        if not vehiculo:
            raise HttpError(404, "El vehículo seleccionado no existe.")
    if conductor_id:
        conductor = Conductor.objects.filter(id=conductor_id).first()
        if not conductor:
            raise HttpError(404, "El conductor seleccionado no existe.")
    return vehiculo, conductor


# ─────────────────────────────────────────────────────────────────────────────
# Estados
# ─────────────────────────────────────────────────────────────────────────────

def validar_transicion(actual, nuevo, vehiculo, conductor):
    validar_opcion(nuevo, E, "estado_reserva")
    if nuevo == actual:
        return
    if nuevo not in TRANSICIONES.get(actual, set()):
        raise HttpError(400, f"No se puede pasar una reserva de {actual} a {nuevo}.")
    if nuevo in (E.CONFIRMADA, E.EN_CURSO) and (vehiculo is None or conductor is None):
        raise HttpError(400, "No se puede confirmar ni iniciar una reserva sin vehículo y conductor asignados (BR-07).")


def validar_estado_inicial(estado, vehiculo, conductor):
    """Estados con los que el panel puede crear una reserva nueva."""
    validar_opcion(estado, E, "estado_reserva")
    if estado not in (E.PENDIENTE, E.CONFIRMADA):
        raise HttpError(400, "Una reserva nueva solo puede crearse como PENDIENTE o CONFIRMADA.")
    if estado == E.CONFIRMADA and (vehiculo is None or conductor is None):
        raise HttpError(400, "No se puede confirmar una reserva sin vehículo y conductor asignados (BR-07).")


# ─────────────────────────────────────────────────────────────────────────────
# Código de reserva (CU-05)
# ─────────────────────────────────────────────────────────────────────────────

def siguiente_codigo():
    """MG-AAAA-NNNN. Incluye reservas borradas lógicamente porque el código es UNIQUE."""
    prefijo = f"MG-{date.today().year}-"
    maximo = 0
    for codigo in Reserva.all_objects.filter(codigo_reserva__startswith=prefijo).values_list("codigo_reserva", flat=True):
        try:
            maximo = max(maximo, int(codigo.rsplit("-", 1)[1]))
        except (ValueError, IndexError):
            pass
    return f"{prefijo}{maximo + 1:04d}"


def crear_con_codigo(**campos):
    """Crea la reserva asignando el correlativo; reintenta si otro registro ganó el número."""
    for _ in range(3):
        try:
            with transaction.atomic():
                return Reserva.objects.create(codigo_reserva=siguiente_codigo(), **campos)
        except IntegrityError:
            continue
    raise HttpError(503, "No se pudo generar el código de la reserva. Intenta nuevamente.")
