"""Correções do lote 1 (revisão T-002): cada teste reproduziu um erro real."""
from datetime import date
from pathlib import Path

import pytest

from otto_ia.entidades import Lexico, extrair_entidades, interpretar_periodo
from otto_ia.preprocessamento import preprocessar

DADOS = Path(__file__).resolve().parents[1] / "dados"
LEX = Lexico.carregar(DADOS)


def ent(texto, hoje):
    return extrair_entidades(preprocessar(texto), hoje, LEX)


@pytest.mark.parametrize("texto,esperado", [
    ("gastei 32,50.", 3250),
    ("paguei 1.234,56.", 123456),
    ("gastei 32,50!", 3250),
    ("gastei -50.", -5000),  # negativo continua negativo; o armazém rejeita (faixa 0..1.000.000)
])
def test_numero_com_pontuacao_no_fim(texto, esperado, hoje):
    assert ent(texto, hoje).valor_centavos == esperado


@pytest.mark.parametrize("texto,esperado", [
    ("gastei dois mil e quinhentos", 250000),
    ("gastei mil e duzentos reais", 120000),
    ("gastei trinta e dois reais e cinquenta centavos", 3250),
    ("gastei cinquenta centavos", 50),
])
def test_extenso_soma_e_centavos(texto, esperado, hoje):
    e = ent(texto, hoje)
    assert [i.valor_centavos for i in e.itens] == [esperado]


@pytest.mark.parametrize("texto", [
    "paguei 50 de juros", "gastei 20 extra", "paguei o salario da diarista 200",
])
def test_verbo_de_gasto_bloqueia_entrada(texto, hoje):
    assert ent(texto, hoje).itens[0].tipo == "gasto"


def test_entrada_sem_verbo_continua(hoje):
    assert ent("salario 3000", hoje).itens[0].tipo == "entrada"


def test_segmento_sem_data_herda_a_da_frase(hoje):
    itens = ent("32 no uber e 58 no ifood ontem", hoje).itens
    assert [i.data for i in itens] == [date(2026, 11, 26)] * 2


def test_datas_proprias_continuam(hoje):
    itens = ent("32 de uber ontem e 58 no ifood hoje", hoje).itens
    assert [i.data for i in itens] == [date(2026, 11, 26), date(2026, 11, 27)]


def test_prefere_numero_depois_de_de(hoje):
    assert ent("comprei 2 pizzas de 40", hoje).itens[0].valor_centavos == 4000


def test_prefere_numero_com_marca_de_dinheiro(hoje):
    assert ent("comprei 2 pizzas por 40 reais", hoje).itens[0].valor_centavos == 4000


def test_varios_numeros_sem_marca_e_ambiguo(hoje):
    item = ent("gastei 5 7 no mercado", hoje).itens
    assert len(item) == 1 and item[0].ambiguo and item[0].valor_centavos is None


def test_ultimos_zero_dias_nao_inverte(hoje):
    p = interpretar_periodo(preprocessar("gastos dos ultimos 0 dias").tokens, hoje)
    assert p is None or p[0] <= p[1]


def test_horario_nao_vira_valor(hoje):
    assert ent("as 14:30 paguei 40 no uber", hoje).itens[0].valor_centavos == 4000


def test_dinheiro_de_presente_nao_e_forma_de_pagamento(hoje):
    assert ent("ganhei 100 de dinheiro de presente", hoje).itens[0].forma_pagamento is None
    assert ent("paguei 100 em dinheiro", hoje).itens[0].forma_pagamento == "dinheiro"


def test_mes_passado_em_janeiro(hoje):
    p = interpretar_periodo(preprocessar("gastos do mes passado").tokens, date(2027, 1, 15))
    assert p == (date(2026, 12, 1), date(2026, 12, 31))


# ---------- T-002: limitações conhecidas (entidades) ----------

@pytest.mark.parametrize("texto", ["cancelei a netflix, gastei 30 no uber", "fui no mercado e gastei 30 no uber"])
def test_valor_fica_com_o_comerciante_da_mesma_oracao(texto, hoje):
    (item,) = ent(texto, hoje).itens
    assert (item.valor_centavos, item.categoria, item.descricao) == (3000, "Transporte", "Uber")


def test_oracao_do_valor_sem_comerciante_usa_o_mais_proximo(hoje):
    assert ent("no uber gastei 30", hoje).itens[0].categoria == "Transporte"
    assert ent("netflix cancelado, uber 30", hoje).itens[0].categoria == "Transporte"


def test_dois_itens_cada_um_com_a_sua_categoria(hoje):
    itens = ent("32 de uber ontem e 58 no ifood hoje", hoje).itens
    assert [(i.valor_centavos, i.categoria) for i in itens] == [(3200, "Transporte"), (5800, "Restaurantes e delivery")]


@pytest.mark.parametrize("texto", ["comprei 2 pães", "comprei 3 cervejas", "comprei 12 pães"])
def test_quantidade_nao_e_valor(texto, hoje):
    assert ent(texto, hoje).itens == []


def test_quantidade_com_valor_unitario_grava_o_valor(hoje):
    # a quantidade (2) é ignorada; o valor é o de 5 reais
    assert [i.valor_centavos for i in ent("paguei 2 cafés de 5 reais", hoje).itens] == [500]


@pytest.mark.parametrize("texto,esperado", [("gastei 2 no uber", 200), ("gastei 2 reais", 200), ("paguei 15 uber", 1500)])
def test_numero_pequeno_com_marca_ou_preposicao_continua_valor(texto, esperado, hoje):
    assert ent(texto, hoje).itens[0].valor_centavos == esperado


@pytest.mark.parametrize("texto", ["quero juntar 5000 ate 2026", "gastei 300 no mercado em 2026", "guardar 300 para 2027"])
def test_ano_depois_de_em_ate_para_nao_e_valor(texto, hoje):
    assert len(ent(texto, hoje).itens) == 1 and ent(texto, hoje).itens[0].valor_centavos in (30000, 500000)


def test_descricao_nunca_e_a_palavra_dia(hoje):
    for texto in ("gastei 50 dia 5 e 30 dia 12", "gastei 30 no dia 31/10"):
        assert all("dia" not in i.descricao.split() for i in ent(texto, hoje).itens)
