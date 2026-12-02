"""Mockup de smartphone no simulador (change 016, design D1–D7).

O simulador deixou de ser uma caixa de página web: a conversa agora mora dentro
de uma moldura de aparelho, com status bar, cabeçalho do WhatsApp Business e
compositor na tela — e os controles de demonstração saíram para um painel ao
lado. O que estes testes travam é a **estrutura** dessa separação, porque é ela
que se perde silenciosamente quando alguém mexe no layout.
"""

from __future__ import annotations

import re
from datetime import date

import pytest
from fastapi.testclient import TestClient

from kam_agent.adapters.memory_session_store import MemorySessionStore
from kam_agent.api.app import create_app
from kam_agent.api.dependencies import obter_porta_dados, obter_porta_sessao, obter_settings
from kam_agent.config import Settings
from kam_agent.ports.seller_data import DadosSeller

#: Atalhos da página (change 017, design D4): sellers com volume na
#: ``seller_sku_sales_V1``. Os nomes são os de exibição — nome de marca, já
#: formatado, nunca razão social nem documento.
PRESETS = ("10024", "7863", "1202", "14272", "17036")

#: Nomes de loja que a página conhece pelos presets (design D3).
NOMES_PRESET = (
    "Mary Jane",
    "Ativa Esportes",
    "First Down",
    "Supergui Esportes",
    "Sportlins",
)

OCASIOES = (
    "rotina_semanal",
    "data_dupla",
    "dia_das_maes",
    "dia_dos_pais",
    "black_friday",
    "natal",
    "dia_do_consumidor",
)


class _PortaFalsa:
    def ler_performance(self, id_seller: str, data_inicio: date, data_fim: date):
        return DadosSeller(seller=None, registros=())

    def ler_seller(self, id_seller: str):
        return None


@pytest.fixture()
def html() -> str:
    app = create_app(Settings(dw_backend="mock"))
    app.dependency_overrides[obter_porta_dados] = _PortaFalsa
    app.dependency_overrides[obter_porta_sessao] = lambda: MemorySessionStore(ttl_segundos=600)
    app.dependency_overrides[obter_settings] = lambda: Settings(dw_backend="mock")
    return TestClient(app).get("/simulador").text


def _entre(html: str, inicio: str, fim: str) -> str:
    """Trecho entre dois marcadores — para afirmar onde um elemento mora."""
    i = html.index(inicio)
    j = html.index(fim, i)
    return html[i:j]


# --- Chassi do aparelho (D1) ----------------------------------------------


def test_aparelho_tem_chassi_com_proporcao_fixa(html: str) -> None:
    assert 'class="aparelho"' in html
    assert "aspect-ratio" in html
    # A tela é o container do conteúdo, com cantos próprios e overflow.
    assert 'class="tela"' in html
    assert ".tela" in html and "overflow: hidden" in html


def test_aparelho_tem_botoes_fisicos_e_barra_de_gesto(html: str) -> None:
    assert "botao-lateral" in html
    assert "power" in html and "silencioso" in html
    assert 'class="gesto"' in html


def test_aparelho_tem_camera_frontal(html: str) -> None:
    assert 'class="ilha"' in html


def test_chassi_nao_usa_imagem_externa(html: str) -> None:
    """A moldura é CSS: sem imagem, sem CDN (design D1)."""
    assert not re.search(r'(?:src|href)\s*=\s*["\']https?://', html, re.IGNORECASE)
    # Nenhuma imagem dentro do aparelho: o chassi é CSS, e a única <img> da
    # página é a do lightbox.
    aparelho = _entre(html, 'class="aparelho"', 'id="lightbox"')
    assert "<img" not in aparelho
    assert html.count("<img") == 1


# --- Barra de status (D2) --------------------------------------------------


def test_barra_de_status_tem_horario_e_icones(html: str) -> None:
    assert 'id="status-hora"' in html
    assert 'class="status-bar"' in html
    # Sinal, rede sem fio e bateria, todos em SVG inline.
    secao = _entre(html, 'class="status-bar"', "</div>")
    assert secao.count("<svg") >= 3


def test_horario_e_atualizado_pelo_relogio_do_dispositivo(html: str) -> None:
    assert "atualizarHora" in html
    assert "new Date()" in html
    assert "setInterval(atualizarHora" in html


# --- Cabeçalho com a Nath (D3) --------------------------------------------


def test_cabecalho_identifica_a_nath_e_o_cargo(html: str) -> None:
    topo = _entre(html, '<header class="topo"', "</header>")
    assert "Nath · Netshoes" in topo
    assert 'class="avatar"' in topo
    assert 'class="selo"' in topo
    # Chamada e menu: dois ícones decorativos.
    assert topo.count("<svg") >= 3


def test_cabecalho_tem_o_subtitulo_do_seller(html: str) -> None:
    assert 'id="topo-seller"' in html


def test_presets_carregam_o_nome_da_loja(html: str) -> None:
    """O nome no aparelho vem do preset — sem chamada nova e sem inventar."""
    for seller, nome in zip(PRESETS, NOMES_PRESET, strict=True):
        assert f'data-seller="{seller}" data-nome="{nome}"' in html


def test_seller_livre_nao_inventa_nome_de_loja(html: str) -> None:
    assert "definirSeller(valor, null)" in html
    assert '"Atendendo: seller "' in html


def test_nome_do_produto_continua_na_pagina(html: str) -> None:
    """Contrato existente: o nome do produto não sai com o redesenho."""
    assert "KAM Virtual Netshoes" in html


# --- Controles fora da tela do aparelho (D4) ------------------------------


def test_painel_de_controles_existe(html: str) -> None:
    assert 'id="painel"' in html
    assert 'class="painel"' in html


def test_controles_moram_no_painel_e_nao_na_tela(html: str) -> None:
    """A tela do aparelho contém conversa e compositor — e só."""
    painel = _entre(html, 'id="painel"', 'class="aparelho"')
    tela = _entre(html, 'class="tela"', 'id="lightbox"')

    for controle in (
        'id="presets"',
        'id="seller-livre"',
        'id="ocasiao"',
        'id="contato-proativo"',
        'id="nova-conversa"',
        'id="sugestoes"',
        'id="sessao-id"',
    ):
        assert controle in painel, f"{controle} deveria estar no painel"
        assert controle not in tela, f"{controle} não deveria estar na tela do aparelho"

    for interno in ('id="conversa"', 'id="compositor"', 'id="mensagem"'):
        assert interno in tela, f"{interno} deveria estar na tela do aparelho"
        assert interno not in painel, f"{interno} não deveria estar no painel"


def test_painel_pode_ser_recolhido(html: str) -> None:
    assert 'id="alternar-painel"' in html
    assert 'aria-expanded="true"' in html
    assert 'aria-controls="painel"' in html
    assert "recolhido" in html


def test_contato_proativo_e_a_acao_principal(html: str) -> None:
    """O botão da demo tem peso de primário, não de link de borda."""
    assert "Simular contato proativo" in html
    assert "#contato-proativo" in html
    assert "#contato-proativo:hover" in html


def test_sugestoes_do_painel_incluem_focar_no_primeiro_ponto(html: str) -> None:
    assert "Focar no primeiro ponto" in html
    assert html.count("data-sugestao=") >= 4


# --- Ocasião comercial no disparo (contrato da 015 preservado) ------------


def test_seletor_de_ocasiao_tem_as_sete_opcoes_e_o_automatico(html: str) -> None:
    select = _entre(html, 'id="ocasiao"', "</select>")
    for ocasiao in OCASIOES:
        assert f'value="{ocasiao}"' in select, f"ocasião {ocasiao} ausente"
    # O automático é o estado inicial.
    assert select.index('value=""') < select.index('value="rotina_semanal"')
    assert "automático" in select


def test_ocasiao_escolhida_vai_no_corpo_do_outreach(html: str) -> None:
    assert "JSON.stringify({ ocasiao: ocasiao })" in html
    assert 'fetch("/outreach"' in html


def test_nova_conversa_volta_a_ocasiao_para_automatico(html: str) -> None:
    reinicio = _entre(html, "function reiniciarConversa", "async function enviar")
    assert 'campoOcasiao.value = ""' in reinicio


def test_ocasiao_e_lida_antes_de_reiniciar_a_conversa(html: str) -> None:
    """`reiniciarConversa` zera a ocasião — ler depois descarta a escolha.

    Era o defeito real: o seletor podia estar em "Black Friday" e o disparo
    saía sempre sem ocasião, porque o valor era lido depois do reset.
    """
    disparo = _entre(
        html,
        "async function dispararContatoProativo",
        'document.getElementById("nova-conversa")',
    )
    assert disparo.index("var ocasiao = campoOcasiao.value") < disparo.index("reiniciarConversa()")


# --- Conversa dentro da tela (D5) -----------------------------------------


def test_indicador_de_digitacao_nomeia_a_nath(html: str) -> None:
    assert "Nath está digitando..." in html
    assert 'linha.id = "digitando"' in html


def test_card_ocupa_a_largura_do_balao(html: str) -> None:
    """Dentro de ~300px de tela, `max-width: 320px` desperdiçaria espaço."""
    assert "max-width: 100%" in _entre(html, ".card-img", "}")


def test_card_abre_no_lightbox(html: str) -> None:
    assert "abrirLightbox(img.src)" in html
    assert 'id="lightbox"' in html


def test_negrito_continua_renderizado(html: str) -> None:
    """Contrato da 015: `**x**` vira <strong>, asterisco isolado é texto."""
    assert r'replace(/\*\*([^*\n]+)\*\*/g, "<strong>$1</strong>")' in html


# --- Responsividade (D7) ---------------------------------------------------


def test_layout_tem_os_dois_pontos_de_quebra(html: str) -> None:
    assert "@media (max-width: 980px)" in html
    assert "@media (max-width: 620px)" in html


def test_tela_larga_poe_painel_e_aparelho_lado_a_lado(html: str) -> None:
    palco = _entre(html, ".palco {", "}")
    assert "display: flex" in palco
    assert "flex-direction: row" not in palco  # padrão é linha


def test_tela_estreita_empilha_com_o_painel_acima(html: str) -> None:
    media = _entre(html, "@media (max-width: 980px)", "@media (max-width: 620px)")
    assert "flex-direction: column" in media
    # O painel vem antes no DOM, então empilhar o coloca acima do aparelho.
    assert html.index('id="painel"') < html.index('class="aparelho"')


def test_aparelho_nao_estoura_a_largura_no_estreito(html: str) -> None:
    media = _entre(html, "@media (max-width: 980px)", "@media (max-width: 620px)")
    assert "width: min(400px, 100%)" in media


# --- Defeitos de interação encontrados na inspeção visual ------------------


def test_placeholder_e_buscado_a_cada_uso(html: str) -> None:
    """`reiniciarConversa` recria o parágrafo; a referência antiga fica órfã.

    Era o defeito real: o "Nova conversa..." continuava preso no alto da
    conversa depois do disparo, porque `esconderVazio` usava a referência
    guardada no carregamento da página.
    """
    funcao = _entre(html, "function esconderVazio", "function criarBalao")
    assert 'getElementById("conversa-vazia")' in funcao


def test_scroll_reancora_quando_o_card_carrega(html: str) -> None:
    """A imagem chega depois do scroll inicial: sem reancorar, o card corta."""
    trecho = _entre(html, 'img.className = "card-img"', "if (corpo.especialista)")
    assert 'addEventListener("load", rolarParaFim)' in trecho


# --- Presets com dado real (change 017, design D4) ------------------------


def test_presets_apontam_para_sellers_com_volume_na_v1() -> None:
    """11562 e 14861 saíram: não têm nenhuma linha na ``seller_sku_sales_V1``.

    Um atalho que abre conversa sem dado faz a demo parecer quebrada — e a
    causa (seller ausente da origem) não aparece na tela.
    """
    assert PRESETS == ("10024", "7863", "1202", "14272", "17036")
    assert "11562" not in PRESETS
    assert "14861" not in PRESETS


def test_nomes_dos_presets_nao_trazem_razao_social_nem_documento(html: str) -> None:
    from kam_agent.apresentacao import contem_documento_fiscal

    for nome in NOMES_PRESET:
        assert not contem_documento_fiscal(nome), nome
        assert "LTDA" not in nome.upper(), nome
        assert "EIRELI" not in nome.upper(), nome


def test_preset_exibe_o_identificador_e_o_nome_de_marca(html: str) -> None:
    for seller, nome in zip(PRESETS, NOMES_PRESET, strict=True):
        assert f"{seller} · {nome}" in html, (seller, nome)
