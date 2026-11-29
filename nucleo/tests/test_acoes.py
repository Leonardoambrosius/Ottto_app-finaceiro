from datetime import date

import pytest

from otto_ia import acoes
from otto_ia.armazem import Armazem
from otto_ia.tipos import Item


@pytest.fixture
def arm(hoje):
    a = Armazem(None)
    a.semear(hoje)
    return a


def soma_direta(arm, de, ate, kind="gasto", cat=None):
    return sum(t["amount_cents"] for t in arm._estado["transactions"]
               if de.isoformat() <= t["occurred_on"] <= ate.isoformat()
               and t["kind"] == kind and (cat is None or t["category"] == cat))


def test_total_por_periodo_confere_com_soma_direta(arm):
    de, ate = date(2026, 10, 1), date(2026, 10, 31)
    assert acoes.total(arm, de, ate) == soma_direta(arm, de, ate) == 592582


def test_total_por_categoria_e_tipo(arm):
    de, ate = date(2026, 9, 1), date(2026, 11, 27)
    assert acoes.total(arm, de, ate, categoria="Transporte") == soma_direta(arm, de, ate, cat="Transporte")
    assert acoes.total(arm, de, ate, tipo="entrada") == soma_direta(arm, de, ate, "entrada") == 1819956


def test_maior_categoria_e_ranking(arm):
    de, ate = date(2026, 10, 1), date(2026, 10, 31)
    ranking = acoes.por_categoria(arm, de, ate)
    assert sum(ranking.values()) == soma_direta(arm, de, ate)
    assert list(ranking.values()) == sorted(ranking.values(), reverse=True)
    assert acoes.maior_categoria(arm, de, ate) == ("Moradia", 160000)


def test_maior_categoria_sem_dados(arm):
    assert acoes.maior_categoria(arm, date(2020, 1, 1), date(2020, 1, 31)) is None


def test_comparar_meses(arm):
    c = acoes.comparar_meses(arm, date(2026, 10, 15), date(2026, 9, 3))
    assert (c["a"], c["b"]) == (592582, 499540)
    assert c["diferenca_centavos"] == 93042
    assert c["variacao_pct"] == pytest.approx(18.6, abs=0.1)


def test_comparar_meses_base_zero(arm):
    assert acoes.comparar_meses(arm, date(2026, 10, 1), date(2020, 1, 1))["variacao_pct"] is None


def test_limite_restante(arm, hoje):
    r = acoes.limite_restante(arm, hoje)
    assert r["limite"] == 500000 and r["gasto"] == 451470
    assert r["restante"] == 48530 and r["usado_pct"] == pytest.approx(90.3, abs=0.1)


def test_limite_restante_estourado_fica_negativo(arm, hoje):
    arm.atualizar_perfil(monthly_limit_cents=400000)
    assert acoes.limite_restante(arm, hoje)["restante"] == -51470


def test_posso_gastar_nao_grava(arm, hoje):
    antes = arm.listar()
    ok = acoes.posso_gastar(arm, 3000, hoje)
    no = acoes.posso_gastar(arm, 30000_00, hoje)
    assert ok["cabe"] is True and ok["restante_depois"] == 48530 - 3000
    assert no["cabe"] is False and no["restante_depois"] < 0
    assert arm.listar() == antes


def test_meses_ate_meta_exemplo_da_spec():
    assert acoes.meses_ate_meta(1500000, 930000, 60000) == 10  # (15000 - 9300) / 600 = 9,5 -> 10


def test_meses_ate_meta_bordas():
    assert acoes.meses_ate_meta(1000, 1000, 100) == 0
    assert acoes.meses_ate_meta(1000, 2000, 100) == 0
    assert acoes.meses_ate_meta(1000, 0, 0) is None
    assert acoes.meses_ate_meta(1000, 0, -5) is None


def test_registrar_completa_data_com_hoje(arm, hoje):
    [t] = acoes.registrar(arm, [Item("gasto", 8000, "Mercado e comida", None, None, "Mercado")], hoje)
    assert t["occurred_on"] == "2026-11-27" and t["amount_cents"] == 8000


def test_registrar_valor_invalido_nao_grava_nada(arm, hoje):
    antes = len(arm.listar())
    with pytest.raises(ValueError):
        acoes.registrar(arm, [Item("gasto", 100, None, None, None, ""), Item("gasto", 0, None, None, None, "")], hoje)
    assert len(arm.listar()) == antes


def test_localizar_para_apagar_mais_recente_primeiro(arm):
    achados = acoes.localizar_para_apagar(arm, ["netflix"])
    assert len(achados) == 3 and all(t["description"] == "Netflix" for t in achados)
    assert [t["occurred_on"] for t in achados] == sorted((t["occurred_on"] for t in achados), reverse=True)


def test_localizar_por_valor_e_sem_acento(arm):
    achados = acoes.localizar_para_apagar(arm, ["agua"])
    assert achados and all("gua" in t["description"] for t in achados)
    assert acoes.localizar_para_apagar(arm, ["netflix"], valor_centavos=1) == []


def test_localizar_sem_termos_nao_devolve_tudo(arm):
    assert acoes.localizar_para_apagar(arm, []) == []
