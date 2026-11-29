import json
import csv
import time
from pathlib import Path

import numpy as np
import pytest
from sklearn.model_selection import StratifiedKFold

from otto_ia.baseline import BaselinePalavras
from otto_ia.classificador import ClassificadorIntencao, carregar_exemplos, carregar_limiares
from otto_ia.preprocessamento import preprocessar
from otto_ia.tipos import Intencao

DADOS = Path(__file__).resolve().parents[1] / "dados"


@pytest.fixture(scope="module")
def exemplos():
    return carregar_exemplos(DADOS / "intencoes_treino.csv")


@pytest.fixture(scope="module")
def clf(exemplos):
    return ClassificadorIntencao.treinar(exemplos)


def test_carrega_exemplos_normalizados(exemplos):
    assert len(exemplos) == 282
    assert len({i for _, i in exemplos}) == 9
    assert all(t == preprocessar(t).normalizado for t, _ in exemplos)


def test_prever_devolve_intencao_com_top3_ordenado(clf):
    r = clf.prever(preprocessar("gastei 50 no mercado").normalizado)
    assert isinstance(r, Intencao)
    assert r.nome == "registrar_gasto"
    assert len(r.top3) == 3
    probs = [p for _, p in r.top3]
    assert probs == sorted(probs, reverse=True)
    assert r.top3[0] == (r.nome, r.confianca)
    assert 0 < r.confianca <= 1


def test_treino_deterministico(exemplos):
    a = ClassificadorIntencao.treinar(exemplos)
    b = ClassificadorIntencao.treinar(exemplos)
    for frase in ["gastei 50 no mercado", "quanto sobra no mes", "apaga o netflix", "blablabla"]:
        n = preprocessar(frase).normalizado
        assert a.prever(n) == b.prever(n)


def test_treino_rapido(exemplos):
    t = time.perf_counter()
    ClassificadorIntencao.treinar(exemplos)
    assert time.perf_counter() - t < 2


def _acuracia_cv(fabrica, exemplos):
    textos = np.array([t for t, _ in exemplos])
    y = np.array([i for _, i in exemplos])
    acertos = 0
    for tr, te in StratifiedKFold(5, shuffle=True, random_state=42).split(textos, y):
        modelo = fabrica(list(zip(textos[tr], y[tr])))
        acertos += sum(modelo.prever(t).nome == r for t, r in zip(textos[te], y[te]))
    return acertos / len(y)


def test_cv5_classificador_acima_de_080(exemplos):
    acc = _acuracia_cv(ClassificadorIntencao.treinar, exemplos)
    print(f"\nACC_CV5_CLASSIFICADOR={acc:.4f}")
    assert acc >= 0.80


def test_baseline_mesma_interface(exemplos):
    base = BaselinePalavras.treinar(exemplos)
    r = base.prever(preprocessar("gastei 50 no mercado").normalizado)
    assert isinstance(r, Intencao)
    assert len(r.top3) == 3
    probs = [p for _, p in r.top3]
    assert probs == sorted(probs, reverse=True)
    assert r.top3[0] == (r.nome, r.confianca)


def test_baseline_sem_palavra_conhecida_tem_confianca_zero(exemplos):
    r = BaselinePalavras.treinar(exemplos).prever("kkkkk jjjjj")
    assert r.confianca == 0.0


def test_cv5_baseline_medido(exemplos):
    acc = _acuracia_cv(BaselinePalavras.treinar, exemplos)
    print(f"\nACC_CV5_BASELINE={acc:.4f}")
    assert 0 <= acc <= 1


def test_limiares_padrao_sem_arquivo(tmp_path):
    assert carregar_limiares(tmp_path / "nao_existe.json")["LIMIAR_INTENCAO"] == 0.45


def test_limiares_le_arquivo(tmp_path):
    p = tmp_path / "limiares.json"
    p.write_text('{"LIMIAR_INTENCAO": 0.6}', encoding="utf-8")
    lim = carregar_limiares(p)
    assert lim["LIMIAR_INTENCAO"] == 0.6
    assert lim["MARGEM_MINIMA"] == 0.10  # o que falta no arquivo cai no padrão


def test_valor_numerico_nao_muda_a_previsao(clf):
    a = clf.prever("uber 18.50")
    b = clf.prever("uber 7")
    assert a == b


def test_mascara_numerica_nao_colide_com_a_palavra_num(clf):
    from otto_ia.classificador import _mascarar
    assert _mascarar("almocei num restaurante 25") != _mascarar("almocei 25 restaurante 25")
    assert "num restaurante" in _mascarar("num restaurante 25")


# ---------- calibração (etapa 5.2) ----------

@pytest.fixture(scope="module")
def calibracao(exemplos):
    from otto_ia.classificador import calibrar
    return calibrar(exemplos)


def test_calibrar_limiares_coerentes(calibracao):
    lim = calibracao["limiares"]
    assert calibracao["origem"] == "cv5-treino"
    assert 0 < lim["LIMIAR_ABSTER"] < lim["LIMIAR_INTENCAO"] <= 1
    assert 0 <= lim["MARGEM_MINIMA"] < 1
    assert lim["LIMIAR_KB"] == 0.30  # mantido
    assert calibracao["cv_acuracia"] >= 0.80


def test_calibrar_executar_cumpre_precisao_minima(calibracao):
    ex = calibracao["zonas"]["executar"]
    assert ex["precisao"] >= 0.90
    assert ex["cobertura"] > 0.30  # não pode ser tudo esclarecimento/abstenção


def test_calibrar_existe_faixa_de_perguntar_e_abster(calibracao):
    z = calibracao["zonas"]
    assert z["perguntar"]["n"] > 0 and z["abster"]["n"] > 0
    assert z["executar"]["n"] + z["perguntar"]["n"] + z["abster"]["n"] == calibracao["n"]


def test_calibrar_deterministico(exemplos, calibracao):
    from otto_ia.classificador import calibrar
    assert calibrar(exemplos) == calibracao


def test_gravar_calibracao_escreve_limiares_e_metricas(calibracao, tmp_path):
    from otto_ia.classificador import gravar_calibracao
    lim, met = tmp_path / "limiares.json", tmp_path / "res" / "calibracao.json"
    gravar_calibracao(calibracao, lim, met)
    dados = json.loads(lim.read_text(encoding="utf-8"))
    assert dados["origem"] == "cv5-treino" and "LIMIAR_INTENCAO" in dados
    assert carregar_limiares(lim)["LIMIAR_INTENCAO"] == dados["LIMIAR_INTENCAO"]
    assert "curva" in json.loads(met.read_text(encoding="utf-8"))


def test_c_do_modelo_e_o_escolhido_na_calibracao(calibracao):
    from otto_ia.classificador import C_LR
    assert calibracao["C"] == C_LR


def test_gravar_calibracao_registra_data_em_limiares(calibracao, tmp_path):
    from datetime import date
    from otto_ia.classificador import gravar_calibracao
    lim = tmp_path / "limiares.json"
    gravar_calibracao(calibracao, lim, tmp_path / "calibracao.json")
    date.fromisoformat(json.loads(lim.read_text(encoding="utf-8"))["calibrado_em"])


def test_limiares_versionado_tem_data_e_valores_inalterados():
    from datetime import date
    from otto_ia.classificador import RAIZ
    d = json.loads((RAIZ / "dados" / "limiares.json").read_text(encoding="utf-8"))
    date.fromisoformat(d["calibrado_em"])
    assert (d["LIMIAR_INTENCAO"], d["MARGEM_MINIMA"], d["LIMIAR_KB"], d["LIMIAR_ABSTER"]) == (0.53, 0.22, 0.3, 0.41)


def test_docstring_declara_limites_da_calibracao():
    from otto_ia.classificador import calibrar
    d = calibrar.__doc__
    assert "aninhada" in d and "otimista" in d and "[LIMIAR_ABSTER; LIMIAR_INTENCAO)" in d and "margem" in d
