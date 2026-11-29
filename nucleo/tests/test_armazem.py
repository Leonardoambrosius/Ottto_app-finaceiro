import json
from datetime import date

import pytest

from otto_ia.armazem import Armazem
from otto_ia.tipos import Item


def soma(itens, kind, prefixo):
    return sum(t["amount_cents"] for t in itens if t["kind"] == kind and t["occurred_on"].startswith(prefixo))


def test_semente_identica_ao_sample_ts(hoje):
    """Números gerados rodando src/lib/store/sample.ts (tsx) com today=2026-11-27."""
    a = Armazem(None)
    a.semear(hoje)
    t = a.listar()
    assert len(t) == 134
    assert soma(t, "gasto", "2026-") == 1543592
    assert soma(t, "entrada", "2026-") == 1819956
    assert (soma(t, "gasto", "2026-09"), soma(t, "gasto", "2026-10"), soma(t, "gasto", "2026-11")) == (499540, 592582, 451470)
    assert (t[0]["occurred_on"], t[0]["category"], t[0]["amount_cents"]) == ("2026-09-01", "Moradia", 160000)
    assert any(x["occurred_on"] == "2026-09-05" and x["category"] == "Salário" and x["amount_cents"] == 520000 for x in t)
    assert max(x["occurred_on"] for x in t) == "2026-11-27"


def test_tres_meses_e_mes_anterior_mais_pesado(hoje):
    a = Armazem(None)
    a.semear(hoje)
    t = a.listar()
    assert {x["occurred_on"][:7] for x in t} == {"2026-09", "2026-10", "2026-11"}
    # a spec diz "out < set"; o sample.ts faz o mês anterior (out) gastar MAIS que set
    assert soma(t, "gasto", "2026-09") < soma(t, "gasto", "2026-10")


def test_semear_duas_vezes_da_o_mesmo_resultado(hoje):
    a, b = Armazem(None), Armazem(None)
    a.semear(hoje); b.semear(hoje); b.semear(hoje)
    assert [(x["occurred_on"], x["amount_cents"]) for x in a.listar()] == [(x["occurred_on"], x["amount_cents"]) for x in b.listar()]


def test_perfil_semeado(hoje):
    a = Armazem(None)
    a.semear(hoje)
    assert a.perfil()["monthly_limit_cents"] == 500000
    assert a.atualizar_perfil(monthly_limit_cents=400000)["monthly_limit_cents"] == 400000


def test_grava_e_rele_arquivo(tmp_path, hoje):
    caminho = tmp_path / "sub" / "armazem.json"
    a = Armazem(caminho)
    a.semear(hoje)
    b = Armazem(caminho)
    assert b.listar() == a.listar()
    assert json.loads(caminho.read_text(encoding="utf-8"))["profile"]["name"] == "Ana"


def test_adicionar_listar_apagar(hoje):
    a = Armazem(None)
    a.semear(hoje)
    [novo] = a.adicionar([Item("gasto", 8000, "Transporte", "pix", date(2026, 11, 26), "Uber")])
    assert novo["amount_cents"] == 8000 and novo["source"] == "texto"
    achados = a.listar(date(2026, 11, 26), date(2026, 11, 26), "gasto", "Transporte")
    assert novo["id"] in [x["id"] for x in achados]
    assert a.apagar(novo["id"])["id"] == novo["id"]
    assert novo["id"] not in [x["id"] for x in a.listar()]


def test_apagar_id_inexistente_devolve_none(hoje):
    a = Armazem(None)
    a.semear(hoje)
    assert a.apagar("nao-existe") is None


def test_ids_nao_repetem_depois_de_apagar(hoje):
    a = Armazem(None)
    [x] = a.adicionar([Item("gasto", 100, None, None, hoje, "a")])
    a.apagar(x["id"])
    [y] = a.adicionar([Item("gasto", 100, None, None, hoje, "b")])
    assert y["id"] != x["id"]


def test_defaults_de_categoria_e_forma(hoje):
    a = Armazem(None)
    [g] = a.adicionar([Item("gasto", 100, None, None, hoje, "x")])
    [e] = a.adicionar([Item("entrada", 100, None, None, hoje, "y")])
    assert (g["category"], g["method"], e["category"]) == ("Outros", "nao_informado", "Outros ganhos")


@pytest.mark.parametrize("item", [
    Item(None, 100, None, None, date(2026, 11, 27), ""),
    Item("gasto", None, None, None, date(2026, 11, 27), ""),
    Item("gasto", 0, None, None, date(2026, 11, 27), ""),
    Item("gasto", -5, None, None, date(2026, 11, 27), ""),
    Item("gasto", 100_000_001, None, None, date(2026, 11, 27), ""),
    Item("gasto", 100, None, None, None, ""),
])
def test_adicionar_rejeita_item_invalido(item):
    a = Armazem(None)
    with pytest.raises(ValueError):
        a.adicionar([item])
    assert a.listar() == []


def test_arquivo_corrompido_nao_e_sobrescrito(tmp_path):
    caminho = tmp_path / "armazem.json"
    caminho.write_text("{quebrado", encoding="utf-8")
    with pytest.raises(ValueError):
        Armazem(caminho)
    assert caminho.read_text(encoding="utf-8") == "{quebrado"
