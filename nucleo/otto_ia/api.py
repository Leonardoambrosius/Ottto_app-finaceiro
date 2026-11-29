"""API e página web do Otto. Só escuta em 127.0.0.1 (uso local)."""
from __future__ import annotations

import secrets
from dataclasses import asdict
from datetime import date
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from starlette.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel, Field

from .pipeline import Otto
from .tipos import Estado

LIMITE = 500
MAX_HISTORICO = 50
COOKIE = "otto_sid"
MAX_CORPO = 8192    # bytes do /enviar (500 caracteres urlencoded, no pior caso, cabem)
MAX_SESSOES = 200
HOSTS = ["127.0.0.1", "localhost", "testserver"]


class Mensagem(BaseModel):
    texto: str = Field(min_length=1, max_length=LIMITE)


def criar_app(otto: Otto | None = None, hoje: date | None = None) -> FastAPI:
    app = FastAPI(title="Otto", docs_url=None, redoc_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=HOSTS)  # bloqueia DNS rebinding (Host estranho -> 400)

    @app.middleware("http")
    async def so_mesma_origem(request: Request, call_next):
        # CSRF: POST com Origin/Referer (quando o navegador envia) precisa ser o próprio servidor (mesmo host:porta)
        if request.method == "POST":
            for cab in ("origin", "referer"):
                valor = request.headers.get(cab)
                if valor is not None and urlsplit(valor).netloc != request.headers.get("host"):
                    return JSONResponse({"detail": "origem não permitida"}, status_code=403)
        return await call_next(request)
    # autoescape do Jinja2 ligado para .html; a página não usa JavaScript
    modelos = Jinja2Templates(directory=Path(__file__).parent / "web")
    # shortcut: sessões em memória e um Armazém compartilhado entre elas; ok para uso local de uma pessoa,
    # trocar por store persistente/por usuário se virar multiusuário
    # shortcut: teto de MAX_SESSOES descartando a mais antiga (ordem de criação), sem expiração por tempo;
    # trocar por TTL/LRU se houver uso real
    sessoes: dict[str, dict] = {}
    motor: list[Otto] = [otto] if otto else []

    def _otto() -> Otto:
        if not motor:
            motor.append(Otto.padrao(hoje=hoje or date.today()))
        return motor[0]

    def _sessao(request: Request) -> tuple[str, dict]:
        sid = request.cookies.get(COOKIE, "")
        if sid not in sessoes:
            sid = secrets.token_urlsafe(24)
            while len(sessoes) >= MAX_SESSOES:
                del sessoes[next(iter(sessoes))]
            sessoes[sid] = {"estado": Estado(), "historico": []}
        return sid, sessoes[sid]

    def _turno(sessao: dict, texto: str) -> dict:
        resposta, sessao["estado"] = _otto().responder(texto, sessao["estado"], hoje or date.today())
        dados = jsonable_encoder({
            "texto": resposta.texto, "decisao": resposta.decisao, "intencao": resposta.intencao,
            "confianca": resposta.confianca, "entidades": resposta.entidades, "cartao": resposta.cartao, "registrados": resposta.registrados,
            "trilha": [asdict(p) for p in resposta.trilha]})
        sessao["historico"] = (sessao["historico"] + [{"usuario": texto, **dados}])[-MAX_HISTORICO:]
        return dados

    def _com_cookie(resp, sid: str):
        resp.set_cookie(COOKIE, sid, httponly=True, samesite="strict")
        return resp

    def _pagina(request: Request, sid: str, sessao: dict, erro: str | None = None, status: int = 200):
        resp = modelos.TemplateResponse(request, "conversa.html", {
            "historico": sessao["historico"], "erro": erro, "limite": LIMITE}, status_code=status)
        return _com_cookie(resp, sid)

    @app.post("/api/chat")
    def chat(msg: Mensagem, request: Request):
        sid, sessao = _sessao(request)
        return _com_cookie(JSONResponse(_turno(sessao, msg.texto)), sid)

    @app.get("/saude")
    def saude():
        o = _otto()
        lim = o.limiares
        return {"ok": True, "intencoes": len(o.classificador.intencoes), "lista_intencoes": o.classificador.intencoes,
                "exemplos_treino": o.classificador.n_treino, "itens_base": len(o.base.itens),
                "limiares": {"LIMIAR_INTENCAO": lim.intencao, "MARGEM_MINIMA": lim.margem,
                             "LIMIAR_KB": lim.kb, "LIMIAR_ABSTER": lim.abster},
                "origem_limiares": lim.origem}

    @app.post("/reiniciar")
    def reiniciar(request: Request):
        # zera só a conversa desta sessão; o armazém (compartilhado) não é mexido
        sid, sessao = _sessao(request)
        sessao["estado"], sessao["historico"] = Estado(), []
        return _com_cookie(RedirectResponse("/", status_code=303), sid)

    @app.get("/")
    def inicio(request: Request):
        sid, sessao = _sessao(request)
        return _pagina(request, sid, sessao)

    @app.post("/enviar")
    async def enviar(request: Request):
        # python-multipart não está instalado: lê o formulário urlencoded à mão
        sid, sessao = _sessao(request)
        # shortcut: o corpo é lido inteiro antes de medir (sem Content-Length confiável); ok em 127.0.0.1
        if int(request.headers.get("content-length") or 0) > MAX_CORPO:
            return JSONResponse({"detail": "corpo grande demais"}, status_code=413)
        corpo = await request.body()
        if len(corpo) > MAX_CORPO:
            return JSONResponse({"detail": "corpo grande demais"}, status_code=413)
        campos = parse_qs(corpo.decode("utf-8", "replace"))
        texto = (campos.get("texto") or [""])[0].strip()
        if not texto or len(texto) > LIMITE:
            return _pagina(request, sid, sessao, f"Escreva entre 1 e {LIMITE} caracteres.", 422)
        _turno(sessao, texto)
        return _com_cookie(RedirectResponse("/#ultima", status_code=303), sid)

    return app


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(criar_app(), host="127.0.0.1", port=8000)
