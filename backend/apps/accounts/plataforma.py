"""Painel da plataforma: o que o operador da WageUp acompanha.

So numeros agregados. Nenhuma resposta desta rota traz nome, e-mail,
produto, venda ou lancamento de uma conta: o operador ve quantos negocios
usam a plataforma e ate onde chegam, nunca o dinheiro de alguem. A conta de
demonstracao fica de fora dos numeros, para eles falarem so de clientes.
"""
from datetime import datetime, timedelta
from decimal import Decimal

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db.models import Count, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from apps.businesses.models import Business
from apps.finance.models import AssistantConversation, StatementImport, Transaction
from apps.marketing.models import CampaignImage, MarketingCampaign, MarketingConversation
from apps.payments.models import Payment
from apps.products.models import Product
from apps.sales.models import Sale

from .models import UserProfile
from .permissions import IsOperator

# Mesmo marcador do seed_demo (businesses/management/commands/seed_demo.py).
DEMO_MARKER = "DEMO-WAGEUP"
DIAS_DO_GRAFICO = 30


def _negocios_com(modelo, ids, **filtros):
    """Conjunto dos negocios (entre `ids`) que tem pelo menos um registro."""
    return set(
        modelo.objects.filter(business_id__in=ids, **filtros)
        .values_list("business_id", flat=True)
        .distinct()
    )


def _dinheiro(valor):
    return str((valor or Decimal("0")).quantize(Decimal("0.01")))


@api_view(["GET"])
@permission_classes([IsOperator])
def painel_view(request):
    User = get_user_model()
    agora = timezone.now()
    hoje = timezone.localdate()
    inicio_mes = timezone.make_aware(datetime(hoje.year, hoje.month, 1))
    semana = agora - timedelta(days=7)

    clientes = (
        User.objects.filter(profile__isnull=False)
        .exclude(profile__role=UserProfile.Role.OPERATOR)
        .exclude(businesses__document=DEMO_MARKER)
    )
    negocios = Business.objects.filter(owner__in=clientes)
    ids = list(negocios.values_list("id", flat=True))
    total = clientes.count()

    # Cadastros por dia, com os dias sem cadastro em zero.
    inicio_grafico = hoje - timedelta(days=DIAS_DO_GRAFICO - 1)
    por_dia = dict(
        clientes.filter(date_joined__date__gte=inicio_grafico)
        .annotate(dia=TruncDate("date_joined"))
        .values("dia")
        .annotate(n=Count("id"))
        .values_list("dia", "n")
    )
    cadastros = [
        {"date": (inicio_grafico + timedelta(days=i)).isoformat(),
         "count": por_dia.get(inicio_grafico + timedelta(days=i), 0)}
        for i in range(DIAS_DO_GRAFICO)
    ]

    # Ate onde cada conta chegou. Cada etapa conta negocios, nao registros.
    com_produto = _negocios_com(Product, ids)
    com_venda = _negocios_com(Sale, ids)
    com_extrato = _negocios_com(StatementImport, ids)
    com_ia = (
        _negocios_com(MarketingCampaign, ids)
        | _negocios_com(MarketingConversation, ids)
        | _negocios_com(AssistantConversation, ids)
    )
    concluiram = clientes.filter(profile__onboarding_completed=True).count()
    funil = [
        {"key": "signup", "label": "Criaram a conta", "count": total},
        {"key": "onboarding", "label": "Concluíram o cadastro guiado", "count": concluiram},
        {"key": "product", "label": "Cadastraram produto", "count": len(com_produto)},
        {"key": "sale", "label": "Registraram venda", "count": len(com_venda)},
        {"key": "ai", "label": "Usaram a IA", "count": len(com_ia)},
        {"key": "statement", "label": "Importaram extrato", "count": len(com_extrato)},
    ]

    ativos = (
        _negocios_com(Sale, ids, created_at__gte=semana)
        | _negocios_com(Transaction, ids, created_at__gte=semana)
        | _negocios_com(Product, ids, created_at__gte=semana)
        | _negocios_com(MarketingCampaign, ids, created_at__gte=semana)
    )

    vendas_mes = Sale.objects.filter(
        business_id__in=ids, status=Sale.Status.DONE, occurred_at__gte=inicio_mes
    ).aggregate(n=Count("id"), total=Sum("total"))
    campanhas_mes = MarketingCampaign.objects.filter(business_id__in=ids, created_at__gte=inicio_mes)

    segmentos = [
        {"segment": item["segment"] or "Não informado", "count": item["n"]}
        for item in negocios.values("segment").annotate(n=Count("id")).order_by("-n", "segment")
    ]

    # Ultimos cadastros sem nome nem e-mail: so quando entrou, o segmento e
    # ate onde chegou.
    recentes = []
    for negocio in negocios.select_related("owner__profile").order_by("-owner__date_joined")[:8]:
        recentes.append({
            "joined_at": negocio.owner.date_joined.isoformat(),
            "segment": negocio.segment or "Não informado",
            "onboarding": negocio.owner.profile.onboarding_completed,
            "product": negocio.id in com_produto,
            "sale": negocio.id in com_venda,
            "ai": negocio.id in com_ia,
        })

    if settings.DEEPSEEK_API_KEY:
        ia = "DeepSeek"
    elif settings.ANTHROPIC_API_KEY:
        ia = "Anthropic"
    else:
        ia = ""
    integracoes = [
        {"key": "pix", "name": "PIX (Abacate Pay)", "active": bool(settings.ABACATE_PAY_API_KEY),
         "detail": "Conta única: liberado só na conta de demonstração"},
        {"key": "ai", "name": "Inteligência artificial", "active": bool(ia),
         "detail": ia or "Sem chave: respostas locais"},
        {"key": "images", "name": "Imagens de campanha",
         "active": bool(settings.CLOUDFLARE_ACCOUNT_ID and settings.CLOUDFLARE_API_TOKEN),
         "detail": "Cloudflare Workers AI"},
        {"key": "email", "name": "E-mail de recuperação",
         "active": bool(settings.RESEND_API_KEY or settings.EMAIL_HOST),
         "detail": "Resend" if settings.RESEND_API_KEY else ("SMTP" if settings.EMAIL_HOST else "Console (desenvolvimento)")},
        {"key": "google", "name": "Entrar com Google", "active": bool(settings.GOOGLE_CLIENT_ID),
         "detail": "Login social"},
    ]

    return Response({
        "generated_at": agora.isoformat(),
        "month": f"{hoje.year:04d}-{hoje.month:02d}",
        "accounts": {
            "total": total,
            "new_7d": clientes.filter(date_joined__gte=semana).count(),
            "new_30d": clientes.filter(date_joined__gte=agora - timedelta(days=30)).count(),
            "active_7d": len(ativos),
            "onboarding_done": concluiram,
        },
        "signups": cadastros,
        "funnel": funil,
        "usage_month": {
            "sales": vendas_mes["n"] or 0,
            "sales_total": _dinheiro(vendas_mes["total"]),
            "products": Product.objects.filter(business_id__in=ids).count(),
            "campaigns": campanhas_mes.count(),
            "campaign_images": CampaignImage.objects.filter(campaign__in=campanhas_mes).count(),
            "statement_lines": StatementImport.objects.filter(
                business_id__in=ids, created_at__gte=inicio_mes
            ).aggregate(n=Sum("imported_count"))["n"] or 0,
            "pix_paid": Payment.objects.filter(
                business_id__in=ids, status=Payment.Status.PAID, created_at__gte=inicio_mes
            ).count(),
        },
        "segments": segmentos,
        "recent": recentes,
        "integrations": integracoes,
        "demo_accounts": Business.objects.filter(document=DEMO_MARKER).count(),
    })
