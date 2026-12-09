"""
Pruebas de DISPONIBILIDAD de vehículos y conductores (lo más delicado del sistema).

Regla (CU-20): un vehículo o conductor no puede estar en dos servicios cuyos
horarios se crucen, dejando al menos 30 minutos entre uno y otro. Se valida en
TODAS las vías: crear, editar, cambiar estado y asignar ruta, y los desplegables
del panel solo ofrecen recursos realmente libres.
"""
from datetime import timedelta
from urllib.parse import quote

import pytest

from conftest import manana
from operaciones.models import Reserva, Vehiculo, Conductor

E = Reserva.EstadoReserva


def payload_panel(servicio, inicio, horas=3, vehiculo=None, conductor=None, estado="CONFIRMADA", pasajeros=5, **extra):
    datos = {
        "cliente_nombre": "Empresa X", "cliente_correo": "x@example.com", "cliente_telefono": "987654321",
        "servicio_id": str(servicio.id),
        "vehiculo_id": str(vehiculo.id) if vehiculo else None,
        "conductor_id": str(conductor.id) if conductor else None,
        "fecha_hora_inicio": inicio.isoformat(), "fecha_hora_fin": (inicio + timedelta(hours=horas)).isoformat(),
        "cantidad_pasajeros": pasajeros, "origen": "Lima", "destino": "Huancayo",
        "tarifa_final": "800.00", "estado_reserva": estado,
    }
    datos.update(extra)
    return datos


def ids(resp):
    return {item["id"] for item in resp.json()}


def lookup(admin, recurso, inicio, fin, reserva_id=None):
    url = f"/admin/lookups/{recurso}?inicio={quote(inicio.isoformat())}&fin={quote(fin.isoformat())}"
    if reserva_id:
        url += f"&reserva_id={reserva_id}"
    return admin.get(url)


# ── Cruces de horario al crear desde el panel ───────────────────────────────

@pytest.mark.parametrize("desfase_horas, descripcion", [
    (0, "mismo horario exacto"),
    (1, "empieza durante el otro servicio"),
    (-1, "termina durante el otro servicio"),
    (3.25, "empieza 15 min después de terminar el otro (menos del margen)"),
    (-3.25, "termina 15 min antes de empezar el otro (menos del margen)"),
])
def test_no_permite_mismo_vehiculo_en_horarios_cruzados(admin, servicio, vehiculo, conductor, conductor2, desfase_horas, descripcion):
    inicio = manana(9)
    assert admin.post("/admin/reservas/", payload_panel(servicio, inicio, vehiculo=vehiculo, conductor=conductor)).status_code == 201
    otro = inicio + timedelta(hours=desfase_horas)
    resp = admin.post("/admin/reservas/", payload_panel(servicio, otro, vehiculo=vehiculo, conductor=conductor2))
    assert resp.status_code == 409, descripcion
    assert "ABC-123" in resp.json()["detail"]
    assert Reserva.objects.count() == 1


def test_no_permite_mismo_conductor_en_horarios_cruzados(admin, servicio, vehiculo, vehiculo2, conductor):
    inicio = manana(9)
    admin.post("/admin/reservas/", payload_panel(servicio, inicio, vehiculo=vehiculo, conductor=conductor))
    resp = admin.post("/admin/reservas/", payload_panel(servicio, inicio + timedelta(hours=1), vehiculo=vehiculo2, conductor=conductor))
    assert resp.status_code == 409
    assert "Juan Pérez" in resp.json()["detail"]


def test_permite_mismo_vehiculo_respetando_margen_de_30_min(admin, servicio, vehiculo, conductor):
    inicio = manana(9)
    admin.post("/admin/reservas/", payload_panel(servicio, inicio, horas=3, vehiculo=vehiculo, conductor=conductor))
    # Termina 12:00 → el siguiente puede empezar 12:30
    resp = admin.post("/admin/reservas/", payload_panel(servicio, inicio + timedelta(hours=3, minutes=30),
                                                        vehiculo=vehiculo, conductor=conductor))
    assert resp.status_code == 201


def test_permite_mismo_vehiculo_en_otro_dia(admin, servicio, vehiculo, conductor):
    admin.post("/admin/reservas/", payload_panel(servicio, manana(9, dias=1), vehiculo=vehiculo, conductor=conductor))
    resp = admin.post("/admin/reservas/", payload_panel(servicio, manana(9, dias=2), vehiculo=vehiculo, conductor=conductor))
    assert resp.status_code == 201


@pytest.mark.parametrize("estado_libera", [E.CANCELADA, E.RECHAZADA, E.COMPLETADA])
def test_reservas_cerradas_no_bloquean_el_vehiculo(admin, servicio, vehiculo, conductor, nueva_reserva, estado_libera):
    inicio = manana(9)
    nueva_reserva(inicio, estado=estado_libera, vehiculo=vehiculo, conductor=conductor)
    resp = admin.post("/admin/reservas/", payload_panel(servicio, inicio, vehiculo=vehiculo, conductor=conductor))
    assert resp.status_code == 201


def test_reserva_pendiente_con_vehiculo_tambien_bloquea(admin, servicio, vehiculo, conductor, nueva_reserva):
    inicio = manana(9)
    nueva_reserva(inicio, estado=E.PENDIENTE, vehiculo=vehiculo)
    resp = admin.post("/admin/reservas/", payload_panel(servicio, inicio, vehiculo=vehiculo, conductor=conductor))
    assert resp.status_code == 409


def test_reserva_borrada_no_bloquea(admin, servicio, vehiculo, conductor, nueva_reserva):
    inicio = manana(9)
    nueva_reserva(inicio, estado=E.CONFIRMADA, vehiculo=vehiculo, conductor=conductor).delete()
    resp = admin.post("/admin/reservas/", payload_panel(servicio, inicio, vehiculo=vehiculo, conductor=conductor))
    assert resp.status_code == 201


# ── Cruces al EDITAR ────────────────────────────────────────────────────────

def test_editar_hacia_un_horario_ocupado_se_rechaza(admin, servicio, vehiculo, conductor):
    a = admin.post("/admin/reservas/", payload_panel(servicio, manana(9), vehiculo=vehiculo, conductor=conductor)).json()
    b = admin.post("/admin/reservas/", payload_panel(servicio, manana(15), vehiculo=vehiculo, conductor=conductor)).json()
    resp = admin.put(f"/admin/reservas/{b['id']}/", payload_panel(servicio, manana(10), vehiculo=vehiculo, conductor=conductor))
    assert resp.status_code == 409
    assert Reserva.objects.get(id=b["id"]).fecha_hora_inicio == manana(15)  # no cambió
    assert a["id"] != b["id"]


def test_editar_una_reserva_no_choca_consigo_misma(admin, servicio, vehiculo, conductor):
    r = admin.post("/admin/reservas/", payload_panel(servicio, manana(9), vehiculo=vehiculo, conductor=conductor)).json()
    resp = admin.put(f"/admin/reservas/{r['id']}/", payload_panel(servicio, manana(9), horas=4, vehiculo=vehiculo,
                                                                   conductor=conductor, notas="Cambio de duración"))
    assert resp.status_code == 200, resp.content
    assert resp.json()["notas"] == "Cambio de duración"


def test_cambiar_vehiculo_a_uno_ocupado_se_rechaza(admin, servicio, vehiculo, vehiculo2, conductor, conductor2):
    admin.post("/admin/reservas/", payload_panel(servicio, manana(9), vehiculo=vehiculo2, conductor=conductor2))
    r = admin.post("/admin/reservas/", payload_panel(servicio, manana(9), vehiculo=vehiculo, conductor=conductor)).json()
    resp = admin.put(f"/admin/reservas/{r['id']}/", payload_panel(servicio, manana(9), vehiculo=vehiculo2, conductor=conductor))
    assert resp.status_code == 409
    assert str(Reserva.objects.get(id=r["id"]).vehiculo_id) == str(vehiculo.id)


# ── Asignación de ruta ───────────────────────────────────────────────────────

def test_asignar_ruta_confirma_y_valida_cruces(admin, servicio, vehiculo, conductor, nueva_reserva):
    ocupada = nueva_reserva(manana(9), estado=E.CONFIRMADA, vehiculo=vehiculo, conductor=conductor)
    libre = nueva_reserva(manana(9, dias=3))
    cruzada = nueva_reserva(manana(10))

    ok = admin.post("/admin/rutas/asignar/", {"reserva_id": str(libre.id), "vehiculo_id": str(vehiculo.id),
                                              "conductor_id": str(conductor.id)})
    assert ok.status_code == 200, ok.content
    assert ok.json()["estado_reserva"] == "CONFIRMADA"

    mal = admin.post("/admin/rutas/asignar/", {"reserva_id": str(cruzada.id), "vehiculo_id": str(vehiculo.id),
                                               "conductor_id": str(conductor.id)})
    assert mal.status_code == 409
    assert ocupada.codigo_reserva in mal.json()["detail"]


def test_asignar_ruta_exige_vehiculo_y_conductor(admin, vehiculo, nueva_reserva):
    r = nueva_reserva()
    resp = admin.post("/admin/rutas/asignar/", {"reserva_id": str(r.id), "vehiculo_id": str(vehiculo.id)})
    assert resp.status_code == 400


def test_asignar_ruta_a_reserva_cerrada_se_rechaza(admin, vehiculo, conductor, nueva_reserva):
    r = nueva_reserva(estado=E.CANCELADA)
    resp = admin.post("/admin/rutas/asignar/", {"reserva_id": str(r.id), "vehiculo_id": str(vehiculo.id),
                                                "conductor_id": str(conductor.id)})
    assert resp.status_code == 400


# ── Aforo y mantenimiento ────────────────────────────────────────────────────

def test_no_permite_mas_pasajeros_que_asientos(admin, servicio, vehiculo, conductor):
    resp = admin.post("/admin/reservas/", payload_panel(servicio, manana(9), vehiculo=vehiculo, conductor=conductor, pasajeros=16))
    assert resp.status_code == 400
    assert "aforo" in resp.json()["detail"]
    ok = admin.post("/admin/reservas/", payload_panel(servicio, manana(9), vehiculo=vehiculo, conductor=conductor, pasajeros=15))
    assert ok.status_code == 201


def test_no_asigna_vehiculo_en_mantenimiento(admin, servicio, vehiculo, conductor):
    vehiculo.estado = Vehiculo.Estado.MANTENIMIENTO
    vehiculo.save()
    resp = admin.post("/admin/reservas/", payload_panel(servicio, manana(9), vehiculo=vehiculo, conductor=conductor))
    assert resp.status_code == 400
    assert "mantenimiento" in resp.json()["detail"]


def test_no_asigna_vehiculo_que_excede_km_sin_mantenimiento(admin, servicio, vehiculo, conductor):
    vehiculo.kilometraje_base = 0
    vehiculo.kilometraje_actual = 10001
    vehiculo.save()
    resp = admin.post("/admin/reservas/", payload_panel(servicio, manana(9), vehiculo=vehiculo, conductor=conductor))
    assert resp.status_code == 400
    assert "BR-03" in resp.json()["detail"]


# ── Desplegables del panel (lookups) ─────────────────────────────────────────

def test_lookup_excluye_recursos_ocupados_en_ese_horario(admin, vehiculo, vehiculo2, conductor, conductor2, nueva_reserva):
    inicio = manana(9)
    nueva_reserva(inicio, estado=E.CONFIRMADA, vehiculo=vehiculo, conductor=conductor)
    v = lookup(admin, "vehiculos", inicio + timedelta(hours=1), inicio + timedelta(hours=2))
    c = lookup(admin, "conductores", inicio + timedelta(hours=1), inicio + timedelta(hours=2))
    assert ids(v) == {str(vehiculo2.id)}
    assert ids(c) == {str(conductor2.id)}


def test_lookup_respeta_el_margen_de_30_min(admin, vehiculo, conductor, nueva_reserva):
    inicio = manana(9)
    nueva_reserva(inicio, horas=3, estado=E.CONFIRMADA, vehiculo=vehiculo, conductor=conductor)
    pegado = lookup(admin, "vehiculos", inicio + timedelta(hours=3, minutes=10), inicio + timedelta(hours=5))
    holgado = lookup(admin, "vehiculos", inicio + timedelta(hours=3, minutes=30), inicio + timedelta(hours=5))
    assert str(vehiculo.id) not in ids(pegado)
    assert str(vehiculo.id) in ids(holgado)


def test_lookup_incluye_recurso_de_la_propia_reserva_al_editar(admin, vehiculo, conductor, nueva_reserva):
    inicio = manana(9)
    r = nueva_reserva(inicio, estado=E.CONFIRMADA, vehiculo=vehiculo, conductor=conductor)
    resp = lookup(admin, "vehiculos", inicio, inicio + timedelta(hours=3), reserva_id=r.id)
    assert str(vehiculo.id) in ids(resp)


def test_lookup_conductor_confirmado_otro_dia_sigue_disponible(admin, servicio, vehiculo, conductor):
    """Antes: confirmar una reserva marcaba al conductor NO_DISPONIBLE para siempre
    y desaparecía de la lista aunque el nuevo servicio fuera otro día."""
    admin.post("/admin/reservas/", payload_panel(servicio, manana(9, dias=1), vehiculo=vehiculo, conductor=conductor))
    resp = lookup(admin, "conductores", manana(9, dias=5), manana(12, dias=5))
    assert str(conductor.id) in ids(resp)


def test_lookup_excluye_vehiculos_en_mantenimiento_o_con_exceso_de_km(admin, vehiculo, vehiculo2):
    vehiculo.estado = Vehiculo.Estado.MANTENIMIENTO
    vehiculo.save()
    vehiculo2.kilometraje_actual = vehiculo2.kilometraje_base + 10001
    vehiculo2.save()
    assert ids(lookup(admin, "vehiculos", manana(9), manana(12))) == set()


# ── Estado de vehículo/conductor (Flota) ─────────────────────────────────────

def test_confirmar_reserva_futura_no_bloquea_el_vehiculo_hoy(admin, servicio, vehiculo, conductor):
    admin.post("/admin/reservas/", payload_panel(servicio, manana(9, dias=7), vehiculo=vehiculo, conductor=conductor))
    vehiculo.refresh_from_db()
    conductor.refresh_from_db()
    assert vehiculo.estado == Vehiculo.Estado.DISPONIBLE
    assert conductor.estado == Conductor.Estado.DISPONIBLE


def test_iniciar_servicio_marca_no_disponible_y_completar_libera(admin, servicio, vehiculo, conductor):
    r = admin.post("/admin/reservas/", payload_panel(servicio, manana(9), vehiculo=vehiculo, conductor=conductor)).json()
    assert admin.put(f"/admin/reservas/{r['id']}/estado", {"estado_reserva": "EN_CURSO"}).status_code == 200
    vehiculo.refresh_from_db()
    conductor.refresh_from_db()
    assert vehiculo.estado == Vehiculo.Estado.NO_DISPONIBLE
    assert conductor.estado == Conductor.Estado.NO_DISPONIBLE

    resp = admin.put(f"/admin/reservas/{r['id']}/estado", {"estado_reserva": "COMPLETADA", "kilometraje_final": 1350})
    assert resp.status_code == 200
    vehiculo.refresh_from_db()
    conductor.refresh_from_db()
    assert vehiculo.estado == Vehiculo.Estado.DISPONIBLE
    assert conductor.estado == Conductor.Estado.DISPONIBLE
    assert vehiculo.kilometraje_actual == 1350


def test_completar_un_servicio_no_libera_vehiculo_que_sigue_en_otro_servicio(vehiculo, conductor, nueva_reserva):
    a = nueva_reserva(manana(9), estado=E.EN_CURSO, vehiculo=vehiculo, conductor=conductor)
    b = nueva_reserva(manana(9, dias=4), estado=E.EN_CURSO, vehiculo=vehiculo, conductor=conductor)
    a.estado_reserva = E.COMPLETADA
    a.save()
    vehiculo.refresh_from_db()
    assert vehiculo.estado == Vehiculo.Estado.NO_DISPONIBLE  # b sigue en curso
    b.estado_reserva = E.COMPLETADA
    b.save()
    vehiculo.refresh_from_db()
    assert vehiculo.estado == Vehiculo.Estado.DISPONIBLE


def test_completar_no_saca_de_mantenimiento(vehiculo, conductor, nueva_reserva):
    r = nueva_reserva(estado=E.EN_CURSO, vehiculo=vehiculo, conductor=conductor)
    Vehiculo.objects.filter(id=vehiculo.id).update(estado=Vehiculo.Estado.MANTENIMIENTO)
    r.estado_reserva = E.COMPLETADA
    r.save()
    vehiculo.refresh_from_db()
    assert vehiculo.estado == Vehiculo.Estado.MANTENIMIENTO


def test_cambiar_vehiculo_en_curso_libera_el_anterior(vehiculo, vehiculo2, conductor, nueva_reserva):
    r = nueva_reserva(estado=E.EN_CURSO, vehiculo=vehiculo, conductor=conductor)
    r.vehiculo = vehiculo2
    r.save()
    vehiculo.refresh_from_db()
    vehiculo2.refresh_from_db()
    assert vehiculo.estado == Vehiculo.Estado.DISPONIBLE
    assert vehiculo2.estado == Vehiculo.Estado.NO_DISPONIBLE


def test_comando_recalcular_disponibilidad(vehiculo, vehiculo2, conductor, nueva_reserva):
    from django.core.management import call_command
    # Datos dejados por la versión anterior: bloqueados sin estar en servicio
    Vehiculo.objects.filter(id=vehiculo.id).update(estado=Vehiculo.Estado.NO_DISPONIBLE)
    Conductor.objects.filter(id=conductor.id).update(estado=Conductor.Estado.NO_DISPONIBLE)
    nueva_reserva(manana(9, dias=5), estado=E.CONFIRMADA, vehiculo=vehiculo, conductor=conductor)
    Vehiculo.objects.filter(id=vehiculo2.id).update(estado=Vehiculo.Estado.MANTENIMIENTO)

    call_command("recalcular_disponibilidad")

    vehiculo.refresh_from_db(); conductor.refresh_from_db(); vehiculo2.refresh_from_db()
    assert vehiculo.estado == Vehiculo.Estado.DISPONIBLE
    assert conductor.estado == Conductor.Estado.DISPONIBLE
    assert vehiculo2.estado == Vehiculo.Estado.MANTENIMIENTO
