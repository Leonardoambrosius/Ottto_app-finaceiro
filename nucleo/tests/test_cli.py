from datetime import date

import pytest

from otto_ia.cli import main
from otto_ia.pipeline import Otto

HOJE = date(2026, 11, 27)


@pytest.fixture(scope="module")
def otto(tmp_path_factory):
    return Otto.padrao(hoje=HOJE, pasta_local=tmp_path_factory.mktemp("local"))


def rodar(otto, falas, *args):
    it = iter(falas)
    saida = []
    main(["--hoje", "2026-11-27", *args], entrada=lambda _p: next(it), saida=saida.append, otto=otto)
    return "\n".join(saida)


def test_sair_encerra_sem_consumir_mais_entrada(otto):
    saida = rodar(otto, ["sair", "gastei 10 no mercado"])
    assert "mercado" not in saida


def test_fim_de_entrada_encerra(otto):
    assert rodar(otto, []) is not None  # StopIteration/EOF não propaga


def test_mostra_resposta_sem_trilha_por_padrao(otto):
    saida = rodar(otto, ["gastei 12 reais no mercado", "sair"])
    assert "Otto:" in saida
    assert "preprocessamento" not in saida


def test_trilha_mostra_etapas_em_ordem(otto):
    saida = rodar(otto, ["gastei 12 reais no mercado", "sair"], "--trilha")
    pos = [saida.index(f"[{e}]") for e in ("preprocessamento", "entidades", "classificador", "acao", "decisao")]
    assert pos == sorted(pos)
