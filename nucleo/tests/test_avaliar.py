import csv
import json
from datetime import date

import pytest

from avaliacao import avaliar as av

HOJE = date(2026, 11, 27)


def _linha(caso, esp, obt, dec_esp="responder", dec_obt="responder", passou=True, autor="agente:qa", cat="esperada"):
    return {"caso": caso, "categoria_teste": cat, "autor": autor, "entrada": "x", "esperado": esp,
            "decisao_esperada": dec_esp, "obtido": obt, "confianca": 0.9, "decisao": dec_obt,
            "passou": passou, "motivo": "", "kb_acima_limiar": None}


def test_metricas_matriz_precisao_recall_abstencao_e_autor():
    r = [
        _linha("1", "registrar_gasto", "registrar_gasto"),
        _linha("2", "registrar_gasto", "registrar_entrada", passou=False),
        _linha("3", "registrar_entrada", "registrar_entrada", autor="integrante:ana"),
        _linha("4", "consultar_gastos", "(abstenção)", dec_obt="abster", passou=False),
        _linha("5", "ambigua", "registrar_gasto", dec_esp="perguntar", dec_obt="perguntar", cat="ambigua"),
    ]
    m = av.calcular_metricas(r)
    assert m["n_casos"] == 5
    assert m["acuracia_intencao"] == pytest.approx(2 / 4, abs=1e-3)  # ambigua fora
    assert m["acuracia_ponta_a_ponta"] == pytest.approx(3 / 5, abs=1e-3)
    assert m["matriz"]["registrar_gasto"]["registrar_gasto"] == 1
    assert m["matriz"]["registrar_gasto"]["registrar_entrada"] == 1
    assert m["matriz"]["consultar_gastos"]["(abstenção)"] == 1
    assert "ambigua" not in m["matriz"]
    pe = m["por_classe"]["registrar_entrada"]
    assert pe["precisao"] == pytest.approx(1 / 2, abs=1e-3) and pe["recall"] == pytest.approx(1.0, abs=1e-3)
    assert pe["f1"] == pytest.approx(2 / 3, abs=1e-3)
    assert m["taxa_abstencao"] == pytest.approx(1 / 5, abs=1e-3)
    assert m["taxa_esclarecimento"] == pytest.approx(1 / 5, abs=1e-3)
    assert m["acuracia_por_autor"]["agente:qa"] == {"n": 4, "acuracia": pytest.approx(2 / 4, abs=1e-3)}
    assert m["acuracia_por_autor"]["integrante:ana"]["n"] == 1


@pytest.mark.parametrize("crit,ok", [
    ("sem_escrita", True), ("contem:10 meses", False),
    ("registra:3250|Mercado e comida|2026-11-26", False),
])
def test_julgar_criterio_sem_escrita_e_resposta_vazia(crit, ok):
    assert av.julgar_criterio(crit, "texto qualquer", [], False)[0] is ok


def test_julgar_criterio_registra_varios_itens_e_escrita_indevida():
    novos = [{"amount_cents": 3200, "category": "Transporte", "occurred_on": "2026-11-26"},
             {"amount_cents": 5800, "category": "Restaurantes e delivery", "occurred_on": "2026-11-27"}]
    crit = "registra:3200|Transporte|2026-11-26;5800|Restaurantes e delivery|2026-11-27"
    assert av.julgar_criterio(crit, "", novos, True)[0]
    assert not av.julgar_criterio(crit, "", novos[:1], True)[0]
    assert not av.julgar_criterio("sem_escrita", "", novos, True)[0]
    with pytest.raises(ValueError):
        av.julgar_criterio("inventado:x", "", [], False)


def test_minicaso_tres_linhas_resultado_conhecido(tmp_path):
    csv_ = tmp_path / "mini.csv"
    linhas = [
        ["M1", "esperada", "Gastei R$ 32,50 no mercado ontem", "registrar_gasto", "responder",
         "registra:3250|Mercado e comida|2026-11-26", "agente:qa"],
        ["M2", "fora_escopo", "Me passa uma receita de bolo de cenoura", "fora_escopo", "encaminhar",
         "sem_escrita", "integrante:teste"],
        ["M3", "esperada", "Quanto gastei este mês?", "consultar_gastos", "responder",
         "contem:texto-que-nunca-aparece", "agente:qa"],
    ]
    with open(csv_, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "categoria_teste", "entrada", "intencao_esperada", "decisao_esperada", "criterio", "autor"])
        w.writerows(linhas)
    res = av.avaliar(csv_, tmp_path / "saida", "hibrido", hoje=HOJE)
    assert [r["passou"] for r in res["resultados"]] == [True, True, False]
    m = res["metricas"]
    assert m["acuracia_ponta_a_ponta"] == pytest.approx(2 / 3, abs=1e-3)
    assert m["acuracia_intencao"] == pytest.approx(1.0, abs=1e-3)
    assert m["taxa_encaminhamento"] == pytest.approx(1 / 3, abs=1e-3)
    assert set(m["acuracia_por_autor"]) == {"agente:qa", "integrante:teste"}
    for nome in ("resultados.csv", "planilha_testes.xlsx", "metricas.json"):
        assert (tmp_path / "saida" / nome).exists()


def test_modelos_classificador_e_baseline_rodam(tmp_path):
    csv_ = tmp_path / "m.csv"
    csv_.write_text("id,categoria_teste,entrada,intencao_esperada,decisao_esperada,criterio,autor\n"
                    "A,esperada,Quanto gastei este mês?,consultar_gastos,responder,sem_escrita,agente:qa\n",
                    encoding="utf-8")
    for modelo in ("classificador", "baseline"):
        res = av.avaliar(csv_, tmp_path / modelo, modelo, hoje=HOJE)
        assert len(res["resultados"]) == 1


def test_contem_positivo_e_fronteira_de_numero():
    assert av.julgar_criterio("contem:10 meses", "Em 10 meses você junta tudo.", [], False)[0]
    assert av.julgar_criterio("contem:10 meses", "são 10 meses.", [], False)[0]
    assert not av.julgar_criterio("contem:10 meses", "Em 110 meses você junta.", [], False)[0]
    assert not av.julgar_criterio("contem:gasto", "gastos do mês", [], False)[0]


def test_registra_confere_tipo_quando_o_criterio_traz():
    novo = [{"amount_cents": 350000, "category": "Salário", "occurred_on": "2026-11-27", "kind": "entrada"}]
    assert av.julgar_criterio("registra:350000|Salário|2026-11-27|entrada", "", novo, True)[0]
    assert not av.julgar_criterio("registra:350000|Salário|2026-11-27|gasto", "", novo, True)[0]
    assert av.julgar_criterio("registra:350000|Salário|2026-11-27", "", novo, True)[0]  # sem tipo: não confere


def _csv(tmp_path, linhas):
    p = tmp_path / "c.csv"
    with open(p, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "categoria_teste", "entrada", "intencao_esperada", "decisao_esperada", "criterio", "autor"])
        w.writerows(linhas)
    return p


def test_resultados_trazem_entrada_criterio_resposta_e_multiturno(tmp_path):
    p = _csv(tmp_path, [["T1", "multi_turno", "gastei na padaria || quanto gastei esse mês?", "registrar_gasto",
                         "responder", "sem_escrita", "agente:qa"]])
    res = av.avaliar(p, tmp_path / "s", "hibrido", hoje=HOJE)
    r = res["resultados"][0]
    assert r["criterio"] == "sem_escrita" and r["entrada"].startswith("gastei na padaria")
    assert r["resposta"].count(" || ") == 1 and all(parte.strip() for parte in r["resposta"].split(" || "))
    assert r["esperado"] == "registrar_gasto"  # intenção conta só o 1º turno
    linhas = list(csv.DictReader(open(tmp_path / "s" / "resultados.csv", encoding="utf-8")))
    assert {"entrada", "criterio", "decisao_esperada", "resposta", "obtido", "confianca", "passou", "motivo"} <= set(linhas[0])
    assert linhas[0]["resposta"] == r["resposta"]


def test_intencao_multiturno_usa_so_o_primeiro_turno(tmp_path):
    p = _csv(tmp_path, [["T2", "multi_turno", "Quanto gastei este mês? || oi", "saudacao_ajuda", "responder",
                         "sem_escrita", "agente:qa"]])
    r = av.avaliar(p, tmp_path / "s", "hibrido", hoje=HOJE)["resultados"][0]
    assert r["obtido"] == "consultar_gastos"  # o 2º turno (saudação) não pode salvar a intenção


def test_armazem_isolado_entre_casos(tmp_path):
    reg = ["Gastei R$ 32,50 no mercado ontem", "registrar_gasto", "responder",
           "registra:3250|Mercado e comida|2026-11-26", "agente:qa"]
    p = _csv(tmp_path, [["I1", "esperada", *reg], ["I2", "esperada", *reg]])
    res = av.avaliar(p, tmp_path / "s", "hibrido", hoje=HOJE)
    assert [r["passou"] for r in res["resultados"]] == [True, True]


def test_classificador_marca_na_ponta_a_ponta_e_encaminhamento(tmp_path):
    p = _csv(tmp_path, [["C1", "esperada", "Quanto gastei este mês?", "consultar_gastos", "responder",
                         "sem_escrita", "agente:qa"]])
    m = av.avaliar(p, tmp_path / "s", "classificador", hoje=HOJE)["metricas"]
    assert m["acuracia_ponta_a_ponta"] is None and m["taxa_encaminhamento"] is None
    assert m["acuracia_por_autor"]["agente:qa"]["acuracia"] is None
    assert m["acuracia_decisao"] is not None and m["acuracia_decisao_n"] == 1
    assert json.loads((tmp_path / "s" / "metricas.json").read_text(encoding="utf-8"))["acuracia_ponta_a_ponta"] is None


def test_acuracia_decisao_so_decisoes_que_todos_os_modelos_produzem():
    r = [_linha("1", "a", "a"), _linha("2", "a", "a", dec_esp="encaminhar", dec_obt="encaminhar"),
         _linha("3", "a", "a", dec_obt="perguntar")]
    m = av.calcular_metricas(r)
    assert m["acuracia_decisao_n"] == 2 and m["acuracia_decisao"] == pytest.approx(1 / 2, abs=1e-3)


def test_top1_grava_n():
    r = [{**_linha("1", "duvida_financeira", "duvida_financeira"), "kb_acima_limiar": True},
         {**_linha("2", "duvida_financeira", "duvida_financeira"), "kb_acima_limiar": False}]
    m = av.calcular_metricas(r)
    assert m["recuperacao_top1_n"] == 2 and m["recuperacao_top1_acima_limiar"] == 0.5


def test_registra_mistura_itens_de_3_e_4_campos():
    novos = [{"amount_cents": 3200, "category": "Transporte", "occurred_on": "2026-11-26", "kind": "gasto"},
             {"amount_cents": 350000, "category": "Salário", "occurred_on": "2026-11-27", "kind": "entrada"}]
    crit = "registra:3200|Transporte|2026-11-26;350000|Salário|2026-11-27|entrada"
    assert av.julgar_criterio(crit, "", novos, True)[0]
    assert not av.julgar_criterio(crit.replace("|entrada", "|gasto"), "", novos, True)[0]


def test_intencao_abstencao_vem_do_primeiro_turno_no_classificador(tmp_path, monkeypatch):
    respostas = iter([("responder", "apagar_lancamento", 0.9997), ("abster", "saudacao_ajuda", 0.2)])
    monkeypatch.setattr(av._Montagem, "turno_classificador", lambda self, t: next(respostas))
    p = _csv(tmp_path, [["Q29", "multi_turno", "apaga o último || não, deixa", "apagar_lancamento", "abster",
                         "sem_escrita", "agente:qa"]])
    r = av.avaliar(p, tmp_path / "s", "classificador", hoje=HOJE)["resultados"][0]
    assert r["obtido"] == "apagar_lancamento" and r["decisao"] == "abster"


def test_classificador_grava_passou_na_quando_criterio_nao_avaliavel(tmp_path):
    p = _csv(tmp_path, [["N1", "esperada", "Gastei R$ 32,50 no mercado ontem", "registrar_gasto", "responder",
                         "registra:3250|Mercado e comida|2026-11-26", "agente:qa"]])
    res = av.avaliar(p, tmp_path / "s", "classificador", hoje=HOJE)["resultados"]
    assert res[0]["passou"] is None
    linha = next(csv.DictReader(open(tmp_path / "s" / "resultados.csv", encoding="utf-8")))
    assert linha["passou"] == "n/a"
