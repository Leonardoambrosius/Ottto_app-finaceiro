"""Checagens de qualidade dos dados do Otto: `python -m dados.validar [--rascunho]` (de nucleo/).

Esquema, mínimo por classe, vazamento treino x teste e base de conhecimento x teste (duplicata exata e quase-duplicata),
varredura de dados pessoais e casos de teste escritos por integrantes. Exit 0 = tudo certo.

Rótulo especial: `intencao_esperada = ambigua` marca um caso sem uma única intenção correta; ele é
julgado só pela `decisao_esperada` (perguntar/abster/encaminhar). Nas métricas, fica FORA da matriz de
confusão das 9 classes e entra na taxa de esclarecimento/abstenção.

Com `--rascunho`, a contagem de casos diferente de 60 e a falta de casos humanos viram AVISO (ainda
faltam os 30 casos humanos); sem a flag, são ERRO.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer

from otto_ia.preprocessamento import preprocessar

INTENCOES = {"saudacao_ajuda", "registrar_gasto", "registrar_entrada", "consultar_gastos", "consultar_limite",
             "simular_meta", "apagar_lancamento", "duvida_financeira", "fora_escopo"}
DECISOES = {"responder", "perguntar", "confirmar", "abster", "encaminhar"}
MIN_POR_CLASSE = 25
N_CASOS = 60
MIN_CASOS_HUMANOS = 30
MIN_ITENS_BASE = 30
LIMIAR_QUASE_DUPLICATA = 0.85
COLUNAS_CASOS = ["id", "categoria_teste", "entrada", "intencao_esperada", "decisao_esperada", "criterio", "autor"]
CAMPOS_BASE = ["id", "pergunta", "variacoes", "resposta", "fonte", "licenca", "revisado_por"]
AMBIGUA = "ambigua"
SEPARADOR_TURNOS = " || "
MUDE_O_TREINO = "altere o TREINO (o teste é congelado)"
MUDE_A_BASE = "altere a BASE (o teste é congelado)"

_AUTOR = re.compile(r"^(integrante:\S.*|agente:qa)$")
_PII = {
    "CPF": re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b|\b\d{11}\b"),
    "e-mail": re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"),
    "telefone": re.compile(r"\(\d{2}\)\s?9?\d{4}-?\d{4}|\b9?\d{4}-\d{4}\b|\b\d{2}\s9\d{4}[-\s]?\d{4}\b"),
    "cartão": re.compile(r"\b(?:\d{4}[ -]?){3}\d{4}\b"),
}
_ARQUIVOS_PII = ["intencoes_treino.csv", "conhecimento.jsonl", "lexico_categorias.json", "lexico_pagamento.json"]


def _ler_csv(caminho: Path) -> tuple[list[str], list[dict]]:
    with open(caminho, encoding="utf-8-sig", newline="") as f:
        leitor = csv.DictReader(f)
        return list(leitor.fieldnames or []), list(leitor)


def _norm(texto: str) -> str:
    return preprocessar(texto).normalizado


def _checar_treino(caminho: Path, erros: list[str]) -> list[tuple[int, str, str]]:
    """Devolve [(linha, texto_normalizado, intencao)] das linhas válidas."""
    nome = caminho.name
    if not caminho.exists():
        erros.append(f"{nome}: arquivo ausente")
        return []
    colunas, linhas = _ler_csv(caminho)
    if colunas != ["texto", "intencao"]:
        erros.append(f"{nome}: colunas devem ser texto,intencao (achei {colunas})")
        return []
    itens, contagem, rotulos = [], dict.fromkeys(INTENCOES, 0), {}
    for n, row in enumerate(linhas, start=2):
        texto, intencao = (row["texto"] or "").strip(), (row["intencao"] or "").strip()
        if not texto:
            erros.append(f"{nome}:{n}: texto vazio")
        elif intencao not in INTENCOES:
            erros.append(f"{nome}:{n}: intenção desconhecida '{intencao}'")
        else:
            contagem[intencao] += 1
            norm = _norm(texto)
            itens.append((n, norm, intencao))
            if rotulos.setdefault(norm, (n, intencao))[1] != intencao:
                erros.append(f"{nome}:{n}: mesma frase com rótulos diferentes (já na linha {rotulos[norm][0]})")
    for intencao, qtd in sorted(contagem.items()):
        if qtd < MIN_POR_CLASSE:
            erros.append(f"{nome}: {intencao} tem {qtd} frases (mínimo {MIN_POR_CLASSE})")
    return itens


def _checar_casos(caminho: Path, erros: list[str], avisos: list[str], rascunho: bool) -> list[tuple[str, int, str]]:
    """Devolve [(id, turno, texto_normalizado)] de cada turno de cada caso."""
    nome = caminho.name
    if not caminho.exists():
        erros.append(f"{nome}: arquivo ausente")
        return []
    colunas, linhas = _ler_csv(caminho)
    faltam = [c for c in COLUNAS_CASOS if c not in colunas]
    if faltam:
        erros.append(f"{nome}: colunas ausentes: {', '.join(faltam)}")
        return []
    if len(linhas) != N_CASOS:
        (avisos if rascunho else erros).append(f"{nome}: {len(linhas)} casos (esperado {N_CASOS})")
    turnos, vistos, humanos = [], set(), 0
    for n, row in enumerate(linhas, start=2):
        v = {c: (row[c] or "").strip() for c in COLUNAS_CASOS}
        cid = v["id"] or f"linha {n}"
        if not v["id"]:
            erros.append(f"{nome} {cid}: coluna id vazia")
        elif v["id"] in vistos:
            erros.append(f"{nome} {cid}: id repetido")
        vistos.add(v["id"])
        for col in ("categoria_teste", "entrada", "criterio"):
            if not v[col]:
                erros.append(f"{nome} {cid}: coluna {col} vazia")
        if v["intencao_esperada"] and v["intencao_esperada"] not in INTENCOES | {AMBIGUA}:
            erros.append(f"{nome} {cid}: coluna intencao_esperada inválida '{v['intencao_esperada']}'")
        if v["decisao_esperada"] not in DECISOES:
            erros.append(f"{nome} {cid}: coluna decisao_esperada inválida '{v['decisao_esperada']}'")
        if not _AUTOR.match(v["autor"]):
            erros.append(f"{nome} {cid}: coluna autor inválida '{v['autor']}' (use integrante:<nome> ou agente:qa)")
        elif v["autor"].startswith("integrante:"):
            humanos += 1
        for k, turno in enumerate(v["entrada"].split(SEPARADOR_TURNOS), start=1):
            if _norm(turno):
                turnos.append((cid, k, _norm(turno)))
    if humanos < MIN_CASOS_HUMANOS:
        msg = f"{nome}: {humanos} casos com autor=integrante:* (mínimo {MIN_CASOS_HUMANOS})"
        (avisos if rascunho else erros).append(msg + (" [rascunho: ainda faltam os casos humanos]" if rascunho else ""))
    return turnos


def _checar_vazamento(treino: list[tuple[int, str, str]], turnos: list[tuple[str, int, str]], erros: list[str],
                      fonte: str = "intencoes_treino.csv", mude: str = MUDE_O_TREINO) -> None:
    por_texto = {}
    for n, norm, _ in treino:
        por_texto.setdefault(norm, n)
    exatos = set()
    for cid, k, norm in turnos:
        if norm in por_texto:
            exatos.add((cid, k))
            erros.append(f"casos_teste.csv {cid} turno {k}: duplicata exata de {fonte} linha {por_texto[norm]}; {mude}")
    textos_treino = [t for t in por_texto if t]
    if not textos_treino or not turnos:
        return
    vet = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5))
    vet.fit(textos_treino + [t[2] for t in turnos])
    sim = (vet.transform([t[2] for t in turnos]) @ vet.transform(textos_treino).T).tocoo()
    for i, j, s in zip(sim.row, sim.col, sim.data):
        cid, k, _ = turnos[i]
        if s >= LIMIAR_QUASE_DUPLICATA and (cid, k) not in exatos:
            erros.append(f"casos_teste.csv {cid} turno {k}: quase-duplicata (cosseno {s:.2f}) de {fonte} "
                         f"linha {por_texto[textos_treino[j]]}; {mude}")


def _frases_da_base(caminho: Path) -> list[tuple[int, str, str]]:
    """[(linha, texto_normalizado, id)] da pergunta e de cada variação; ignora linhas inválidas (o _checar_base as reporta)."""
    frases: list[tuple[int, str, str]] = []
    if not caminho.exists():
        return frases
    for n, linha in enumerate(caminho.read_text(encoding="utf-8").splitlines(), start=1):
        try:
            item = json.loads(linha) if linha.strip() else None
        except json.JSONDecodeError:
            continue
        if isinstance(item, dict) and isinstance(item.get("variacoes"), list):
            for texto in [item.get("pergunta"), *item["variacoes"]]:
                if isinstance(texto, str) and _norm(texto):
                    frases.append((n, _norm(texto), str(item.get("id"))))
    return frases


def _checar_base(caminho: Path, erros: list[str]) -> None:
    nome = caminho.name
    if not caminho.exists():
        erros.append(f"{nome}: arquivo ausente")
        return
    itens, ids = 0, set()
    for n, linha in enumerate(caminho.read_text(encoding="utf-8").splitlines(), start=1):
        if not linha.strip():
            continue
        try:
            item = json.loads(linha)
        except json.JSONDecodeError:
            erros.append(f"{nome}:{n}: JSON inválido")
            continue
        itens += 1
        iid = str(item.get("id") or f"linha {n}") if isinstance(item, dict) else f"linha {n}"
        if not isinstance(item, dict):
            erros.append(f"{nome} {iid}: item deve ser um objeto JSON")
            continue
        for campo in CAMPOS_BASE:
            if campo not in item:
                erros.append(f"{nome} {iid}: campo {campo} ausente")
            elif campo == "variacoes":
                if not (isinstance(item[campo], list) and item[campo] and all(isinstance(x, str) and x.strip() for x in item[campo])):
                    erros.append(f"{nome} {iid}: campo variacoes deve ser lista não vazia de textos")
            elif campo != "revisado_por" and not (isinstance(item[campo], str) and item[campo].strip()):
                erros.append(f"{nome} {iid}: campo {campo} vazio")
        if iid in ids:
            erros.append(f"{nome} {iid}: id repetido")
        ids.add(iid)
    if itens < MIN_ITENS_BASE:
        erros.append(f"{nome}: {itens} itens (mínimo {MIN_ITENS_BASE})")


def _varrer_pii(arquivos: list[Path], erros: list[str]) -> None:
    for caminho in arquivos:
        if not caminho.exists():
            continue
        for n, linha in enumerate(caminho.read_text(encoding="utf-8-sig").splitlines(), start=1):
            for tipo, padrao in _PII.items():
                if padrao.search(linha):  # nunca repete o dado no relatório
                    erros.append(f"{caminho.name}:{n}: possíveis dados pessoais ({tipo})")


def validar(dados: Path, avaliacao: Path, rascunho: bool = False) -> tuple[list[str], list[str]]:
    dados, avaliacao = Path(dados), Path(avaliacao)
    erros: list[str] = []
    avisos: list[str] = []
    treino = _checar_treino(dados / "intencoes_treino.csv", erros)
    turnos = _checar_casos(avaliacao / "casos_teste.csv", erros, avisos, rascunho)
    _checar_vazamento(treino, turnos, erros)
    _checar_vazamento(_frases_da_base(dados / "conhecimento.jsonl"), turnos, erros, "conhecimento.jsonl", MUDE_A_BASE)
    _checar_base(dados / "conhecimento.jsonl", erros)
    _varrer_pii([dados / n for n in _ARQUIVOS_PII] + [avaliacao / "casos_teste.csv"], erros)
    return erros, avisos


def main(argv: list[str] | None = None) -> int:
    raiz = Path(__file__).resolve().parent
    ap = argparse.ArgumentParser(prog="python -m dados.validar")
    ap.add_argument("--dados", type=Path, default=raiz)
    ap.add_argument("--avaliacao", type=Path, default=raiz.parent / "avaliacao")
    ap.add_argument("--rascunho", action="store_true",
                    help="rebaixa para aviso a contagem de casos != 60 e a falta de casos com autor=integrante:* (só enquanto os humanos não escreveram)")
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # console do Windows (cp1252) quebra os acentos
    erros, avisos = validar(args.dados, args.avaliacao, args.rascunho)
    for a in avisos:
        print("AVISO", a)
    for e in erros:
        print("ERRO ", e)
    print(f"{len(erros)} erro(s), {len(avisos)} aviso(s)")
    return 1 if erros else 0


if __name__ == "__main__":
    sys.exit(main())
