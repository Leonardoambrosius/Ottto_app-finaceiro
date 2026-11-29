from pathlib import Path

import pytest

from otto_ia.entidades import Lexico, extrair_entidades
from otto_ia.preprocessamento import preprocessar

DADOS = Path(__file__).resolve().parents[1] / "dados"


def valor(texto, hoje):
    return extrair_entidades(preprocessar(texto), hoje, Lexico.carregar(DADOS)).valor_centavos


@pytest.mark.parametrize("texto,esperado", [
    ("gastei R$ 32,50", 3250),
    ("gastei 32 conto", 3200),
    ("gastei trinta e dois reais", 3200),
    ("paguei 1.234,56", 123456),
    ("gastei 2 mil", 200000),
    ("gastei 3k", 300000),
    ("gastei 1.5k", 150000),
    ("gastei mil reais", 100000),
    ("gastei 0", 0),
    ("gastei -50", -5000),
    ("gastei 99999999", 9999999900),
])
def test_valor(texto, esperado, hoje):
    assert valor(texto, hoje) == esperado


def test_sem_valor(hoje):
    assert valor("quanto gastei esse mes", hoje) is None


def test_numero_de_data_nao_e_valor(hoje):
    assert valor("quanto gastei nos ultimos 30 dias", hoje) is None
    assert valor("gastei no dia 12", hoje) is None


def test_valor_vai_para_o_item(hoje):
    e = extrair_entidades(preprocessar("gastei 32 conto"), hoje, Lexico.carregar(DADOS))
    assert [i.valor_centavos for i in e.itens] == [3200]


@pytest.mark.parametrize("texto", ["gastei 2 mil e 500 no mercado", "gastei 2 mil e quinhentos no mercado"])
def test_mil_e_resto_e_um_item_so(texto, hoje):
    e = extrair_entidades(preprocessar(texto), hoje, Lexico.carregar(DADOS))
    assert [i.valor_centavos for i in e.itens] == [250000]
    assert e.itens[0].ambiguo is False
    assert e.itens[0].categoria == "Mercado e comida"


@pytest.mark.parametrize("texto,valor_esperado,cat,dia", [
    ("gastei 50 dia 12", 5000, None, 12),
    ("paguei a conta de luz de 150 dia 10", 15000, "Contas da casa", 10),
])
def test_dia_seguido_de_digito_e_data_nao_unidade(texto, valor_esperado, cat, dia, hoje):
    e = extrair_entidades(preprocessar(texto), hoje, Lexico.carregar(DADOS))
    assert len(e.itens) == 1
    i = e.itens[0]
    assert (i.valor_centavos, i.categoria, i.data) == (valor_esperado, cat, hoje.replace(day=dia))


def test_ultimos_7_dias_continua_periodo(hoje):
    assert valor("gastei 50 nos ultimos 7 dias", hoje) == 5000
