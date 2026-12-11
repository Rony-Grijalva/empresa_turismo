"""
Pruebas de la API PÚBLICA (lo que usa el cliente en la página web).

  - RF-01  Listado de servicios (solo activos)
  - RF-02/RF-04  Registro de reserva y código MG-AAAA-NNNN (CU-05)
  - CU-03  Validaciones del formulario en el servidor
  - RF-05  Correo de confirmación
  - RF-08 / CU-06  Seguimiento por código sin exponer datos personales
  - CU-07  Formulario de contacto

Ejecutar:  .\\venv\\Scripts\\python -m pytest -v
"""
from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.core import mail
from django.utils import timezone

from conftest import manana
from operaciones.models import Servicio, Reserva, MensajeContacto


def datos_reserva(servicio, **cambios):
    inicio = manana(10)
    datos = {
        "servicio_id": str(servicio.id),
        "cliente_nombre": "María López",
        "cliente_correo": "maria@example.com",
        "cliente_telefono": "987654321",
        "fecha_hora_inicio": inicio.isoformat(),
        "fecha_hora_fin": (inicio + timedelta(hours=3)).isoformat(),
        "cantidad_pasajeros": 4,
        "origen": "Aeropuerto Jorge Chávez",
        "destino": "Miraflores",
        "notas": "Llevamos 6 maletas",
    }
    datos.update(cambios)
    return datos


# ── Servicios ────────────────────────────────────────────────────────────────

def test_lista_solo_servicios_activos(publico, servicio):
    Servicio.objects.create(nombre="Inactivo", tarifa_referencial=Decimal("1"), activo=False)
    resp = publico.get("/operaciones/servicios")
    assert resp.status_code == 200
    assert [s["nombre"] for s in resp.json()] == ["Transporte Turístico"]


# ── Registro de reserva ──────────────────────────────────────────────────────

def test_crea_reserva_con_todos_los_datos(publico, servicio):
    resp = publico.post("/operaciones/reservas", datos_reserva(servicio))
    assert resp.status_code == 201, resp.content
    r = Reserva.objects.get(codigo_reserva=resp.json()["codigo_reserva"])
    assert r.estado_reserva == Reserva.EstadoReserva.PENDIENTE
    assert r.cliente_nombre == "María López"
    assert r.cliente_correo == "maria@example.com"
    assert r.cliente_telefono == "987654321"
    assert r.cantidad_pasajeros == 4
    assert r.origen == "Aeropuerto Jorge Chávez" and r.destino == "Miraflores"
    assert r.notas == "Llevamos 6 maletas"
    assert r.tarifa_final == Decimal("250.00")  # tarifa referencial del servicio
    assert r.vehiculo is None and r.conductor is None


def test_codigo_correlativo_por_anio(publico, servicio):
    anio = date.today().year
    c1 = publico.post("/operaciones/reservas", datos_reserva(servicio)).json()["codigo_reserva"]
    c2 = publico.post("/operaciones/reservas", datos_reserva(servicio)).json()["codigo_reserva"]
    assert c1 == f"MG-{anio}-0001"
    assert c2 == f"MG-{anio}-0002"


def test_codigo_no_reutiliza_numero_de_reserva_borrada(publico, servicio):
    c1 = publico.post("/operaciones/reservas", datos_reserva(servicio)).json()["codigo_reserva"]
    Reserva.objects.get(codigo_reserva=c1).delete()  # borrado lógico
    c2 = publico.post("/operaciones/reservas", datos_reserva(servicio)).json()["codigo_reserva"]
    assert c2.endswith("-0002")


def test_envia_correo_de_confirmacion(publico, servicio):
    mail.outbox = []
    codigo = publico.post("/operaciones/reservas", datos_reserva(servicio)).json()["codigo_reserva"]
    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == ["maria@example.com"]
    assert codigo in mail.outbox[0].body


def test_telefono_con_prefijo_51_se_normaliza(publico, servicio):
    resp = publico.post("/operaciones/reservas", datos_reserva(servicio, cliente_telefono="+51 987 654 321"))
    assert resp.status_code == 201
    assert Reserva.objects.get().cliente_telefono == "987654321"


@pytest.mark.parametrize("cambio, mensaje", [
    ({"fecha_hora_inicio": "2020-01-01T10:00:00-05:00", "fecha_hora_fin": "2020-01-01T12:00:00-05:00"}, "pasado"),
    ({"fecha_hora_fin": manana(8).isoformat()}, "posterior"),               # fin antes que inicio
    ({"fecha_hora_fin": manana(10).isoformat()}, "posterior"),              # fin igual a inicio
    ({"origen": "Lima", "destino": "  lima "}, "iguales"),
    ({"cliente_nombre": "   "}, "obligatorio"),
    ({"origen": ""}, "obligatorio"),
    ({"cliente_correo": "no-es-correo"}, "correo"),
    ({"cliente_telefono": "12345"}, "teléfono"),
    ({"cliente_telefono": "887654321"}, "teléfono"),                       # no empieza con 9
    ({"cantidad_pasajeros": 1000}, "pasajeros"),
])
def test_rechaza_datos_invalidos(publico, servicio, cambio, mensaje):
    resp = publico.post("/operaciones/reservas", datos_reserva(servicio, **cambio))
    assert resp.status_code == 400, resp.content
    assert mensaje in resp.json()["detail"].lower()
    assert Reserva.objects.count() == 0


@pytest.mark.parametrize("pasajeros", [0, -3])
def test_rechaza_pasajeros_no_positivos(publico, servicio, pasajeros):
    resp = publico.post("/operaciones/reservas", datos_reserva(servicio, cantidad_pasajeros=pasajeros))
    assert resp.status_code in (400, 422)
    assert Reserva.objects.count() == 0


def test_rechaza_servicio_inactivo_o_inexistente(publico, servicio):
    servicio.activo = False
    servicio.save()
    assert publico.post("/operaciones/reservas", datos_reserva(servicio)).status_code == 400
    otro = datos_reserva(servicio, servicio_id="00000000-0000-0000-0000-000000000000")
    assert publico.post("/operaciones/reservas", otro).status_code == 400


def test_rechaza_json_incompleto(publico, servicio):
    datos = datos_reserva(servicio)
    del datos["fecha_hora_inicio"]
    assert publico.post("/operaciones/reservas", datos).status_code == 422


def test_cliente_no_puede_fijar_tarifa_ni_estado(publico, servicio):
    """Campos extra enviados por un cliente malicioso se ignoran."""
    datos = datos_reserva(servicio, tarifa_final="1.00", estado_reserva="CONFIRMADA")
    assert publico.post("/operaciones/reservas", datos).status_code == 201
    r = Reserva.objects.get()
    assert r.tarifa_final == Decimal("250.00")
    assert r.estado_reserva == Reserva.EstadoReserva.PENDIENTE


# ── Seguimiento ──────────────────────────────────────────────────────────────

def test_seguimiento_por_codigo_sin_datos_sensibles(publico, servicio):
    codigo = publico.post("/operaciones/reservas", datos_reserva(servicio)).json()["codigo_reserva"]
    resp = publico.get(f"/operaciones/reservas/seguimiento/{codigo.lower()}")  # no distingue mayúsculas
    assert resp.status_code == 200
    data = resp.json()
    assert data["codigo_reserva"] == codigo
    assert data["estado_reserva"] == "PENDIENTE"
    assert data["servicio_nombre"] == "Transporte Turístico"
    assert data["cliente_nombre"] == "María"  # solo el primer nombre
    for privado in ("cliente_correo", "cliente_telefono", "tarifa_final", "id", "notas"):
        assert privado not in data


def test_seguimiento_codigo_inexistente(publico, db):
    resp = publico.get("/operaciones/reservas/seguimiento/MG-9999-9999")
    assert resp.status_code == 404


def test_seguimiento_no_muestra_reservas_borradas(publico, servicio):
    codigo = publico.post("/operaciones/reservas", datos_reserva(servicio)).json()["codigo_reserva"]
    Reserva.objects.get(codigo_reserva=codigo).delete()
    assert publico.get(f"/operaciones/reservas/seguimiento/{codigo}").status_code == 404


# ── Contacto ─────────────────────────────────────────────────────────────────

def test_contacto_guarda_mensaje(publico, db):
    resp = publico.post("/operaciones/contacto/", {
        "nombre": "Pedro", "email": "pedro@example.com", "asunto": "Cotización", "mensaje": "Hola",
    })
    assert resp.status_code == 200
    m = MensajeContacto.objects.get()
    assert (m.nombre, m.email, m.leido) == ("Pedro", "pedro@example.com", False)


@pytest.mark.parametrize("cambio", [{"email": "malo"}, {"mensaje": "   "}, {"nombre": ""}])
def test_contacto_rechaza_datos_invalidos(publico, db, cambio):
    datos = {"nombre": "Pedro", "email": "pedro@example.com", "asunto": "Cotización", "mensaje": "Hola"}
    datos.update(cambio)
    assert publico.post("/operaciones/contacto/", datos).status_code == 400
    assert MensajeContacto.objects.count() == 0


def test_raiz_del_servidor_responde_ok(client):
    """Render comprueba la raíz del servicio: debe responder 200, no 404."""
    resp = client.get("/")
    assert resp.status_code == 200
    assert resp.json()["estado"] == "operacional"


def test_raiz_head_sin_cuerpo(client):
    resp = client.head("/")
    assert resp.status_code == 200
    assert resp.content == b""
