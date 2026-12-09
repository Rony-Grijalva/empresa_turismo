"""Pruebas de la gestión de usuarios del panel."""
from usuarios.models import Usuario


def datos_usuario(**cambios):
    datos = {"username": "operador1", "email": "operador@test.pe", "nombre_completo": "Operador Uno",
             "telefono": "987000111", "rol": "ADMIN", "is_active": True}
    datos.update(cambios)
    return datos


def test_crear_usuario_con_contrasena_por_defecto(admin, publico):
    resp = admin.post("/admin/usuarios/", datos_usuario())
    assert resp.status_code == 201, resp.content
    assert "password" not in resp.json()
    login = publico.post("/token/pair", {"email": "operador@test.pe", "password": "Grijalva2026*"})
    assert login.status_code == 200


def test_no_permite_correo_duplicado(admin):
    admin.post("/admin/usuarios/", datos_usuario())
    resp = admin.post("/admin/usuarios/", datos_usuario(username="otro"))
    assert resp.status_code == 400


def test_admin_no_puede_quitarse_su_rol(admin, admin_user):
    datos = datos_usuario(username=admin_user.username, email=admin_user.email, rol="CLIENTE")
    assert admin.put(f"/admin/usuarios/{admin_user.id}/", datos).status_code == 400


def test_admin_no_puede_eliminarse_a_si_mismo(admin, admin_user):
    assert admin.delete(f"/admin/usuarios/{admin_user.id}/").status_code == 400
    assert Usuario.objects.filter(id=admin_user.id).exists()


def test_eliminar_otro_usuario(admin):
    uid = admin.post("/admin/usuarios/", datos_usuario()).json()["id"]
    assert admin.delete(f"/admin/usuarios/{uid}/").status_code == 200
    assert not Usuario.objects.filter(id=uid).exists()
