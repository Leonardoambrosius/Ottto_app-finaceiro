"""Ações determinísticas sobre o armazém. Todo valor em centavos inteiros; `hoje` sempre injetado."""
from __future__ import annotations

import calendar
from dataclasses import replace
from datetime import date

from .armazem import Armazem
from .preprocessamento import preprocessar
from .tipos import Item


def total(arm: Armazem, de: date, ate: date, tipo: str = "gasto", categoria: str | None = None) -> int:
    return sum(t["amount_cents"] for t in arm.listar(de, ate, tipo, categoria))


def por_categoria(arm: Armazem, de: date, ate: date, tipo: str = "gasto") -> dict[str, int]:
    """Total por categoria, da maior para a menor."""
    soma: dict[str, int] = {}
    for t in arm.listar(de, ate, tipo):
        soma[t["category"]] = soma.get(t["category"], 0) + t["amount_cents"]
    return dict(sorted(soma.items(), key=lambda kv: (-kv[1], kv[0])))


def maior_categoria(arm: Armazem, de: date, ate: date, tipo: str = "gasto") -> tuple[str, int] | None:
    ranking = por_categoria(arm, de, ate, tipo)
    return next(iter(ranking.items()), None)


def _mes(d: date) -> tuple[date, date]:
    return d.replace(day=1), d.replace(day=calendar.monthrange(d.year, d.month)[1])


def comparar_meses(arm: Armazem, mes_a: date, mes_b: date, tipo: str = "gasto") -> dict:
    """Compara o mês de `mes_a` com o de `mes_b` (qualquer dia do mês serve)."""
    a, b = total(arm, *_mes(mes_a), tipo), total(arm, *_mes(mes_b), tipo)
    return {"a": a, "b": b, "diferenca_centavos": a - b,
            "variacao_pct": round((a - b) / b * 100, 1) if b else None}


def limite_restante(arm: Armazem, hoje: date) -> dict:
    limite = arm.perfil().get("monthly_limit_cents") or 0
    gasto = total(arm, hoje.replace(day=1), hoje)
    return {"limite": limite, "gasto": gasto, "restante": limite - gasto,
            "usado_pct": round(gasto / limite * 100, 1) if limite else None}


def posso_gastar(arm: Armazem, valor_centavos: int, hoje: date) -> dict:
    """Projeção: cabe no limite do mês? Não grava nada."""
    r = limite_restante(arm, hoje)
    depois = r["restante"] - valor_centavos
    return {"cabe": depois >= 0, "valor": valor_centavos, "restante_antes": r["restante"], "restante_depois": depois}


def meses_ate_meta(alvo_centavos: int, guardado_centavos: int, mensal_centavos: int) -> int | None:
    """Meses (arredondado para cima) até a meta; None se não há aporte mensal positivo."""
    falta = alvo_centavos - guardado_centavos
    if falta <= 0:
        return 0
    if mensal_centavos <= 0:
        return None
    return -(-falta // mensal_centavos)  # teto inteiro


def registrar(arm: Armazem, itens: list[Item], hoje: date) -> list[dict]:
    """Grava os itens (data ausente = hoje). Qualquer item inválido: ValueError e nada é gravado."""
    return arm.adicionar([i if i.data else replace(i, data=hoje) for i in itens])


def localizar_para_apagar(arm: Armazem, termos: list[str], valor_centavos: int | None = None) -> list[dict]:
    """Lançamentos cuja descrição ou categoria contém algum termo (sem acento), mais recentes primeiro."""
    termos = [t for t in termos if t]
    if not termos:
        return []
    achados = []
    for t in arm.listar():
        palavras = set(preprocessar(f"{t['description']} {t['category']}").tokens)
        if palavras & set(termos) and (valor_centavos is None or t["amount_cents"] == valor_centavos):
            achados.append(t)
    return sorted(achados, key=lambda t: (t["occurred_on"], t["created_at"]), reverse=True)
