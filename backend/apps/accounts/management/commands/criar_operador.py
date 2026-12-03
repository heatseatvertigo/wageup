"""Cria (ou atualiza a senha de) a conta do operador da plataforma.

    python backend/manage.py criar_operador --email operador@wageup.local

Sem --password, pede a senha no terminal, sem mostrar. O operador entra pela
mesma tela de login e cai no painel da plataforma (numeros agregados). Ele
nao tem negocio: nao vende, nao gera PIX e nao abre os dados de ninguem.

Seguranca: o comando so mexe numa conta que ja e de operador. Um e-mail que
pertence a um cliente e recusado, para o comando nunca tirar o negocio de
alguem nem transformar um cliente em operador.
"""
from getpass import getpass

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from apps.accounts.models import UserProfile


class Command(BaseCommand):
    help = "Cria a conta do operador da plataforma (painel com numeros agregados)."

    def add_arguments(self, parser):
        parser.add_argument("--email", default="operador@wageup.local")
        parser.add_argument("--name", default="Operador WageUp")
        parser.add_argument("--password", help="Sem este argumento, a senha e pedida no terminal.")

    def handle(self, *args, **options):
        User = get_user_model()
        email = options["email"].strip().lower()
        senha = options["password"]
        if not senha:
            senha = getpass("Senha do operador: ")
            if senha != getpass("Repita a senha: "):
                raise CommandError("As senhas nao conferem. Nada foi feito.")

        user = User.objects.filter(email__iexact=email).first()
        if user:
            perfil = getattr(user, "profile", None)
            if not perfil or perfil.role != UserProfile.Role.OPERATOR:
                raise CommandError(
                    f"{email} ja e uma conta de cliente. Use outro e-mail para o operador."
                )
        try:
            validate_password(senha, user)
        except ValidationError as erro:
            raise CommandError(" ".join(erro.messages))

        if user:
            user.set_password(senha)
            user.first_name = options["name"]
            user.save(update_fields=["password", "first_name"])
            acao = "Senha atualizada"
        else:
            user = User.objects.create_user(
                username=email, email=email, password=senha, first_name=options["name"]
            )
            UserProfile.objects.create(
                user=user,
                role=UserProfile.Role.OPERATOR,
                business_name="WageUp",
                onboarding_completed=True,
            )
            acao = "Operador criado"
        self.stdout.write(self.style.SUCCESS(f"{acao}: {email}. Entre pela tela de login do site."))
