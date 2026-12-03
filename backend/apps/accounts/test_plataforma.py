"""Painel da plataforma (apps/accounts/plataforma.py) e comando criar_operador.

O que este arquivo trava: so o operador abre o painel; a resposta nunca traz
nome, e-mail ou produto de uma conta; a conta de demonstracao fica fora dos
numeros; o comando nao transforma cliente em operador.
"""
import json
from decimal import Decimal
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from apps.businesses.models import Business
from apps.products.models import Product

from .models import UserProfile

SENHA = "senha-forte-123"
User = get_user_model()


def _cliente(user):
    cliente = APIClient()
    cliente.credentials(HTTP_AUTHORIZATION=f"Token {Token.objects.create(user=user).key}")
    return cliente


class PainelTests(TestCase):
    def setUp(self):
        call_command("criar_operador", email="op@wageup.local", password=SENHA, stdout=StringIO())
        self.operador = User.objects.get(email="op@wageup.local")
        self.api = _cliente(self.operador)

    def _conta(self, email, negocio, segmento="", concluiu=True, document=""):
        user = User.objects.create_user(username=email, email=email, password=SENHA, first_name="Fulana Secreta")
        UserProfile.objects.create(user=user, role="member", business_name=negocio, onboarding_completed=concluiu)
        return Business.objects.create(owner=user, name=negocio, segment=segmento, document=document)

    def test_so_o_operador_abre(self):
        negocio = self._conta("ana@wageup.local", "Doces da Ana")
        self.assertEqual(_cliente(negocio.owner).get("/api/platform/overview/").status_code, 403)
        self.assertEqual(APIClient().get("/api/platform/overview/").status_code, 401)
        self.assertEqual(self.api.get("/api/platform/overview/").status_code, 200)

    def test_numeros_agregados_sem_dado_pessoal(self):
        ana = self._conta("ana@wageup.local", "Doces da Ana", "Alimentação")
        self._conta("leo@wageup.local", "Marmitas do Léo", "Alimentação", concluiu=False)
        Product.objects.create(business=ana, name="Brigadeiro Secreto", price=Decimal("4"), cost=Decimal("1"))
        self._conta("demo@wageup.local", "Doces da Demo", document="DEMO-WAGEUP")

        r = self.api.get("/api/platform/overview/")
        dados = r.json()
        self.assertEqual(dados["accounts"]["total"], 2)
        self.assertEqual(dados["accounts"]["onboarding_done"], 1)
        self.assertEqual(dados["demo_accounts"], 1)
        funil = {etapa["key"]: etapa["count"] for etapa in dados["funnel"]}
        self.assertEqual(funil["product"], 1)
        self.assertEqual(funil["sale"], 0)
        self.assertEqual(dados["segments"], [{"segment": "Alimentação", "count": 2}])
        self.assertEqual(len(dados["signups"]), 30)
        self.assertEqual(sum(d["count"] for d in dados["signups"]), 2)

        conteudo = r.content.decode()
        for segredo in ("ana@wageup.local", "Fulana Secreta", "Doces da Ana", "Brigadeiro Secreto"):
            self.assertNotIn(segredo, conteudo)

    def test_operador_entra_e_e_reconhecido(self):
        r = APIClient().post("/api/auth/login/", {"email": "op@wageup.local", "password": SENHA}, format="json")
        self.assertEqual(r.status_code, 200)
        usuario = r.json()["user"]
        self.assertTrue(usuario["is_operator"])
        self.assertFalse(usuario["can_manage_payments"])
        self.assertFalse(usuario["can_access_finance"])


class CriarOperadorTests(TestCase):
    def test_nao_transforma_cliente_em_operador(self):
        user = User.objects.create_user(username="ana@wageup.local", email="ana@wageup.local", password=SENHA)
        UserProfile.objects.create(user=user, role="member")
        with self.assertRaises(CommandError):
            call_command("criar_operador", email="ana@wageup.local", password=SENHA, stdout=StringIO())
        user.profile.refresh_from_db()
        self.assertEqual(user.profile.role, "member")

    def test_rodar_de_novo_troca_a_senha(self):
        call_command("criar_operador", email="op@wageup.local", password=SENHA, stdout=StringIO())
        call_command("criar_operador", email="op@wageup.local", password="outra-senha-forte-456", stdout=StringIO())
        self.assertEqual(User.objects.filter(email="op@wageup.local").count(), 1)
        self.assertTrue(User.objects.get(email="op@wageup.local").check_password("outra-senha-forte-456"))

    def test_senha_fraca_e_recusada(self):
        with self.assertRaises(CommandError):
            call_command("criar_operador", email="op@wageup.local", password="123", stdout=StringIO())
        self.assertFalse(User.objects.filter(email="op@wageup.local").exists())
