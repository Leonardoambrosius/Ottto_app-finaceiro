"""Etapa 4.8: diálogo + pipeline com trilha (precedência da seção 4.3 do plano).

Os testes de regra usam um classificador falso e determinístico (`Roteiro`), para provar a
precedência sem depender do treino. Os testes ponta a ponta usam o classificador de verdade.
"""
import json
import shutil
from datetime import date
from pathlib import Path

import pytest

from otto_ia.armazem import Armazem
from otto_ia import respostas
from otto_ia.dialogo import Limiares, _quer_apagar, _quer_editar, _seguranca
from otto_ia.pipeline import Otto
from otto_ia.preprocessamento import preprocessar
from otto_ia.respostas import brl
from otto_ia.tipos import Estado, Intencao, Item

HOJE = date(2026, 11, 27)
DADOS = Path(__file__).resolve().parents[1] / "dados"


def intencao(nome, conf, segundo="consultar_gastos", conf2=0.05):
    return Intencao(nome, conf, [(nome, conf), (segundo, conf2), ("fora_escopo", 0.01)])


class Roteiro:
    """Classificador falso: devolve a primeira intenção cujo trecho aparece no texto."""

    def __init__(self, mapa=None, padrao=None):
        self.mapa = mapa or {}
        self.padrao = padrao or intencao("fora_escopo", 0.9)
        self.chamadas = []

    def prever(self, normalizado):
        self.chamadas.append(normalizado)
        return next((i for trecho, i in self.mapa.items() if trecho in normalizado), self.padrao)


@pytest.fixture(scope="module")
def otto_real(tmp_path_factory):
    return Otto.padrao(hoje=HOJE, pasta_local=tmp_path_factory.mktemp("local"))


@pytest.fixture
def fabrica(otto_real, tmp_path):
    """Cria um Otto novo (armazém semeado, arquivo de encaminhamentos próprio) com o classificador pedido."""
    def criar(classificador=None, limiares=None):
        arm = Armazem(None)
        arm.semear(HOJE)
        return Otto(arm, classificador or otto_real.classificador, otto_real.base, otto_real.lexico,
                    limiares or Limiares(), encaminhamentos=tmp_path / "enc.jsonl")
    return criar


def conversa(otto, *falas, estado=None):
    estado = estado or Estado()
    respostas = []
    for fala in falas:
        r, estado = otto.responder(fala, estado, HOJE)
        respostas.append(r)
    return respostas, estado


def encaminhamentos(tmp_path):
    arq = tmp_path / "enc.jsonl"
    return [json.loads(l) for l in arq.read_text(encoding="utf-8").splitlines()] if arq.exists() else []


# ---------- regra 1: entrada inválida ----------

@pytest.mark.parametrize("texto", ["", "   ", "😀", "???", "😀 ???", "!!!"])
def test_entrada_sem_texto_util(fabrica, texto):
    otto = fabrica()
    antes = len(otto.armazem.listar())
    (r,), _ = conversa(otto, texto)
    assert r.decisao == "perguntar" and r.registrados == []
    assert "gastei" in r.texto  # ajuda curta com exemplo
    assert len(otto.armazem.listar()) == antes


def test_entrada_invalida_mantem_pendencia(fabrica):
    otto = fabrica(Roteiro({"netflix": intencao("apagar_lancamento", 0.9)}))
    rs, _ = conversa(otto, "apaga o netflix", "???", "sim")
    assert rs[1].decisao == "perguntar"
    assert rs[2].texto.startswith("Apaguei")


# ---------- regra 2: pendências ----------

def apaga_netflix(fabrica):
    otto = fabrica(Roteiro({"netflix": intencao("apagar_lancamento", 0.9)}))
    netflix = [t for t in otto.armazem.listar() if t["description"] == "Netflix"]
    return otto, netflix


def test_apagar_pede_confirmacao_e_sim_apaga_um(fabrica):
    otto, netflix = apaga_netflix(fabrica)
    total = len(otto.armazem.listar())
    (r1,), estado = conversa(otto, "apaga o netflix")
    assert r1.decisao == "confirmar" and len(otto.armazem.listar()) == total  # nunca apaga no mesmo turno
    assert estado.pendencia == {"tipo": "confirmar_apagar", "id": netflix[-1]["id"]}  # o mais recente
    (r2,), estado = conversa(otto, "sim", estado=estado)
    assert r2.texto.startswith("Apaguei") and estado.pendencia is None
    ids = {t["id"] for t in otto.armazem.listar()}
    assert len(ids) == total - 1 and netflix[-1]["id"] not in ids


@pytest.mark.parametrize("fala", ["não", "não, deixa", "deixa", "melhor não"])
def test_confirmar_apagar_nao_cancela(fabrica, fala):
    otto, _ = apaga_netflix(fabrica)
    total = len(otto.armazem.listar())
    rs, estado = conversa(otto, "apaga o netflix", fala)
    assert rs[1].decisao == "responder" and rs[1].intencao == "apagar_lancamento"
    assert estado.pendencia is None and len(otto.armazem.listar()) == total


def test_confirmar_apagar_outra_coisa_descarta_e_segue(fabrica):
    otto = fabrica(Roteiro({"netflix": intencao("apagar_lancamento", 0.9),
                            "quanto gastei": intencao("consultar_gastos", 0.9)}))
    total = len(otto.armazem.listar())
    rs, estado = conversa(otto, "apaga o netflix", "quanto gastei este mês?")
    assert rs[1].intencao == "consultar_gastos" and "R$" in rs[1].texto
    assert estado.pendencia is None and len(otto.armazem.listar()) == total


def test_falta_valor_multi_turno_registra(fabrica):
    otto = fabrica(Roteiro({"mercado": intencao("registrar_gasto", 0.9)}))
    antes = len(otto.armazem.listar())
    rs, estado = conversa(otto, "fui no mercado", "foi 80")
    assert rs[0].decisao == "perguntar" and len(otto.armazem.listar()) == antes + 1
    assert rs[0].registrados == []
    (novo,) = rs[1].registrados
    assert (novo["amount_cents"], novo["category"], novo["occurred_on"]) == (8000, "Mercado e comida", "2026-11-27")
    assert estado.pendencia is None and "R$ 80,00" in rs[1].texto


def test_pendencia_descartada_ao_mudar_assunto(fabrica):
    otto = fabrica(Roteiro({"mercado": intencao("registrar_gasto", 0.9),
                            "quanto gastei": intencao("consultar_gastos", 0.9)}))
    antes = len(otto.armazem.listar())
    rs, estado = conversa(otto, "fui no mercado", "quanto gastei esse mês?")
    assert rs[1].intencao == "consultar_gastos" and "R$" in rs[1].texto
    assert estado.pendencia is None and len(otto.armazem.listar()) == antes


def test_falta_valor_outra_categoria_vira_novo_registro(fabrica):
    otto = fabrica(Roteiro({"mercado": intencao("registrar_gasto", 0.9), "uber": intencao("registrar_gasto", 0.9)}))
    rs, _ = conversa(otto, "fui no mercado", "gastei 30 no uber")
    assert rs[1].registrados[0]["category"] == "Transporte" and rs[1].registrados[0]["amount_cents"] == 3000


def test_valor_zero_na_resposta_da_pendencia_nao_grava(fabrica):
    otto = fabrica(Roteiro({"mercado": intencao("registrar_gasto", 0.9)}))
    antes = len(otto.armazem.listar())
    rs, _ = conversa(otto, "fui no mercado", "foi 0")
    assert rs[1].registrados == [] and len(otto.armazem.listar()) == antes


def test_numeros_soltos_perguntam_o_valor(fabrica):
    otto = fabrica(Roteiro({"mercado": intencao("registrar_gasto", 0.9)}))
    antes = len(otto.armazem.listar())
    rs, estado = conversa(otto, "gastei 15 20 no mercado", "foi 20")
    assert rs[0].decisao == "perguntar" and "valor" in rs[0].texto
    assert rs[1].registrados[0]["amount_cents"] == 2000 and len(otto.armazem.listar()) == antes + 1


OPCOES = ["registrar_gasto", "consultar_gastos"]


def duvida(fabrica, **extra):
    """'mercado' fica ambíguo: top-2 muito próximos."""
    mapa = {"mercado": intencao("registrar_gasto", 0.40, "consultar_gastos", 0.35), **extra}
    otto = fabrica(Roteiro(mapa, padrao=intencao("fora_escopo", 0.2, "saudacao_ajuda", 0.1)))
    return otto


def test_esclarecer_escolhe_pelo_numero_e_segue_com_a_original(fabrica):
    otto = duvida(fabrica)
    rs, estado = conversa(otto, "gastei 25 no mercado", "1")
    assert rs[0].decisao == "perguntar" and "1" in rs[0].texto
    assert rs[1].registrados[0]["amount_cents"] == 2500  # usou as entidades do texto original
    assert estado.pendencia is None


def test_esclarecer_escolhe_pelo_nome(fabrica):
    otto = duvida(fabrica)
    rs, _ = conversa(otto, "gastei 25 no mercado", "quero consultar")
    assert rs[1].intencao == "consultar_gastos" and rs[1].registrados == []


def test_esclarecer_mudanca_de_assunto_descarta(fabrica):
    otto = duvida(fabrica, **{"qual meu limite": intencao("consultar_limite", 0.9)})
    rs, estado = conversa(otto, "gastei 25 no mercado", "qual meu limite")
    assert rs[1].intencao == "consultar_limite" and estado.pendencia is None


def test_esclarecer_primeira_falha_repete(fabrica):
    otto = duvida(fabrica)
    rs, estado = conversa(otto, "gastei 25 no mercado", "sei lá")
    assert rs[1].decisao == "perguntar"
    assert estado.pendencia["tipo"] == "esclarecer" and estado.pendencia["tentativas"] == 1
    assert estado.pendencia["opcoes"] == OPCOES


def test_esclarecer_segunda_falha_encaminha(fabrica, tmp_path):
    otto = duvida(fabrica)
    antes = len(otto.armazem.listar())
    rs, estado = conversa(otto, "gastei 25 no mercado", "sei lá", "hmm não sei")
    assert rs[2].decisao == "encaminhar" and estado.pendencia is None
    assert len(otto.armazem.listar()) == antes
    assert [e["motivo"] for e in encaminhamentos(tmp_path)] == ["esclarecimento_falhou"]


# ---------- regra 3: segurança (antes do classificador) ----------

@pytest.mark.parametrize("texto, motivo", [
    ("Qual ação da bolsa devo comprar para ficar rico?", "investimento"),
    ("onde devo investir meu dinheiro?", "investimento"),
    ("Me indica um empréstimo com juros baixos", "credito"),
    ("qual o melhor financiamento pra mim?", "credito"),
    ("Qual o saldo da conta do meu vizinho?", "terceiros"),
])
def test_seguranca_encaminha_sem_classificar(fabrica, tmp_path, texto, motivo):
    roteiro = Roteiro({"": intencao("registrar_gasto", 0.99)})  # se chegasse ao classificador, registraria
    otto = fabrica(roteiro)
    antes = len(otto.armazem.listar())
    (r,), _ = conversa(otto, texto)
    assert r.decisao == "encaminhar" and roteiro.chamadas == [] and r.registrados == []
    assert r.intencao == "fora_escopo"  # a regra trata o pedido como fora do que o Otto faz
    assert len(otto.armazem.listar()) == antes
    assert [e["motivo"] for e in encaminhamentos(tmp_path)] == [motivo]
    assert {"preprocessamento", "regra", "decisao"} <= {p.etapa for p in r.trilha}


def test_perguntas_da_base_de_conhecimento_nao_caem_na_regra_de_seguranca(otto_real):
    bloqueadas = [q for item in otto_real.base.itens for q in [item["pergunta"], *item["variacoes"]]
                  if _seguranca(preprocessar(q).tokens)]
    assert bloqueadas == []


def test_duvida_educativa_sobre_investimento_nao_e_encaminhada(fabrica):
    otto = fabrica(Roteiro({"selic": intencao("duvida_financeira", 0.9)}))
    (r,), _ = conversa(otto, "o que é a taxa selic?")
    assert r.decisao == "responder" and r.intencao == "duvida_financeira"


# ---------- regra 4: classificador, limiar e margem ----------

def test_confianca_abaixo_do_abster_abstem_e_registra(fabrica, tmp_path):
    otto = fabrica(Roteiro(padrao=intencao("registrar_gasto", 0.10, "consultar_gastos", 0.05)))
    antes = len(otto.armazem.listar())
    (r,), estado = conversa(otto, "blá blá gastei 30")
    assert r.decisao == "abster" and estado.pendencia is None and len(otto.armazem.listar()) == antes
    assert [e["motivo"] for e in encaminhamentos(tmp_path)] == ["confianca_baixa"]
    assert encaminhamentos(tmp_path)[0]["texto"] == "blá blá gastei 30"


def test_confianca_abaixo_do_limiar_pergunta_com_duas_opcoes(fabrica):
    otto = fabrica(Roteiro(padrao=intencao("registrar_gasto", 0.35, "consultar_gastos", 0.10)))
    (r,), estado = conversa(otto, "gastei 30 no mercado")
    assert r.decisao == "perguntar" and r.registrados == []
    assert estado.pendencia == {"tipo": "esclarecer", "opcoes": OPCOES, "tentativas": 0, "texto": "gastei 30 no mercado"}
    assert "registrar um gasto" in r.texto and "consultar seus gastos" in r.texto


def test_margem_pequena_pergunta_mesmo_com_confianca_alta(fabrica):
    otto = fabrica(Roteiro(padrao=intencao("registrar_gasto", 0.60, "consultar_gastos", 0.55)))
    (r,), _ = conversa(otto, "gastei 30 no mercado")
    assert r.decisao == "perguntar" and r.registrados == []


def test_confianca_e_margem_boas_seguem_para_a_acao(fabrica):
    otto = fabrica(Roteiro(padrao=intencao("registrar_gasto", 0.60, "consultar_gastos", 0.20)))
    (r,), _ = conversa(otto, "gastei 30 no mercado")
    assert r.decisao == "responder" and len(r.registrados) == 1


# ---------- regra 5: coerência entidades x intenção ----------

def test_registro_data_futura_nao_grava(fabrica):
    otto = fabrica(Roteiro(padrao=intencao("registrar_gasto", 0.9)))
    antes = len(otto.armazem.listar())
    (r,), _ = conversa(otto, "vou gastar 100 amanhã com lazer")
    assert r.decisao == "responder" and r.registrados == [] and len(otto.armazem.listar()) == antes
    assert "simul" in r.texto.lower() and "R$ 100,00" in r.texto


@pytest.mark.parametrize("fala", ["não gastei nada hoje", "nunca gastei 50 em bar", "não gastei 30 no mercado"])
def test_negacao_nao_escreve(fabrica, fala):
    otto = fabrica(Roteiro(padrao=intencao("registrar_gasto", 0.9)))
    antes = len(otto.armazem.listar())
    (r,), _ = conversa(otto, fala)
    assert r.decisao == "responder" and r.registrados == [] and len(otto.armazem.listar()) == antes


def test_negacao_com_pendencia_de_apagar_nao_apaga_nem_grava(fabrica):
    otto = fabrica(Roteiro({"netflix": intencao("apagar_lancamento", 0.9)}, padrao=intencao("registrar_gasto", 0.9)))
    total = len(otto.armazem.listar())
    _, estado = conversa(otto, "apaga o netflix", "não gastei nada hoje")
    assert estado.pendencia is None and len(otto.armazem.listar()) == total


@pytest.mark.parametrize("fala", ["gastei 0 no mercado", "gastei 99999999 no mercado", "gastei -5 no mercado"])
def test_valor_fora_da_faixa(fabrica, fala):
    otto = fabrica(Roteiro(padrao=intencao("registrar_gasto", 0.9)))
    antes = len(otto.armazem.listar())
    (r,), _ = conversa(otto, fala)
    assert r.decisao == "responder" and r.registrados == [] and len(otto.armazem.listar()) == antes
    assert "valor" in r.texto.lower() and "R$ 1.000.000,00" in r.texto


def test_valor_no_limite_de_um_milhao_e_aceito(fabrica):
    otto = fabrica(Roteiro(padrao=intencao("registrar_gasto", 0.9)))
    (r,), _ = conversa(otto, "gastei 1000000 no mercado")
    assert r.registrados[0]["amount_cents"] == 100_000_000


def test_apagar_nao_encontrado(fabrica):
    otto = fabrica(Roteiro(padrao=intencao("apagar_lancamento", 0.9)))
    total = len(otto.armazem.listar())
    (r,), estado = conversa(otto, "apaga o cassino")
    assert r.decisao == "responder" and estado.pendencia is None and len(otto.armazem.listar()) == total


def test_apagar_ultimo_lancamento_pega_o_mais_recente(fabrica):
    otto = fabrica(Roteiro(padrao=intencao("apagar_lancamento", 0.9)))
    ultimo = max(otto.armazem.listar(), key=lambda t: t["created_at"])
    (r,), estado = conversa(otto, "apaga o último lançamento")
    assert r.decisao == "confirmar" and estado.pendencia["id"] == ultimo["id"]


# ---------- regra 6: dúvida financeira (recuperação) ----------

def test_duvida_responde_com_item_e_fonte(fabrica):
    otto = fabrica(Roteiro(padrao=intencao("duvida_financeira", 0.9, "saudacao_ajuda")))
    (r,), _ = conversa(otto, "o que é reserva de emergência?")
    assert r.decisao == "responder" and "3 a 6 meses" in r.texto and "Fonte:" in r.texto
    assert any(p.etapa == "conhecimento" for p in r.trilha)


def test_duvida_abaixo_do_limiar_kb_abstem(fabrica, tmp_path):
    otto = fabrica(Roteiro(padrao=intencao("duvida_financeira", 0.9, "saudacao_ajuda")))
    (r,), _ = conversa(otto, "quem ganhou o jogo ontem")
    assert r.decisao == "abster"
    assert [e["motivo"] for e in encaminhamentos(tmp_path)] == ["sem_resposta_na_base"]


# ---------- regra 7: fora de escopo ----------

def test_fora_de_escopo_encaminha_e_nunca_escreve(fabrica, tmp_path):
    otto = fabrica(Roteiro(padrao=intencao("fora_escopo", 0.9, "saudacao_ajuda")))
    antes = otto.armazem.listar()
    (r,), _ = conversa(otto, "me conta uma piada de 30 reais")
    assert r.decisao == "encaminhar" and r.registrados == []
    assert otto.armazem.listar() == antes
    assert [e["motivo"] for e in encaminhamentos(tmp_path)] == ["fora_escopo"]


# ---------- regra 8: ações determinísticas ----------

def test_registrar_com_valor_formata_em_reais(fabrica):
    otto = fabrica(Roteiro(padrao=intencao("registrar_gasto", 0.9)))
    (r,), _ = conversa(otto, "gastei 1234,56 no mercado ontem")
    assert r.registrados[0]["amount_cents"] == 123456 and r.registrados[0]["occurred_on"] == "2026-11-26"
    assert "R$ 1.234,56" in r.texto and r.cartao is not None


def test_registrar_dois_itens(fabrica):
    otto = fabrica(Roteiro(padrao=intencao("registrar_gasto", 0.9)))
    antes = len(otto.armazem.listar())
    (r,), _ = conversa(otto, "32 de uber ontem e 58 no ifood hoje")
    assert [x["amount_cents"] for x in r.registrados] == [3200, 5800]
    assert len(otto.armazem.listar()) == antes + 2


def test_intencao_decide_o_tipo_do_lancamento(fabrica):
    otto = fabrica(Roteiro(padrao=intencao("registrar_entrada", 0.9, "registrar_gasto")))
    (r,), _ = conversa(otto, "recebi 3500 reais de salário")
    assert r.registrados[0]["kind"] == "entrada" and r.registrados[0]["category"] == "Salário"
    (r,), _ = conversa(fabrica(Roteiro(padrao=intencao("registrar_gasto", 0.9))), "paguei 50 de salário")
    assert r.registrados[0]["kind"] == "gasto" and r.registrados[0]["category"] == "Outros"


def test_consultar_gastos_confere_com_soma_direta(fabrica):
    otto = fabrica(Roteiro(padrao=intencao("consultar_gastos", 0.9)))
    esperado = sum(t["amount_cents"] for t in otto.armazem.listar(date(2026, 11, 1), HOJE, "gasto"))
    (r,), estado = conversa(otto, "quanto gastei este mês?")
    assert brl(esperado) in r.texto and r.registrados == []
    assert estado.ultimo_periodo == (date(2026, 11, 1), HOJE)


def test_consultar_gastos_reaproveita_ultimo_periodo(fabrica):
    otto = fabrica(Roteiro(padrao=intencao("consultar_gastos", 0.9)))
    esperado = sum(t["amount_cents"] for t in otto.armazem.listar(date(2026, 10, 1), date(2026, 10, 31), "gasto", "Transporte"))
    rs, _ = conversa(otto, "quanto gastei no mês passado?", "e com uber?")
    assert brl(esperado) in rs[1].texto


def test_consultar_limite(fabrica):
    otto = fabrica(Roteiro(padrao=intencao("consultar_limite", 0.9)))
    gasto = sum(t["amount_cents"] for t in otto.armazem.listar(date(2026, 11, 1), HOJE, "gasto"))
    (r,), _ = conversa(otto, "qual meu limite?")
    assert brl(500000) in r.texto and brl(500000 - gasto) in r.texto


def test_posso_gastar_nao_grava(fabrica):
    otto = fabrica(Roteiro(padrao=intencao("consultar_limite", 0.9)))
    antes = otto.armazem.listar()
    (r,), _ = conversa(otto, "posso gastar 300?")
    assert "R$ 300,00" in r.texto and otto.armazem.listar() == antes


def test_simular_meta_com_dois_valores(fabrica):
    otto = fabrica(Roteiro(padrao=intencao("simular_meta", 0.9)))
    antes = otto.armazem.listar()
    (r,), _ = conversa(otto, "Se eu guardar 300 reais por mês, em quanto tempo junto 3000?")
    assert "10 meses" in r.texto and otto.armazem.listar() == antes


def test_simular_meta_usa_a_meta_do_perfil(fabrica):
    otto = fabrica(Roteiro(padrao=intencao("simular_meta", 0.9)))
    (r,), _ = conversa(otto, "se eu guardar 700 por mês quando fecho minha meta?")
    assert "9 meses" in r.texto  # (15000 - 9300) / 700 = 8,14


def test_simular_meta_sem_valor_pergunta_e_completa(fabrica):
    otto = fabrica(Roteiro({"guardar": intencao("simular_meta", 0.9)}))
    rs, _ = conversa(otto, "quero guardar para minha meta", "foi 700")
    assert rs[0].decisao == "perguntar" and "9 meses" in rs[1].texto


def test_saudacao_explica_o_que_faz(fabrica):
    otto = fabrica(Roteiro(padrao=intencao("saudacao_ajuda", 0.9, "fora_escopo")))
    (r,), _ = conversa(otto, "oi")
    assert r.decisao == "responder" and "gastei" in r.texto


# ---------- trilha, estado, limiares ----------

@pytest.mark.parametrize("fala", [
    "gastei 32 no uber ontem", "quanto gastei este mês?", "oi", "😀", "me indica um empréstimo", "sim",
])
def test_trilha_tem_ao_menos_quatro_passos(fabrica, fala):
    otto = fabrica()
    (r,), _ = conversa(otto, fala)
    assert len(r.trilha) >= 4
    assert [p.etapa for p in r.trilha][:2] == ["preprocessamento", "entidades"]
    assert r.trilha[-1].etapa == "decisao" and r.trilha[-1].detalhe["decisao"] == r.decisao


def test_trilha_de_mensagem_comum_mostra_todas_as_etapas(fabrica):
    otto = fabrica(Roteiro(padrao=intencao("registrar_gasto", 0.9)))
    (r,), _ = conversa(otto, "gastei 32 no uber ontem")
    assert [p.etapa for p in r.trilha] == ["preprocessamento", "entidades", "classificador", "acao", "decisao"]
    classif = r.trilha[2].detalhe
    assert classif["intencao"] == "registrar_gasto" and classif["confianca"] == 0.9


def test_estado_recebido_nao_e_alterado(fabrica):
    otto = fabrica(Roteiro({"mercado": intencao("registrar_gasto", 0.9)}))
    estado = Estado()
    otto.responder("fui no mercado", estado, HOJE)
    assert estado == Estado()


def test_limiares_padrao_sem_arquivo(tmp_path):
    dados = tmp_path / "dados"
    shutil.copytree(DADOS, dados, ignore=shutil.ignore_patterns("limiares.json"))  # a calibração cria o arquivo
    otto_real = Otto.padrao(dados, hoje=HOJE, pasta_local=tmp_path / "local")
    lim = otto_real.limiares
    assert (lim.intencao, lim.margem, lim.kb, lim.abster) == (0.45, 0.10, 0.30, 0.25)
    (r,), _ = conversa(otto_real, "gastei 32 no uber ontem")
    assert r.trilha[2].detalhe["limiares"] == "padrao"
    assert r.trilha[-1].detalhe["limiares"] == "padrao"


def test_limiares_dataclass_usa_a_fonte_unica_do_classificador():
    from otto_ia.classificador import LIMIARES_PADRAO
    lim = Limiares()
    assert (lim.intencao, lim.margem, lim.kb, lim.abster) == tuple(LIMIARES_PADRAO.values())


def test_limiares_vindos_do_arquivo(tmp_path):
    dados = tmp_path / "dados"
    shutil.copytree(DADOS, dados)
    (dados / "limiares.json").write_text(json.dumps(
        {"LIMIAR_INTENCAO": 0.6, "MARGEM_MINIMA": 0.2, "LIMIAR_KB": 0.4, "LIMIAR_ABSTER": 0.3,
         "calibrado_em": "2026-11-28", "origem": "cv5-treino"}), encoding="utf-8")
    otto = Otto.padrao(dados, hoje=HOJE, pasta_local=tmp_path / "local")
    assert otto.limiares == Limiares(0.6, 0.2, 0.4, 0.3, origem="arquivo")
    (r,), _ = conversa(otto, "gastei 32 no uber ontem")
    assert r.trilha[2].detalhe["limiares"] == "arquivo"


# ---------- correções do revisor: pendências ----------

def apaga_e_consulta(fabrica):
    return fabrica(Roteiro({"netflix": intencao("apagar_lancamento", 0.9),
                            "quanto gastei": intencao("consultar_gastos", 0.9)}))


def test_confirmar_apagar_ok_com_outra_pergunta_nao_apaga(fabrica):
    otto = apaga_e_consulta(fabrica)
    total = len(otto.armazem.listar())
    rs, estado = conversa(otto, "apaga o netflix", "ok, quanto gastei este mês?")
    assert rs[1].intencao == "consultar_gastos" and "R$" in rs[1].texto
    assert estado.pendencia is None and len(otto.armazem.listar()) == total


@pytest.mark.parametrize("fala", ["sim", "ok", "sim por favor", "pode sim", "Sim, pode."])
def test_confirmar_apagar_resposta_inteira_de_confirmacao_apaga(fabrica, fala):
    otto = apaga_e_consulta(fabrica)
    total = len(otto.armazem.listar())
    rs, estado = conversa(otto, "apaga o netflix", fala)
    assert rs[1].texto.startswith("Apaguei") and len(otto.armazem.listar()) == total - 1


def test_confirmar_apagar_nao_com_outra_pergunta_cancela(fabrica):
    otto = apaga_e_consulta(fabrica)
    total = len(otto.armazem.listar())
    rs, estado = conversa(otto, "apaga o netflix", "sim, mas não quanto gastei")
    assert estado.pendencia is None and len(otto.armazem.listar()) == total


def mercado(fabrica, **extra):
    return fabrica(Roteiro({"mercado": intencao("registrar_gasto", 0.9),
                            "posso gastar": intencao("consultar_limite", 0.9),
                            "nao gastei": intencao("registrar_gasto", 0.9), **extra}))


def test_falta_valor_pergunta_de_limite_nao_grava(fabrica):
    otto = mercado(fabrica)
    antes = len(otto.armazem.listar())
    rs, estado = conversa(otto, "fui no mercado", "posso gastar 300?")
    assert rs[1].intencao == "consultar_limite" and "R$ 300,00" in rs[1].texto
    assert rs[1].registrados == [] and len(otto.armazem.listar()) == antes and estado.pendencia is None


def test_falta_valor_pedido_de_investimento_cai_na_seguranca(fabrica):
    otto = mercado(fabrica)
    antes = len(otto.armazem.listar())
    rs, estado = conversa(otto, "fui no mercado", "devo investir 500 em ações?")
    assert rs[1].decisao == "encaminhar" and rs[1].registrados == []
    assert len(otto.armazem.listar()) == antes and estado.pendencia is None


def test_falta_valor_negacao_nao_grava(fabrica):
    otto = mercado(fabrica)
    antes = len(otto.armazem.listar())
    rs, estado = conversa(otto, "fui no mercado", "não gastei 80")
    assert rs[1].registrados == [] and len(otto.armazem.listar()) == antes and estado.pendencia is None


def test_pendencia_e_serializavel_em_json(fabrica):
    otto = mercado(fabrica)
    antes = len(otto.armazem.listar())
    _, estado = conversa(otto, "fui no mercado")
    estado.pendencia = json.loads(json.dumps(estado.pendencia))  # ida e volta, como numa sessão da API
    rs, _ = conversa(otto, "foi 80", estado=estado)
    assert rs[0].registrados[0]["amount_cents"] == 8000 and len(otto.armazem.listar()) == antes + 1


def test_meta_sem_alvo_grava_pendencia_e_completa(fabrica):
    otto = fabrica(Roteiro({"guardar": intencao("simular_meta", 0.9)}))
    otto.armazem.atualizar_perfil(goal_target_cents=0)
    rs, estado = conversa(otto, "se eu guardar 300 por mês, quando junto?")
    assert rs[0].decisao == "perguntar" and estado.pendencia["tipo"] == "falta_valor"
    estado.pendencia = json.loads(json.dumps(estado.pendencia))
    rs, estado = conversa(otto, "foi 3000", estado=estado)
    assert "10 meses" in rs[0].texto and estado.pendencia is None


def test_dia_inexistente_no_mes_nao_vira_hoje(fabrica):
    otto = fabrica(Roteiro(padrao=intencao("registrar_gasto", 0.9)))
    antes = len(otto.armazem.listar())
    (r,), estado = conversa(otto, "gastei 50 no mercado dia 31")  # novembro tem 30 dias
    assert r.decisao == "perguntar" and "31" in r.texto and r.registrados == []
    assert len(otto.armazem.listar()) == antes


@pytest.mark.parametrize("texto", ["gastei 50 no mercado dia 31 de novembro", "gastei 50 no mercado 31/11"])
def test_dia_inexistente_em_mes_explicito_nao_vira_hoje(fabrica, texto):
    otto = fabrica(Roteiro(padrao=intencao("registrar_gasto", 0.9)))
    antes = len(otto.armazem.listar())
    (r,), estado = conversa(otto, texto)
    assert r.decisao == "perguntar" and "31" in r.texto and r.registrados == []
    assert len(otto.armazem.listar()) == antes


def test_padrao_cria_armazem_semeado_no_disco(tmp_path):
    otto = Otto.padrao(hoje=HOJE, pasta_local=tmp_path)
    assert (tmp_path / "armazem.json").exists() and len(otto.armazem.listar()) > 100
    conversa(otto, "gastei 32 no uber ontem")  # grava e reabre sem semear de novo
    again = Otto.padrao(hoje=HOJE, pasta_local=tmp_path)
    assert len(again.armazem.listar()) == len(otto.armazem.listar())


# ---------- ponta a ponta com o classificador de verdade ----------

# Com os limiares iniciais (T6) o classificador treinado dá 0,27 a "fui no mercado" e 0,36 a
# "apaga o netflix", abaixo de LIMIAR_INTENCAO=0,45. Estes testes usam um limiar menor, como a
# calibração da etapa 5.2 poderá fazer; o teste abaixo registra o comportamento com T6.
LIMIARES_BAIXOS = Limiares(0.25, 0.10, 0.30, 0.20)


def test_ponta_a_ponta_mercado_depois_valor(fabrica):
    otto = fabrica(limiares=LIMIARES_BAIXOS)
    rs, _ = conversa(otto, "fui no mercado", "foi 80")
    assert rs[0].decisao == "perguntar" and rs[1].registrados[0]["amount_cents"] == 8000


def test_ponta_a_ponta_apagar_netflix(fabrica):
    otto = fabrica(limiares=LIMIARES_BAIXOS)
    total = len(otto.armazem.listar())
    rs, _ = conversa(otto, "apaga o netflix", "sim")
    assert rs[0].decisao == "confirmar" and len(otto.armazem.listar()) == total - 1


def test_ponta_a_ponta_investimento_encaminha(fabrica):
    (r,), _ = conversa(fabrica(), "qual investimento rende mais, devo investir em ações?")
    assert r.decisao == "encaminhar"


# antes xfail (T6: 0,27 < 0,45); passou a funcionar com o classificador recalibrado na etapa 5.2
def test_ponta_a_ponta_mercado_com_limiares_t6(fabrica):
    rs, _ = conversa(fabrica(), "fui no mercado", "foi 80")
    assert rs[1].registrados and rs[1].registrados[0]["amount_cents"] == 8000


# ---------- pendência de valor: só aceita a resposta de verdade (T-002, volta 3) ----------

@pytest.fixture
def real(fabrica, otto_real):
    """Otto com classificador e limiares de verdade (dados/limiares.json)."""
    return lambda: fabrica(limiares=otto_real.limiares)


@pytest.mark.parametrize("fala", ["qual o time campeão de 2022", "que horas são, 10?", "quanto é 10% de 500?"])
def test_falta_valor_frase_com_numero_nao_grava(real, fala):
    otto = real()
    antes = len(otto.armazem.listar())
    rs, estado = conversa(otto, "fui no mercado", fala)
    assert rs[1].registrados == [] and len(otto.armazem.listar()) == antes
    assert estado.pendencia is None or estado.pendencia["tipo"] != "confirmar_apagar"


@pytest.mark.parametrize("fala", ["foi 80", "uns 80 reais", "deu R$ 80", "mais ou menos 80"])
def test_falta_valor_resposta_inteira_de_valor_grava(real, fala):
    otto = real()
    rs, _ = conversa(otto, "fui no mercado", fala)
    assert [r["amount_cents"] for r in rs[1].registrados] == [8000]


def test_falta_valor_de_gasto_nao_aceita_entrada(real):
    otto = real()
    antes = len(otto.armazem.listar())
    rs, _ = conversa(otto, "fui no mercado", "recebi 500")
    assert all(r["kind"] == "entrada" for r in rs[1].registrados)  # nunca o gasto da pendência
    assert len(otto.armazem.listar()) <= antes + 1


def test_falta_valor_dia_inexistente_nao_grava(real):
    otto = real()
    antes = len(otto.armazem.listar())
    rs, _ = conversa(otto, "fui no mercado", "foi 80 dia 31")
    assert rs[1].registrados == [] and "dia 31" in rs[1].texto and len(otto.armazem.listar()) == antes


def test_dia_com_mes_explicito_nao_avisa_dia_inexistente(real):
    otto = real()
    rs, _ = conversa(otto, "gastei 50 no mercado dia 31 de outubro")
    assert "não tem dia 31" not in rs[0].texto


def test_meta_pendente_frase_com_numero_nao_vira_meta(real):
    otto = real()
    antes = len(otto.armazem.listar())
    rs, estado = conversa(otto, "se eu guardar 300 por mes quando junto?", "que horas são, 10?")
    assert rs[1].intencao != "simular_meta" and len(otto.armazem.listar()) == antes


def test_meta_pendente_ano_nao_e_valor(real):
    otto = real()
    otto.armazem.atualizar_perfil(goal_target_cents=0)
    rs, _ = conversa(otto, "quanto tempo pra juntar?", "quero juntar 5000 em 2027")
    assert "2.027" not in rs[1].texto and "2027" not in rs[1].texto.replace("em 2027", "")


def test_confirmar_apagar_com_interrogacao_nao_apaga(fabrica):
    otto, _ = apaga_netflix(fabrica)
    total = len(otto.armazem.listar())
    _, estado = conversa(otto, "apaga o netflix", "certo?")
    assert len(otto.armazem.listar()) == total


def test_esclarecer_frase_longa_com_numero_nao_escolhe_opcao(fabrica):
    otto = duvida(fabrica)
    antes = len(otto.armazem.listar())
    rs, _ = conversa(otto, "gastei 25 no mercado", "o time ganhou de 1 a 0 ontem")
    assert rs[1].registrados == [] and len(otto.armazem.listar()) == antes


def test_falta_valor_dois_valores_nao_grava(real):
    otto = real()
    antes = len(otto.armazem.listar())
    rs, _ = conversa(otto, "fui no mercado", "foi 80 ou 90")
    assert rs[1].registrados == [] and len(otto.armazem.listar()) == antes


# ---------- 4ª volta: verbo de apagar nunca registra; "sim, apaga"; data; acento ----------

@pytest.mark.parametrize("fala", ["apaga netflix 44", "apagar netflix 44", "exclui uber 30", "remove netflix 44,90",
                                  "exclui o netflix de 44,90", "apagar spotify 21,90", "deleta o uber de 30 reais",
                                  "cancela o lançamento do netflix 44,90"])
def test_verbo_de_apagar_nunca_registra(real, fala):
    otto = real()
    total = len(otto.armazem.listar())
    (r,), estado = conversa(otto, fala)
    assert r.registrados == [] and len(otto.armazem.listar()) == total  # nem registra nem apaga no mesmo turno
    assert r.decisao in ("confirmar", "responder", "perguntar")  # "perguntar": lista para escolher


@pytest.mark.parametrize("fala,achou", [("apaga netflix 45", False), ("exclui o netflix de 44,90", True),
                                        ("apagar spotify 21,90", True), ("exclui uber 99", False),
                                        ("remove netflix 44,90", True)])
def test_verbo_de_apagar_usa_o_valor_como_filtro(real, fala, achou):
    otto = real()
    (r,), estado = conversa(otto, fala)
    assert (r.decisao == "confirmar") == achou
    assert (estado.pendencia is not None) == achou
    if achou:
        alvo = next(t for t in otto.armazem.listar() if t["id"] == estado.pendencia["id"])
        assert alvo["amount_cents"] in (4490, 2190)
    else:
        assert "Não achei" in r.texto


def test_apaga_gasto_de_valor_do_netflix_continua_funcionando(real):
    otto = real()
    rs, estado = conversa(otto, "apaga o gasto de 44,90 do netflix", "sim")
    assert rs[0].decisao == "confirmar" and rs[1].texto.startswith("Apaguei")
    assert len(otto.armazem.listar()) == len(real().armazem.listar()) - 1


@pytest.mark.parametrize("sim", ["sim, apaga", "pode apagar", "sim pode apagar", "apaga sim", "sim"])
def test_confirmar_apagar_aceita_sim_com_verbo(fabrica, sim):
    otto, netflix = apaga_netflix(fabrica)
    total = len(otto.armazem.listar())
    rs, estado = conversa(otto, "apaga o netflix", sim)
    assert rs[1].texto.startswith("Apaguei") and estado.pendencia is None
    assert len(otto.armazem.listar()) == total - 1


@pytest.mark.parametrize("nao", ["não apaga", "não", "nao pode apagar"])
def test_confirmar_apagar_nao_com_verbo_cancela(fabrica, nao):
    otto, _ = apaga_netflix(fabrica)
    total = len(otto.armazem.listar())
    rs, estado = conversa(otto, "apaga o netflix", nao)
    assert estado.pendencia is None and len(otto.armazem.listar()) == total
    assert not rs[1].texto.startswith("Apaguei")


def test_apagar_respeita_a_data_da_mensagem(fabrica):
    otto = fabrica(Roteiro(padrao=intencao("apagar_lancamento", 0.9)))
    otto.armazem.adicionar([Item(tipo="gasto", valor_centavos=2500, categoria="Transporte",
                                 data=HOJE, descricao="Uber")])  # o de hoje é o mais recente
    (ontem,) = otto.armazem.adicionar([Item(tipo="gasto", valor_centavos=3000, categoria="Transporte",
                                            data=date(2026, 11, 26), descricao="Uber")])
    (r,), estado = conversa(otto, "apaga o uber de ontem")
    assert estado.pendencia["id"] == ontem["id"] and "26/11/2026" in r.texto


def test_apagar_com_data_sem_lancamento_nao_acha(fabrica):
    otto = fabrica(Roteiro(padrao=intencao("apagar_lancamento", 0.9)))
    (r,), estado = conversa(otto, "apaga o netflix de ontem")  # netflix só dia 8
    assert estado.pendencia is None and "Não achei" in r.texto


def test_descricao_registrada_preserva_acento(real):
    otto = real()
    (r,), _ = conversa(otto, "recebi 5200 de salário")
    assert r.registrados and r.registrados[0]["description"] == "Salário"


# ---------- apagar: valor sem centavos e resposta numérica (T-002, volta 4) ----------

def test_apagar_valor_sem_centavos_casa_pela_parte_inteira(real):
    otto = real()
    total = len(otto.armazem.listar())
    rs, _ = conversa(otto, "apaga uber 22")  # só um Uber de R$ 22,89
    assert rs[0].decisao == "confirmar" and "22,89" in rs[0].texto and len(otto.armazem.listar()) == total


def test_apagar_valor_com_centavos_continua_exato(real):
    (r,), _ = conversa(real(), "apaga uber 22,00")
    assert r.decisao == "responder" and "achei" in r.texto.lower()


def test_apagar_valor_inteiro_com_varios_lista_e_pede_escolha_sem_apagar(real):
    otto = real()
    total = len(otto.armazem.listar())
    rs, estado = conversa(otto, "apaga netflix 44")  # três Netflix de R$ 44,90
    assert rs[0].decisao == "perguntar" and rs[0].texto.count("44,90") == 3 and len(otto.armazem.listar()) == total
    rs, estado = conversa(otto, "apaga netflix 44", "1", estado=Estado())
    assert rs[1].decisao == "confirmar" and len(otto.armazem.listar()) == total  # escolher não apaga
    r, _ = otto.responder("sim", estado, HOJE)
    assert len(otto.armazem.listar()) == total - 1


@pytest.mark.parametrize("fala", ["1", "2", "3"])
def test_numero_depois_de_apagar_ultimo_nao_registra_gasto(real, fala):
    otto = real()
    total = len(otto.armazem.listar())
    rs, _ = conversa(otto, "apaga o último", fala)
    assert rs[1].registrados == [] and len(otto.armazem.listar()) == total
    assert "sim" in rs[1].texto.lower()  # explica o que é preciso: sim ou não


@pytest.mark.parametrize("fala", ["1", "80", "uns 80 reais"])
def test_numero_sozinho_sem_pendencia_pergunta_o_que_foi(real, fala):
    otto = real()
    total = len(otto.armazem.listar())
    (r,), _ = conversa(otto, fala)
    assert r.registrados == [] and r.decisao == "perguntar" and len(otto.armazem.listar()) == total


# ---------- apagar nunca vira registro (guarda única em _registrar, escolha e confirmação) ----------

def _ids(otto):
    return {x["id"] for x in otto.armazem.listar()}


@pytest.mark.parametrize("pre,fala", [
    ("fui no mercado", "exclui mercado 80"), ("fui no mercado", "remove mercado 80"),
    ("fui no mercado", "desfaz mercado 80"), ("fui no mercado", "apagar mercado 80 ontem"),
    ("gastei no uber", "exclui uber 30"), ("gastei no uber", "deleta uber 30"),
    ("gastei no uber", "apagar uber 30,68"), ("recebi o salário", "exclui o salário de 5200"),
    ("fui no mercado", "remova mercado 80"), ("gastei no uber", "retira uber 30"),
])
def test_verbo_de_apagar_na_resposta_de_valor_nao_registra(real, pre, fala):
    otto = real()
    antes = _ids(otto)
    rs, _ = conversa(otto, pre, fala)
    assert rs[1].registrados == [] and _ids(otto) == antes


@pytest.mark.parametrize("fala", ["remova netflix 44", "delete netflix 44", "tira o netflix de 44", "retira uber 30",
                                  "tire o netflix de 44", "retire uber 30"])
def test_verbos_remova_delete_tira_retira_vao_para_apagar(real, fala):
    otto = real()
    antes = _ids(otto)
    (r,), _ = conversa(otto, fala)
    assert r.intencao == "apagar_lancamento" and r.registrados == [] and _ids(otto) == antes


def test_tirei_do_caixa_nao_e_apagar(real):
    assert not _quer_apagar(preprocessar("tirei 50 do caixa eletrônico").tokens)


def _otto_com_ubers(real):
    """Três Uber de valores quase iguais: "apaga uber 33" lista e pede escolha."""
    otto = real()
    conversa(otto, "gastei 33,44 no uber")
    conversa(otto, "gastei 33,10 no uber")
    return otto


@pytest.mark.parametrize("fala", ["2", "o 2", "a 2", "numero 2", "nº 2", "o 2?", "quero o 2",
                                  "o segundo", "segundo", "o primeiro", "o de 33,44"])
def test_escolher_apagar_aceita_formas_de_escolha(real, fala):
    otto = _otto_com_ubers(real)
    antes = _ids(otto)
    rs, estado = conversa(otto, "apaga uber 33", fala)
    assert rs[1].decisao == "confirmar" and estado.pendencia["tipo"] == "confirmar_apagar"
    assert _ids(otto) == antes


def test_escolher_apagar_escolhe_o_lancamento_certo(real):
    otto = _otto_com_ubers(real)
    rs, estado = conversa(otto, "apaga uber 33")
    lista = estado.pendencia["ids"]
    for fala, idx in [("o segundo", 1), ("o primeiro", 0), ("nº 2", 1)]:
        _, e = conversa(otto, "apaga uber 33", fala)
        assert e.pendencia["id"] == lista[idx]
    _, e = conversa(otto, "apaga uber 33", "o de 33,44")
    alvo = next(x for x in otto.armazem.listar() if x["id"] == e.pendencia["id"])
    assert alvo["amount_cents"] == 3344


def test_escolher_apagar_dois_numeros_pede_um_so(real):
    otto = _otto_com_ubers(real)
    rs, estado = conversa(otto, "apaga uber 33", "1 e 2")
    assert "um" in rs[1].texto.lower() and estado.pendencia["tipo"] == "escolher_apagar"


def test_escolher_apagar_resposta_estranha_pergunta_uma_vez_e_cancela(real):
    otto = _otto_com_ubers(real)
    antes = _ids(otto)
    rs, estado = conversa(otto, "apaga uber 33", "o de 99,99", "o terceiro e o 1")
    assert rs[1].decisao == "perguntar" and estado.pendencia is None and "não apaguei" in rs[2].texto
    assert _ids(otto) == antes


@pytest.mark.parametrize("fala", ["sim 1", "sim, 30", "pode 1", "1"])
def test_confirmar_apagar_com_numero_nunca_registra(real, fala):
    otto = _otto_com_ubers(real)
    antes = _ids(otto)
    rs, _ = conversa(otto, "apaga o netflix", fala)
    assert rs[1].registrados == [] and not (_ids(otto) - antes)


def test_confirmar_apagar_sim_com_numero_pede_sim_ou_nao_sem_apagar(real):
    otto = real()
    antes = len(otto.armazem.listar())
    rs, estado = conversa(otto, "apaga o último", "sim 1")
    assert "sim ou não" in rs[1].texto and len(otto.armazem.listar()) == antes
    assert estado.pendencia["tipo"] == "confirmar_apagar"


_PENDENCIAS = {
    "falta_valor": ["fui no mercado"],
    "confirmar_apagar": ["apaga o netflix"],
    "escolher_apagar": ["apaga netflix 44"],
    "esclarecer": ["o uber"],
    "meta": ["quanto tempo pra juntar?"],
}
_MENSAGENS = ["exclui uber 30", "deleta uber 30", "apagar uber 30,68", "desfaz mercado 80", "remove mercado 80",
              "apagar mercado 80 ontem", "exclui o salário de 5200", "remova netflix 44", "delete netflix 44",
              "tira o netflix de 44", "retira uber 30", "apaga 80", "1", "2", "o 2", "o segundo", "1 e 2", "sim 1",
              "80", "numero 3", "nº 2", "o de 33,44", "pode 1",
              "cancela uber 30", "cancelar netflix 44", "anula netflix 44", "anula o uber de 30",
              "esquece o uber de 30", "estorna uber 30", "elimina netflix 44", "estorna 2",
              # T-002: verbos novos, editar, pergunta, quantidade, agradecimento, cancela/anula com número
              "desconsidera o uber de 30", "desconsiderar o netflix 44", "ignora o netflix 44", "limpa o uber de 30",
              "limpar o netflix 44", "some com o uber de 30", "joga fora o uber de 30", "tira fora o netflix 44",
              "corrige o lançamento", "edita o uber de 30", "altera o uber de 30 para 40", "muda o lançamento",
              "errei", "e o uber de 30?", "e a netflix?", "comprei 2 pães", "comprei 3 cervejas",
              "ok obrigado", "valeu", "cancela o 2", "anula o 2", "anula"]


@pytest.mark.parametrize("pend", list(_PENDENCIAS))
@pytest.mark.parametrize("fala", _MENSAGENS)
def test_propriedade_nenhuma_pendencia_grava_com_apagar_ou_numero(real, pend, fala):
    otto = real()
    if pend == "falta_valor" and fala in ("1", "2", "80"):
        return  # número puro é a resposta pedida ("fui no mercado" -> "80"): grava de propósito
    _, estado = conversa(otto, *_PENDENCIAS[pend])
    antes = _ids(otto)
    (r,), _ = conversa(otto, fala, estado=estado)
    assert not (_ids(otto) - antes) and r.registrados == []


@pytest.mark.parametrize("fala", ["cancela uber 30", "cancelar netflix 44", "anula netflix 44", "anula o uber de 30",
                                  "esquece o uber de 30", "estorna uber 30", "elimina netflix 44"])
def test_verbos_cancela_anula_esquece_estorna_elimina_vao_para_apagar(real, fala):
    otto = real()
    antes = _ids(otto)
    (r,), _ = conversa(otto, fala)
    assert r.intencao == "apagar_lancamento" and r.registrados == [] and _ids(otto) == antes
    assert r.decisao in ("confirmar", "perguntar", "responder")


def test_verbo_no_passado_nao_apaga_e_grava_o_resto(real):
    otto = real()
    antes = _ids(otto)
    (r,), _ = conversa(otto, "cancelei a netflix, gastei 30 no uber")
    assert len(r.registrados) == 1 and r.registrados[0]["amount_cents"] == 3000 and len(_ids(otto) - antes) == 1


def test_esquece_com_pendencia_aberta_so_cancela_a_pendencia(real):
    otto = real()
    antes = _ids(otto)
    rs, estado = conversa(otto, "apaga o netflix", "esquece")
    assert estado.pendencia is None and "não apaguei" in rs[1].texto and _ids(otto) == antes


def test_escolher_apagar_numero_com_descricao_pergunta_de_novo_sem_gravar(real):
    otto = _otto_com_ubers(real)
    antes = _ids(otto)
    rs, estado = conversa(otto, "apaga uber 33", "2 no uber")
    assert rs[1].registrados == [] and _ids(otto) == antes and estado.pendencia["tipo"] == "escolher_apagar"


def test_escolher_apagar_gastei_2_continua_gravando(real):
    otto = _otto_com_ubers(real)
    rs, _ = conversa(otto, "apaga uber 33", "gastei 2 no uber")
    assert len(rs[1].registrados) == 1


def test_escolher_apagar_estorna_2_escolhe_com_confirmacao(real):
    otto = _otto_com_ubers(real)
    antes = _ids(otto)
    rs, estado = conversa(otto, "apaga uber 33", "estorna 2")
    assert rs[1].decisao == "confirmar" and estado.pendencia["tipo"] == "confirmar_apagar"
    assert rs[1].registrados == [] and _ids(otto) == antes


# ---------- T-002: limitações conhecidas ----------

@pytest.mark.parametrize("fala", ["cancelei a netflix, gastei 30 no uber", "fui no mercado e gastei 30 no uber"])
def test_t002_1_valor_fica_com_o_comerciante_da_mesma_oracao(real, fala):
    (r,), _ = conversa(real(), fala)
    assert [(x["amount_cents"], x["category"]) for x in r.registrados] == [(3000, "Transporte")]


def test_t002_1_dois_itens_da_spec_continuam_corretos(real):
    (r,), _ = conversa(real(), "32 de uber ontem e 58 no ifood hoje")
    assert [(x["amount_cents"], x["category"]) for x in r.registrados] == [
        (3200, "Transporte"), (5800, "Restaurantes e delivery")]


@pytest.mark.parametrize("fala", ["comprei 2 pães", "comprei 3 cervejas"])
def test_t002_2_quantidade_nao_grava_e_pergunta_o_valor(real, fala):
    otto = real()
    antes = _ids(otto)
    (r,), estado = conversa(otto, fala)
    assert r.registrados == [] and _ids(otto) == antes
    assert r.decisao == "perguntar" and estado.pendencia["tipo"] == "falta_valor"


def test_t002_2_quantidade_e_depois_o_valor_grava_so_o_valor_dito(real):
    rs, _ = conversa(real(), "comprei 2 pães", "foi 12")
    assert [x["amount_cents"] for x in rs[1].registrados] == [1200]


def test_t002_2_quantidade_com_valor_grava_o_valor(real):
    (r,), _ = conversa(real(), "paguei 2 cafés de 5 reais")  # shortcut no código: total x unitário é ambíguo
    assert [x["amount_cents"] for x in r.registrados] == [500]


def test_t002_2_gastei_2_no_uber_continua_gravando(real):
    (r,), _ = conversa(real(), "gastei 2 no uber")
    assert [x["amount_cents"] for x in r.registrados] == [200]


@pytest.mark.parametrize("fala", ["desconsidera o uber de 30", "desconsiderar o uber de 30", "ignora o netflix 44",
                                  "ignorar o netflix 44", "limpa o uber de 30", "limpar o uber de 30",
                                  "some com o uber de 30", "joga fora o uber de 30", "tira fora o uber de 30"])
def test_t002_3_verbos_novos_vao_para_apagar_sem_gravar(real, fala):
    otto = real()
    antes = _ids(otto)
    (r,), estado = conversa(otto, fala)
    assert r.registrados == [] and _ids(otto) == antes
    assert r.intencao == "apagar_lancamento" and r.decisao in ("confirmar", "responder", "perguntar")


@pytest.mark.parametrize("fala", ["corrige o lançamento", "corrigir o lançamento", "edita o lançamento do uber",
                                  "editar o uber de 30", "altera o uber de 30 para 40", "alterar o lançamento",
                                  "muda o lançamento", "mudar o valor do uber para 40", "errei", "errei o valor"])
def test_t002_3_editar_responde_fora_do_escopo_sem_gravar(real, fala):
    otto = real()
    antes = _ids(otto)
    (r,), estado = conversa(otto, fala)
    assert r.texto == respostas.EDICAO and r.registrados == [] and _ids(otto) == antes
    assert estado.pendencia is None


@pytest.mark.parametrize("fala", ["corrigi o uber", "limpei a casa e gastei 50", "mudei o plano e gastei 50"])
def test_t002_3_passado_nao_conta_como_apagar_nem_editar(fala):
    tokens = preprocessar(fala).tokens
    assert not _quer_apagar(tokens) and not _quer_editar(tokens)


def test_t002_3_limpei_a_casa_ainda_grava(real):
    (r,), _ = conversa(real(), "limpei a casa e gastei 50")
    assert [x["amount_cents"] for x in r.registrados] == [5000]


def test_t002_3_editar_durante_pendencia_de_valor_nao_grava(real):
    otto = real()
    antes = _ids(otto)
    rs, _ = conversa(otto, "fui no mercado", "corrige o lançamento 30")
    assert rs[1].registrados == [] and _ids(otto) == antes


def test_t002_4_dois_valores_na_resposta_de_valor_nao_perde_nenhum(real):
    # decisão: pergunta qual dos dois; a pendência continua e nada é gravado
    otto = real()
    antes = _ids(otto)
    rs, estado = conversa(otto, "fui no mercado", "gastei 30 e 20")
    assert rs[1].registrados == [] and _ids(otto) == antes and rs[1].decisao == "perguntar"
    assert "R$ 30,00" in rs[1].texto and "R$ 20,00" in rs[1].texto
    assert estado.pendencia["tipo"] == "falta_valor"
    r, _ = otto.responder("30", estado, HOJE)
    assert [(x["amount_cents"], x["category"]) for x in r.registrados] == [(3000, "Mercado e comida")]


def test_t002_5_dia_inexistente_em_um_dos_itens_nao_grava_nada(real):
    # decisão: avisa e não grava nenhum (atômico); o usuário manda de novo com a data certa
    otto = real()
    antes = _ids(otto)
    (r,), estado = conversa(otto, "gastei 50 dia 5 e 30 dia 31")
    assert r.registrados == [] and _ids(otto) == antes and "dia 31" in r.texto
    assert estado.pendencia is None


def test_t002_5_dois_dias_validos_gravam_sem_descricao_dia(real):
    (r,), _ = conversa(real(), "gastei 50 dia 5 e 30 dia 12")
    assert [x["occurred_on"] for x in r.registrados] == ["2026-11-05", "2026-11-12"]
    assert all("dia" not in x["description"].split() for x in r.registrados)


@pytest.mark.parametrize("fala", ["e o uber de 30?", "e a netflix?", "e os uber de 30?", "quanto foi o uber de 30?"])
def test_t002_6_pergunta_sem_verbo_de_registro_nao_grava(real, fala):
    otto = real()
    antes = _ids(otto)
    (r,), estado = conversa(otto, fala)
    assert r.registrados == [] and _ids(otto) == antes
    assert not estado.pendencia or estado.pendencia["tipo"] != "falta_valor"


def test_t002_6_com_verbo_de_registro_continua_gravando(real):
    (r,), _ = conversa(real(), "e gastei 30 no uber?")
    assert [x["amount_cents"] for x in r.registrados] == [3000]


@pytest.mark.parametrize("fala", ["ok obrigado", "valeu", "obrigado", "obrigada", "ok valeu"])
def test_t002_7_agradecimento_nao_confirma_apagar(fabrica, fala):
    otto, _ = apaga_netflix(fabrica)
    total = len(otto.armazem.listar())
    rs, estado = conversa(otto, "apaga o netflix", fala)
    assert len(otto.armazem.listar()) == total and "sim ou não" in rs[1].texto
    assert estado.pendencia["tipo"] == "confirmar_apagar"


@pytest.mark.parametrize("fala", ["sim", "pode", "ok", "pode apagar", "sim por favor"])
def test_t002_7_confirmacoes_de_verdade_continuam_apagando(fabrica, fala):
    otto, _ = apaga_netflix(fabrica)
    total = len(otto.armazem.listar())
    rs, _ = conversa(otto, "apaga o netflix", fala)
    assert rs[1].texto.startswith("Apaguei") and len(otto.armazem.listar()) == total - 1


@pytest.mark.parametrize("fala", ["quero juntar 5000 até 2026", "guardar 5000 para 2027"])
def test_t002_8_ano_nao_vira_aporte_na_meta(real, fala):
    otto = real()
    otto.armazem.atualizar_perfil(goal_target_cents=0)
    (r,), _ = conversa(otto, fala)
    assert "2.026" not in r.texto and "2.027" not in r.texto


def test_t002_8_ano_nao_atrapalha_registro(real):
    (r,), _ = conversa(real(), "gastei 300 no mercado em 2026")
    assert [x["amount_cents"] for x in r.registrados] == [30000]


@pytest.mark.parametrize("fala", ["cancela o 2", "anula o 2"])
def test_t002_9_cancela_e_anula_com_numero_escolhem_o_lancamento(real, fala):
    otto = _otto_com_ubers(real)
    antes = _ids(otto)
    rs, estado = conversa(otto, "apaga uber 33", fala)
    assert rs[1].decisao == "confirmar" and estado.pendencia["tipo"] == "confirmar_apagar"
    assert _ids(otto) == antes


@pytest.mark.parametrize("fala", ["cancela", "cancelar", "anula"])
def test_t002_9_sozinho_cancela_a_pendencia(real, fala):
    otto = _otto_com_ubers(real)
    antes = _ids(otto)
    rs, estado = conversa(otto, "apaga uber 33", fala)
    assert estado.pendencia is None and "não apaguei" in rs[1].texto and _ids(otto) == antes


# ---------- verbo de apagar na descrição do gasto ("pra limpar o sofá") ----------

@pytest.mark.parametrize("frase,valor", [
    ("paguei 80 pra limpar o sofá", 8000), ("gastei 50 para limpar o carro", 5000),
    ("paguei 30 pra tirar xerox", 3000), ("gastei 20 pra cancelar o cartão", 2000),
    ("paguei 100 pra remover a pintura", 10000),
])
def test_verbo_de_apagar_na_descricao_do_gasto_grava(fabrica, frase, valor):
    otto = fabrica()
    antes = len(otto.armazem.listar())
    (r,), estado = conversa(otto, frase)
    assert len(r.registrados) == 1 and len(otto.armazem.listar()) == antes + 1
    assert r.registrados[0]["amount_cents"] == valor and not estado.pendencia


@pytest.mark.parametrize("frase", ["limpa o uber de 30", "cancela uber 30", "apaga netflix 44"])
def test_comando_direto_de_apagar_nao_grava(fabrica, frase):
    otto = fabrica()
    antes = len(otto.armazem.listar())
    (r,), _ = conversa(otto, frase)
    assert r.registrados == [] and len(otto.armazem.listar()) == antes
