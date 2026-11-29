"""Corpus de regressão (T-002): frases comuns que DEVEM gravar com valor/categoria certos,
e comandos que NÃO podem gravar nada. Cada caso nasceu de um erro real da revisão."""
import tempfile
from datetime import date
from pathlib import Path

import pytest

from otto_ia import respostas
from otto_ia.armazem import Armazem
from otto_ia.pipeline import Otto
from otto_ia.tipos import Estado

HOJE = date(2026, 11, 27)
_BASE = Otto.padrao(hoje=HOJE, pasta_local=Path(tempfile.mkdtemp()))  # nunca em dados/: a semente gravava dados/armazem.json


def _otto(semear: bool = False) -> Otto:
    arm = Armazem(None)
    if semear:
        arm.semear(HOJE)
    return Otto(arm, _BASE.classificador, _BASE.base, _BASE.lexico, _BASE.limiares, None)


# (frase, [(tipo, centavos, categoria ou None para não conferir)])
GRAVA = [
    ("gastei 50 no mercado", [("gasto", 5000, "Mercado e comida")]),
    ("paguei 120 de luz", [("gasto", 12000, "Contas da casa")]),
    ("comprei um tênis de 300", [("gasto", 30000, "Compras")]),
    ("gastei 2 no uber", [("gasto", 200, "Transporte")]),
    ("recebi 5200 de salário", [("entrada", 520000, "Salário")]),
    ("32 de uber ontem e 58 no ifood hoje", [("gasto", 3200, "Transporte"), ("gasto", 5800, "Restaurantes e delivery")]),
    ("paguei 80 pra limpar o sofá", [("gasto", 8000, None)]),
    ("cancelei a netflix, gastei 30 no uber", [("gasto", 3000, "Transporte")]),
    ("gastei 20 pras crianças", [("gasto", 2000, None)]),
    ("paguei 15 apenas no uber", [("gasto", 1500, "Transporte")]),
    ("gastei 10 todos no mercado", [("gasto", 1000, "Mercado e comida")]),
    ("paguei 20 pros meninos no mercado", [("gasto", 2000, "Mercado e comida")]),
    ("paguei aluguel de 2000", [("gasto", 200000, "Moradia")]),
    ("paguei 2000 de aluguel", [("gasto", 200000, "Moradia")]),
    ("comprei um celular de 2000", [("gasto", 200000, None)]),
    ("parcela de 1950", [("gasto", 195000, None)]),
    ("bônus de 2000", [("entrada", 200000, None)]),
    ("paguei 45 na limpa fossa", [("gasto", 4500, None)]),
    ("gastei 30 no mercado ignora o troco", [("gasto", 3000, "Mercado e comida")]),
    ("gastei 40 na lavanderia limpa e seca", [("gasto", 4000, None)]),
    ("comprei uma muda de planta no mercado por 20", [("gasto", 2000, "Mercado e comida")]),
    ("gastei 15 reais no ifood", [("gasto", 1500, "Restaurantes e delivery")]),
    ("paguei 3 parcelas de 100 da tv", [("gasto", 10000, None)]),
    ("gastei 18 ontem no uber", [("gasto", 1800, "Transporte")]),
    ("paguei 50 para mudar o sofá de lugar", [("gasto", 5000, None)]),
    ("gastei 40 na farmácia de remédios", [("gasto", 4000, "Saúde")]),
    ("paguei 30 de limpeza", [("gasto", 3000, None)]),
    ("gastei 100 no mercado e paguei 50 de luz", [("gasto", 10000, "Mercado e comida"), ("gasto", 5000, "Contas da casa")]),
    ("recebi 300 de freela", [("entrada", 30000, "Trabalho extra")]),
    ("paguei 12 no café e 8 de pão", [("gasto", 1200, "Restaurantes e delivery"), ("gasto", 800, "Mercado e comida")]),
    ("gastei 5 reais em 2 pães", [("gasto", 500, None)]),
    ("gastei 1990 no notebook", [("gasto", 199000, "Compras")]),
    ("paguei 2026 de iptu", [("gasto", 202600, "Moradia")]),
    ("paguei 200 de mensalidade da escola", [("gasto", 20000, "Educação")]),
    ("gastei 60 no posto", [("gasto", 6000, "Transporte")]),
    ("paguei 15 nas compras", [("gasto", 1500, None)]),
    ("ganhei 100 de presente", [("entrada", 10000, "Presente")]),
    ("comprei 3 cafés por 15 reais", [("gasto", 1500, None)]),
    ("gastei 25,90 no ifood", [("gasto", 2590, "Restaurantes e delivery")]),
    ("paguei 1.200 de condomínio", [("gasto", 120000, "Moradia")]),
    ("gastei 70 de gasolina", [("gasto", 7000, "Transporte")]),
    ("assinei a netflix por 40", [("gasto", 4000, "Assinaturas")]),
    ("paguei o curso de inglês, 300", [("gasto", 30000, None)]),
    ("comprei remédio por 35", [("gasto", 3500, "Saúde")]),
    ("gastei 90 na padaria ontem", [("gasto", 9000, "Mercado e comida")]),
    ("recebi 1500 de salário", [("entrada", 150000, "Salário")]),
    ("gastei 12 reais com 3 pessoas no ifood", [("gasto", 1200, "Restaurantes e delivery")]),
    ("paguei 60 de internet", [("gasto", 6000, "Contas da casa")]),
    ("gastei 8 no metrô", [("gasto", 800, "Transporte")]),
]


@pytest.mark.parametrize("frase,esperado", GRAVA, ids=[g[0] for g in GRAVA])
def test_grava_com_valor_e_categoria_certos(frase, esperado):
    r, _ = _otto().responder(frase, Estado(), HOJE)
    obtido = [(x["kind"], x["amount_cents"], x["category"]) for x in r.registrados]
    assert len(obtido) == len(esperado), (r.decisao, r.texto)
    for (tipo, centavos, cat), (t, c, k) in zip(esperado, obtido):
        assert (t, c) == (tipo, centavos), r.texto
        assert cat is None or k == cat, r.texto


NAO_GRAVA = [
    "apaga o uber", "apaga o netflix", "exclui o último lançamento", "desfaz o último", "remove o gasto de 30",
    "ignora o netflix", "limpa o netflix", "desconsidera o netflix", "tira fora o netflix", "some com o netflix",
    "corrige o último lançamento", "edita o valor", "muda o netflix", "errei o valor", "altera o valor do uber",
    "quanto gastei esse mês?", "e o uber de 30?", "quanto foi o uber de 30?", "posso gastar 300?",
    "o que é Selic?", "comprei 2 pães", "não gastei nada hoje", "oi",
]


@pytest.mark.parametrize("frase", NAO_GRAVA)
def test_nao_grava_nem_apaga(frase):
    o = _otto(semear=True)
    antes = {x["id"] for x in o.armazem.listar()}
    r, _ = o.responder(frase, Estado(), HOJE)
    assert r.registrados == [], r.texto
    assert {x["id"] for x in o.armazem.listar()} == antes, r.texto


def test_edicao_nao_termina_em_pergunta_sem_pendencia():
    r, e = _otto(semear=True).responder("corrige o último lançamento", Estado(), HOJE)
    assert e.pendencia is None and not r.texto.rstrip().endswith("?"), r.texto


def test_quantidade_depois_valor_grava_com_descricao():
    o = _otto()
    _, e = o.responder("comprei 2 pães", Estado(), HOJE)
    r, _ = o.responder("10", e, HOJE)
    assert [(x["amount_cents"], x["description"].lower()) for x in r.registrados] == [(1000, "pães")]


# Bateria do revisor: o que gravava no 72c7a54 e segue gravando (None = só confere que gravou).
GRAVA_REVISOR = [
    ("paguei 20 paus no uber", 2000), ("gastei 20 paus", 2000), ("gastei 15 pratas no lanche", 1500),
    ("gastei 10 dólares no app", 1000), ("paguei 20 mangos de gasolina", 2000), ("comprei 2 pizzas de 40", 4000),
    ("comprei 20 muda de planta", 2000),
    ("comprei uma muda por 20", 2000), ("paguei 300 da fatura de dezembro de 2025", None),
    ("paguei 1500 em 2 vezes", 150000), ("gastei 18 reais hoje", 1800), ("gastei 1200 em 2025", 120000), ("paguei 2000 para 2026", 200000), ("paguei 15 lucas", 1500),
    ("gastei 15 varias vezes no uber", 1500),
    ("gastei 20 meus no lanche", 2000), ("torrei 200 no shopping", 20000), ("paguei 8 de 2 cafés", None),
    ("comprei 6 cervejas de 5", 500), ("gastei 50 no mercado e errei o caminho", 5000),
    ("errei, gastei 30 no uber", 3000), ("gastei 30 no uber e muda o netflix", 3000),
    ("gastei 20 no mercado pra minha mãe", 2000), ("paguei 100 de condomínio dia 10", 10000),
    ("gastei 15 em 3 dias", 1500), ("paguei 9,90 no spotify", 990),
    ("paguei 39.90 de netflix", 3990), ("gastei 1k no mercado", 100000), ("gastei 20 conto no bar", 2000),
    ("gastei 15 pila", 1500), ("gastei 50 golpinhos", 5000), ("paguei 10 euros", 1000), ("paguei 10 dólares", 1000),
    ("gastei 12 ontem", 1200), ("gastei 20 tudo no bar", 2000),
    ("gastei 20 domingo", 2000), 
]


@pytest.mark.parametrize("frase,centavos", GRAVA_REVISOR, ids=[g[0] for g in GRAVA_REVISOR])
def test_revisor_continua_gravando(frase, centavos):
    r, _ = _otto().responder(frase, Estado(), HOJE)
    assert len(r.registrados) == 1, (r.decisao, r.texto)
    assert centavos is None or r.registrados[0]["amount_cents"] == centavos, r.texto


# Não gravavam no 72c7a54 (perguntas, números ambíguos, comandos); seguem sem gravar nem apagar.
NAO_GRAVA_REVISOR = [
    "gastei 10 cervejas", "comprei 4 pneus", "gastei 20 temers", "gastei 20 sabados", "comprei 2 cafés",
    "paguei 20 marcos pelo frete", "paguei 45 limpa fossa", "comprei 15 limpa vidro",
    "gastei 12 com 3 pessoas no ifood", "gastei 30 com 2 amigos", "gastei 50 em 2 pizzas",
    "gastei 20 tira manchas", "paguei 300 de ipva 2026", "comprei um carro 2020 por 30000",
    "gastei 30 c 2 amigos no bar", "comprei 3 coxinhas por 12", "gastei 40 com 4 cervejas",
    "gastei 30 no uber e apaga o netflix", "vale a pena mudar o plano da academia?",
    "o que muda se eu cortar o ifood?", "quero mudar meu orçamento de lazer", "ignora", "ignora isso", "desconsidera",
    "limpa tudo", "gastei 25 dia 12/11 no posto", "comprei 4 pneus por 1200", "gastei 60 em 3 livros",
    "devo mudar de operadora de celular?", "como mudar meus hábitos no ifood?", "quero alterar minha meta",
    "mudar o plano de saúde vale a pena?", "o valor do aluguel vai mudar, o que faço?", "como faço pra corrigir um gasto?",
    "quanto muda meu saldo se eu gastar 300?",
]


@pytest.mark.parametrize("frase", NAO_GRAVA_REVISOR)
def test_revisor_continua_sem_gravar(frase):
    o = _otto(semear=True)
    antes = {x["id"] for x in o.armazem.listar()}
    r, _ = o.responder(frase, Estado(), HOJE)
    assert r.registrados == [], r.texto
    assert {x["id"] for x in o.armazem.listar()} == antes, r.texto


@pytest.mark.parametrize("frase", [
    "vale a pena mudar o plano da academia?", "o que muda se eu cortar o ifood?",
    "como mudar meus hábitos no ifood?", "quero mudar meu orçamento de lazer"])
def test_pergunta_com_mudar_nao_vira_edicao(frase):
    r, _ = _otto(semear=True).responder(frase, Estado(), HOJE)
    assert r.texto != respostas.EDICAO
