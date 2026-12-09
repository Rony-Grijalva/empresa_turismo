"""
Pruebas del PANEL ADMINISTRATIVO: reservas, estados, flota, conductores,
mensajes, dashboard y reportes.
"""
import re
from datetime import date, timedelta
from decimal import Decimal

import pytest

from conftest import manana
from operaciones.models import Reserva, Vehiculo, Conductor, MensajeContacto, Mantenimiento
from operaciones.test_disponibilidad import payload_panel

E = Reserva.EstadoReserva


# ── Flujo completo: cliente reserva en la web → administrador la gestiona ────

def test_flujo_completo_cliente_y_panel(publico, admin, servicio, vehiculo, conductor):
    inicio = manana(8, dias=2)
    web = publico.post("/operaciones/reservas", {
        "servicio_id": str(servicio.id), "cliente_nombre": "Colegio San José",
        "cliente_correo": "colegio@example.com", "cliente_telefono": "912345678",
        "fecha_hora_inicio": inicio.isoformat(), "fecha_hora_fin": (inicio + timedelta(hours=6)).isoformat(),
        "cantidad_pasajeros": 12, "origen": "Lima", "destino": "Lunahuaná", "notas": "Paseo escolar",
    })
    assert web.status_code == 201
    codigo = web.json()["codigo_reserva"]

    # 1) El administrador la ve en el listado con todos los datos del cliente
    lista = admin.get("/admin/reservas/").json()
    assert lista["count"] == 1
    r = lista["items"][0]
    assert r["codigo_reserva"] == codigo
    assert (r["cliente_nombre"], r["cliente_correo"], r["cliente_telefono"]) == ("Colegio San José", "colegio@example.com", "912345678")
    assert (r["origen"], r["destino"], r["cantidad_pasajeros"], r["notas"]) == ("Lima", "Lunahuaná", 12, "Paseo escolar")
    assert r["servicio_nombre"] == "Transporte Turístico"

    # 2) La encuentra por código, por nombre y por correo
    for termino in (codigo, "San José", "colegio@"):
        assert admin.get(f"/admin/reservas/?q={termino}").json()["count"] == 1
    assert admin.get("/admin/reservas/?q=noexiste").json()["count"] == 0

    # 3) Asigna vehículo y conductor → queda CONFIRMADA
    asignada = admin.post("/admin/rutas/asignar/", {"reserva_id": r["id"], "vehiculo_id": str(vehiculo.id),
                                                    "conductor_id": str(conductor.id)})
    assert asignada.status_code == 200
    assert asignada.json()["vehiculo_nombre"].startswith("ABC-123")

    # 4) El cliente ve el cambio en Seguimiento
    seg = publico.get(f"/operaciones/reservas/seguimiento/{codigo}").json()
    assert seg["estado_reserva"] == "CONFIRMADA"
    assert seg["conductor_nombre"] == "Juan Pérez"

    # 5) Inicia y completa el servicio, registrando el kilometraje
    assert admin.put(f"/admin/reservas/{r['id']}/estado", {"estado_reserva": "EN_CURSO"}).status_code == 200
    fin = admin.put(f"/admin/reservas/{r['id']}/estado", {"estado_reserva": "COMPLETADA", "kilometraje_final": 1250})
    assert fin.status_code == 200
    vehiculo.refresh_from_db()
    assert vehiculo.kilometraje_actual == 1250
    assert publico.get(f"/operaciones/reservas/seguimiento/{codigo}").json()["estado_reserva"] == "COMPLETADA"


# ── Crear / editar ───────────────────────────────────────────────────────────

def test_reserva_creada_en_panel_usa_codigo_correlativo(admin, servicio):
    resp = admin.post("/admin/reservas/", payload_panel(servicio, manana(9), estado="PENDIENTE"))
    assert resp.status_code == 201, resp.content
    assert re.fullmatch(rf"MG-{date.today().year}-\d{{4}}", resp.json()["codigo_reserva"])


def test_no_confirma_sin_vehiculo_y_conductor(admin, servicio, vehiculo):
    resp = admin.post("/admin/reservas/", payload_panel(servicio, manana(9), vehiculo=vehiculo, estado="CONFIRMADA"))
    assert resp.status_code == 400
    assert "BR-07" in resp.json()["detail"]


@pytest.mark.parametrize("cambio", [
    {"estado_reserva": "INVENTADO"},
    {"estado_reserva": "COMPLETADA"},           # no se puede crear ya completada
    {"estado_pago": "REGALADO"},
    {"metodo_pago_registro": "BITCOIN"},
    {"tarifa_final": "-5"},
    {"cliente_correo": "sin-arroba"},
    {"origen": "Lima", "destino": "LIMA"},
    {"fecha_hora_inicio": "2020-05-01T10:00:00-05:00", "fecha_hora_fin": "2020-05-01T12:00:00-05:00"},
])
def test_panel_rechaza_datos_invalidos(admin, servicio, cambio):
    datos = payload_panel(servicio, manana(9), estado="PENDIENTE")
    datos.update(cambio)
    assert admin.post("/admin/reservas/", datos).status_code == 400
    assert Reserva.objects.count() == 0


def test_editar_reserva_pasada_sin_cambiar_fechas_esta_permitido(admin, servicio, vehiculo, conductor, nueva_reserva):
    """Cerrar o corregir un servicio ya realizado no debe bloquearse por 'fecha pasada'."""
    ayer = manana(9, dias=-1)
    r = nueva_reserva(ayer, estado=E.EN_CURSO, vehiculo=vehiculo, conductor=conductor)
    datos = payload_panel(r.servicio, ayer, vehiculo=vehiculo, conductor=conductor, estado="COMPLETADA",
                          kilometraje_final=1500, estado_pago="PAGADO", metodo_pago_registro="YAPE")
    resp = admin.put(f"/admin/reservas/{r.id}/", datos)
    assert resp.status_code == 200, resp.content
    r.refresh_from_db()
    assert (r.estado_reserva, r.estado_pago, r.metodo_pago_registro) == ("COMPLETADA", "PAGADO", "YAPE")
    vehiculo.refresh_from_db()
    assert vehiculo.kilometraje_actual == 1500


def test_reserva_inexistente_da_404(admin, db):
    assert admin.get("/admin/reservas/00000000-0000-0000-0000-000000000000/").status_code == 404


# ── Transiciones de estado (CU-16) ───────────────────────────────────────────

@pytest.mark.parametrize("desde, hacia, permitido", [
    (E.PENDIENTE, E.CONFIRMADA, True),
    (E.PENDIENTE, E.RECHAZADA, True),
    (E.PENDIENTE, E.CANCELADA, True),
    (E.PENDIENTE, E.EN_CURSO, False),
    (E.PENDIENTE, E.COMPLETADA, False),
    (E.CONFIRMADA, E.EN_CURSO, True),
    (E.CONFIRMADA, E.CANCELADA, True),
    (E.CONFIRMADA, E.COMPLETADA, False),
    (E.EN_CURSO, E.COMPLETADA, True),
    (E.EN_CURSO, E.CANCELADA, False),
    (E.COMPLETADA, E.PENDIENTE, False),
    (E.CANCELADA, E.CONFIRMADA, False),
    (E.RECHAZADA, E.PENDIENTE, False),
])
def test_transiciones_de_estado(admin, vehiculo, conductor, nueva_reserva, desde, hacia, permitido):
    r = nueva_reserva(estado=desde, vehiculo=vehiculo, conductor=conductor)
    resp = admin.put(f"/admin/reservas/{r.id}/estado", {"estado_reserva": hacia})
    assert (resp.status_code == 200) == permitido, resp.content
    r.refresh_from_db()
    assert r.estado_reserva == (hacia if permitido else desde)


def test_estado_inexistente_se_rechaza(admin, nueva_reserva):
    r = nueva_reserva()
    assert admin.put(f"/admin/reservas/{r.id}/estado", {"estado_reserva": "INVENTADO"}).status_code == 400


def test_kilometraje_final_menor_al_actual_se_rechaza(admin, vehiculo, conductor, nueva_reserva):
    r = nueva_reserva(estado=E.EN_CURSO, vehiculo=vehiculo, conductor=conductor)
    resp = admin.put(f"/admin/reservas/{r.id}/estado", {"estado_reserva": "COMPLETADA", "kilometraje_final": 10})
    assert resp.status_code == 400
    r.refresh_from_db()
    assert r.estado_reserva == E.EN_CURSO


def test_eliminar_reserva_es_borrado_logico(admin, nueva_reserva):
    r = nueva_reserva()
    assert admin.delete(f"/admin/reservas/{r.id}/").status_code == 200
    assert not Reserva.objects.filter(id=r.id).exists()
    assert Reserva.all_objects.filter(id=r.id, deleted_at__isnull=False).exists()


# ── Flota, mantenimiento y conductores ───────────────────────────────────────

def test_crud_vehiculo(admin, db):
    datos = {"placa": "NEW-001", "marca": "Hyundai", "modelo": "County", "capacidad": 29, "anio": 2024,
             "estado": "DISPONIBLE", "kilometraje_actual": 100, "kilometraje_base": 100}
    creado = admin.post("/admin/vehiculos/", datos)
    assert creado.status_code == 201
    vid = creado.json()["id"]
    datos["capacidad"] = 30
    assert admin.put(f"/admin/vehiculos/{vid}/", datos).json()["capacidad"] == 30
    assert admin.delete(f"/admin/vehiculos/{vid}/").status_code == 200
    assert not Vehiculo.objects.filter(id=vid).exists()


def test_registrar_mantenimiento_reinicia_contador(admin, vehiculo):
    resp = admin.post("/admin/mantenimientos/", {"vehiculo_id": str(vehiculo.id), "fecha": str(date.today()),
                                                 "kilometraje_realizado": 12000, "costo": "350.00",
                                                 "descripcion": "Cambio de aceite"})
    assert resp.status_code == 201, resp.content
    vehiculo.refresh_from_db()
    assert (vehiculo.kilometraje_actual, vehiculo.kilometraje_base) == (12000, 12000)
    assert Mantenimiento.objects.filter(vehiculo=vehiculo).count() == 1


@pytest.mark.parametrize("cambio", [{"costo": "-1"}, {"kilometraje_realizado": -5},
                                    {"fecha": str(date.today() + timedelta(days=3))}])
def test_mantenimiento_invalido(admin, vehiculo, cambio):
    datos = {"vehiculo_id": str(vehiculo.id), "fecha": str(date.today()), "kilometraje_realizado": 1200,
             "costo": "100", "descripcion": "x"}
    datos.update(cambio)
    assert admin.post("/admin/mantenimientos/", datos).status_code == 400
    assert Mantenimiento.objects.count() == 0


def test_crud_conductor(admin, db):
    creado = admin.post("/admin/conductores/", {"nombre": "Luis Ramos", "licencia": "Q11112222",
                                                "telefono": "999888777", "estado": "DISPONIBLE"})
    assert creado.status_code == 201
    cid = creado.json()["id"]
    assert admin.get("/admin/conductores/").json()["count"] == 1
    assert admin.delete(f"/admin/conductores/{cid}/").status_code == 200
    assert Conductor.objects.count() == 0


# ── Mensajes ─────────────────────────────────────────────────────────────────

def test_mensaje_de_contacto_llega_al_panel_y_se_marca_leido(publico, admin, db):
    publico.post("/operaciones/contacto/", {"nombre": "Rosa", "email": "rosa@example.com",
                                            "asunto": "Consulta", "mensaje": "¿Tienen buses de 40?"})
    lista = admin.get("/admin/mensajes/").json()
    assert lista["count"] == 1 and lista["items"][0]["leido"] is False
    mid = lista["items"][0]["id"]
    assert admin.put(f"/admin/mensajes/{mid}/leido", {"leido": True}).json()["leido"] is True
    assert MensajeContacto.objects.get(id=mid).leido


# ── Dashboard y reportes ─────────────────────────────────────────────────────

def test_dashboard_cuenta_reservas_e_ingresos_del_mes(admin, vehiculo, conductor, nueva_reserva):
    hoy = date.today()
    inicio = manana(9, dias=0)
    nueva_reserva(inicio, estado=E.COMPLETADA, vehiculo=vehiculo, conductor=conductor)
    nueva_reserva(inicio + timedelta(hours=5), estado=E.PENDIENTE)
    stats = admin.get(f"/admin/dashboard/stats/?month={hoy.month}&year={hoy.year}").json()
    assert stats["total_reservas"] == 2
    assert stats["ingresos_estimados"] == 250.0  # solo cuenta las completadas
    chart = admin.get(f"/admin/dashboard/chart/?month={hoy.month}&year={hoy.year}").json()
    assert sum(d["reservas"] for d in chart) == 2


def test_reporte_csv(admin, nueva_reserva):
    nueva_reserva(manana(9, dias=0))
    resp = admin.get("/admin/reportes/reservas-csv/")
    assert resp.status_code == 200
    assert resp["Content-Type"].startswith("text/csv")
    assert "MG-TEST-0001" in resp.content.decode()
