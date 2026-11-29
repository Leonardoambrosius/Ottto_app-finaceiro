from datetime import date
from pathlib import Path

import pytest

from otto_ia.entidades import Lexico, extrair_entidades, interpretar_data
from otto_ia.preprocessamento import preprocessar

DADOS = Path(__file__).resolve().parents[1] / "dados"
LEX = Lexico.carregar(DADOS)


def ent(texto, hoje):
    return extrair_entidades(preprocessar(texto), hoje, LEX)


@pytest.mark.parametrize("texto,esperado", [
    ("ontem", date(2026, 11, 26)),
    ("anteontem", date(2026, 11, 25)),
    ("hoje", date(2026, 11, 27)),
    ("amanha", date(2026, 11, 28)),
    ("sexta passada", date(2026, 11, 20)),
    ("na segunda", date(2026, 11, 23)),
    ("dia 12", date(2026, 11, 12)),
    ("12/11", date(2026, 11, 12)),
    ("dia 31", None),  # novembro tem 30 dias
    ("dia 31 de outubro", date(2026, 10, 31)),
    ("dia 5 de dezembro", date(2025, 12, 5)),  # futuro: ano anterior
    ("dia 8 de marco", date(2026, 3, 8)),
    ("dia 31 de novembro", None),
    ("10/11", date(2026, 11, 10)),
    ("31/11", None),
    ("sem data", None),
])
def test_data(texto, esperado, hoje):
    assert interpretar_data(preprocessar(texto).tokens, hoje) == esperado


@pytest.mark.parametrize("texto,esperado", [
    ("quanto gastei mes passado", (date(2026, 10, 1), date(2026, 10, 31))),
    ("quanto gastei este mes", (date(2026, 11, 1), date(2026, 11, 27))),
    ("quanto gastei esse mes", (date(2026, 11, 1), date(2026, 11, 27))),
    ("quanto gastei semana passada", (date(2026, 11, 16), date(2026, 11, 22))),
    ("quanto gastei nos ultimos 7 dias", (date(2026, 11, 21), date(2026, 11, 27))),
    ("quanto gastei em outubro", (date(2026, 10, 1), date(2026, 10, 31))),
    ("quanto gastei hoje", (date(2026, 11, 27), date(2026, 11, 27))),
])
def test_periodo(texto, esperado, hoje):
    assert ent(texto, hoje).periodo == esperado


def test_sem_periodo(hoje):
    assert ent("quanto gastei", hoje).periodo is None


def test_pagamento_e_categoria(hoje):
    e = ent("gastei 40 na padaria no pix", hoje)
    assert e.itens[0].forma_pagamento == "pix"
    assert e.itens[0].categoria == "Mercado e comida"
    assert e.categoria == "Mercado e comida"
    assert ent("paguei 90 no cartao de debito", hoje).itens[0].forma_pagamento == "cartao_debito"
    assert ent("gastei 30 de uber", hoje).itens[0].forma_pagamento is None


def test_pagamento_mais_longo_vence(hoje):
    assert ent("paguei 90 no cartao de credito", hoje).itens[0].forma_pagamento == "cartao_credito"


def test_categoria_respeita_tipo(hoje):
    e = ent("recebi 200 de presente", hoje)
    assert e.itens[0].tipo == "entrada" and e.itens[0].categoria == "Presente"
    e = ent("comprei um presente de 80", hoje)
    assert e.itens[0].tipo == "gasto" and e.itens[0].categoria == "Compras"
    assert ent("recebi meu salario de 5000", hoje).itens[0].categoria == "Salário"


@pytest.mark.parametrize("texto,neg", [
    ("nao gastei nada", True),
    ("nao, deixa", True),
    ("gastei 30 de uber", False),
    ("quanto gastei", False),
])
def test_negacao(texto, neg, hoje):
    assert ent(texto, hoje).negacao is neg


def test_varios_itens(hoje):
    e = ent("32 de uber ontem e 58 no ifood hoje", hoje)
    assert len(e.itens) == 2
    a, b = e.itens
    assert (a.valor_centavos, a.categoria, a.data) == (3200, "Transporte", date(2026, 11, 26))
    assert (b.valor_centavos, b.categoria, b.data) == (5800, "Restaurantes e delivery", date(2026, 11, 27))


def test_item_unico_com_e_no_meio(hoje):
    assert len(ent("gastei 30 de pizza e refri", hoje).itens) == 1


def test_data_do_item_unico(hoje):
    assert ent("gastei 20 de uber ontem", hoje).itens[0].data == date(2026, 11, 26)


def test_descricao_nao_vira_palavra_de_moeda(hoje):
    from otto_ia.entidades import Lexico, extrair_entidades
    from otto_ia.preprocessamento import preprocessar
    from pathlib import Path
    lex = Lexico.carregar(Path(__file__).resolve().parents[1] / "dados")
    for frase in ["gastei 100 reais", "paguei 50 real", "gastei 30 conto", "gastei 20 pila"]:
        d = extrair_entidades(preprocessar(frase), hoje, lex).itens[0].descricao
        assert not set(d.split()) & {"reais", "real", "conto", "pila"}, (frase, d)
