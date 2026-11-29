import json
from pathlib import Path

import pytest

from otto_ia.conhecimento import LIMIAR_KB, BaseConhecimento
from otto_ia.preprocessamento import preprocessar

CAMINHO = Path(__file__).resolve().parents[1] / "dados" / "conhecimento.jsonl"
CINCO = ["selic", "pix", "golpes", "mei", "reserva-emergencia"]


def norm(t):
    return preprocessar(t).normalizado


@pytest.fixture(scope="module")
def base():
    return BaseConhecimento.carregar(CAMINHO)


def itens():
    return [json.loads(l) for l in CAMINHO.read_text(encoding="utf-8").splitlines() if l.strip()]


@pytest.mark.parametrize("iid", CINCO)
def test_variacao_recupera_o_item_certo_em_top1(base, iid):
    item = next(i for i in itens() if i["id"] == iid)
    for variacao in item["variacoes"]:
        achado, score = base.buscar(norm(variacao))[0]
        assert achado["id"] == iid and score >= LIMIAR_KB


@pytest.mark.parametrize("pergunta,iid", [
    ("quanto devo guardar de reserva de emergencia", "reserva-emergencia"),
    ("como evitar golpes no pix", "golpes"),
    ("vale a pena parcelar sem juros", "parcelamento-sem-juros"),
    ("o que e fgc", "fgc"),
])
def test_reformulacao_fora_da_base_tambem_acerta(base, pergunta, iid):
    achado, score = base.buscar(norm(pergunta))[0]
    assert achado["id"] == iid and score >= LIMIAR_KB


@pytest.mark.parametrize("fora", ["quem ganhou o jogo ontem", "qual a previsao do tempo amanha", "me conta uma piada"])
def test_fora_do_assunto_fica_abaixo_do_limiar(base, fora):
    assert base.buscar(norm(fora))[0][1] < LIMIAR_KB


def test_buscar_devolve_k_itens_distintos_ordenados(base):
    r = base.buscar(norm("como funciona o cartao de credito"), k=3)
    assert len(r) == 3
    assert len({i["id"] for i, _ in r}) == 3
    scores = [s for _, s in r]
    assert scores == sorted(scores, reverse=True)
    assert r[0][0]["id"] == "cartao-credito"


def test_consulta_vazia_nao_quebra(base):
    assert base.buscar("") == []
    assert base.buscar("   ") == []


def test_resultado_traz_resposta_e_fonte(base):
    item, _ = base.buscar(norm("o que e selic"))[0]
    assert item["resposta"] and item["fonte"]


def test_base_vazia_reprova(tmp_path):
    p = tmp_path / "k.jsonl"
    p.write_text("\n", encoding="utf-8")
    with pytest.raises(ValueError):
        BaseConhecimento.carregar(p)


def test_limiar_kb_vem_de_fonte_unica():
    from otto_ia.classificador import LIMIARES_PADRAO, carregar_limiares
    assert LIMIAR_KB == LIMIARES_PADRAO["LIMIAR_KB"] == carregar_limiares(None)["LIMIAR_KB"]
