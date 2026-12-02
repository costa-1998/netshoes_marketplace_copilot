"""Renderizadores de card: view model, Jinja2 e Playwright (design D4–D6)."""

from __future__ import annotations

import logging
import math
from pathlib import Path

from kam_agent.apresentacao import (
    ROTULO_ACAO,
    ROTULO_GARGALO,
    formatar_moeda,
    formatar_percentual,
    gmv_agregado,
    identidade_produto,
    nome_exibicao,
    participacao_top3,
    unidades_agregadas,
)
from kam_agent.domain.agrupamento import agrupar_recomendacoes, severidade_do_grupo
from kam_agent.domain.enums import Severidade
from kam_agent.ports.renderer_port import AcaoCard, CardViewModel, ItemAcaoCard

logger = logging.getLogger(__name__)

#: Diretório dos templates do card.
DIRETORIO_TEMPLATES = Path(__file__).resolve().parent.parent / "templates"
NOME_TEMPLATE = "recommendation_card.html"

#: Largura do layout, otimizada para leitura em tela móvel (design D6).
LARGURA_CARD_PX = 600
ESCALA_DISPOSITIVO = 2
#: Altura inicial do viewport; o card é recortado à altura real do conteúdo.
ALTURA_MINIMA_PX = 200

#: Altura real do conteúdo renderizado, para evitar faixa vazia no rodapé.
_ALTURA_CONTEUDO_JS = (
    "Math.max("
    "document.body.scrollHeight, document.body.offsetHeight, "
    "document.documentElement.scrollHeight, document.documentElement.offsetHeight"
    ")"
)

#: Cor por severidade — a mesma do card, para o badge e a borda lateral.
COR_POR_SEVERIDADE: dict[str, str] = {
    "critica": "#d92d20",
    "alta": "#dc6803",
    "media": "#b54708",
    "baixa": "#067647",
    "nao_avaliavel": "#98a2b3",
}

_ROTULO_GARGALO = ROTULO_GARGALO
_ROTULO_ACAO = ROTULO_ACAO
_moeda = formatar_moeda
_percentual = formatar_percentual


def montar_view_model(estado: dict) -> CardViewModel | None:
    """Achata o estado auditado em um view model de exibição (design D5).

    Não calcula negócio: apenas formata o que já veio consolidado. Devolve
    ``None`` quando não há recomendações.

    A partir da 015 o card é por **ação agrupada** (D3): três SKUs com o mesmo
    ajuste viram um bloco com os três produtos e o impacto somado, e cada
    produto é identificado por ``Nome (SKU)`` (D1).
    """
    recomendacoes = estado.get("recomendacoes") or ()
    if not recomendacoes:
        return None

    seller = estado.get("seller")
    consolidados = estado.get("consolidados") or ()

    nomes = {
        (c.sku_filho or c.sku_pai): c.nome_produto
        for c in consolidados
        if (c.sku_filho or c.sku_pai) and c.nome_produto
    }
    severidades = _severidades_por_sku(estado)

    cards = tuple(
        AcaoCard(
            severidade=_rotulo_severidade_do_grupo(acao, severidades),
            cor_severidade=_cor_severidade_do_grupo(acao, severidades),
            acao=_ROTULO_ACAO.get(acao.tipo.value, acao.tipo.value),
            gargalo=_ROTULO_GARGALO.get(acao.gargalo_principal.value, acao.gargalo_principal.value),
            itens=tuple(
                ItemAcaoCard(
                    produto=identidade_produto(nomes.get(item.identidade), item.identidade),
                    sku=item.identidade,
                    impacto_formatado=(_moeda(item.impacto) if item.impacto is not None else "—"),
                )
                for item in acao.itens
            ),
            impacto_combinado_formatado=(
                _moeda(acao.impacto_combinado) if acao.impacto_combinado is not None else None
            ),
        )
        for acao in agrupar_recomendacoes(recomendacoes)
    )

    return CardViewModel(
        # Nome fantasia quando houver (change 013): o card é a vitrine da loja,
        # e o nome que o seller reconhece é o da fachada.
        nome_seller=nome_exibicao(seller),
        reputacao=(
            f"{seller.nota_reputacao:.1f}"
            if seller is not None and getattr(seller, "nota_reputacao", None) is not None
            else None
        ),
        gmv_formatado=_moeda(gmv_agregado(consolidados)),
        # Indicadores transparentes ao seller (D5 da 014): conversão e
        # rentabilidade eram réguas internas da plataforma exibidas numa imagem
        # que o seller encaminha. Unidades e participação dizem o mesmo sobre a
        # loja dele sem expor a régua.
        unidades_formatadas=_unidades(unidades_agregadas(consolidados)),
        participacao_top3_formatada=_percentual(participacao_top3(consolidados, recomendacoes)),
        acoes=cards,
    )


def _unidades(valor: float | None) -> str:
    """Unidades vendidas no padrão pt-BR, sem casas decimais quando inteiro."""
    if valor is None:
        return "—"
    inteiro = int(round(valor))
    return f"{inteiro:,}".replace(",", ".")


def _severidades_por_sku(estado: dict) -> dict[str, Severidade]:
    """Identidade do SKU → severidade do diagnóstico correspondente."""
    return {
        (d.sku_filho or d.sku_pai): d.severidade
        for d in (estado.get("diagnosticos") or ())
        if d.sku_filho or d.sku_pai
    }


def _severidade_da_acao(acao, severidades: dict[str, Severidade]) -> str:
    """Severidade do grupo: a mais grave entre os itens (D3/015).

    Usar a do primeiro item faria a ação parecer mais leve do que o pior caso
    que ela contém.
    """
    return severidade_do_grupo(acao, severidades).value


def _rotulo_severidade_do_grupo(acao, severidades: dict[str, Severidade]) -> str:
    return _severidade_da_acao(acao, severidades).upper()


def _cor_severidade_do_grupo(acao, severidades: dict[str, Severidade]) -> str:
    padrao = COR_POR_SEVERIDADE["nao_avaliavel"]
    return COR_POR_SEVERIDADE.get(_severidade_da_acao(acao, severidades), padrao)


def _ambiente_jinja():
    from jinja2 import Environment, FileSystemLoader, select_autoescape

    return Environment(
        loader=FileSystemLoader(str(DIRETORIO_TEMPLATES)),
        autoescape=select_autoescape(["html"]),
    )


def renderizar_html(view_model: CardViewModel) -> str:
    """Renderiza o HTML do card via Jinja2 (sem navegador)."""
    template = _ambiente_jinja().get_template(NOME_TEMPLATE)
    return template.render(**view_model.model_dump())


class JinjaCardRenderer:
    """Renderer que devolve apenas o HTML — útil para teste e depuração."""

    def renderizar(self, view_model: CardViewModel) -> bytes | None:
        return renderizar_html(view_model).encode("utf-8")


class MockRenderer:
    """Renderer local: não gera imagem (design D6)."""

    def renderizar(self, view_model: CardViewModel) -> bytes | None:
        return None


class PlaywrightCardRenderer:
    """Renderer que gera PNG via Chromium headless (design D6)."""

    def renderizar(self, view_model: CardViewModel) -> bytes | None:
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:  # pragma: no cover - depende do ambiente
            logger.warning("Playwright indisponível; card não será gerado.")
            return None

        try:
            html = renderizar_html(view_model)
            with sync_playwright() as p:
                navegador = p.chromium.launch()
                pagina = navegador.new_page(
                    viewport={"width": LARGURA_CARD_PX, "height": ALTURA_MINIMA_PX},
                    device_scale_factor=ESCALA_DISPOSITIVO,
                )
                pagina.set_content(html, wait_until="load")
                # ``full_page=True`` nunca produz menos que o viewport, então um
                # viewport alto deixaria faixa vazia no rodapé. Ajustar à altura
                # real do conteúdo mantém o card colado no texto.
                altura = max(ALTURA_MINIMA_PX, math.ceil(pagina.evaluate(_ALTURA_CONTEUDO_JS)))
                pagina.set_viewport_size({"width": LARGURA_CARD_PX, "height": altura})
                imagem = pagina.screenshot(full_page=True, type="png")
                navegador.close()
                return imagem
        except Exception:  # noqa: BLE001 - falha de render não quebra a resposta
            logger.exception("Falha ao gerar o card PNG; a resposta textual segue.")
            return None


def chromium_disponivel() -> bool:
    """True quando o Chromium do Playwright pode ser lançado (para o health)."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return False
    try:
        with sync_playwright() as p:
            navegador = p.chromium.launch()
            navegador.close()
            return True
    except Exception:  # noqa: BLE001 - qualquer falha significa indisponível
        return False
