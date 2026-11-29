"""Classificador de intenções: TF-IDF (palavras 1-2 + caracteres 3-5) + Regressão Logística (T2)."""
from __future__ import annotations

import argparse
import csv
import json
import re
from datetime import date
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import log_loss
from sklearn.model_selection import StratifiedKFold
from sklearn.pipeline import FeatureUnion, Pipeline

from .preprocessamento import preprocessar
from .tipos import Intencao

# T6: valores iniciais; a calibração (etapa 5.2) grava nucleo/dados/limiares.json
LIMIARES_PADRAO = {"LIMIAR_INTENCAO": 0.45, "MARGEM_MINIMA": 0.10, "LIMIAR_KB": 0.30, "LIMIAR_ABSTER": 0.25}

RAIZ = Path(__file__).resolve().parents[1]
GRADE_C = (1, 3, 10, 30, 100, 300)
# Muda a decisão T2 da spec (LR com C padrão = 1): com 9 classes e ~280 frases, C=1 (log-loss CV 1,11) achata as
# probabilidades (confiança ~0,26 para frases corretas) e nenhum limiar separa bem. C escolhido
# por CV5 SÓ NO TREINO, menor log-loss com acurácia CV a <= 0,5 pt da melhor (ver calibrar()): C=100, log-loss 0,56.
C_LR = 100.0


# O valor (18.50, 3k, 10/11) não diz a intenção; mascara para o modelo não decorar números.
_NUMERO = re.compile(r"\d+(?:[.,/]\d+)*k?")


def _mascarar(texto: str) -> str:
    return _NUMERO.sub("nnum", texto)  # "num" colidiria com a contração ("num restaurante")


def carregar_limiares(caminho: Path | None) -> dict:
    """Padrões de T6, sobrescritos pelo que existir no arquivo (se existir)."""
    lim = dict(LIMIARES_PADRAO)
    if caminho is not None and Path(caminho).exists():
        dados = json.loads(Path(caminho).read_text(encoding="utf-8"))
        lim.update({k: float(v) for k, v in dados.items() if k in lim})
    return lim


def carregar_exemplos(caminho: Path) -> list[tuple[str, str]]:
    """Lê `texto,intencao` e devolve (texto normalizado, intenção)."""
    with open(caminho, encoding="utf-8", newline="") as f:
        return [(preprocessar(r["texto"]).normalizado, r["intencao"]) for r in csv.DictReader(f)]


class ClassificadorIntencao:
    def __init__(self, modelo: Pipeline):
        self._modelo = modelo

    @classmethod
    def treinar(cls, exemplos: list[tuple[str, str]], seed: int = 42, C: float | None = None) -> "ClassificadorIntencao":
        """`exemplos`: (texto já normalizado, intenção)."""
        modelo = Pipeline([
            ("tfidf", FeatureUnion([
                ("palavras", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)),
                ("chars", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)),
            ])),
            ("lr", LogisticRegression(C=C_LR if C is None else C, max_iter=1000, class_weight="balanced", random_state=seed)),
        ])
        modelo.fit([_mascarar(t) for t, _ in exemplos], [i for _, i in exemplos])
        obj = cls(modelo)
        obj.n_treino = len(exemplos)  # exposto em /saude
        return obj

    @property
    def intencoes(self) -> list[str]:
        return [str(c) for c in self._modelo.classes_]

    def prever(self, normalizado: str) -> Intencao:
        probs = self._modelo.predict_proba([_mascarar(normalizado)])[0]
        ordem = sorted(zip(self._modelo.classes_, probs), key=lambda x: (-x[1], x[0]))[:3]
        top3 = [(str(n), float(p)) for n, p in ordem]
        return Intencao(nome=top3[0][0], confianca=top3[0][1], top3=top3)


# ---------- calibração dos limiares (etapa 5.2) ----------

PRECISAO_EXECUTAR = 0.90   # acima de LIMIAR_INTENCAO (e com margem), pelo menos 90% de acerto
PRECISAO_PERGUNTAR = 0.50  # perguntar só vale enquanto o top-1 da faixa acerta >= 50%
MIN_FAIXA = 5


def _cv_probas(exemplos: list[tuple[str, str]], C: float, seed: int = 42):
    """Probabilidades fora-da-dobra (CV5 estratificada); o pipeline é ajustado dentro de cada dobra."""
    textos = np.array([t for t, _ in exemplos])
    y = np.array([i for _, i in exemplos])
    classes = sorted(set(y))
    probs = np.zeros((len(y), len(classes)))
    for tr, te in StratifiedKFold(5, shuffle=True, random_state=seed).split(textos, y):
        m = ClassificadorIntencao.treinar(list(zip(textos[tr], y[tr])), seed, C)._modelo
        probs[te] = m.predict_proba([_mascarar(t) for t in textos[te]])
    return y, probs, classes


def _conf_margem_acerto(y, probs, classes):
    ordem = np.sort(probs, axis=1)
    conf, margem = ordem[:, -1], ordem[:, -1] - ordem[:, -2]
    acerto = np.array(classes)[probs.argmax(axis=1)] == y
    return conf, margem, acerto


def _zona(mask, acerto, n):
    k = int(mask.sum())
    return {"n": k, "cobertura": round(k / n, 4), "precisao": round(float(acerto[mask].mean()), 4) if k else None}


def calibrar(exemplos: list[tuple[str, str]], seed: int = 42) -> dict:
    """Escolhe C e os limiares só com o treino (CV5 estratificada, seed 42).

    C: menor log-loss fora-da-dobra entre os de GRADE_C com acurácia CV >= 0,80 e a <= 0,5 pt da melhor.
    LIMIAR_INTENCAO + MARGEM_MINIMA: par que MAXIMIZA a cobertura de "executar"
      (conf >= intenção e margem >= mínima) com precisão >= PRECISAO_EXECUTAR; empate: maior precisão.
    LIMIAR_ABSTER: desce a partir de LIMIAR_INTENCAO enquanto a faixa [a, intenção) acerta o top-1
      em >= PRECISAO_PERGUNTAR; o ponto onde cai abaixo disso é o limite: abaixo dele abstém.
    LIMIAR_KB: mantido (a CV de intenção não o informa).

    Limites (honestidade da estimativa):
    - C e os limiares saem das MESMAS probabilidades fora-da-dobra, sem CV aninhada: escolher e medir no
      mesmo conjunto torna as precisões/coberturas daqui uma estimativa otimista. O número que vale para
      relatório é o do teste (avaliacao/), que não entra aqui.
    - O critério de 0,50 (PRECISAO_PERGUNTAR) vale para a FAIXA de confiança [LIMIAR_ABSTER; LIMIAR_INTENCAO).
      A zona "perguntar" reportada é maior que a faixa: também reúne quem passou de LIMIAR_INTENCAO mas tem
      margem < MARGEM_MINIMA (top-2 próximo), e esses acertam menos; por isso a precisão média da zona pode
      ficar abaixo de 0,50 sem violar o critério da faixa.
    - O arquivo de saída da curva é avaliacao/resultados/calibracao.json (não há metricas.json aqui: o
      metricas.json da avaliação final, v1/, é gerado pela etapa 5.1).
    """
    candidatos = []
    for C in GRADE_C:
        y, probs, classes = _cv_probas(exemplos, C, seed)
        acc = float((np.array(classes)[probs.argmax(axis=1)] == y).mean())
        candidatos.append({"C": C, "acuracia_cv": round(acc, 4), "log_loss": round(float(log_loss(y, probs, labels=classes)), 4)})
    melhor_acc = max(c["acuracia_cv"] for c in candidatos)
    # a acurácia manda; só dentro de 0,5 pt da melhor o log-loss desempata (C muito alto = sem regularização)
    validos = [c for c in candidatos if c["acuracia_cv"] >= 0.80 and c["acuracia_cv"] >= melhor_acc - 0.005] or candidatos
    C = min(validos, key=lambda c: (c["log_loss"], c["C"]))["C"]
    y, probs, classes = _cv_probas(exemplos, C, seed)
    conf, margem, acerto = _conf_margem_acerto(y, probs, classes)
    n = len(y)

    melhor = None  # (cobertura, precisão, -t, -m)
    for t in np.arange(0.05, 0.96, 0.01):
        for m in np.arange(0.0, 0.51, 0.01):
            mask = (conf >= t) & (margem >= m)
            if not mask.any() or acerto[mask].mean() < PRECISAO_EXECUTAR:
                continue
            chave = (mask.sum() / n, acerto[mask].mean(), -t, -m)
            if melhor is None or chave > melhor[0]:
                melhor = (chave, round(float(t), 2), round(float(m), 2))
    if melhor is None:
        raise RuntimeError("nenhum par (intenção, margem) atinge a precisão mínima no treino")
    _, t_int, m_min = melhor
    executa = (conf >= t_int) & (margem >= m_min)

    # faixa de esclarecimento = [a, LIMIAR_INTENCAO): desce a até o top-1 da faixa acertar < PRECISAO_PERGUNTAR
    # (faixa com menos de MIN_FAIXA frases é ruído: não decide). Abaixo de a, abstém.
    abster = t_int
    for a in np.arange(t_int - 0.01, 0.04, -0.01):
        faixa = (conf >= a) & (conf < t_int)
        if faixa.sum() >= MIN_FAIXA and acerto[faixa].mean() < PRECISAO_PERGUNTAR:
            break
        abster = round(float(a), 2)
    lim = {"LIMIAR_INTENCAO": t_int, "MARGEM_MINIMA": m_min,
           "LIMIAR_KB": LIMIARES_PADRAO["LIMIAR_KB"], "LIMIAR_ABSTER": abster}

    abstem = conf < abster
    perguntar = ~abstem & ~executa
    curva = [{"confianca": round(float(x), 2), "cobertura": round(float((conf >= x).mean()), 4),
              "precisao": round(float(acerto[conf >= x].mean()), 4) if (conf >= x).any() else None,
              "taxa_abstencao": round(float((conf < x).mean()), 4)} for x in np.arange(0.05, 0.96, 0.05)]
    return {"origem": "cv5-treino", "n": n, "seed": seed, "C": C, "candidatos_C": candidatos,
            "cv_acuracia": next(c["acuracia_cv"] for c in candidatos if c["C"] == C),
            "limiares": lim,
            "criterio": {"precisao_executar": PRECISAO_EXECUTAR, "precisao_perguntar": PRECISAO_PERGUNTAR},
            "zonas": {"executar": _zona(executa, acerto, n), "perguntar": _zona(perguntar, acerto, n),
                      "abster": _zona(abstem, acerto, n)},
            "curva": curva}


def gravar_calibracao(cal: dict, limiares: Path, metricas: Path) -> None:
    limiares, metricas = Path(limiares), Path(metricas)
    metricas.parent.mkdir(parents=True, exist_ok=True)
    hoje = date.today().isoformat()
    limiares.write_text(json.dumps({**cal["limiares"], "origem": cal["origem"], "C": cal["C"], "calibrado_em": hoje},
                                   indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    metricas.write_text(json.dumps(cal, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Calibra C e limiares (CV5 só no treino).")
    ap.add_argument("--calibrar", action="store_true", required=True)
    ap.parse_args()
    cal = calibrar(carregar_exemplos(RAIZ / "dados" / "intencoes_treino.csv"))
    gravar_calibracao(cal, RAIZ / "dados" / "limiares.json", RAIZ / "avaliacao" / "resultados" / "calibracao.json")
    print(json.dumps({k: cal[k] for k in ("C", "cv_acuracia", "limiares", "zonas")}, indent=2, ensure_ascii=False))
