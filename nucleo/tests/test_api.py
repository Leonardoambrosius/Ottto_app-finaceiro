from datetime import date

import pytest
from fastapi.testclient import TestClient

from otto_ia.api import criar_app
from otto_ia.pipeline import Otto

HOJE = date(2026, 11, 27)


@pytest.fixture(scope="module")
def otto(tmp_path_factory):
    return Otto.padrao(hoje=HOJE, pasta_local=tmp_path_factory.mktemp("local"))


@pytest.fixture
def cli(otto):
    return TestClient(criar_app(otto, HOJE))


def test_chat_texto_longo_422(cli):
    assert cli.post("/api/chat", json={"texto": "a" * 501}).status_code == 422


def test_chat_texto_vazio_422(cli):
    assert cli.post("/api/chat", json={"texto": ""}).status_code == 422


def test_chat_valido_traz_trilha(cli):
    r = cli.post("/api/chat", json={"texto": "gastei 12 reais no mercado"})
    assert r.status_code == 200
    j = r.json()
    assert j["texto"] and j["decisao"]
    assert [p["etapa"] for p in j["trilha"]][:2] == ["preprocessamento", "entidades"]


def _texto(c, t):
    return c.post("/api/chat", json={"texto": t}).json()["texto"]


def test_chat_mantem_estado_por_sessao(otto):
    a, novo = TestClient(criar_app(otto, HOJE)), TestClient(criar_app(otto, HOJE))
    _texto(a, "gastei no mercado")  # abre um esclarecimento (1 ou 2)
    assert _texto(a, "1") != _texto(novo, "1")


def test_sessoes_distintas_nao_dividem_estado(otto):
    a, b, ref = (TestClient(criar_app(otto, HOJE)) for _ in range(3))
    _texto(a, "gastei no mercado")
    assert _texto(b, "1") == _texto(ref, "1")


def test_pagina_inicial_acessivel(cli):
    r = cli.get("/")
    assert r.status_code == 200
    assert "<label" in r.text and "aria-live" in r.text
    assert "<script" not in r.text


def test_formulario_mostra_conversa_e_trilha(cli):
    r = cli.post("/enviar", content="texto=gastei+12+reais+no+mercado",
                 headers={"content-type": "application/x-www-form-urlencoded"}, follow_redirects=True)
    assert r.status_code == 200
    assert "gastei 12 reais no mercado" in r.text
    assert "preprocessamento" in r.text


def test_formulario_escapa_html(cli):
    r = cli.post("/enviar", content="texto=%3Cscript%3Ealert(1)%3C%2Fscript%3E",
                 headers={"content-type": "application/x-www-form-urlencoded"}, follow_redirects=True)
    assert "<script>alert" not in r.text
    assert "&lt;script&gt;" in r.text


def test_formulario_texto_longo_mostra_erro(cli):
    r = cli.post("/enviar", content="texto=" + "a" * 501,
                 headers={"content-type": "application/x-www-form-urlencoded"}, follow_redirects=True)
    assert r.status_code == 422
    assert 'role="alert"' in r.text


# ---------- /saude, /reiniciar, CSRF, limites, foco ----------

FORM = {"content-type": "application/x-www-form-urlencoded"}


def test_saude_mostra_intencoes_base_e_limiares(cli):
    r = cli.get("/saude")
    assert r.status_code == 200
    j = r.json()
    assert j["ok"] is True and j["intencoes"] == 9 and len(j["lista_intencoes"]) == 9
    assert j["exemplos_treino"] > 200 and j["itens_base"] > 0
    assert set(j["limiares"]) >= {"LIMIAR_INTENCAO", "MARGEM_MINIMA", "LIMIAR_KB", "LIMIAR_ABSTER"}
    assert j["origem_limiares"] == "arquivo"


def test_reiniciar_zera_a_conversa_da_sessao(cli):
    cli.post("/enviar", content="texto=gastei+12+reais+no+mercado", headers=FORM)
    assert "gastei 12 reais no mercado" in cli.get("/").text
    r = cli.post("/reiniciar", follow_redirects=False)
    assert r.status_code == 303
    assert "gastei 12 reais no mercado" not in cli.get("/").text


def test_reiniciar_limpa_esclarecimento_pendente(otto):
    a, ref = TestClient(criar_app(otto, HOJE)), TestClient(criar_app(otto, HOJE))
    _texto(a, "gastei no mercado")
    a.post("/reiniciar")
    assert _texto(a, "1") == _texto(ref, "1")


def test_post_de_outra_origem_e_rejeitado_e_nao_grava(otto):
    antes = len(otto.armazem.listar())
    c = TestClient(criar_app(otto, HOJE))
    r = c.post("/enviar", content="texto=gastei+12+reais+no+mercado",
               headers={**FORM, "Origin": "http://evil.example"})
    assert r.status_code == 403
    assert len(otto.armazem.listar()) == antes
    assert c.post("/reiniciar", headers={"Origin": "http://evil.example"}).status_code == 403
    assert c.post("/api/chat", json={"texto": "oi"}, headers={"Referer": "http://evil.example/x"}).status_code == 403
    assert c.post("/enviar", content="texto=oi", headers={**FORM, "Origin": "null"}).status_code == 403


def test_post_da_propria_origem_passa(cli):
    for origem in ("http://127.0.0.1:8000", "http://localhost:8000"):
        r = cli.post("/enviar", content="texto=oi", headers={**FORM, "Origin": origem, "Host": origem[7:]},
                     follow_redirects=False)
        assert r.status_code == 303, origem
    r = cli.post("/enviar", content="texto=oi", headers={**FORM, "Referer": "http://testserver/"},
                 follow_redirects=False)
    assert r.status_code == 303


def test_host_estranho_e_rejeitado(cli):
    assert cli.get("/", headers={"Host": "evil.example"}).status_code == 400


def test_corpo_grande_do_enviar_413(cli):
    r = cli.post("/enviar", content="texto=" + "a" * 9000, headers=FORM)
    assert r.status_code == 413


def test_sessoes_em_memoria_tem_teto(otto, monkeypatch):
    import otto_ia.api as api
    monkeypatch.setattr(api, "MAX_SESSOES", 3)
    app = criar_app(otto, HOJE)
    a, ref = TestClient(app), TestClient(app)
    _texto(a, "gastei no mercado")
    for _ in range(3):
        TestClient(app).get("/")  # 3 sessões novas empurram a mais antiga para fora
    assert _texto(a, "1") == _texto(ref, "1")


def test_chat_devolve_entidades(cli):
    j = cli.post("/api/chat", json={"texto": "gastei 12 reais no mercado"}).json()
    assert j["entidades"]["itens"][0]["valor_centavos"] == 1200


def test_pagina_move_foco_para_ultima_resposta_e_contorno_escuro(cli):
    r = cli.post("/enviar", content="texto=gastei+12+reais+no+mercado", headers=FORM, follow_redirects=False)
    assert r.headers["location"] == "/#ultima"
    html = cli.get("/").text
    assert 'id="ultima"' in html and 'tabindex="-1"' in html
    assert "#f2a900" not in html and "<label" in html and "aria-live" in html
