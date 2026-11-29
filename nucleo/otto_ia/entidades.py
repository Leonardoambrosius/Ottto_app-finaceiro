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
_MOEDA = {"reais", "real", "conto", "contos", "pila", "pilas", "mil",
          "paus", "pratas", "mangos", "dolares", "dólares", "euros", "lucas"}  # unidade do valor, não descreve o gasto
_CUES = _CUE_ENTRADA | _CUE_GASTO  # o verbo abre uma nova oração: "cancelei a netflix, gastei 30 no uber"
# palavras que acabam em "s" mas não são o substantivo contado depois de um número ("gastei 15 depois")
_NAO_CONTAVEL = _MOEDA | _UNIDADE_DEPOIS | {"centavos", "centavo", "depois", "antes", "pois", "apos", "mais", "menos",
                                            "uns", "umas", "pelos", "pelas", "nos", "nas", "dos", "das", "aos", "mas",
                                            "pras", "pros", "apenas", "todos", "todas", "esses", "essas", "nesses", "nessas",
                                            "juntos", "juntas", "meninos", "meninas", "criancas", "filhos", "filhas",
                                            "amigos", "amigas", "pessoas", "varias", "varios", "vários", "meus", "minhas"}  # destinatários/advérbios, não o item comprado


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

    def buscar_categoria(self, tokens: list[str], tipo: str | None = None,
                         perto: int | None = None) -> tuple[str, str] | None:
        """(categoria, palavra) da frase mais longa (empate: a primeira no texto) compatível com o tipo.
        Com `perto` (posição do valor): só vale a oração do valor; sem comerciante nela, o mais próximo do valor."""
        achados: list[tuple[int, int, str, str]] = []  # (tamanho da frase, posição, categoria, palavra)
        for frase, cats in self.categorias.items():
            i = _frase(tokens, frase)
            cat = next((c for c in cats if tipo is None or (c in CATEGORIAS_ENTRADA) == (tipo == "entrada")), None) if i >= 0 else None
            if cat:
                achados.append((len(frase), i, cat, " ".join(frase)))
        if not achados:
            return None
        if perto is None:
            melhor = min(achados, key=lambda a: (-a[0], a[1]))
        else:
            ini = max((j for j in range(perto + 1) if tokens[j] in _CUES), default=0)
            fim = min((j for j in range(perto + 1, len(tokens)) if tokens[j] in _CUES), default=len(tokens))
            na_oracao = [a for a in achados if ini <= a[1] < fim]
            melhor = (min(na_oracao, key=lambda a: (-a[0], abs(a[1] - perto), a[1])) if na_oracao
                      else min(achados, key=lambda a: (abs(a[1] - perto), -a[0])))
        return melhor[2], melhor[3]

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


_INICIO_DE_ANO = {"fim", "final", "inicio", "comeco"}


def valores(tokens: list[str], ano_apos_de: bool = False) -> list[tuple[int, int]]:
    """Lista de (posição, centavos) dos valores monetários. `ano_apos_de`: pendência de meta, onde "de 2027" é ano."""
    achados = []
    n_numeros = sum(bool(_NUMERO.fullmatch(t)) for t in tokens)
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
            if t.isdigit() and len(t) == 4 and 1900 <= int(t) <= 2100 and prox != "reais" and (
                    ant in ("em", "ate", "para")
                    or (ant == "de" and (ano_apos_de or (i > 1 and (tokens[i - 2] in _MESES or tokens[i - 2] in _INICIO_DE_ANO))))):
                continue  # "juntar 5000 até 2026", "dezembro de 2026": ano não é dinheiro; em registro "tv de 2000" é valor
            if (n_numeros == 1 and t.isdigit() and int(t) <= 20 and len(prox) > 3 and prox.endswith("s")
                    and prox not in _NAO_CONTAVEL):
                continue  # "comprei 2 pães": quantidade, não valor. shortcut: só vale sem outro número na frase; "2 cafés de 5 reais" grava 5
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

def segmentos(tokens: list[str]) -> list[list[str]]:
    """Corta em "e" só quando os dois lados têm valor ("32 de uber e 58 no ifood")."""
    segs: list[list[str]] = [[]]
    for i, t in enumerate(tokens):
        if t == "e" and valores(segs[-1]) and valores(tokens[i + 1:]):
            segs.append([])
        else:
            segs[-1].append(t)
    return segs


_segmentos = segmentos  # alias de compatibilidade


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
          data_padrao: date | None = None, ambiguo: bool = False, acentuadas: dict[str, str] | None = None,
          pos: int | None = None) -> Item:
    entrada = bool(_CUE_ENTRADA & set(tokens))
    if not entrada and not (_CUE_GASTO & set(tokens)):  # verbo de gasto bloqueia a inferência
        # categoria só de entrada ("salario", "freela") também indica entrada
        a = lexico.buscar_categoria(tokens)
        entrada = bool(a and a[0] in CATEGORIAS_ENTRADA and not lexico.buscar_categoria(tokens, "gasto"))
    tipo = "entrada" if entrada else "gasto"
    achado = lexico.buscar_categoria(tokens, tipo, pos)
    acentuadas = acentuadas or {}  # a descrição mostrada volta com o acento que o usuário escreveu
    com_acento = lambda palavras: " ".join(acentuadas.get(p, p) for p in palavras)  # noqa: E731
    return Item(
        tipo=tipo, valor_centavos=valor, categoria=achado[0] if achado else None,
        forma_pagamento=lexico.buscar_pagamento(tokens), data=interpretar_data(tokens, hoje) or data_padrao,
        ambiguo=ambiguo,
        descricao=(com_acento(achado[1].split()).capitalize() if achado
                   else com_acento(t for i, t in enumerate(tokens) if not _NUMERO.fullmatch(t) and t not in _MOEDA
                                   and not (t == "dia" and tokens[i + 1:i + 2] and tokens[i + 1][0].isdigit()))),  # "dia 12", "dia 31/10" é data
    )


def descricao_livre(pre: Preprocessado) -> str:
    """Palavras da frase sem verbo, número ou moeda, com o acento original ("comprei 2 pães" -> "pães")."""
    acentuadas = {preprocessar(w).normalizado: w.lower() for w in re.findall(r"[^\W\d_]+", pre.original)}
    return " ".join(acentuadas.get(t, t) for t in pre.tokens
                    if not _NUMERO.fullmatch(t) and t not in _MOEDA and t not in _CUES)


def extrair_entidades(pre: Preprocessado, hoje: date, lexico: Lexico) -> Entidades:
    tokens = pre.tokens
    itens = []
    data_frase = interpretar_data(tokens, hoje)  # segmento sem data própria herda a da frase
    acentuadas = {preprocessar(w).normalizado: w.lower() for w in re.findall(r"[^\W\d_]+", pre.original)}
    for seg in segmentos(tokens):
        vals = valores(seg)
        if vals:
            valor, ambiguo = _escolher_valor(seg, vals)
            pos = next((p for p, v in vals if v == valor), None)  # onde o valor escolhido aparece
            itens.append(_item(seg, valor, hoje, lexico, data_frase, ambiguo, acentuadas, pos))
    achado = lexico.buscar_categoria(tokens)
    return Entidades(
        itens=itens,
        periodo=interpretar_periodo(tokens, hoje),
        categoria=itens[0].categoria if itens and itens[0].categoria else (achado[0] if achado else None),
        valor_centavos=itens[0].valor_centavos if itens else None,
        negacao=bool(_NEGACAO & set(tokens)),
    )
