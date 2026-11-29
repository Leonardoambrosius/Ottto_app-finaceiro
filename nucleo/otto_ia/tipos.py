"""Tipos compartilhados do núcleo (contrato da seção 4.1 do plano)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Literal

Decisao = Literal["responder", "perguntar", "confirmar", "abster", "encaminhar"]


@dataclass(frozen=True)
class Preprocessado:
    original: str
    normalizado: str
    tokens: list[str]


@dataclass
class Item:
    """Um lançamento extraído."""
    tipo: Literal["gasto", "entrada"] | None = None
    valor_centavos: int | None = None
    categoria: str | None = None
    forma_pagamento: str | None = None
    data: date | None = None
    descricao: str = ""
    ambiguo: bool = False  # vários números sem marca de dinheiro: o diálogo deve perguntar o valor


@dataclass
class Entidades:
    itens: list[Item] = field(default_factory=list)
    periodo: tuple[date, date] | None = None
    categoria: str | None = None
    valor_centavos: int | None = None
    negacao: bool = False


@dataclass(frozen=True)
class Intencao:
    nome: str
    confianca: float
    top3: list[tuple[str, float]]


@dataclass(frozen=True)
class Passo:
    """Trilha: preprocessamento, entidades, classificador, regra, conhecimento, acao, decisao."""
    etapa: str
    detalhe: dict


@dataclass
class Estado:
    # {"tipo": "falta_valor", "intencao": str, "itens": [...]}
    # | {"tipo": "confirmar_apagar", "id": str}
    # | {"tipo": "esclarecer", "opcoes": [str, str], "tentativas": int}
    pendencia: dict | None = None
    ultimo_periodo: tuple[date, date] | None = None


@dataclass
class Resposta:
    texto: str
    decisao: Decisao
    intencao: str | None
    confianca: float
    entidades: Entidades
    cartao: dict | None
    registrados: list[dict]
    trilha: list[Passo]
