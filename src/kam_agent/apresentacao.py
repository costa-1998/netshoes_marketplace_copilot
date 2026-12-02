"""Formatação pt-BR e indicadores agregados da janela (design D5).

Módulo puro, sem dependência de framework: usado tanto pelo renderizador do
card quanto pelo contexto de redação do LLM. Nada aqui decide negócio — as
funções só somam campos já consolidados e formatam para exibição.

A partir da change 014, o que este módulo expõe é **transparente ao seller**:
receita, unidades, participação na receita e variação percentual. Métricas
internas da plataforma — margem, rentabilidade, conversão, comissão — não
nascem aqui e não devem nascer em outro lugar para virar texto.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable

#: Rótulo de exibição por gargalo (card e redação).
#:
#: Sem ``trava_1p`` (design D2 da 014): a presença de estoque próprio deixou de
#: ser gargalo, e o rótulo era o caminho pelo qual ela virava texto ao seller.
ROTULO_GARGALO: dict[str, str] = {
    "ruptura_curva_a": "Ruptura de estoque (Curva A)",
    "logistica_prazo_frete": "Prazo/frete abaixo do vencedor",
    "preco_acima_concorrente": "Preço acima do concorrente",
    "cancelamento_alto": "Cancelamentos acima do limite",
    "atrito_checkout": "Atrito no checkout",
    "nenhum": "Sem gargalo",
    "nao_avaliavel": "Não avaliável",
}

#: Rótulo de exibição por ação recomendada.
ROTULO_ACAO: dict[str, str] = {
    "reposicao_estoque": "Repor estoque",
    "reducao_preco": "Reduzir preço",
    "ajuste_frete_prazo": "Ajustar frete e prazo",
    "investigar_cancelamento": "Investigar cancelamentos",
    "ajuste_funil": "Ajustar funil de checkout",
    "nenhuma": "Nenhuma ação",
}


def formatar_moeda(valor: float | None) -> str:
    """Formata em reais no padrão pt-BR, preservando os centavos auditados."""
    if valor is None:
        return "R$ 0,00"
    inteiro = f"{valor:,.2f}"
    return "R$ " + inteiro.replace(",", "X").replace(".", ",").replace("X", ".")


def identidade_produto(nome: str | None, sku: str | None) -> str:
    """Identidade de produto no formato ``Nome (SKU)`` (design D1 da 015).

    É a forma que o seller reconhece no WhatsApp e a única em que a busca por
    nome e por código funciona ao mesmo tempo. Antes, três sítios escreviam o
    identificador de três maneiras — e o card e o texto divergiam.

    Sem nome, devolve ``(SKU)``: nunca o código nu, que era justamente o que o
    seller não reconhecia.
    """
    nome_limpo = (nome or "").strip()
    sku_limpo = (sku or "").strip()
    if nome_limpo and sku_limpo:
        return f"{nome_limpo} ({sku_limpo})"
    if nome_limpo:
        return nome_limpo
    if sku_limpo:
        return f"({sku_limpo})"
    return "seu produto"


def enfatizar(texto: str | None) -> str:
    """Marca o texto em negrito, quando há texto (design D2 da 015).

    O marcador é ``**...**``, o mesmo que o simulador renderiza. Texto vazio
    não vira ``****``, que apareceria como asteriscos soltos no balão.
    """
    limpo = (texto or "").strip()
    return f"**{limpo}**" if limpo else ""


def frase_ajuste_percentual(delta: float | None, *, autorizado: bool = True) -> str | None:
    """Frase do percentual exato de ajuste para igualar o vencedor (D4/015).

    ``delta`` é o mesmo ``delta_percentual`` que o diagnóstico expõe: nenhum
    cálculo novo, nenhuma régua nova. Três casos, e os três importam:

    - delta positivo e ajuste autorizado → "reduza o preço em **7,5%** para
      igualar a oferta vencedora";
    - delta zero → alinhamento, e não "reduza 0,0%", que soaria a erro;
    - delta ausente ou ajuste não autorizado → nenhuma frase de redução.

    A frase descreve o **tamanho** do ajuste; quem autoriza o corte continua
    sendo o guardrail.
    """
    if delta is None:
        return None
    pontos = delta * 100.0
    if abs(pontos) < 0.05:
        return "Seu preço já está alinhado com o vencedor."
    if pontos < 0:
        return None
    if not autorizado:
        return None
    ajuste = enfatizar(formatar_percentual_curto(delta))
    return f"Reduza o preço em {ajuste} para igualar a oferta vencedora."


def formatar_percentual_curto(valor: float | None) -> str:
    """Percentual com uma casa, para frases de ajuste (``7,5%``).

    O percentual de exibição do card usa duas casas; numa frase de ação, a
    segunda casa é ruído e alonga a mensagem de WhatsApp sem informar mais.
    """
    if valor is None:
        return "—"
    return f"{valor * 100:.1f}%".replace(".", ",")


def formatar_percentual(valor: float | None) -> str:
    """Formata uma fração (0.0293) como percentual pt-BR (``2,93%``)."""
    if valor is None:
        return "—"
    return f"{valor * 100:.2f}%".replace(".", ",")


def gmv_agregado(consolidados: Iterable) -> float | None:
    """Receita faturada somada na janela; ``None`` quando não há base."""
    valores = [c.receita_faturada or 0.0 for c in consolidados]
    return sum(valores) if valores else None


def unidades_agregadas(consolidados: Iterable) -> float | None:
    """Unidades vendidas somadas na janela; ``None`` quando não há base."""
    consolidados = tuple(consolidados)
    if not consolidados:
        return None
    valores = [c.unidades_vendidas for c in consolidados if c.unidades_vendidas is not None]
    return sum(valores) if valores else None


def participacao_na_receita(receita: float | None, receita_total: float | None) -> float | None:
    """Fração da receita da janela que o item representa (D4 da 014).

    ``0.145`` = 14,5% da receita do período. ``None`` quando qualquer um dos
    dois não é medição — divisão por zero ou percentual sobre campo não
    preenchido não entram no card nem na redação.
    """
    if receita is None or receita_total is None or receita <= 0 or receita_total <= 0:
        return None
    return receita / receita_total


def participacao_top3(consolidados: Iterable, top3: Iterable) -> float | None:
    """Participação das recomendações consolidadas na receita da janela.

    Explica ao seller por que aqueles três itens foram priorizados: eles
    respondem por tal fatia da receita do período.
    """
    consolidados = tuple(consolidados)
    receita_total = sum(c.receita_faturada or 0.0 for c in consolidados)
    if receita_total <= 0:
        return None

    por_sku = {c.sku_filho or c.sku_pai: c.receita_faturada or 0.0 for c in consolidados}
    receita_top3 = sum(
        por_sku.get(r.sku_filho or r.sku_pai, 0.0) for r in top3 if r.sku_filho or r.sku_pai
    )
    if receita_top3 <= 0:
        return None
    return receita_top3 / receita_total


def variacao_de_navegacao(registros: Iterable) -> float | None:
    """Variação percentual de sessões contra o período anterior (D4 da 014).

    O "período anterior" são as duas metades da própria janela lida: compara a
    soma de ``sessoes`` da metade recente com a da metade antiga. Nenhum número
    absoluto de navegação é exposto — só a variação.

    Devolve ``None`` quando a janela tem menos de dois dias distintos, quando
    a metade anterior não tem sessão medida ou quando não há sessão nenhuma.
    """
    registros = tuple(registros)
    datas = sorted({r.data for r in registros})
    if len(datas) < 2:
        return None

    corte = datas[len(datas) // 2]
    antigas = [r for r in registros if r.data < corte]
    recentes = [r for r in registros if r.data >= corte]

    def _sessoes(lista: Iterable) -> float:
        return sum(r.sessoes for r in lista if r.sessoes is not None)

    total_anterior = _sessoes(antigas)
    total_recente = _sessoes(recentes)
    if total_anterior <= 0:
        return None
    return (total_recente - total_anterior) / total_anterior


# --- Ficha técnica do SKU (change 010, D6) ---------------------------------


def diagnostico_comercial(sku) -> str:
    """Uma frase comercial direta sobre o SKU, com as lentes em silêncio.

    Recebe um ``SkuNoContexto`` por duck typing para o módulo seguir sem
    depender de ``ports``. A ordem é a das lentes: ruptura antes de impacto (o
    risco imediato vem primeiro).

    Não há mais ramo de estoque próprio (D2 da 014): a trava é interna, e o
    texto ao seller fala de disponibilidade e prazo — sem nomear a razão.
    """
    estoque = getattr(sku, "estoque", None)
    if estoque is not None and estoque <= 5:
        gmv = getattr(sku, "gmv_formatado", None)
        receita = f" para um item de {gmv} de receita" if gmv else ""
        return (
            f"Atenção imediata: restam apenas {int(estoque)} unidades{receita}. "
            "Reponha agora para não perder vendas por ruptura."
        )
    impacto = getattr(sku, "impacto_formatado", None)
    if impacto:
        return (
            f"Corrija o gargalo e recupere até {impacto}/mês: cada dia parado é "
            "receita que não entra."
        )
    return "Produto sem gargalo crítico no período. Mantenha o estoque e o preço atuais."


def ficha_tecnica(sku) -> str:
    """Card textual estruturado do SKU, no formato que o WhatsApp lê bem.

    Campo ausente é omitido, nunca estimado (spec da 010). Usado pelo fallback
    do grafo e pelo mock, para os dois não divergirem.

    Sem rentabilidade e sem status de estoque próprio (D3 da 014): são métricas
    internas da plataforma, e a ficha é material que o seller encaminha.

    O título identifica o produto por nome e SKU (D1 da 015), e não só pelo
    código — a ficha é o material que o seller reencaminha para o time dele.
    """
    identidade = identidade_produto(getattr(sku, "nome", None), sku.sku)
    linhas = [f"Ficha técnica — {identidade}", f"SKU: {sku.sku}"]
    if getattr(sku, "categoria_curva", None):
        linhas.append(f"Curva: {sku.categoria_curva}")
    if getattr(sku, "preco_formatado", None):
        linhas.append(f"Preço atual: {sku.preco_formatado}")
    if getattr(sku, "gmv_formatado", None):
        linhas.append(f"Receita no período: {sku.gmv_formatado}")
    if getattr(sku, "unidades", None) is not None:
        linhas.append(f"Unidades vendidas: {int(sku.unidades)}")
    if getattr(sku, "estoque", None) is not None:
        linhas.append(f"Estoque atual: {int(sku.estoque)} un.")
    if getattr(sku, "participacao_receita_formatada", None):
        linhas.append(f"Participação na receita: {sku.participacao_receita_formatada}")
    if getattr(sku, "gargalo_principal", None):
        linhas.append(f"Gargalo: {sku.gargalo_principal}")
    if getattr(sku, "impacto_formatado", None):
        linhas.append(f"Impacto estimado: {sku.impacto_formatado}/mês")
    linhas.append("")
    linhas.append(diagnostico_comercial(sku))
    return "\n".join(linhas)


FICHA_INDISPONIVEL = (
    "Não encontrei esse produto no seu catálogo. Me passe o código do SKU que você quer analisar."
)


# --- Ação agrupada (change 015, design D3) ---------------------------------


def frase_acao_agrupada(
    acao,
    nomes: dict[str, str] | None = None,
) -> str:
    """Uma linha de ação agrupada, com produtos, impactos e total (D3/015).

    ``nomes`` mapeia identidade do SKU → nome do produto. Sem o nome, o item
    aparece como ``(SKU)`` — a mesma regra de :func:`identidade_produto`, para
    texto e card não divergirem.

    O impacto combinado só entra quando todos os itens foram medidos: somar o
    não medido como zero apresentaria um total que o dado não sustenta.
    """
    nomes = nomes or {}
    rotulo = ROTULO_ACAO.get(
        getattr(acao.tipo, "value", str(acao.tipo)),
        getattr(acao.tipo, "value", str(acao.tipo)),
    )
    gargalo = ROTULO_GARGALO.get(
        getattr(acao.gargalo_principal, "value", ""), "gargalo identificado"
    )

    produtos = " e ".join(
        enfatizar(identidade_produto(nomes.get(item.identidade), item.identidade))
        for item in acao.itens
    )
    individuos = "; ".join(
        f"{identidade_produto(nomes.get(item.identidade), item.identidade)}: "
        f"{enfatizar(formatar_moeda(item.impacto))}/mês"
        if item.impacto is not None
        else f"{identidade_produto(nomes.get(item.identidade), item.identidade)}: "
        "impacto não estimado"
        for item in acao.itens
    )

    linha = f"{rotulo} — {produtos} ({gargalo})."
    if acao.quantidade > 1:
        linha += f" Impacto individual: {individuos}."
    if acao.impacto_combinado is not None:
        prefixo = "Juntos" if acao.quantidade > 1 else "Impacto estimado"
        linha += f" {prefixo}: {enfatizar(formatar_moeda(acao.impacto_combinado))}/mês."
    return linha


#: Nome neutro quando a origem não traz nome fantasia nem nome do seller.
NOME_NEUTRO = "sua loja"

#: Quantidade de dígitos a partir da qual o texto é documento fiscal. CPF tem
#: 11 e CNPJ 14; o corte em 8 deixa margem para documento truncado.
#:
#: A contagem é feita sobre a **projeção só de dígitos**, e não sobre o texto
#: original: 379 dos 794 nomes com documento no cadastro real vêm mascarados
#: (``65.188.028 Diogo Coelho da Cruz``), e um padrão de sequência contígua
#: deixaria todos passarem. Nome de marca legítimo não chega a 8 dígitos.
_MINIMO_DIGITOS_DOCUMENTO = 8

#: Marcadores de razão social e de denominação de atividade. Nome fantasia com
#: um deles é cadastro empresarial, não a marca que o seller reconhece.
#: Correspondência por palavra inteira, sem acento, para "ME" não casar
#: "MELISSA" nem "COMERCIO" deixar de casar "COMÉRCIO".
_MARCADORES_RAZAO_SOCIAL: frozenset[str] = frozenset(
    {
        "ltda",
        "eireli",
        "me",
        "epp",
        "sa",
        "limitada",
        "comercio",
        "comercial",
        "industria",
        "distribuidora",
        "importadora",
        "exportadora",
    }
)

#: Palavras que permanecem em caixa alta ao formatar o nome de marca: são
#: siglas, não palavras. Abaixo de 3 letras o Title Case destruiria a marca.
_TAMANHO_MAXIMO_SIGLA = 2

#: Conectivos portugueses de duas letras. Sem esta lista, "JESSICA DE ALMEIDA
#: MORAIS" viraria "Jessica DE Almeida Morais" — a sigla preservada aqui seria
#: uma preposição, não uma marca.
_CONECTIVOS: frozenset[str] = frozenset(
    {"de", "da", "do", "das", "dos", "e", "a", "o", "as", "os", "em", "no", "na"}
)


def contem_documento_fiscal(texto: str | None) -> bool:
    """True quando o texto carrega documento fiscal, mascarado ou não.

    Conta dígitos em vez de procurar sequência contígua: ``65.188.028`` tem
    dois pontos no meio e ainda é CPF.
    """
    return sum(c.isdigit() for c in (texto or "")) >= _MINIMO_DIGITOS_DOCUMENTO


def _marcadores(texto: str) -> set[str]:
    """Palavras do texto normalizadas sem acento e em minúsculas."""
    decomposto = unicodedata.normalize("NFD", texto or "")
    sem_acento = "".join(c for c in decomposto if unicodedata.category(c) != "Mn")
    return {palavra.lower() for palavra in re.findall(r"[A-Za-zÀ-ÿ]+", sem_acento)}


def nome_de_marca(valor: str | None) -> str | None:
    """Devolve o valor se ele for nome de marca; ``None`` caso contrário.

    Um nome fantasia do cadastro real é razão social em 60% dos casos e traz
    CPF em 10% — exibir o valor cru faz a Nath cumprimentar o seller com
    "Oi, SHOPTENNIS COMERCIO DE ARTIGOS ESPORTIVOS LTDA!" ou com o CPF dele.
    """
    limpo = (valor or "").strip()
    if not limpo:
        return None
    if contem_documento_fiscal(limpo):
        return None
    if _marcadores(limpo) & _MARCADORES_RAZAO_SOCIAL:
        return None
    # "S/A" e "S.A." não sobrevivem como palavra: o extrator separa em "s" e
    # "a", e "a" é artigo. O padrão cobre a grafia pontuada diretamente.
    if re.search(r"\bs\s*[/.]\s*a\b", limpo, re.IGNORECASE):
        return None
    return limpo


def formatar_caixa_amigavel(texto: str | None) -> str:
    """Title Case preservando siglas curtas e tokens com dígito.

    ``ATIVA ESPORTES`` vira ``Ativa Esportes``; ``JK SHOES IMPORTADOS`` mantém
    ``JK``; ``10K SPORTS`` mantém ``10K``. Nome já em caixa mista é devolvido
    como está — o cadastro tem marcas grafadas assim de propósito.
    """
    limpo = (texto or "").strip()
    if not limpo:
        return limpo
    if not limpo.isupper():
        return limpo

    palavras: list[str] = []
    for indice, palavra in enumerate(limpo.split()):
        nucleo = palavra.lower()
        # "J A CAMISARIA": o "A" é inicial, não preposição. Só rebaixa o
        # conectivo quando ele não está cercado de iniciais.
        inicial_anterior = indice > 0 and len(limpo.split()[indice - 1]) <= _TAMANHO_MAXIMO_SIGLA
        if indice > 0 and nucleo in _CONECTIVOS and not inicial_anterior:
            palavras.append(nucleo)
        elif len(palavra) <= _TAMANHO_MAXIMO_SIGLA or any(c.isdigit() for c in palavra):
            palavras.append(palavra)
        else:
            palavras.append(palavra[:1] + palavra[1:].lower())
    return " ".join(palavras)


def nome_exibicao(seller) -> str:
    """Nome da loja para exibição: marca do fantasia, depois marca do seller.

    Prefere o nome fantasia quando ele é nome de marca, e recai no nome do
    seller caso contrário (change 017, design D3). O guardrail de documento
    vale para o **resultado**, não só para o fantasia: existe seller cujo
    ``nome_seller`` é ``53444522 GABRIEL ORTIZ TOLLER``.

    O ``id_seller`` é identificador de leitura, não nome de loja: exibi-lo
    ("Olá, 10026!") soaria a vazamento de sistema, e o seller não se reconhece.
    """
    if seller is None:
        return NOME_NEUTRO

    fantasia = nome_de_marca(getattr(seller, "nome_fantasia", None))
    if fantasia:
        return formatar_caixa_amigavel(fantasia)

    nome = nome_de_marca(getattr(seller, "nome_seller", None))
    if nome:
        return formatar_caixa_amigavel(nome)

    return NOME_NEUTRO
