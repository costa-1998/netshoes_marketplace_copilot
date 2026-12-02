"""Apresentação da Nath, ocasião comercial e produtos sazonais na abertura (015).

O que estes testes travam:

- a Nath se apresenta pelo nome e cargo na **primeira** linha, tanto na
  redação quanto no fallback determinístico — a apresentação é código, não
  pedido ao modelo;
- o limite de brevidade vale sobre o **corpo**: a apresentação não pode ser a
  razão de um gargalo ser cortado;
- a ocasião comercial e o produto sazonal entram como gancho, e só quando o
  dado sustenta (nunca "Black Friday" sem produto que se beneficie dela).
"""

from __future__ import annotations

from datetime import date

from kam_agent.agents.contexto import GargaloNoContexto
from kam_agent.agents.proativo import (
    GANCHO_FINAL,
    LIMITE_CARACTERES_PROATIVO,
    LIMITE_TOTAL_PROATIVO,
    apresentacao_nath,
    montar_plano,
    texto_proativo,
    texto_proativo_deterministico,
)
from kam_agent.domain.aggregation import consolidar_janela
from kam_agent.domain.calendario_comercial import OcasaoComercial
from kam_agent.domain.diagnostic_engine import diagnosticar_catalogo
from kam_agent.domain.enums import TipoRecomendacao
from kam_agent.domain.guardrails import consolidar_top3
from kam_agent.domain.models import PerformanceSKU, Recomendacao, SellerMaster

REFERENCIA = date(2026, 11, 27)


def _gargalo(ordem: int = 1, produto: str | None = "Caneca Térmica Inox", sku: str = "F1"):
    return GargaloNoContexto(
        ordem=ordem,
        gargalo="ruptura_curva_a",
        produto=produto,
        sku=sku,
        impacto_estimado=1200.0,
        impacto_formatado="R$ 1.200,00",
    )


def _registro(**extra: object) -> PerformanceSKU:
    dados: dict[str, object] = {
        "data": REFERENCIA,
        "id_seller": "10026",
        "sku_pai": "0914-060",
        "sku_filho": "0914-060-UN",
        "nome_produto": "Camiseta Esportiva Masculina - G",
        "categoria_do_produto": "Roupas",
        "categoria_curva": "A",
        "cobertura": 0.5,
        "tem_1p": False,
        "estoque": 1.0,
        "preco_por": 89.9,
        "receita_faturada": 1200.0,
        "unidades_vendidas": 12.0,
        "margem": 400.0,
        "cliques": 300.0,
        "compras_faturadas": 12.0,
        "cancelamentos": 0.0,
    }
    dados.update(extra)
    return PerformanceSKU(**dados)


def _plano(ocasiao: str | None = None, registros=None) -> dict:
    registros = registros or (_registro(),)
    consolidados = consolidar_janela(registros, janela_dias=14)
    diagnosticos = diagnosticar_catalogo(consolidados)
    recomendacoes = [
        Recomendacao(
            tipo=d.acao_recomendada,
            impacto_financeiro_estimado=d.impacto_mensal_estimado,
            justificativa=d.motivo,
            sku_pai=d.sku_pai,
            sku_filho=d.sku_filho,
            gargalo=d.gargalo,
            guardrails=d.guardrails,
        )
        for d in diagnosticos
        if d.avaliado and d.acao_recomendada is not TipoRecomendacao.NENHUMA
    ]
    seller = SellerMaster(
        id_seller="10026", nome_seller="Futebol Shop Oficial", nome_fantasia="Futebol Shop"
    )
    return montar_plano(
        seller,
        consolidados,
        diagnosticos,
        consolidar_top3(recomendacoes),
        REFERENCIA,
        ocasiao=ocasiao,
    )


# --- Apresentação ----------------------------------------------------------


def test_apresentacao_tem_nome_e_cargo() -> None:
    texto = apresentacao_nath("Futebol Shop")
    assert "**Nath**" in texto
    assert "**Gerente de Contas**" in texto
    assert "**Netshoes**" in texto
    assert texto.startswith("Oi, Futebol Shop!")


def test_apresentacao_sem_nome_nao_inventa_loja() -> None:
    assert apresentacao_nath(None) == (
        "Oi, sua loja! Aqui é a **Nath**, sua **Gerente de Contas** na **Netshoes**."
    )


def test_texto_abre_com_a_apresentacao() -> None:
    texto = texto_proativo("Futebol Shop", [_gargalo()])
    assert texto.startswith(apresentacao_nath("Futebol Shop"))
    assert texto.splitlines()[0] == apresentacao_nath("Futebol Shop")


def test_texto_termina_no_gancho() -> None:
    assert texto_proativo("Futebol Shop", [_gargalo()]).rstrip().endswith(GANCHO_FINAL)


def test_texto_sem_gargalos_tambem_se_apresenta() -> None:
    """Loja saudável não é desculpa para a Nath não se apresentar."""
    texto = texto_proativo("Futebol Shop", [])
    assert texto.startswith(apresentacao_nath("Futebol Shop"))


def test_apresentacao_nao_consome_o_limite_do_corpo() -> None:
    texto = texto_proativo("Futebol Shop", [_gargalo()])
    preambulo, _, corpo = texto.partition("\n\n")
    assert preambulo == apresentacao_nath("Futebol Shop")
    assert len(corpo) <= LIMITE_CARACTERES_PROATIVO
    assert len(texto) <= LIMITE_TOTAL_PROATIVO


def test_muitos_gargalos_ainda_cabem_no_limite() -> None:
    gargalos = [_gargalo(i, f"Produto {i}", f"S{i}") for i in range(1, 6)]
    texto = texto_proativo("Futebol Shop", gargalos)
    _, _, corpo = texto.partition("\n\n")
    assert len(corpo) <= LIMITE_CARACTERES_PROATIVO
    assert GANCHO_FINAL in texto


def test_fallback_do_plano_se_apresenta() -> None:
    """Quando a redação do modelo reprova, a primeira impressão não pode sumir."""
    fallback = texto_proativo_deterministico(_plano())
    assert "**Nath**" in fallback
    assert "**Gerente de Contas**" in fallback
    assert GANCHO_FINAL in fallback


def test_gargalo_da_abertura_usa_nome_e_sku() -> None:
    texto = texto_proativo("Futebol Shop", [_gargalo()])
    assert "Caneca Térmica Inox (F1)" in texto


# --- Ocasião comercial e sazonais ------------------------------------------


def test_plano_registra_a_ocasiao() -> None:
    plano = _plano(ocasiao=OcasaoComercial.BLACK_FRIDAY.value)
    assert plano["ocasiao"] == "black_friday"


def test_plano_sem_ocasiao_registra_ausencia() -> None:
    assert _plano()["ocasiao"] is None


def test_ocasiao_com_produto_aderente_entra_na_abertura() -> None:
    texto = texto_proativo(
        "Futebol Shop",
        [_gargalo()],
        ocasiao=OcasaoComercial.DIA_DAS_MAES.value,
        sazonais=["Camiseta Esportiva Masculina - G (0914-060-UN)"],
    )
    assert "Dia das Mães" in texto
    assert "**Camiseta Esportiva Masculina - G (0914-060-UN)**" in texto


def test_ocasiao_sem_produto_aderente_nao_anuncia_a_data() -> None:
    """Anunciar Black Friday sem produto que se beneficie seria gancho vazio."""
    texto = texto_proativo("Futebol Shop", [_gargalo()], ocasiao="black_friday", sazonais=[])
    assert "Black Friday" not in texto


def test_ocasiao_invalida_nao_quebra_o_texto() -> None:
    texto = texto_proativo("Futebol Shop", [_gargalo()], ocasiao="carnaval", sazonais=["X (F1)"])
    assert "Carnaval" not in texto
    assert GANCHO_FINAL in texto


def test_produto_sazonal_aderente_e_destacado_no_plano() -> None:
    aderente = _registro(
        sku_pai="1000-001",
        sku_filho="1000-001-UN",
        nome_produto="Blusa Floral Feminina - M",
        categoria_do_produto="Roupas",
    )
    plano = _plano(ocasiao=OcasaoComercial.DIA_DAS_MAES.value, registros=(aderente,))
    sazonais = plano["produtos_sazonais"]
    assert sazonais, "o nome e a categoria casam com os termos do Dia das Mães"
    assert "floral" in sazonais[0]["termos"]
    assert sazonais[0]["produto"] == "Blusa Floral Feminina - M (1000-001-UN)"


def test_produto_sem_aderencia_nao_e_destacado() -> None:
    """Sem termo em comum, o plano não inventa aderência para preencher a lista."""
    plano = _plano(ocasiao=OcasaoComercial.DIA_DAS_MAES.value)
    assert plano["produtos_sazonais"] == []


def test_plano_com_ocasiao_sem_aderencia_nao_destaca_produto() -> None:
    plano = _plano(ocasiao=OcasaoComercial.ROTINA_SEMANAL.value)
    assert plano["produtos_sazonais"] == []


# --- Agrupamento na abertura (D3/015) --------------------------------------


def _gargalo_acao(ordem: int, acao: str, produto: str, sku: str, impacto: float | None):
    formatado = None
    if impacto is not None:
        formatado = f"R$ {impacto:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return GargaloNoContexto(
        ordem=ordem,
        gargalo="logistica_prazo_frete",
        produto=produto,
        sku=sku,
        acao=acao,
        impacto_estimado=impacto,
        impacto_formatado=formatado,
    )


def test_abertura_agrupa_gargalos_com_a_mesma_acao() -> None:
    texto = texto_proativo(
        "Futebol Shop",
        [
            _gargalo_acao(1, "ajuste_frete_prazo", "Conjunto Santos", "S1", 1000.0),
            _gargalo_acao(2, "ajuste_frete_prazo", "Conjunto Flamengo", "S2", 500.0),
        ],
    )
    corpo = texto.split("\n\n", 1)[1]
    assert corpo.count("1. ") == 1
    assert "Conjunto Santos (S1)" in corpo
    assert "Conjunto Flamengo (S2)" in corpo
    assert "**R$ 1.500,00**" in corpo


def test_abertura_nao_soma_impacto_nao_medido() -> None:
    texto = texto_proativo(
        "Futebol Shop",
        [
            _gargalo_acao(1, "ajuste_frete_prazo", "Conjunto Santos", "S1", 1000.0),
            _gargalo_acao(2, "ajuste_frete_prazo", "Conjunto Flamengo", "S2", None),
        ],
    )
    corpo = texto.split("\n\n", 1)[1]
    # Sem total somado: os individuos aparecem, e o não medido não vira zero.
    assert "R$ 1.000,00" in corpo
    assert "1.500" not in corpo


def test_abertura_acoes_distintas_ficam_separadas() -> None:
    texto = texto_proativo(
        "Futebol Shop",
        [
            _gargalo_acao(1, "ajuste_frete_prazo", "Conjunto Santos", "S1", 1000.0),
            _gargalo_acao(2, "reposicao_estoque", "Caneca", "S2", 500.0),
        ],
    )
    corpo = texto.split("\n\n", 1)[1]
    assert "1. " in corpo and "2. " in corpo
