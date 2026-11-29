"""Normalização PT-BR: minúsculas, sem acento, números em dígitos, gírias de dinheiro."""
from __future__ import annotations

import re
import unicodedata
from decimal import Decimal

from .tipos import Preprocessado

_UNIDADES = {
    "zero": 0, "um": 1, "uma": 1, "dois": 2, "duas": 2, "tres": 3, "quatro": 4, "cinco": 5,
    "seis": 6, "sete": 7, "oito": 8, "nove": 9, "dez": 10, "onze": 11, "doze": 12,
    "treze": 13, "catorze": 14, "quatorze": 14, "quinze": 15, "dezesseis": 16,
    "dezessete": 17, "dezoito": 18, "dezenove": 19, "vinte": 20, "trinta": 30,
    "quarenta": 40, "cinquenta": 50, "sessenta": 60, "setenta": 70, "oitenta": 80,
    "noventa": 90, "cem": 100, "cento": 100, "duzentos": 200, "trezentos": 300,
    "quatrocentos": 400, "quinhentos": 500, "seiscentos": 600, "setecentos": 700,
    "oitocentos": 800, "novecentos": 900,
}
_DINHEIRO = {"real", "reais", "conto", "contos", "pila", "pilas", "mil"}
_NUM = re.compile(r"\d{1,2}/\d{1,2}(?:/\d{2,4})?|\d+(?:[.,]\d+)*")
_NUM_TOKEN = re.compile(r"-?\d+(?:\.\d+)?k?|\d{1,2}/\d{1,2}(?:/\d{2,4})?")


def _sem_acento(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def _formatar_numero(m: re.Match) -> str:
    n = m.group(0)
    if "/" in n:
        return n
    if "," in n:
        return n.replace(".", "").replace(",", ".")
    if re.fullmatch(r"\d{1,3}(\.\d{3})+", n):  # 1.234 = milhar
        return n.replace(".", "")
    return n


def _mil_e_numero(tokens: list[str], i: int) -> bool:
    return i + 2 < len(tokens) and tokens[i + 1] == "e" and (tokens[i + 2] in _UNIDADES or tokens[i + 2].isdigit())


def _extenso_para_digitos(tokens: list[str]) -> list[str]:
    out: list[str] = []
    i = 0
    while i < len(tokens):
        t = tokens[i]
        proximo = tokens[i + 1] if i + 1 < len(tokens) else ""
        # "um"/"uma" soltos são artigo ("gastei com um uber"); só viram número antes de dinheiro
        # "mil" só entra na soma quando vem "e" + número ("mil e duzentos"); "2 mil" e "mil reais" ficam como estão
        comeca = t in _UNIDADES or (t == "mil" and _mil_e_numero(tokens, i))
        if comeca and not (t in ("um", "uma") and proximo not in _DINHEIRO):
            total, atual, j = 0, 0, i
            if t == "mil" and out and out[-1].isdigit():  # "2 mil e 500": o dígito antes de "mil" é o multiplicador
                atual = int(out.pop())
            while j < len(tokens):
                if tokens[j] in _UNIDADES:
                    atual += _UNIDADES[tokens[j]]
                elif tokens[j].isdigit() and j and tokens[j - 1] == "e" and total:
                    atual += int(tokens[j])  # resto em dígitos depois de "mil e"
                elif tokens[j] == "mil" and _mil_e_numero(tokens, j):
                    total, atual = total + (atual or 1) * 1000, 0
                elif tokens[j] == "e" and j + 1 < len(tokens) and (tokens[j + 1] in _UNIDADES or tokens[j + 1].isdigit()):
                    pass  # "e" dentro do número por extenso: continua somando
                else:
                    break
                j += 1
            out.append(str(total + atual))
            i = j
        else:
            out.append(t)
            i += 1
    return out


def _centavos_para_decimal(tokens: list[str]) -> list[str]:
    """"32 reais e 50 centavos" -> "32.5 reais"; "50 centavos" -> "0.5"."""
    s = " ".join(tokens)
    s = re.sub(r"\b(\d+) reais e (\d{1,2}) centavos?\b",
               lambda m: f"{Decimal(m[1]) + Decimal(m[2]) / 100} reais", s)
    s = re.sub(r"\b(\d{1,2}) centavos?\b", lambda m: str(Decimal(m[1]) / 100), s)
    return s.split()


def preprocessar(texto: str) -> Preprocessado:
    s = _sem_acento((texto or "").lower())
    s = re.sub(r"\b\d{1,2}:\d{2}\b", " ", s)  # horário ("14:30") não é valor
    s = re.sub(r"r\$\s*(\d+(?:[.,]\d+)*)", r"\1 reais", s)
    s = _NUM.sub(_formatar_numero, s)
    tokens: list[str] = []
    for bruto in s.split():
        bruto = bruto.rstrip(".,!?;:")  # "32.50." -> "32.50"; sem isso o número perdia decimais e sinal
        if _NUM_TOKEN.fullmatch(bruto):
            tokens.append(bruto)
        else:
            tokens.extend(re.sub(r"[^a-z0-9]+", " ", bruto).split())
    tokens = _extenso_para_digitos(tokens)
    tokens = ["reais" if t in ("conto", "contos", "pila", "pilas", "real") else t for t in tokens]
    tokens = [t for i, t in enumerate(tokens) if not (t == "reais" and i and tokens[i - 1] == "reais")]
    tokens = _centavos_para_decimal(tokens)
    return Preprocessado(original=texto or "", normalizado=" ".join(tokens), tokens=tokens)
