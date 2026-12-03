from django.db import models
from django.conf import settings


class UserProfile(models.Model):
    class Role(models.TextChoices):
        ADMIN = "admin", "Admin"
        MEMBER = "member", "Membro"
        # Quem opera a plataforma: ve so o painel com numeros agregados, nao
        # tem negocio e nao abre os dados de nenhuma conta.
        OPERATOR = "operator", "Operador da plataforma"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    role = models.CharField(max_length=24, choices=Role.choices, default=Role.MEMBER)
    business_name = models.CharField(max_length=160, blank=True)
    onboarding_completed = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def is_operator(self):
        return self.role == self.Role.OPERATOR

    # Cada conta e dona do proprio negocio e ve o proprio financeiro inteiro:
    # movimentacoes, extrato, meta, insights e assistente.
    @property
    def can_access_finance(self):
        return not self.is_operator

    # O PIX passa pela Abacate Pay, que no TCC e uma conta unica: cobranca
    # gerada por qualquer cadastro cairia nessa conta. So as contas de
    # WAGEUP_ADMIN_EMAILS (a de demonstracao) geram PIX.
    @property
    def can_manage_payments(self):
        return self.role == self.Role.ADMIN or self.user.is_staff or self.user.is_superuser

    def __str__(self):
        return f"{self.user.email or self.user.username} ({self.role})"
