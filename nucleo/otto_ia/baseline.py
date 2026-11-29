"""Alternativa A: classificador só por palavras-chave (mesma interface do ClassificadorIntencao)."""
from __future__ import annotations

from collections import defaultdict

from .tipos import Intencao


class BaselinePalavras:
    def __init__(self, pesos: dict[str, dict[str, float]], intencoes: list[str]):
        self._pesos = pesos  # palavra -> {intencao: peso}
        self._intencoes = intencoes

    @classmethod
    def treinar(cls, exemplos: list[tuple[str, str]], seed: int = 42) -> "BaselinePalavras":
        """Palavra-chave de uma intenção = palavra vista nela; peso 1/nº de intenções que a usam."""
        donos: dict[str, set[str]] = defaultdict(set)
        for texto, intencao in exemplos:
            for palavra in texto.split():
                donos[palavra].add(intencao)
        pesos = {p: {i: 1 / len(is_) for i in is_} for p, is_ in donos.items()}
        return cls(pesos, sorted({i for _, i in exemplos}))

    def prever(self, normalizado: str) -> Intencao:
        pontos = dict.fromkeys(self._intencoes, 0.0)
        for palavra in normalizado.split():
            for i, w in self._pesos.get(palavra, {}).items():
                pontos[i] += w
        total = sum(pontos.values())
        ordem = sorted(pontos.items(), key=lambda x: (-x[1], x[0]))[:3]
        top3 = [(n, p / total if total else 0.0) for n, p in ordem]
        return Intencao(nome=top3[0][0], confianca=top3[0][1], top3=top3)
