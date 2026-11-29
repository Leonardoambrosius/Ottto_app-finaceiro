"""Recuperação na base curada: TF-IDF + similaridade do cosseno sobre pergunta e variações de cada item."""
from __future__ import annotations

import json
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer

from .classificador import carregar_limiares
from .preprocessamento import preprocessar

LIMIAR_KB = carregar_limiares(None)["LIMIAR_KB"]  # alias do padrão; o pipeline lê o calibrado de dados/limiares.json
# palavras gramaticais que não distinguem assunto; sem elas "quem ganhou o jogo" casava com "quem precisa declarar..."
_VAZIAS = ["o", "a", "os", "as", "um", "uma", "de", "do", "da", "dos", "das", "em", "no", "na", "nos", "nas", "e", "ou",
           "que", "quem", "como", "para", "pra", "por", "com", "se", "eu", "meu", "minha", "me", "ao", "qual", "quais"]


class BaseConhecimento:
    def __init__(self, itens: list[dict]):
        if not itens:
            raise ValueError("base de conhecimento vazia")
        self.itens = itens
        self._dono: list[int] = []  # frase i pertence ao item _dono[i]
        frases: list[str] = []
        for n, item in enumerate(itens):
            for texto in [item["pergunta"], *item["variacoes"]]:
                frases.append(preprocessar(texto).normalizado)
                self._dono.append(n)
        # shortcut: sem stemming ("golpe" não casa "golpes"), as variações da base cobrem o plural; melhorar com stemmer RSLP se faltar
        self._vet = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, stop_words=_VAZIAS)
        self._matriz = self._vet.fit_transform(frases)

    @classmethod
    def carregar(cls, caminho: Path) -> "BaseConhecimento":
        linhas = Path(caminho).read_text(encoding="utf-8-sig").splitlines()
        return cls([json.loads(l) for l in linhas if l.strip()])

    def buscar(self, normalizado: str, k: int = 3) -> list[tuple[dict, float]]:
        """Top-k itens (um score por item: a melhor frase dele), do mais ao menos parecido."""
        if not normalizado.strip():
            return []
        # palavras fora do vocabulário somem do vetor; sem este fator, "me conta uma piada" casava só por "conta"
        palavras = [t for t in normalizado.split() if t not in _VAZIAS]
        if not palavras:
            return []
        cobertura = sum(t in self._vet.vocabulary_ for t in palavras) / len(palavras)
        sims = (self._vet.transform([normalizado]) @ self._matriz.T).toarray()[0] * cobertura
        melhor: dict[int, float] = {}
        for frase, s in enumerate(sims):
            n = self._dono[frase]
            melhor[n] = max(melhor.get(n, 0.0), float(s))
        ordem = sorted(melhor.items(), key=lambda p: (-p[1], p[0]))[:k]
        return [(self.itens[n], s) for n, s in ordem]
