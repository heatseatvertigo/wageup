from rest_framework.permissions import BasePermission


class CanManagePayments(BasePermission):
    """Gera e consulta PIX: so a conta liberada (WAGEUP_ADMIN_EMAILS ou staff).

    O financeiro em si e de toda conta; o que fica restrito e a cobranca,
    porque a Abacate Pay do TCC e uma conta so.
    """

    message = "O PIX esta liberado apenas para a conta de demonstracao."

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if user.is_staff or user.is_superuser:
            return True
        return getattr(getattr(user, "profile", None), "role", None) == "admin"


# Nome antigo, mantido para quem ainda importa.
IsAdminRole = CanManagePayments


class IsOperator(BasePermission):
    """Painel da plataforma: so a conta com role "operator"."""

    message = "Apenas o operador da plataforma acessa este painel."

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        return getattr(getattr(user, "profile", None), "role", None) == "operator"
