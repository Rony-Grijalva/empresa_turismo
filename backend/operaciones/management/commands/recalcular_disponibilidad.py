"""
Corrige el estado de vehículos y conductores guardado por la versión anterior,
que los marcaba NO_DISPONIBLE al CONFIRMAR una reserva (aunque fuera para otro día).

Regla actual: NO_DISPONIBLE solo mientras tengan una reserva EN_CURSO.
Los vehículos en MANTENIMIENTO no se tocan.

Uso:  python manage.py recalcular_disponibilidad [--simular]
"""
from django.core.management.base import BaseCommand

from operaciones.models import Vehiculo, Conductor, Reserva


class Command(BaseCommand):
    help = "Recalcula DISPONIBLE / NO_DISPONIBLE de vehículos y conductores según las reservas EN_CURSO."

    def add_arguments(self, parser):
        parser.add_argument("--simular", action="store_true", help="Solo muestra los cambios, no guarda.")

    def handle(self, *args, simular=False, **opciones):
        en_curso = Reserva.objects.filter(estado_reserva=Reserva.EstadoReserva.EN_CURSO)
        veh_ocupados = set(en_curso.exclude(vehiculo=None).values_list("vehiculo_id", flat=True))
        con_ocupados = set(en_curso.exclude(conductor=None).values_list("conductor_id", flat=True))
        cambios = 0

        for v in Vehiculo.objects.exclude(estado=Vehiculo.Estado.MANTENIMIENTO):
            nuevo = Vehiculo.Estado.NO_DISPONIBLE if v.id in veh_ocupados else Vehiculo.Estado.DISPONIBLE
            if v.estado != nuevo:
                cambios += 1
                self.stdout.write(f"Vehículo {v.placa}: {v.estado} -> {nuevo}")
                if not simular:
                    Vehiculo.objects.filter(id=v.id).update(estado=nuevo)

        for c in Conductor.objects.all():
            nuevo = Conductor.Estado.NO_DISPONIBLE if c.id in con_ocupados else Conductor.Estado.DISPONIBLE
            if c.estado != nuevo:
                cambios += 1
                self.stdout.write(f"Conductor {c.nombre}: {c.estado} -> {nuevo}")
                if not simular:
                    Conductor.objects.filter(id=c.id).update(estado=nuevo)

        accion = "Se detectarían" if simular else "Se corrigieron"
        self.stdout.write(self.style.SUCCESS(f"{accion} {cambios} estados."))
