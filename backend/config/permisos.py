"""Autenticación del panel: token JWT válido + rol administrador."""
from ninja_jwt.authentication import JWTAuth


class SoloAdministradores(JWTAuth):
    """Acepta solo usuarios activos con rol ADMIN (o superusuarios).

    Sin esto, cualquier cuenta con rol CLIENTE que obtenga un token podría
    usar todos los endpoints del panel.
    """

    def authenticate(self, request, token):
        usuario = super().authenticate(request, token)
        if usuario and usuario.is_active and (usuario.is_superuser or getattr(usuario, "rol", "") == "ADMIN"):
            return usuario
        return None
