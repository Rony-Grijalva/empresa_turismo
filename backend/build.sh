#!/usr/bin/env bash
# exit on error
set -o errexit

pip install -r requirements.txt
python manage.py collectstatic --no-input
python manage.py migrate

# Datos iniciales: servicios, flota, conductores y usuario administrador
# (idempotente). Las reservas de muestra solo se cargan si la base no tiene ninguna.
python seed_data.py
python manage.py shell -c "import sys; from operaciones.models import Reserva; sys.exit(0 if Reserva.objects.exists() else 3)" || python seed_reservas.py
