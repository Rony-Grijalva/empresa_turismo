"""Fixtures compartidas por todas las pruebas del backend."""
import json
from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone
from ninja_jwt.tokens import RefreshToken

from operaciones import api as operaciones_api
from operaciones.models import Servicio, Vehiculo, Conductor, Reserva
from usuarios.models import Usuario


class _HiloInmediato:
    """Sustituye threading.Thread para que el correo se envíe en línea (pruebas deterministas)."""

    def __init__(self, target=None, args=(), kwargs=None, daemon=None):
        self._target, self._args, self._kwargs = target, args, kwargs or {}

    def start(self):
        if self._target:
            self._target(*self._args, **self._kwargs)


@pytest.fixture(autouse=True)
def correos_sincronos(monkeypatch):
    monkeypatch.setattr(operaciones_api.threading, "Thread", _HiloInmediato)


class Api:
    """Cliente HTTP sobre la API real (/api/...), con o sin token JWT."""

    def __init__(self, client, token=None):
        self.client = client
        self.headers = {"HTTP_AUTHORIZATION": f"Bearer {token}"} if token else {}

    def _send(self, metodo, url, data=None):
        kwargs = dict(self.headers)
        if data is not None:
            kwargs.update(data=json.dumps(data, default=str), content_type="application/json")
        return getattr(self.client, metodo)("/api" + url, **kwargs)

    def get(self, url):
        return self.client.get("/api" + url, **self.headers)

    def post(self, url, data=None):
        return self._send("post", url, data)

    def put(self, url, data=None):
        return self._send("put", url, data)

    def delete(self, url, data=None):
        return self._send("delete", url, data)


@pytest.fixture
def publico(client):
    return Api(client)


@pytest.fixture
def admin_user(db):
    return Usuario.objects.create_user(
        email="admin@test.pe", username="admin_test", password="Clave-Prueba-123",
        nombre_completo="Admin Prueba", rol=Usuario.Rol.ADMINISTRADOR, is_staff=True,
    )


@pytest.fixture
def admin(client, admin_user):
    return Api(client, str(RefreshToken.for_user(admin_user).access_token))


@pytest.fixture
def servicio(db):
    return Servicio.objects.create(nombre="Transporte Turístico", descripcion="Prueba",
                                   tarifa_referencial=Decimal("250.00"), activo=True)


@pytest.fixture
def vehiculo(db):
    return Vehiculo.objects.create(placa="ABC-123", marca="Toyota", modelo="Hiace",
                                   capacidad=15, anio=2022, kilometraje_actual=1000)


@pytest.fixture
def vehiculo2(db):
    return Vehiculo.objects.create(placa="XYZ-987", marca="Toyota", modelo="Coaster",
                                   capacidad=30, anio=2023, kilometraje_actual=500)


@pytest.fixture
def conductor(db):
    return Conductor.objects.create(nombre="Juan Pérez", licencia="Q12345678", telefono="987654321")


@pytest.fixture
def conductor2(db):
    return Conductor.objects.create(nombre="Ana Torres", licencia="Q87654321", telefono="912345678")


def manana(horas=9, dias=1):
    """Fecha futura a la hora indicada (hora de Lima)."""
    base = timezone.localtime() + timedelta(days=dias)
    return base.replace(hour=horas, minute=0, second=0, microsecond=0)


@pytest.fixture
def nueva_reserva(servicio):
    """Crea una reserva directamente en BD (sin pasar por la API)."""
    contador = {"n": 0}

    def _crear(inicio=None, horas=3, estado=Reserva.EstadoReserva.PENDIENTE, vehiculo=None, conductor=None, pasajeros=5):
        contador["n"] += 1
        inicio = inicio or manana()
        return Reserva.objects.create(
            codigo_reserva=f"MG-TEST-{contador['n']:04d}", cliente_nombre="Cliente Test",
            cliente_correo="cliente@test.pe", servicio=servicio, fecha_hora_inicio=inicio,
            fecha_hora_fin=inicio + timedelta(hours=horas), cantidad_pasajeros=pasajeros,
            origen="Lima", destino="Ica", tarifa_final=Decimal("250.00"), estado_reserva=estado,
            vehiculo=vehiculo, conductor=conductor,
        )
    return _crear
