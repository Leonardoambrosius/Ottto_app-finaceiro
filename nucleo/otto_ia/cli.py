"""Conversa com o Otto no terminal: python -m otto_ia.cli [--trilha] [--hoje AAAA-MM-DD]."""
from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

from .pipeline import Otto
from .tipos import Estado


def main(argv=None, entrada=input, saida=print, otto: Otto | None = None) -> None:
    ap = argparse.ArgumentParser(prog="otto_ia.cli")
    ap.add_argument("--trilha", action="store_true", help="mostra cada passo da decisão")
    ap.add_argument("--hoje", type=date.fromisoformat, default=None, help="data de hoje (AAAA-MM-DD)")
    ap.add_argument("--local", type=Path, default=None, help="pasta de armazem.json e encaminhamentos")
    args = ap.parse_args(argv)
    hoje = args.hoje or date.today()
    otto = otto or Otto.padrao(hoje=hoje, pasta_local=args.local)
    estado = Estado()
    saida("Otto: oi! Digite 'sair' para encerrar.")
    while True:
        try:
            texto = entrada("Você: ").strip()
        except (EOFError, StopIteration):
            return
        if texto.lower() == "sair":
            return
        resposta, estado = otto.responder(texto, estado, hoje)
        if args.trilha:
            for p in resposta.trilha:
                saida(f"  [{p.etapa}] {json.dumps(p.detalhe, ensure_ascii=False, default=str)}")
        saida(f"Otto: {resposta.texto}")


if __name__ == "__main__":
    main()
