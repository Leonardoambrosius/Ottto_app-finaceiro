"""Extração de entidades por regras e léxico (sem modelo): valor, data, período,
categoria, forma de pagamento, negação e vários itens."""
from __future__ import annotations

import calendar
import json
import re
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from .preprocessamento import preprocessar
from .tipos import Entidades, Item, Preprocessado

CATEGORIAS_ENTRADA = {"Salário", "Trabalho extra", "Presente", "Outros ganhos"}
_MESES = ["janeiro", "fevereiro", "marco", "abril", "maio", "junho", "julho", "agosto",
          "setembro", "outubro", "novembro", "dezembro"]
_DIAS_SEMANA = ["segunda", "terca", "quarta", "quinta", "sexta", "sabado", "domingo"]
_UNIDADE_DEPOIS = {"dias", "dia", "meses", "mes", "semanas", "semana", "vezes", "x", "anos", "ano",
                   "horas", "parcelas"}
_NEGACAO = {"nao", "nunca", "jamais", "nenhum", "nenhuma", "nada"}
_CUE_ENTRADA = {"recebi", "ganhei", "entrou", "caiu", "depositaram", "depositou", "recebimento", "pagaram", "vendi"}
_CUE_GASTO = {"gastei", "paguei", "comprei", "gasto", "gastamos", "pagamos", "compramos", "bancou", "torrei"}
_NUMERO = re.compile(r"-?\d+(?:\.\d+)?k?")
_MOEDA = {"reais", "real", "conto", "contos", "pila", "pilas", "mil"}  # unidade do valor, não descreve o gasto


def _frase(tokens: list[str], frase: tuple[str, ...]) -> int:
    """Índice da primeira ocorrência contígua de `frase` em `tokens`, ou -1."""
    n = len(frase)
    for i in range(len(tokens) - n + 1):
        if tuple(tokens[i:i + n]) == frase:
            return i
    return -1


@dataclass
class Lexico:
    categorias: dict[tuple[str, ...], list[str]]   # frase -> categorias possíveis
    pagamentos: dict[tuple[str, ...], str]         # frase -> chave de forma de pagamento

    @classmethod
    def carregar(cls, pasta: Path) -> "Lexico":
        def ler(nome: str) -> dict:
            dados = json.loads((Path(pasta) / nome).read_text(encoding="utf-8"))
            return {k: v for k, v in dados.items() if not k.startswith("_")}  # "_autoria" etc.

        categorias: dict[tuple[str, ...], list[str]] = {}
        for cat, palavras in ler("lexico_categorias.json").items():
            for p in palavras:
                categorias.setdefault(tuple(preprocessar(p).tokens), []).append(cat)
        pagamentos = {
            tuple(preprocessar(p).tokens): chave
            for chave, palavras in ler("lexico_pagamento.json").items() for p in palavras
        }
        return cls(categorias, pagamentos)

    def buscar_categoria(self, tokens: list[str], tipo: str | None = None) -> tuple[str, str] | None:
        """(categoria, palavra) da frase mais longa (empate: a primeira no texto) compatível com o tipo."""
        melhor: tuple[int, int, str, str] | None = None
        for frase, cats in self.categorias.items():
            i = _frase(tokens, frase)
            if i < 0:
                continue
            cat = next((c for c in cats if tipo is None or (c in CATEGORIAS_ENTRADA) == (tipo == "entrada")), None)
            if cat and (melhor is None or (-len(frase), i) < (-melhor[0], melhor[1])):
                melhor = (len(frase), i, cat, " ".join(frase))
        return (melhor[2], melhor[3]) if melhor else None

    def buscar_pagamento(self, tokens: list[str]) -> str | None:
        # "dinheiro de presente" é de onde veio o dinheiro, não a forma de pagamento
        tokens = " ".join(tokens).replace("dinheiro de presente", "").split()
        achados = [(len(f), c) for f, c in self.pagamentos.items() if _frase(tokens, f) >= 0]
        return max(achados)[1] if achados else None


# ---------- valor ----------

def _centavos(num: str, multiplicador: int = 1) -> int:
    k = num.endswith("k")
    d = Decimal(num.rstrip("k")) * multiplicador * (1000 if k else 1) * 100
    return int(d.to_integral_value(ROUND_HALF_UP))


def valores(tokens: list[str]) -> list[tuple[int, int]]:
    """Lista de (posição, centavos) dos valores monetários."""
    achados = []
    for i, t in enumerate(tokens):
        ant = tokens[i - 1] if i else ""
        prox = tokens[i + 1] if i + 1 < len(tokens) else ""
        if t == "mil" and not _NUMERO.fullmatch(ant):
            achados.append((i, 100000))
        elif _NUMERO.fullmatch(t):
            dia_de_data = prox == "dia" and i + 2 < len(tokens) and tokens[i + 2].isdigit()  # "50 dia 12"
            if ant in ("dia", "dias") or (prox in _UNIDADE_DEPOIS and not dia_de_data):
                continue  # "dia 12", "30 dias" são datas/períodos
            if prox == "de" and i + 2 < len(tokens) and tokens[i + 2] in _MESES:
                continue  # "12 de novembro"
            achados.append((i, _centavos(t, 1000 if prox == "mil" else 1)))
    return achados


_valores = valores  # alias de compatibilidade


# ---------- data e período ----------

def _dia_valido(ano: int, mes: int, dia: int) -> date | None:
    if 1 <= mes <= 12 and 1 <= dia <= calendar.monthrange(ano, mes)[1]:
        return date(ano, mes, dia)
    return None


def _dia_do_mes(dia: int, mes: int, hoje: date) -> date | None:
    """Dia+mês sem ano: o corrente; se cair no futuro, é gasto do ano anterior."""
    d = _dia_valido(hoje.year, mes, dia)
    return _dia_valido(hoje.year - 1, mes, dia) if d and d > hoje else d


def interpretar_data(tokens: list[str], hoje: date) -> date | None:
    if "anteontem" in tokens:
        return hoje - timedelta(days=2)
    if "ontem" in tokens:
        return hoje - timedelta(days=1)
    if "hoje" in tokens:
        return hoje
    if _frase(tokens, ("depois", "de", "amanha")) >= 0:
        return hoje + timedelta(days=2)
    if "amanha" in tokens:
        return hoje + timedelta(days=1)
    for t in tokens:
        m = re.fullmatch(r"(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?", t)
        if m:
            if not m.group(3):
                return _dia_do_mes(int(m.group(1)), int(m.group(2)), hoje)
            ano = int(m.group(3))
            return _dia_valido(ano + 2000 if ano < 100 else ano, int(m.group(2)), int(m.group(1)))
    for i, t in enumerate(tokens[:-1]):
        if t == "dia" and tokens[i + 1].isdigit():
            if i + 3 < len(tokens) and tokens[i + 2] == "de" and tokens[i + 3] in _MESES:
                return _dia_do_mes(int(tokens[i + 1]), _MESES.index(tokens[i + 3]) + 1, hoje)
            # shortcut: "dia N" é sempre do mês corrente (futuro cai na regra de data futura); refinar se virar queixa
            return _dia_valido(hoje.year, hoje.month, int(tokens[i + 1]))
    for t in tokens:
        if t in _DIAS_SEMANA:  # último dia da semana estritamente antes de hoje ("sexta" numa sexta = semana passada)
            atras = (hoje.weekday() - _DIAS_SEMANA.index(t)) % 7 or 7
            return hoje - timedelta(days=atras)
    return None


def interpretar_periodo(tokens: list[str], hoje: date) -> tuple[date, date] | None:
    if _frase(tokens, ("mes", "passado")) >= 0:
        fim = hoje.replace(day=1) - timedelta(days=1)
        return fim.replace(day=1), fim
    if any(_frase(tokens, (a, "mes")) >= 0 for a in ("este", "esse", "neste", "nesse")) or _frase(tokens, ("mes", "atual")) >= 0:
        return hoje.replace(day=1), hoje
    if _frase(tokens, ("semana", "passada")) >= 0:
        seg = hoje - timedelta(days=hoje.weekday() + 7)
        return seg, seg + timedelta(days=6)
    if any(_frase(tokens, (a, "semana")) >= 0 for a in ("esta", "essa", "nesta", "nessa")):
        return hoje - timedelta(days=hoje.weekday()), hoje
    for i, t in enumerate(tokens[:-2]):
        if t == "ultimos" and tokens[i + 1].isdigit() and int(tokens[i + 1]) >= 1 and tokens[i + 2] == "dias":
            return hoje - timedelta(days=int(tokens[i + 1]) - 1), hoje
    for t in tokens:
        if t in _MESES:
            mes = _MESES.index(t) + 1
            ini = date(hoje.year if mes <= hoje.month else hoje.year - 1, mes, 1)
            return ini, ini.replace(day=calendar.monthrange(ini.year, ini.month)[1])
    d = interpretar_data(tokens, hoje)
    return (d, d) if d else None


# ---------- itens ----------

def _segmentos(tokens: list[str]) -> list[list[str]]:
    """Corta em "e" só quando os dois lados têm valor ("32 de uber e 58 no ifood")."""
    segs: list[list[str]] = [[]]
    for i, t in enumerate(tokens):
        if t == "e" and valores(segs[-1]) and valores(tokens[i + 1:]):
            segs.append([])
        else:
            segs[-1].append(t)
    return segs


def _escolher_valor(tokens: list[str], vals: list[tuple[int, int]]) -> tuple[int | None, bool]:
    """(centavos, ambíguo). Prefere o número com marca de dinheiro, depois o que vem após "de";
    se ainda sobrar mais de um, não chuta: devolve (None, True)."""
    if len(vals) == 1:
        return vals[0][1], False
    def marcado(i: int) -> bool:
        prox = tokens[i + 1] if i + 1 < len(tokens) else ""
        return tokens[i] == "mil" or tokens[i].endswith("k") or prox in ("reais", "mil")
    for regra in (marcado, lambda i: i > 0 and tokens[i - 1] == "de"):
        achados = [v for p, v in vals if regra(p)]
        if len(achados) == 1:
            return achados[0], False
    return None, True


def _item(tokens: list[str], valor: int | None, hoje: date, lexico: Lexico,
          data_padrao: date | None = None, ambiguo: bool = False, acentuadas: dict[str, str] | None = None) -> Item:
    entrada = bool(_CUE_ENTRADA & set(tokens))
    if not entrada and not (_CUE_GASTO & set(tokens)):  # verbo de gasto bloqueia a inferência
        # categoria só de entrada ("salario", "freela") também indica entrada
        a = lexico.buscar_categoria(tokens)
        entrada = bool(a and a[0] in CATEGORIAS_ENTRADA and not lexico.buscar_categoria(tokens, "gasto"))
    tipo = "entrada" if entrada else "gasto"
    achado = lexico.buscar_categoria(tokens, tipo)
    acentuadas = acentuadas or {}  # a descrição mostrada volta com o acento que o usuário escreveu
    com_acento = lambda palavras: " ".join(acentuadas.get(p, p) for p in palavras)  # noqa: E731
    return Item(
        tipo=tipo, valor_centavos=valor, categoria=achado[0] if achado else None,
        forma_pagamento=lexico.buscar_pagamento(tokens), data=interpretar_data(tokens, hoje) or data_padrao,
        ambiguo=ambiguo,
        descricao=(com_acento(achado[1].split()).capitalize() if achado
                   else com_acento(t for t in tokens if not _NUMERO.fullmatch(t) and t not in _MOEDA)),
    )


def extrair_entidades(pre: Preprocessado, hoje: date, lexico: Lexico) -> Entidades:
    tokens = pre.tokens
    itens = []
    data_frase = interpretar_data(tokens, hoje)  # segmento sem data própria herda a da frase
    acentuadas = {preprocessar(w).normalizado: w.lower() for w in re.findall(r"[^\W\d_]+", pre.original)}
    for seg in _segmentos(tokens):
        vals = valores(seg)
        if vals:
            valor, ambiguo = _escolher_valor(seg, vals)
            itens.append(_item(seg, valor, hoje, lexico, data_frase, ambiguo, acentuadas))
    achado = lexico.buscar_categoria(tokens)
    return Entidades(
        itens=itens,
        periodo=interpretar_periodo(tokens, hoje),
        categoria=itens[0].categoria if itens and itens[0].categoria else (achado[0] if achado else None),
        valor_centavos=itens[0].valor_centavos if itens else None,
        negacao=bool(_NEGACAO & set(tokens)),
    )
