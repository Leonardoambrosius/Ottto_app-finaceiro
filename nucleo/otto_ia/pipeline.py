"""Otto: orquestra pré-processamento, entidades e o motor de decisão, e monta a trilha."""
from __future__ import annotations

from datetime import date
from pathlib import Path

from .armazem import Armazem
from .classificador import ClassificadorIntencao, carregar_exemplos
from .conhecimento import BaseConhecimento
from .dialogo import Dialogo, Limiares, Turno
from .entidades import Lexico, extrair_entidades
from .preprocessamento import preprocessar
from .tipos import Estado, Passo, Resposta

RAIZ = Path(__file__).resolve().parents[1]  # nucleo/

__all__ = ["Otto", "Limiares"]


class Otto:
    def __init__(self, armazem: Armazem, classificador, base: BaseConhecimento, lexico: Lexico,
                 limiares: Limiares, encaminhamentos: Path | None = None):
        self.armazem, self.classificador, self.base = armazem, classificador, base
        self.lexico, self.limiares = lexico, limiares
        self.dialogo = Dialogo(armazem, classificador, base, lexico, limiares, encaminhamentos)

    @classmethod
    def padrao(cls, caminho_dados: Path | None = None, hoje: date | None = None,
               pasta_local: Path | None = None) -> "Otto":
        """Monta tudo a partir de nucleo/dados/ e treina o classificador ao iniciar (T3, sem pickle).
        `pasta_local` guarda armazem.json e encaminhamentos.jsonl (padrão: nucleo/.dados); o armazém
        é semeado com dados fictícios na primeira vez, usando `hoje` (padrão: a data de hoje)."""
        dados = Path(caminho_dados) if caminho_dados else RAIZ / "dados"
        local = Path(pasta_local) if pasta_local else RAIZ / ".dados"
        armazem = Armazem(local / "armazem.json")
        if not (local / "armazem.json").exists():
            armazem.semear(hoje or date.today())
        return cls(
            armazem,
            ClassificadorIntencao.treinar(carregar_exemplos(dados / "intencoes_treino.csv")),
            BaseConhecimento.carregar(dados / "conhecimento.jsonl"),
            Lexico.carregar(dados),
            Limiares.carregar(dados / "limiares.json"),
            local / "encaminhamentos.jsonl",
        )

    def responder(self, texto: str, estado: Estado, hoje: date) -> tuple[Resposta, Estado]:
        """Um turno. Não altera `estado`: devolve um novo."""
        pre = preprocessar(texto)
        ent = extrair_entidades(pre, hoje, self.lexico)
        trilha = [
            Passo("preprocessamento", {"original": pre.original, "normalizado": pre.normalizado}),
            Passo("entidades", {
                "itens": [{"tipo": i.tipo, "valor_centavos": i.valor_centavos, "categoria": i.categoria,
                           "data": i.data.isoformat() if i.data else None} for i in ent.itens],
                "periodo": [d.isoformat() for d in ent.periodo] if ent.periodo else None,
                "categoria": ent.categoria, "negacao": ent.negacao}),
        ]
        return self.dialogo.decidir(Turno(pre.original, pre, ent, hoje, trilha), estado)
