"""Avaliação (T-002 etapa 5): roda casos_teste.csv e mede intenção, ponta a ponta, abstenção etc.

Uso: python -m avaliacao.avaliar --saida avaliacao/resultados/v1 [--modelo hibrido|classificador|baseline]
Sem --modelo roda os três: hibrido em SAIDA/, os outros em SAIDA/<modelo>/, e preenche a aba Comparação.
- hibrido: Otto completo (classificador + regras + ações). baseline: o mesmo pipeline com BaselinePalavras.
- classificador: só ClassificadorIntencao + limiares (sem entidades, regras nem ações): `registra:`/`contem:` falham
  por construção, então ponta a ponta, encaminhamento e acurácia por autor ficam "n/a" (null no JSON); compare os
  modelos pela acurácia de intenção e pela acurácia de decisão.
Multi-turno (` || `): decisão e critério vêm do último turno; a intenção conta só o 1º turno (o que abre o pedido).
Critérios: `contem:X` casa por fronteira de palavra/número ("10 meses" não casa em "110 meses");
`registra:valor|categoria|data[|tipo]` confere o tipo (gasto/entrada) só quando o 4º campo vem no critério.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import tempfile
from datetime import date
from pathlib import Path

from openpyxl import Workbook

from otto_ia.armazem import Armazem
from otto_ia.baseline import BaselinePalavras
from otto_ia.classificador import ClassificadorIntencao, carregar_exemplos
from otto_ia.conhecimento import BaseConhecimento
from otto_ia.dialogo import Limiares
from otto_ia.entidades import Lexico
from otto_ia.pipeline import RAIZ, Otto
from otto_ia.preprocessamento import preprocessar
from otto_ia.tipos import Estado

HOJE = date(2026, 11, 27)
ABST = "(abstenção)"
MODELOS = ("hibrido", "classificador", "baseline")
CSV_PADRAO = RAIZ / "avaliacao" / "casos_teste.csv"
CHAVES_COMPARACAO = ["acuracia_intencao", "acuracia_ponta_a_ponta", "taxa_abstencao", "taxa_encaminhamento",
                     "taxa_esclarecimento", "recuperacao_top1_acima_limiar", "recuperacao_top1_n", "acuracia_decisao",
                     "acuracia_decisao_n"]
# decisões que os 3 modelos conseguem produzir: base justa da acurácia de decisão (o classificador não encaminha nem confirma)
DECISOES_COMPARAVEIS = ("responder", "perguntar", "abster")
NA = "n/a"


def julgar_criterio(criterio: str, texto: str, novos: list[dict], mudou: bool) -> tuple[bool, str]:
    """`novos`: lançamentos criados no caso; `mudou`: o armazém foi alterado (criou ou apagou)."""
    criterio = criterio.strip()
    if criterio == "sem_escrita":
        return (not mudou, "" if not mudou else "escreveu no armazém")
    if criterio.startswith("contem:"):
        alvo = criterio[7:].strip()
        ok = re.search(rf"(?<!\w){re.escape(alvo.casefold())}(?!\w)", texto.casefold()) is not None
        return ok, "" if ok else f"resposta não contém '{alvo}'"
    if criterio.startswith("registra:"):
        esp = sorted(tuple(p.strip() for p in item.split("|")) for item in criterio[9:].split(";") if item.strip())
        obt = sorted((str(n["amount_cents"]), n["category"], n["occurred_on"], n.get("kind", "")) for n in novos)
        # item com 4º campo confere o tipo; com 3, não (aceita mistura)
        ok = len(esp) == len(obt) and all(e[:3] == o[:3] and (len(e) < 4 or e[3] == o[3]) for e, o in zip(esp, obt))
        return ok, "" if ok else f"esperava registrar {esp}, registrou {obt}"
    raise ValueError(f"formato de critério desconhecido: {criterio!r}")


def _r(x):
    return None if x is None else round(x, 4)


def calcular_metricas(res: list[dict], modelo: str | None = None) -> dict:
    n = len(res)
    cls = [r for r in res if r["esperado"] != "ambigua"]
    classes = sorted({r["esperado"] for r in cls} | {r["obtido"] for r in cls if r["obtido"] != ABST})
    matriz = {c: dict.fromkeys([*classes, ABST], 0) for c in sorted({r["esperado"] for r in cls})}
    for r in cls:
        matriz[r["esperado"]][r["obtido"]] += 1
    por_classe = {}
    for c in classes:
        tp = matriz.get(c, {}).get(c, 0)
        prev = sum(linha[c] for linha in matriz.values())
        real = sum(matriz.get(c, {}).values())
        p = tp / prev if prev else None
        rc = tp / real if real else None
        f1 = (2 * p * rc / (p + rc) if p + rc else 0.0) if p is not None and rc is not None else None
        por_classe[c] = {"precisao": _r(p), "recall": _r(rc), "f1": _r(f1), "suporte": real}

    def taxa(d):
        return _r(sum(r["decisao"] == d for r in res) / n) if n else None

    autores: dict[str, list[bool]] = {}
    for r in res:
        autores.setdefault(r["autor"], []).append(bool(r["passou"]))
    kb = [r["kb_acima_limiar"] for r in res if r["esperado"] == "duvida_financeira" and r["kb_acima_limiar"] is not None]
    comp = [r for r in res if r["decisao_esperada"] in DECISOES_COMPARAVEIS]
    sem_acao = modelo == "classificador"  # sem ações/regras: estas métricas seriam por construção
    return {
        "n_casos": n,
        "acuracia_intencao": _r(sum(r["esperado"] == r["obtido"] for r in cls) / len(cls)) if cls else None,
        "acuracia_ponta_a_ponta": None if sem_acao or not n else _r(sum(bool(r["passou"]) for r in res) / n),
        "taxa_abstencao": taxa("abster"),
        "taxa_encaminhamento": None if sem_acao else taxa("encaminhar"),
        "taxa_esclarecimento": taxa("perguntar"),
        # shortcut: sem gabarito de item da base nos casos, mede só se o top-1 passa de LIMIAR_KB; melhorar com coluna de item esperado
        "recuperacao_top1_acima_limiar": _r(sum(kb) / len(kb)) if kb else None,
        "recuperacao_top1_n": len(kb),
        "acuracia_decisao": _r(sum(r["decisao"] == r["decisao_esperada"] for r in comp) / len(comp)) if comp else None,
        "acuracia_decisao_n": len(comp),
        "acuracia_por_autor": {a: {"n": len(v), "acuracia": None if sem_acao else _r(sum(v) / len(v))}
                               for a, v in sorted(autores.items())},
        "matriz": matriz,
        "por_classe": por_classe,
    }


class _Montagem:
    """Peças caras (treino, base, léxico) criadas uma vez; armazém novo por caso."""

    def __init__(self, modelo: str, dados: Path):
        exemplos = carregar_exemplos(dados / "intencoes_treino.csv")
        self.modelo = modelo
        self.clf = (BaselinePalavras if modelo == "baseline" else ClassificadorIntencao).treinar(exemplos)
        self.base = BaseConhecimento.carregar(dados / "conhecimento.jsonl")
        self.lexico = Lexico.carregar(dados)
        self.limiares = Limiares.carregar(dados / "limiares.json")

    def turno_classificador(self, texto: str) -> tuple[str, str | None, float]:
        i = self.clf.prever(preprocessar(texto).normalizado)
        lim = self.limiares
        if i.confianca < lim.abster:
            return "abster", i.nome, i.confianca
        margem = i.top3[0][1] - i.top3[1][1] if len(i.top3) > 1 else 1.0
        if i.confianca < lim.intencao or margem < lim.margem:
            return "perguntar", i.nome, i.confianca
        return "responder", i.nome, i.confianca


def _rodar_caso(m: _Montagem, caso: dict, hoje: date, pasta_tmp: Path) -> dict:
    arm = Armazem(None)
    arm.semear(hoje)
    antes = {t["id"] for t in arm.listar()}
    turnos = [t.strip() for t in caso["entrada"].split(" || ")]
    saidas = []  # (texto, decisao, intencao, conf)
    if m.modelo == "classificador":
        for t in turnos:
            d, i, c = m.turno_classificador(t)
            saidas.append(("", d, i, c))
    else:
        otto = Otto(arm, m.clf, m.base, m.lexico, m.limiares, pasta_tmp / f"enc_{caso['id']}.jsonl")
        estado = Estado()
        for t in turnos:
            r, estado = otto.responder(t, estado, hoje)
            saidas.append((r.texto, r.decisao, r.intencao, r.confianca))
    esp = caso["intencao_esperada"]
    escolhida = saidas[0]  # a intenção é a do 1º turno, que abre o pedido
    texto, decisao, _, _ = saidas[-1]
    obtido = ABST if escolhida[1] == "abster" or not escolhida[2] else escolhida[2]  # abstenção do MESMO turno da intenção
    depois = arm.listar()
    novos = [t for t in depois if t["id"] not in antes]
    mudou = bool(novos) or len(depois) != len(antes)
    ok_crit, motivo = julgar_criterio(caso["criterio"], texto, novos, mudou)
    ok_dec = decisao == caso["decisao_esperada"]
    motivos = [x for x in (motivo, "" if ok_dec else f"decisão {decisao}, esperava {caso['decisao_esperada']}") if x]
    busca = m.base.buscar(preprocessar(turnos[-1]).normalizado, k=1)
    return {
        "caso": caso["id"], "categoria_teste": caso["categoria_teste"], "autor": caso["autor"],
        "entrada": caso["entrada"], "criterio": caso["criterio"], "esperado": esp,
        "decisao_esperada": caso["decisao_esperada"], "resposta": " || ".join(s[0] for s in saidas),
        "obtido": obtido, "confianca": round(escolhida[3], 4), "decisao": decisao,
        "passou": None if m.modelo == "classificador" and not caso["criterio"].strip() == "sem_escrita"
        else ok_crit and ok_dec, "motivo": "; ".join(motivos),
        "kb_acima_limiar": bool(busca and busca[0][1] >= m.limiares.kb),
    }


def _na(v):
    return NA if v is None else v


def _planilha(pasta: Path, res: list[dict], met: dict, comparacao: dict[str, dict]) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Casos"
    cab = ["caso", "categoria_teste", "autor", "entrada", "criterio", "esperado", "decisao_esperada", "resposta",
           "obtido", "confianca", "decisao", "passou", "motivo"]
    ws.append(cab)
    for _l in [[_na(r[c]) if c == "passou" else r[c] for c in cab] for r in res]:
        ws.append(_l)
    wm = wb.create_sheet("Métricas")
    wm.append(["métrica", "valor"])
    for k, v in met.items():
        if k == "acuracia_por_autor":
            for _l in [[f"acurácia ponta a ponta ({a})", _na(d["acuracia"])] for a, d in v.items()]:
                wm.append(_l)
        elif k == "por_classe":
            for c, d in v.items():
                wm.append([f"{c}: precisão / recall / F1 / suporte",
                           f"{d['precisao']} / {d['recall']} / {d['f1']} / {d['suporte']}"])
        elif k != "matriz":
            wm.append([k, _na(v)])
    wx = wb.create_sheet("Matriz")
    colunas = list(next(iter(met["matriz"].values()))) if met["matriz"] else [ABST]
    wx.append(["esperado \\ obtido", *colunas])
    for _l in [[c, *linha.values()] for c, linha in met["matriz"].items()]:
        wx.append(_l)
    wc = wb.create_sheet("Comparação")
    presentes = [m for m in MODELOS if m in comparacao]
    wc.append(["métrica", *presentes])
    for _l in [[k, *[_na(comparacao[m].get(k)) for m in presentes]] for k in CHAVES_COMPARACAO]:
        wc.append(_l)
    wc.append([])
    wc.append(["nota", "classificador: sem entidades, regras nem ações; ponta a ponta e encaminhamento são n/a por "
               "construção. Compare os 3 modelos por acuracia_intencao e acuracia_decisao (só decisões "
               "responder/perguntar/abster; n em acuracia_decisao_n). recuperacao_top1_n = casos duvida_financeira usados."])
    pasta.mkdir(parents=True, exist_ok=True)
    wb.save(pasta / "planilha_testes.xlsx")


def _ler_casos(caminho: Path) -> list[dict]:
    with open(caminho, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def avaliar(caminho_csv: Path, saida: Path, modelo: str, hoje: date = HOJE,
            comparacao: dict[str, dict] | None = None, dados: Path | None = None) -> dict:
    if modelo not in MODELOS:
        raise ValueError(f"modelo desconhecido: {modelo}")
    m = _Montagem(modelo, Path(dados) if dados else RAIZ / "dados")
    with tempfile.TemporaryDirectory() as tmp:
        res = [_rodar_caso(m, c, hoje, Path(tmp)) for c in _ler_casos(caminho_csv)]
    met = calcular_metricas(res, modelo)
    saida = Path(saida)
    saida.mkdir(parents=True, exist_ok=True)
    with open(saida / "resultados.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        cab = ["caso", "entrada", "criterio", "esperado", "decisao_esperada", "resposta", "obtido", "confianca",
               "decisao", "passou", "motivo"]
        w.writerow(cab)
        w.writerows([[_na(r[c]) if c == "passou" else r[c] for c in cab] for r in res])
    (saida / "metricas.json").write_text(json.dumps({"modelo": modelo, **met}, ensure_ascii=False, indent=1),
                                         encoding="utf-8")
    _planilha(saida, res, met, {**(comparacao or {}), modelo: met})
    return {"resultados": res, "metricas": met}


def _pasta(saida: Path, modelo: str) -> Path:
    return saida if modelo == "hibrido" else saida / modelo


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--saida", required=True, type=Path)
    ap.add_argument("--modelo", choices=MODELOS)
    ap.add_argument("--casos", type=Path, default=CSV_PADRAO)
    a = ap.parse_args(argv)
    saidas = {m: avaliar(a.casos, _pasta(a.saida, m), m) for m in ([a.modelo] if a.modelo else MODELOS)}
    comp = {m: s["metricas"] for m, s in saidas.items()}
    for m in MODELOS:  # completa com rodadas anteriores de outros modelos
        p = _pasta(a.saida, m) / "metricas.json"
        if m not in comp and p.exists():
            comp[m] = json.loads(p.read_text(encoding="utf-8"))
    for m, s in saidas.items():  # regrava a planilha já com a Comparação completa
        _planilha(_pasta(a.saida, m), s["resultados"], s["metricas"], comp)
    for m, mt in comp.items():
        print(m, {k: mt[k] for k in ("n_casos", *CHAVES_COMPARACAO)})


if __name__ == "__main__":
    main()
