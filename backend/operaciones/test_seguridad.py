"""
Pruebas de seguridad: qué puede hacer alguien sin sesión o sin rol de administrador.
"""
import pytest
from ninja_jwt.tokens import RefreshToken

from conftest import Api
from operaciones.models import Reserva
from usuarios.models import Usuario


def test_endpoints_publicos_inseguros_fueron_eliminados(publico, nueva_reserva):
    """Antes cualquiera podía listar todas las reservas o modificarlas sin iniciar sesión."""
    r = nueva_reserva()
    assert publico.get("/operaciones/reservas").status_code in (404, 405)
    resp = publico.put(f"/operaciones/reservas/{r.id}/admin", {"tarifa_final": "1", "estado_reserva": "CONFIRMADA"})
    assert resp.status_code in (404, 405)
    r.refresh_from_db()
    assert r.estado_reserva == Reserva.EstadoReserva.PENDIENTE


@pytest.mark.parametrize("metodo, url", [
    ("get", "/admin/reservas/"),
    ("get", "/admin/dashboard/stats/"),
    ("get", "/admin/vehiculos/"),
    ("get", "/admin/conductores/"),
    ("get", "/admin/mensajes/"),
    ("get", "/admin/usuarios/"),
    ("get", "/admin/reportes/reservas-csv/"),
    ("post", "/admin/reservas/"),
])
def test_panel_exige_sesion(publico, db, metodo, url):
    resp = getattr(publico, metodo)(url) if metodo == "get" else publico.post(url, {})
    assert resp.status_code == 401


def test_token_invalido_es_rechazado(client, db):
    api = Api(client, "token-falso")
    assert api.get("/admin/reservas/").status_code == 401


def test_usuario_con_rol_cliente_no_entra_al_panel(client, db):
    cliente = Usuario.objects.create_user(email="cliente@test.pe", username="cli", password="Clave-123456",
                                          rol=Usuario.Rol.CLIENTE)
    api = Api(client, str(RefreshToken.for_user(cliente).access_token))
    assert api.get("/admin/reservas/").status_code == 401
    assert api.get("/admin/usuarios/").status_code == 401


def test_usuario_desactivado_no_entra_al_panel(client, admin_user):
    token = str(RefreshToken.for_user(admin_user).access_token)
    admin_user.is_active = False
    admin_user.save()
    assert Api(client, token).get("/admin/reservas/").status_code == 401


def test_login_correcto_e_incorrecto(publico, admin_user):
    ok = publico.post("/token/pair", {"email": "admin@test.pe", "password": "Clave-Prueba-123"})
    assert ok.status_code == 200 and "access" in ok.json()
    mal = publico.post("/token/pair", {"email": "admin@test.pe", "password": "otra"})
    assert mal.status_code == 401
    nadie = publico.post("/token/pair", {"email": "nadie@test.pe", "password": "x"})
    assert nadie.status_code == 401
