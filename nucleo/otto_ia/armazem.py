"""Armazém JSON local + semente de dados fictícios (porta de src/lib/store/sample.ts, semente 42).

Formato (nomes iguais aos do MemoryStore TS): {"profile": {...}, "transactions": [{id, kind,
amount_cents, category, description, method, occurred_on, source, created_at}]}.
"""
from __future__ import annotations

import calendar
import json
import math
import os
from datetime import date
from pathlib import Path

from .tipos import Item

LIMITE_CENTAVOS = 100_000_000  # R$ 1.000.000

SAMPLE_PROFILE = {
    "name": "Ana",
    "income_range": "5k_10k",
    "monthly_limit_cents": 500000,
    "goal_name": "Reserva de emergência",
    "goal_target_cents": 1500000,
    "goal_saved_cents": 930000,
    "onboarded": True,
}

_M = 0xFFFFFFFF


def _imul(a: int, b: int) -> int:
    return (a * b) & _M


def _rng(seed: int):
    """mulberry32, idêntico ao `rng` do sample.ts."""
    estado = seed & _M

    def proximo() -> float:
        nonlocal estado
        estado = (estado + 0x6D2B79F5) & _M
        t = _imul(estado ^ (estado >> 15), 1 | estado)
        t = ((t + _imul(t ^ (t >> 7), 61 | t)) & _M) ^ t
        return ((t ^ (t >> 14)) & _M) / 4294967296

    return proximo


def _mes_anterior(d: date) -> date:
    return date(d.year - 1, 12, 1) if d.month == 1 else date(d.year, d.month - 1, 1)


def transacoes_amostra(hoje: date) -> list[dict]:
    """Três meses de vida financeira fictícia, terminando em `hoje` (mês anterior mais pesado)."""
    r = _rng(42)
    pick = lambda xs: xs[math.floor(r() * len(xs))]  # noqa: E731
    between = lambda a, b: math.floor((a + r() * (b - a)) * 100 + 0.5)  # noqa: E731  (Math.round)
    out: list[dict] = []

    def add(dia: date, kind: str, cents: int, cat: str, desc: str, method: str) -> None:
        out.append({"occurred_on": dia.isoformat(), "kind": kind, "amount_cents": cents,
                    "category": cat, "description": desc, "method": method, "source": "texto"})

    anterior = _mes_anterior(hoje)
    meses = sorted([_mes_anterior(anterior), anterior, hoje.replace(day=1)])
    for mi, inicio in enumerate(meses):
        ultimo = hoje.day if mi == 2 else calendar.monthrange(inicio.year, inicio.month)[1]
        day = lambda d: inicio.replace(day=min(d, ultimo))  # noqa: E731
        has = lambda d: d <= ultimo  # noqa: E731
        pesado = mi == 1  # mês passado: gastou mais

        if has(5): add(day(5), "entrada", 520000, "Salário", "Salário", "pix")
        if has(18) and mi != 0: add(day(18), "entrada", between(600, 1400), "Trabalho extra", "Freela de design", "pix")
        if has(1): add(day(1), "gasto", 160000, "Moradia", "Aluguel", "boleto")
        if has(10): add(day(10), "gasto", between(140, 210), "Contas da casa", "Conta de luz", "boleto")
        if has(12): add(day(12), "gasto", 11000, "Contas da casa", "Internet", "cartao_credito")
        if has(15): add(day(15), "gasto", between(60, 90), "Contas da casa", "Conta de água", "boleto")
        if has(8): add(day(8), "gasto", 4490, "Assinaturas", "Netflix", "cartao_credito")
        if has(9): add(day(9), "gasto", 2190, "Assinaturas", "Spotify", "cartao_credito")
        if has(14): add(day(14), "gasto", 1990, "Assinaturas", "Prime Video", "cartao_credito")
        if has(20): add(day(20), "gasto", 3990, "Assinaturas", "Max", "cartao_credito")
        if has(3): add(day(3), "gasto", 52000, "Educação", "Curso de inglês", "boleto")

        # a ordem das chamadas a r() (valor, descrição, forma) precisa ser a do TypeScript
        for d in (2, 9, 16, 23, 30):
            if has(d):
                v = between(160, 340 if pesado else 280)
                add(day(d), "gasto", v, "Mercado e comida", pick(["Mercado", "Supermercado", "Feira"]), pick(["pix", "cartao_debito", "cartao_credito"]))
        for d in range(1, ultimo + 1, 2 if pesado else 3):
            v = between(32, 78)
            add(day(d), "gasto", v, "Restaurantes e delivery", pick(["iFood", "Almoço", "Pizza", "Lanche"]), pick(["cartao_credito", "pix"]))
        for d in range(2, ultimo + 1, 2):
            v = between(14, 38)
            add(day(d), "gasto", v, "Transporte", pick(["Uber", "99", "Ônibus"]), pick(["cartao_credito", "pix"]))
        if has(6): add(day(6), "gasto", between(80, 160), "Saúde", "Farmácia", "cartao_debito")
        if has(21):
            v = between(70, 260 if pesado else 140)
            add(day(21), "gasto", v, "Lazer", pick(["Cinema", "Bar com amigos", "Show"]), "cartao_credito")
        if pesado and has(25): add(day(25), "gasto", 38990, "Compras", "Tênis novo", "cartao_credito")
        if has(27):
            v = between(40, 120)
            add(day(27), "gasto", v, "Compras", pick(["Presente", "Roupa", "Casa"]), "pix")

    return [t for t in out if t["occurred_on"] <= hoje.isoformat()]


class Armazem:
    """Armazém em memória; com `caminho`, relê o arquivo ao abrir e grava a cada mudança."""

    def __init__(self, caminho: Path | None):
        self.caminho = Path(caminho) if caminho else None
        self._estado: dict = {"profile": {}, "transactions": []}
        self._seq = 0
        if self.caminho and self.caminho.exists():
            # arquivo corrompido levanta ValueError e NÃO é sobrescrito (evita perda de dados)
            self._estado = json.loads(self.caminho.read_text(encoding="utf-8"))
            self._estado.setdefault("profile", {})
            self._estado.setdefault("transactions", [])

    def _gravar(self) -> None:
        if not self.caminho:
            return
        self.caminho.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.caminho.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._estado, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, self.caminho)

    def _proximo(self) -> int:
        # contador só cresce, então um id apagado nunca é reaproveitado na mesma sessão
        # shortcut: recomeça do maior id ao reabrir o arquivo; trocar por UUID se isso incomodar
        maior = max((int(t["id"][1:]) for t in self._estado["transactions"] if str(t["id"])[1:].isdigit()), default=0)
        self._seq = max(self._seq, maior) + 1
        return self._seq

    def semear(self, hoje: date) -> None:
        self._estado["profile"] = dict(SAMPLE_PROFILE)
        self._estado["transactions"] = []
        self._seq = 0
        self._inserir(transacoes_amostra(hoje))

    def _inserir(self, linhas: list[dict]) -> list[dict]:
        n = self._proximo()
        novos = [{**linha, "id": f"t{n + i}", "created_at": n + i} for i, linha in enumerate(linhas)]
        self._seq = n + len(linhas) - 1
        self._estado["transactions"].extend(novos)
        self._gravar()
        return [dict(t) for t in novos]

    def listar(self, de: date | None = None, ate: date | None = None,
               tipo: str | None = None, categoria: str | None = None) -> list[dict]:
        achados = [
            t for t in self._estado["transactions"]
            if (de is None or t["occurred_on"] >= de.isoformat())
            and (ate is None or t["occurred_on"] <= ate.isoformat())
            and (tipo is None or t["kind"] == tipo)
            and (categoria is None or t["category"] == categoria)
        ]
        return [dict(t) for t in sorted(achados, key=lambda t: (t["occurred_on"], t["created_at"]))]

    def adicionar(self, itens: list[Item]) -> list[dict]:
        linhas = []
        for it in itens:  # valida tudo antes de gravar: ou entra tudo ou nada
            if it.tipo not in ("gasto", "entrada"):
                raise ValueError("tipo do lançamento ausente ou inválido")
            if it.valor_centavos is None or not 0 < it.valor_centavos <= LIMITE_CENTAVOS:
                raise ValueError("valor fora da faixa (0 a R$ 1.000.000)")
            if it.data is None:
                raise ValueError("data ausente")
            linhas.append({
                "occurred_on": it.data.isoformat(), "kind": it.tipo, "amount_cents": it.valor_centavos,
                "category": it.categoria or ("Outros" if it.tipo == "gasto" else "Outros ganhos"),
                "description": it.descricao, "method": it.forma_pagamento or "nao_informado", "source": "texto",
            })
        return self._inserir(linhas)

    def apagar(self, id: str) -> dict | None:
        for i, t in enumerate(self._estado["transactions"]):
            if t["id"] == id:
                removido = self._estado["transactions"].pop(i)
                self._gravar()
                return removido
        return None

    def perfil(self) -> dict:
        return dict(self._estado["profile"])

    def atualizar_perfil(self, **campos) -> dict:
        self._estado["profile"].update(campos)
        self._gravar()
        return self.perfil()
