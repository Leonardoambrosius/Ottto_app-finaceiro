import json
import re
from pathlib import Path

import pytest

from otto_ia.entidades import Lexico

RAIZ = Path(__file__).resolve().parents[1]
CATEGORIES_TS = RAIZ.parent / "src" / "lib" / "categories.ts"


# Espelha GASTO_CATEGORIES + ENTRADA_CATEGORIES de src/lib/categories.ts (fora do pacote do núcleo).
CATEGORIAS_APP = [
    "Moradia", "Mercado e comida", "Restaurantes e delivery", "Transporte", "Saúde", "Educação", "Lazer",
    "Assinaturas", "Contas da casa", "Compras", "Outros",
    "Salário", "Trabalho extra", "Presente", "Outros ganhos",
]
# formas de pagamento do app (METHODS, exceto nao_informado)
PAGAMENTOS_APP = {"pix", "cartao_credito", "cartao_debito", "dinheiro", "boleto", "outro"}


def _lista_ts(nome: str, fonte: str) -> list[str]:
    bloco = re.search(rf"{nome} = \[(.*?)\] as const", fonte, re.S).group(1)
    return re.findall(r'"([^"]+)"', bloco)


def _lexico(nome: str) -> dict:
    return json.loads((RAIZ / "dados" / nome).read_text(encoding="utf-8"))


def test_todas_as_categorias_do_app_estao_no_lexico():
    assert len(CATEGORIAS_APP) == 15
    assert [c for c in CATEGORIAS_APP if c not in _lexico("lexico_categorias.json")] == []


def test_formas_de_pagamento_do_app_estao_no_lexico():
    assert PAGAMENTOS_APP <= set(_lexico("lexico_pagamento.json"))


@pytest.mark.skipif(not CATEGORIES_TS.exists(), reason="src/ fora do pacote")
def test_lista_fixa_de_categorias_espelha_o_categories_ts():
    fonte = CATEGORIES_TS.read_text(encoding="utf-8")
    assert sorted(CATEGORIAS_APP) == sorted(_lista_ts("GASTO_CATEGORIES", fonte) + _lista_ts("ENTRADA_CATEGORIES", fonte))


@pytest.mark.skipif(not CATEGORIES_TS.exists(), reason="src/ fora do pacote")
def test_lista_fixa_de_pagamentos_espelha_o_categories_ts():
    fonte = CATEGORIES_TS.read_text(encoding="utf-8")
    chaves = set(re.findall(r"^\s+(\w+): \"", re.search(r"METHODS = \{(.*?)\} as const", fonte, re.S).group(1), re.M))
    assert PAGAMENTOS_APP == {c for c in chaves if c != "nao_informado"}


def test_loader_ignora_chaves_com_underscore(tmp_path):
    (tmp_path / "lexico_categorias.json").write_text(
        json.dumps({"_autoria": "x", "Transporte": ["uber"]}), encoding="utf-8")
    (tmp_path / "lexico_pagamento.json").write_text(
        json.dumps({"_autoria": "x", "pix": ["pix"]}), encoding="utf-8")
    lex = Lexico.carregar(tmp_path)
    assert lex.categorias == {("uber",): ["Transporte"]}
    assert lex.pagamentos == {("pix",): "pix"}



def test_nome_de_cada_categoria_e_palavra_dela():
    from otto_ia.preprocessamento import preprocessar
    lex = json.loads((RAIZ / "dados" / "lexico_categorias.json").read_text(encoding="utf-8"))
    faltam = [c for c, p in lex.items() if not c.startswith("_") and preprocessar(c).normalizado not in p]
    assert faltam == []
