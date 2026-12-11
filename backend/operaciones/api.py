from ninja.responses import Status
from ninja import Router
from ninja.errors import HttpError
from django.shortcuts import get_object_or_404
from django.http import Http404
import threading
from uuid import UUID

from operaciones.correo import enviar_correo
from operaciones.models import Reserva, Servicio, Vehiculo, Conductor, MensajeContacto
from operaciones import reglas
from operaciones.schemas import ReservaCreateSchema, ReservaOutSchema, ReservaSeguimientoSchema, Schema, ModelSchema, MensajeContactoIn

class ServicioOutSchema(ModelSchema):
    class Meta:
        model = Servicio
        fields = ['id', 'nombre', 'descripcion', 'tarifa_referencial', 'activo']

router = Router(tags=["Operaciones"])

@router.get("/servicios", response=list[ServicioOutSchema])
def listar_servicios(request):
    """
    Lista los servicios activos disponibles para reserva.
    """
    return Servicio.objects.filter(activo=True)

@router.post("/reservas", response={201: ReservaOutSchema})
def crear_reserva(request, payload: ReservaCreateSchema):
    """
    Crea una nueva reserva desde la web.
    La tarifa referencial se asigna como tarifa final provisional.
    """
    # Tarifa referencial pasa a tarifa final temporalmente
    
    servicio = Servicio.objects.filter(id=payload.servicio_id, activo=True).first()
    if not servicio:
        raise HttpError(400, "El servicio seleccionado no existe o no está disponible.")

    # Validaciones del lado del servidor (CU-03): no basta con las del navegador.
    nombre = reglas.texto_requerido(payload.cliente_nombre, "nombre", 200)
    correo = reglas.validar_correo(payload.cliente_correo)
    telefono = reglas.normalizar_telefono(payload.cliente_telefono)
    inicio, fin = reglas.validar_fechas(payload.fecha_hora_inicio, payload.fecha_hora_fin)
    origen, destino = reglas.validar_ruta(payload.origen, payload.destino)
    pasajeros = reglas.validar_pasajeros(payload.cantidad_pasajeros)
    notas = (payload.notas or "").strip()[:2000] or None

    # Código MG-AAAA-NNNN correlativo, con reintentos si hay colisión (RF-04 / CU-05).
    reserva = reglas.crear_con_codigo(
        cliente=None,  # No vinculamos usuario auth
        cliente_nombre=nombre,
        cliente_correo=correo,
        cliente_telefono=telefono,
        servicio=servicio,
        fecha_hora_inicio=inicio,
        fecha_hora_fin=fin,
        cantidad_pasajeros=pasajeros,
        origen=origen,
        destino=destino,
        tarifa_final=servicio.tarifa_referencial,
        estado_reserva=Reserva.EstadoReserva.PENDIENTE,
        notas=notas,
    )

    # RF-05: Enviar el correo de confirmación en SEGUNDO PLANO (hilo aparte).
    # Así la creación de la reserva responde de inmediato aunque el servidor SMTP
    # esté lento o inaccesible (evita que el worker se cuelgue y devuelva 500).
    threading.Thread(target=_enviar_correo_confirmacion, args=(reserva, servicio), daemon=True).start()

    return Status(201, reserva)


def _enviar_correo_confirmacion(reserva, servicio):
    """Envía el correo de confirmación de reserva (RF-05). No interrumpe el flujo si falla."""
    enviar_correo(
        destinatario=reserva.cliente_correo,
        asunto=f"Confirmación de reserva {reserva.codigo_reserva} — Multiservicios Grijalva",
        mensaje=(
            f"Hola {reserva.cliente_nombre},\n\n"
            f"Hemos recibido tu solicitud de reserva. Estos son tus datos:\n\n"
            f"  • Código de seguimiento: {reserva.codigo_reserva}\n"
            f"  • Servicio: {servicio.nombre}\n"
            f"  • Fecha: {reserva.fecha_hora_inicio.strftime('%d/%m/%Y %H:%M')}\n"
            f"  • Origen: {reserva.origen}\n"
            f"  • Destino: {reserva.destino}\n\n"
            f"Puedes consultar el estado de tu reserva ingresando tu código "
            f"en la sección 'Seguimiento' de nuestra web.\n\n"
            f"Gracias por confiar en nosotros.\n"
            f"Multiservicios Grijalva SAC"
        ),
    )

@router.get("/reservas/seguimiento/{codigo}", response={200: ReservaSeguimientoSchema, 404: dict})
def seguimiento_reserva(request, codigo: str):
    """
    RF-08: Consulta pública del estado de una reserva mediante su código de
    seguimiento (formato MG-AAAA-NNNN). No requiere autenticación.
    """
    try:
        reserva = Reserva.objects.select_related('servicio', 'vehiculo', 'conductor').get(
            codigo_reserva__iexact=codigo.strip()
        )
    except Reserva.DoesNotExist:
        return Status(404, {"detail": "No se encontró ninguna reserva con ese código."})
    return Status(200, reserva)

@router.post("/contacto/", response={200: dict})
def recibir_contacto(request, payload: MensajeContactoIn):
    """
    Recibe los datos del formulario de contacto y los guarda en la base de datos.
    """
    MensajeContacto.objects.create(
        nombre=reglas.texto_requerido(payload.nombre, "nombre", 100),
        email=reglas.validar_correo(payload.email),
        telefono=reglas.normalizar_telefono(payload.telefono),
        asunto=reglas.texto_requerido(payload.asunto, "asunto", 200),
        mensaje=reglas.texto_requerido(payload.mensaje, "mensaje", 5000),
    )
    return {"success": True, "message": "Mensaje enviado"}
