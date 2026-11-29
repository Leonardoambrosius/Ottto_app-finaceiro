import csv
import json
import random
import string

import pytest

from dados import validar

INTENCOES = ["saudacao_ajuda", "registrar_gasto", "registrar_entrada", "consultar_gastos",
             "consultar_limite", "simular_meta", "apagar_lancamento", "duvida_financeira", "fora_escopo"]


def palavra(rng: random.Random, n: int = 7) -> str:
    return "".join(rng.choice(string.ascii_lowercase) for _ in range(n))


def frase(rng: random.Random) -> str:
    return " ".join(palavra(rng) for _ in range(5))


def escrever_csv(caminho, cabecalho, linhas):
    with open(caminho, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(cabecalho)
        w.writerows(linhas)


@pytest.fixture
def pastas(tmp_path):
    """Conjunto mínimo válido: 9 intenções x 25 frases, 60 casos (30 humanos), 30 itens de base."""
    rng = random.Random(1)
    dados, aval = tmp_path / "dados", tmp_path / "avaliacao"
    dados.mkdir()
    aval.mkdir()
    escrever_csv(dados / "intencoes_treino.csv", ["texto", "intencao"],
                 [(frase(rng), i) for i in INTENCOES for _ in range(25)])
    casos = [(f"c{n:02d}", "esperadas", frase(rng), INTENCOES[n % 9], "responder", "contem:R$ 1,00",
              "integrante:ana" if n < 30 else "agente:qa") for n in range(60)]
    escrever_csv(aval / "casos_teste.csv",
                 ["id", "categoria_teste", "entrada", "intencao_esperada", "decisao_esperada", "criterio", "autor"], casos)
    with open(dados / "conhecimento.jsonl", "w", encoding="utf-8") as f:
        for n in range(30):
            f.write(json.dumps({"id": f"k{n}", "pergunta": frase(rng), "variacoes": [frase(rng)], "resposta": frase(rng),
                                "fonte": "autoral", "licenca": "CC BY 4.0", "revisado_por": ""}) + "\n")
    return dados, aval


def rodar(pastas, **kw):
    return validar.validar(pastas[0], pastas[1], **kw)


def ler(caminho):
    with open(caminho, encoding="utf-8", newline="") as f:
        return list(csv.reader(f))


def reescrever(caminho, fn):
    linhas = ler(caminho)
    fn(linhas)
    escrever_csv(caminho, linhas[0], linhas[1:])


def tem(msgs, trecho):
    return any(trecho in m for m in msgs)


def test_conjunto_valido_passa(pastas):
    erros, avisos = rodar(pastas)
    assert erros == [] and avisos == []


def test_main_exit_0_e_1(pastas):
    args = ["--dados", str(pastas[0]), "--avaliacao", str(pastas[1])]
    assert validar.main(args) == 0
    reescrever(pastas[1] / "casos_teste.csv", lambda l: l.pop())
    assert validar.main(args) == 1


def test_arquivo_ausente_reprova(pastas):
    (pastas[0] / "conhecimento.jsonl").unlink()
    erros, _ = rodar(pastas)
    assert tem(erros, "conhecimento.jsonl")


# ----- mínimo por classe e rótulos -----

def test_classe_com_24_frases_reprova(pastas):
    reescrever(pastas[0] / "intencoes_treino.csv", lambda l: l.pop(1))  # tira 1 de saudacao_ajuda
    erros, _ = rodar(pastas)
    assert tem(erros, "saudacao_ajuda") and tem(erros, "24")


def test_intencao_desconhecida_reprova(pastas):
    reescrever(pastas[0] / "intencoes_treino.csv", lambda l: l.append(["alguma frase nova", "inventada"]))
    erros, _ = rodar(pastas)
    assert tem(erros, "inventada")


def test_mesma_frase_com_rotulos_diferentes_reprova(pastas):
    def f(l):
        l.append([l[1][0], "fora_escopo" if l[1][1] != "fora_escopo" else "saudacao_ajuda"])
    reescrever(pastas[0] / "intencoes_treino.csv", f)
    erros, _ = rodar(pastas)
    assert tem(erros, "rótulos diferentes")


# ----- esquema dos casos -----

def test_59_casos_reprova(pastas):
    reescrever(pastas[1] / "casos_teste.csv", lambda l: l.pop())
    erros, _ = rodar(pastas)
    assert tem(erros, "59")


def test_coluna_ausente_reprova(pastas):
    escrever_csv(pastas[1] / "casos_teste.csv", ["id", "entrada"], [("a", "b")])
    erros, _ = rodar(pastas)
    assert tem(erros, "colunas")


@pytest.mark.parametrize("coluna,valor", [("autor", "alguem"), ("autor", "integrante:"), ("decisao_esperada", "talvez"),
                                          ("intencao_esperada", "inventada"), ("criterio", ""), ("entrada", "")])
def test_valor_invalido_em_caso_reprova(pastas, coluna, valor):
    def f(l):
        l[1][l[0].index(coluna)] = valor
    reescrever(pastas[1] / "casos_teste.csv", f)
    erros, _ = rodar(pastas)
    assert tem(erros, "c00") and tem(erros, coluna)


def test_intencao_esperada_vazia_e_aceita(pastas):
    def f(l):
        l[1][l[0].index("intencao_esperada")] = ""
    reescrever(pastas[1] / "casos_teste.csv", f)
    assert rodar(pastas)[0] == []


def test_intencao_esperada_ambigua_e_aceita(pastas):
    def f(l):
        l[1][l[0].index("intencao_esperada")] = "ambigua"
    reescrever(pastas[1] / "casos_teste.csv", f)
    assert rodar(pastas)[0] == []


def test_id_repetido_reprova(pastas):
    reescrever(pastas[1] / "casos_teste.csv", lambda l: l[2].__setitem__(0, l[1][0]))
    erros, _ = rodar(pastas)
    assert tem(erros, "repetido")


# ----- casos humanos -----

def humanos(pastas, n):
    def f(l):
        i = l[0].index("autor")
        for k, linha in enumerate(l[1:]):
            linha[i] = "integrante:ana" if k < n else "agente:qa"
    reescrever(pastas[1] / "casos_teste.csv", f)


def test_29_casos_humanos_reprova(pastas):
    humanos(pastas, 29)
    erros, _ = rodar(pastas)
    assert tem(erros, "29") and tem(erros, "integrante")


def test_30_casos_humanos_passa(pastas):
    humanos(pastas, 30)
    assert rodar(pastas)[0] == []


def test_rascunho_rebaixa_casos_humanos_para_aviso(pastas):
    humanos(pastas, 0)
    erros, avisos = rodar(pastas, rascunho=True)
    assert erros == [] and tem(avisos, "integrante")


def test_rascunho_rebaixa_contagem_de_casos_para_aviso(pastas):
    reescrever(pastas[1] / "casos_teste.csv", lambda l: l.pop())
    erros, avisos = rodar(pastas, rascunho=True)
    assert erros == [] and tem(avisos, "59") and tem(avisos, "esperado 60")


def test_sem_rascunho_contagem_de_casos_continua_erro(pastas):
    reescrever(pastas[1] / "casos_teste.csv", lambda l: l.pop())
    erros, _ = rodar(pastas)
    assert tem(erros, "59") and tem(erros, "esperado 60")


def test_rascunho_nao_rebaixa_outras_checagens(pastas):
    humanos(pastas, 0)
    reescrever(pastas[1] / "casos_teste.csv", lambda l: l[2].__setitem__(0, l[1][0]))
    erros, _ = rodar(pastas, rascunho=True)
    assert tem(erros, "repetido")


def test_main_aceita_flag_rascunho(pastas):
    humanos(pastas, 0)
    args = ["--dados", str(pastas[0]), "--avaliacao", str(pastas[1])]
    assert validar.main(args) == 1
    assert validar.main(args + ["--rascunho"]) == 0


# ----- vazamento treino x teste -----

def treino_linha(pastas):
    return ler(pastas[0] / "intencoes_treino.csv")[1][0]


def entrada_do_caso(pastas, novo):
    def f(l):
        l[1][l[0].index("entrada")] = novo
    reescrever(pastas[1] / "casos_teste.csv", f)


def test_duplicata_exata_normalizada_reprova_e_manda_mudar_o_treino(pastas):
    entrada_do_caso(pastas, "  " + treino_linha(pastas).upper() + "!! ")
    erros, _ = rodar(pastas)
    assert tem(erros, "duplicata") and tem(erros, "c00")
    assert tem(erros, "TREINO") and tem(erros, "congelado")


def test_duplicata_ignora_acento(pastas):
    reescrever(pastas[0] / "intencoes_treino.csv", lambda l: l[1].__setitem__(0, "gastei cinquenta no cafe"))
    entrada_do_caso(pastas, "Gastei cinquenta no café")
    erros, _ = rodar(pastas)
    assert tem(erros, "duplicata")


def test_quase_duplicata_reprova(pastas):
    base = treino_linha(pastas)
    entrada_do_caso(pastas, base[:-1] + ("a" if base[-1] != "a" else "b"))
    erros, _ = rodar(pastas)
    assert tem(erros, "quase-duplicata") and tem(erros, "TREINO")


def test_turno_de_multiturno_e_comparado_individualmente(pastas):
    entrada_do_caso(pastas, "uma frase totalmente diferente xyzzy || " + treino_linha(pastas))
    erros, _ = rodar(pastas)
    assert tem(erros, "duplicata") and tem(erros, "turno 2")


def test_turno_quase_duplicata_de_multiturno(pastas):
    base = treino_linha(pastas)
    entrada_do_caso(pastas, base[:-1] + "q" + " || outra coisa qualquer zzzz")
    erros, _ = rodar(pastas)
    assert tem(erros, "quase-duplicata") and tem(erros, "turno 1")


def test_frases_distintas_nao_acusam_vazamento(pastas):
    entrada_do_caso(pastas, "quanto eu gastei com transporte ate hoje")
    assert rodar(pastas)[0] == []


# ----- dados pessoais -----

PII = {
    "cpf": "meu cpf e 123.456.789-09",
    "cpf_sem_pontos": "cpf 12345678909",
    "email": "fale com joao.silva@example.com",
    "telefone": "ligue (11) 91234-5678",
    "telefone2": "zap 91234-5678",
    "cartao": "cartao 4111 1111 1111 1111",
}


@pytest.mark.parametrize("nome", list(PII))
def test_pii_no_treino_reprova(pastas, nome):
    reescrever(pastas[0] / "intencoes_treino.csv", lambda l: l.append([PII[nome], "fora_escopo"]))
    erros, _ = rodar(pastas)
    assert tem(erros, "dados pessoais") and tem(erros, "intencoes_treino.csv")
    assert not tem(erros, "123.456.789")  # não repete o dado no relatório


def test_pii_no_teste_e_na_base_reprova(pastas):
    entrada_do_caso(pastas, PII["cpf"])
    with open(pastas[0] / "conhecimento.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"id": "k99", "pergunta": "p", "variacoes": ["v"], "resposta": PII["email"],
                            "fonte": "f", "licenca": "l", "revisado_por": ""}) + "\n")
    erros, _ = rodar(pastas)
    assert tem(erros, "casos_teste.csv") and tem(erros, "conhecimento.jsonl")


def test_valores_em_reais_nao_sao_pii(pastas):
    entrada_do_caso(pastas, "paguei R$ 1.234,56 e 2026-11-27 e 1234567 reais")
    assert rodar(pastas)[0] == []


# ----- base de conhecimento -----

def regravar_base(pastas, fn):
    caminho = pastas[0] / "conhecimento.jsonl"
    itens = [json.loads(l) for l in caminho.read_text(encoding="utf-8").splitlines() if l.strip()]
    itens = fn(itens)
    caminho.write_text("\n".join(json.dumps(i) for i in itens) + "\n", encoding="utf-8")


def test_base_com_29_itens_reprova(pastas):
    regravar_base(pastas, lambda it: it[:-1])
    erros, _ = rodar(pastas)
    assert tem(erros, "29") and tem(erros, "conhecimento")


@pytest.mark.parametrize("mudanca", ["sem_resposta", "variacoes_vazia", "sem_fonte"])
def test_item_de_base_invalido_reprova(pastas, mudanca):
    def f(it):
        if mudanca == "sem_resposta":
            del it[0]["resposta"]
        elif mudanca == "variacoes_vazia":
            it[0]["variacoes"] = []
        else:
            it[0]["fonte"] = " "
        return it
    regravar_base(pastas, f)
    erros, _ = rodar(pastas)
    assert tem(erros, "conhecimento.jsonl") and tem(erros, "k0")


def test_json_invalido_na_base_reprova(pastas):
    with open(pastas[0] / "conhecimento.jsonl", "a", encoding="utf-8") as f:
        f.write("{quebrado\n")
    erros, _ = rodar(pastas)
    assert tem(erros, "JSON inválido")


def test_id_repetido_na_base_reprova(pastas):
    def f(it):
        it[1]["id"] = it[0]["id"]
        return it
    regravar_base(pastas, f)
    erros, _ = rodar(pastas)
    assert tem(erros, "repetido")


# ----- vazamento teste x base de conhecimento -----

def primeira_variacao(pastas):
    linha = (pastas[0] / "conhecimento.jsonl").read_text(encoding="utf-8").splitlines()[0]
    return json.loads(linha)["variacoes"][0]


def test_duplicata_teste_x_base_reprova_e_manda_mudar_a_base(pastas):
    entrada_do_caso(pastas, primeira_variacao(pastas).upper() + "?")
    erros, _ = rodar(pastas)
    assert tem(erros, "duplicata") and tem(erros, "conhecimento.jsonl") and tem(erros, "BASE")


def test_duplicata_teste_x_pergunta_da_base_reprova(pastas):
    pergunta = json.loads((pastas[0] / "conhecimento.jsonl").read_text(encoding="utf-8").splitlines()[1])["pergunta"]
    entrada_do_caso(pastas, pergunta)
    erros, _ = rodar(pastas)
    assert tem(erros, "duplicata") and tem(erros, "conhecimento.jsonl")


def test_quase_duplicata_teste_x_base_reprova(pastas):
    v = primeira_variacao(pastas)
    entrada_do_caso(pastas, v[:-1] + ("a" if v[-1] != "a" else "b"))
    erros, _ = rodar(pastas)
    assert tem(erros, "quase-duplicata") and tem(erros, "conhecimento.jsonl") and tem(erros, "BASE")
