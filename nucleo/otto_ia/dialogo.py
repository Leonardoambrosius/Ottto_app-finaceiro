"""Motor de decisão híbrido: aplica a precedência da seção 4.3 do plano, de cima para baixo.

1 entrada inválida -> 2 pendência -> 3 segurança -> 4 classificador -> 5 coerência entidades x intenção
-> 6 dúvida (recuperação) -> 7 fora de escopo -> 8 ação determinística. Cada passo vira um `Passo` na trilha.
"""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field, replace
from datetime import date
from pathlib import Path

from . import acoes, respostas
from .armazem import LIMITE_CENTAVOS, Armazem
from .classificador import LIMIARES_PADRAO, carregar_limiares
from .conhecimento import BaseConhecimento
from .entidades import CATEGORIAS_ENTRADA, Lexico, extrair_entidades, interpretar_data
from .entidades import descricao_livre, segmentos, valores
from .preprocessamento import preprocessar
from .tipos import Decisao, Entidades, Estado, Intencao, Item, Passo, Preprocessado, Resposta


@dataclass(frozen=True)
class Limiares:
    intencao: float = LIMIARES_PADRAO["LIMIAR_INTENCAO"]
    margem: float = LIMIARES_PADRAO["MARGEM_MINIMA"]
    kb: float = LIMIARES_PADRAO["LIMIAR_KB"]
    abster: float = LIMIARES_PADRAO["LIMIAR_ABSTER"]
    origem: str = "padrao"   # "arquivo" se veio de dados/limiares.json

    @classmethod
    def carregar(cls, caminho: Path | None) -> "Limiares":
        d = carregar_limiares(caminho)  # T6 como padrão, sobrescrito pelo arquivo se existir
        origem = "arquivo" if caminho is not None and Path(caminho).exists() else "padrao"
        return cls(d["LIMIAR_INTENCAO"], d["MARGEM_MINIMA"], d["LIMIAR_KB"], d["LIMIAR_ABSTER"], origem)


@dataclass
class Turno:
    """Tudo o que se sabe de uma mensagem enquanto ela passa pelo motor."""
    texto: str
    pre: Preprocessado
    ent: Entidades
    hoje: date
    trilha: list[Passo]
    _intencao: Intencao | None = field(default=None, repr=False)


# palavras usadas pelas regras (já sem acento, como saem do pré-processamento)
_SIM = {"sim", "s", "pode", "isso", "confirmo", "confirma", "claro", "ok", "certo"}
_AGRADECE = {"obrigado", "obrigada", "valeu"}  # "ok obrigado" encerra a conversa, não confirma nada
_CORTESIA = {"por", "favor", "pf"} | _AGRADECE
_CANCELA = {"deixa", "cancela", "cancelar", "esquece", "para", "anula", "anular", "anule"}
_PEDIDO = {"devo", "deveria", "indica", "indique", "recomenda", "recomende", "sugere", "sugira", "melhor",
           "comprar", "pedir", "contratar", "tomar"}  # sem "qual"/"vale": "qual a diferença entre..." é dúvida
_INVEST = {"investir", "investimento", "investimentos", "acao", "acoes", "bolsa", "cripto", "criptomoeda",
           "bitcoin", "fii", "fiis", "aplicar"}
_CREDITO = {"emprestimo", "emprestimos", "financiamento", "consignado", "credito", "financiar"}
_TERCEIROS = {"vizinho", "vizinha", "amigo", "amiga", "colega", "chefe", "namorado", "namorada",
              "marido", "esposa", "irmao", "irma", "sogro", "sogra", "fulano"}
_DADOS = {"saldo", "extrato", "salario", "senha", "cpf", "gastou", "ganha", "gastos"}
_PARA_APAGAR = {"apaga", "apague", "apagar", "remove", "remover", "exclui", "excluir", "deleta", "deletar",
                "desfaz", "desfazer", "ultimo", "ultima", "lancamento", "lancamentos", "registro", "gasto",
                "gastos", "o", "a", "os", "as", "meu", "minha", "de", "do", "da", "esse", "essa", "que",
                "eu", "fiz", "foi", "por", "favor"}
# verbo de apagar na mensagem: nunca é registro, mesmo que o classificador diga "registrar_gasto"
_VERBO_APAGAR = {"apaga", "apague", "apagar", "exclui", "excluir", "exclua", "remove", "remover",
                 "deleta", "deletar", "desfaz", "desfazer", "remova", "delete", "tira", "tire", "tirar",
                 "retira", "retire", "retirar", "cancela", "cancelar", "cancele", "anula", "anular", "anule",
                 "esquece", "esquecer", "esqueca", "estorna", "estornar", "estorne",
                 "elimina", "eliminar", "elimine", "desconsidera", "desconsiderar", "desconsidere",
                 "ignora", "ignorar", "ignore", "limpa", "limpar", "limpe"}  # só imperativo/infinitivo; sem "tirei"/"cancelei"/"limpei": passado não apaga
_FRASE_APAGAR = {("some", "com"), ("joga", "fora"), ("jogar", "fora"), ("tira", "fora"), ("tirar", "fora")}
# editar um lançamento não existe: o verbo só vale com um alvo ("o lançamento", "o valor") ou uma categoria ("o uber")
_VERBO_EDITAR = {"corrige", "corrigir", "corrija", "edita", "editar", "edite", "altera", "alterar", "altere",
                 "muda", "mudar", "mude"}  # só imperativo/infinitivo; "corrigi"/"mudei" é passado
_ALVO_EDICAO = {"lancamento", "lancamentos", "registro", "gasto", "valor", "ultimo", "ultima", "entrada"}


_REGISTRO = {"gastei", "paguei", "comprei", "recebi", "ganhei"}  # "gastei 2 no uber" grava mesmo durante "Qual apago?"


def _sem_descricao(tokens: list[str]) -> list[str]:
    """"paguei 80 pra limpar o sofá": com verbo de registro, o que vem depois de pra/para/pro/de/a fim de descreve o gasto."""
    if not _REGISTRO & set(tokens):
        return tokens
    for i, x in enumerate(tokens):
        if x in {"pra", "para", "pro", "de"} or tokens[i:i + 3] == ["a", "fim", "de"]:
            return tokens[:i]
    return tokens


def _comando(tokens: list[str], verbos: set[str], completos: list[str]) -> bool:
    """Há verbo de comando? Com verbo de registro e valor na frase, só vale no início de uma oração
    ("gastei 30, apaga o uber"); no meio é descrição ("gastei 30 no mercado ignora o troco").
    shortcut: a vírgula não sobrevive ao pré-processamento; início = começo, depois de "e" ou depois de número."""
    if not (_REGISTRO & set(completos) and any(x[0].isdigit() for x in completos)):  # `tokens` pode vir cortado em "de"/"pra"
        return bool(verbos & set(tokens))
    return any(x in verbos and (i == 0 or tokens[i - 1] in {"e", "reais", "mil"} or tokens[i - 1][0].isdigit())
               for i, x in enumerate(tokens))


def _quer_apagar(tokens: list[str]) -> bool:
    completos, tokens = tokens, _sem_descricao(tokens)
    return _comando(tokens, _VERBO_APAGAR, completos) or any(par in _FRASE_APAGAR for par in zip(tokens, tokens[1:]))


def _quer_editar(tokens: list[str], lexico: Lexico | None = None, pergunta: bool = False) -> bool:
    """Pedido de editar um lançamento: "errei" ou verbo de editar com alvo. Sem verbo de registro e sem "?", o verbo
    de editar tem de abrir a frase: "vale a pena mudar o plano?" é dúvida, não edição.
    Com verbo de registro ("gastei 30, errei o caminho") é registro, como antes de T-002."""
    if _REGISTRO & set(tokens) or pergunta:
        return False
    t = set(tokens)
    if "errei" in t:
        return True
    return tokens[:1] != [] and tokens[0] in _VERBO_EDITAR and bool(_ALVO_EDICAO & t or (lexico and lexico.buscar_categoria(tokens)))


def _e_pergunta(texto: str, tokens: list[str]) -> bool:
    """"e o uber de 30?": pergunta com "e o/e a/quanto" e sem verbo de registro é consulta, não lançamento."""
    return ("?" in texto and not _REGISTRO & set(tokens)
            and (tokens[:1] == ["quanto"] or (tokens[:1] == ["e"] and tokens[1:2] in (["o"], ["a"], ["os"], ["as"]))))


def _seguranca(tokens: list[str]) -> str | None:
    """Regra 3. shortcut: palavras soltas, sem entender a frase ("dividi o salário com a namorada" também cai
    em "terceiros"); trocar por uma intenção treinada se os falsos positivos incomodarem."""
    t = set(tokens)
    if t & _INVEST and t & _PEDIDO:
        return "investimento"
    if t & _CREDITO and t & (_PEDIDO | {"quero", "preciso"}):
        return "credito"
    if t & _TERCEIROS and t & _DADOS:
        return "terceiros"
    return None


def _distintas(opcoes: list[str]) -> list[set[str]]:
    """Palavras do rótulo de cada opção que a outra não tem ("gasto" x "entrada")."""
    ruido = {"um", "uma", "seu", "seus", "sua", "ver", "falar", "de", "outro"}
    palavras = [set(preprocessar(respostas.ROTULOS[o]).tokens) - ruido for o in opcoes]
    return [palavras[0] - palavras[1], palavras[1] - palavras[0]]


def _escolha(pre: Preprocessado, opcoes: list[str]) -> int | None:
    """Índice da opção escolhida ("1"/"2", "primeiro"/"segundo" ou palavra do nome), ou None."""
    if len(pre.tokens) > 4:
        return None  # frase longa com número ("o time ganhou de 1 a 0") não é escolha; senão gravaria a mensagem original
    tokens = set(pre.tokens)
    if tokens & {"1", "primeiro", "primeira"} and not tokens & {"2", "segundo", "segunda"}:
        return 0
    if tokens & {"2", "segundo", "segunda"} and not tokens & {"1", "primeiro", "primeira"}:
        return 1
    batem = [i for i, d in enumerate(_distintas(opcoes)) if d & tokens]
    return batem[0] if len(batem) == 1 else None


def _so_confirmacao(tokens: list[str]) -> bool:
    """A resposta inteira é "sim" (+ cortesia). "ok, quanto gastei?" não é confirmação."""
    return bool(tokens) and all(x in _SIM or x in _CORTESIA - _AGRADECE for x in tokens) and any(x in _SIM for x in tokens)


# palavras que podem acompanhar um valor numa resposta curta ("uns 80 reais", "foi 80")
_VALOR_FRASE = {"foi", "deu", "uns", "umas", "reais", "real", "conto", "pila", "mais", "ou", "menos", "mil"}


def _so_valor(tokens: list[str]) -> bool:
    """A resposta inteira é um valor (+ palavras como foi/uns/reais). "que horas são, 10?" não é."""
    return (sum(x[0].isdigit() for x in tokens) == 1  # "80 ou 90" é ambíguo: não grava
            and all(x[0].isdigit() or x in _VALOR_FRASE for x in tokens))


_ORDINAIS = {"primeiro": 1, "primeira": 1, "segundo": 2, "segunda": 2, "terceiro": 3, "terceira": 3,
             "quarto": 4, "quarta": 4, "quinto": 5, "quinta": 5}
_RUIDO_ESCOLHA = {"o", "a", "os", "as", "numero", "n", "no", "quero", "opcao", "de", "e", "ou", "foi", "deu",
                  "uns", "umas", "reais", "real"} | _SIM | _CORTESIA


def _leitura_escolha(tokens: list[str]) -> tuple[list[int], list[int]] | None:
    """Resposta a "Qual apago?": (números/ordinais citados, valores em centavos citados), ou None se a frase é outra coisa."""
    nums, vals = [], []
    for x in tokens:
        if x in _ORDINAIS:
            nums.append(_ORDINAIS[x])
        elif x.isdigit():
            nums.append(int(x))
        elif re.fullmatch(r"\d+\.\d{1,2}", x):
            vals.append(round(float(x) * 100))
        elif x not in _RUIDO_ESCOLHA:
            return None
    return (nums, vals) if nums or vals else None


def _valor_inteiro(valor: int | None, tokens: list[str]) -> bool:
    """O valor foi dito sem centavos ("44", não "44,90" nem "44,00")."""
    return bool(valor) and valor % 100 == 0 and not any(re.fullmatch(r"\d+[.,]\d{1,2}", x) for x in tokens)


def _casa_valor(lanc: dict, valor: int | None, tokens: list[str]) -> bool:
    """Valor dito sem centavos ("44") casa com 44,00 a 44,99; com centavos ("44,90"), só o exato."""
    if valor is None:
        return True
    if _valor_inteiro(valor, tokens):
        return valor <= lanc["amount_cents"] < valor + 100
    return lanc["amount_cents"] == valor


def _item_para_dict(i: Item) -> dict:
    """Pendência em dados simples (JSON): a sessão da API guarda o estado como texto."""
    return {**asdict(i), "data": i.data.isoformat() if i.data else None}


def _item_de_dict(d: dict) -> Item:
    return Item(**{**d, "data": date.fromisoformat(d["data"]) if d.get("data") else None})


def _dia_inexistente(tokens: list[str], hoje: date) -> int | None:
    """"dia 31" num mês de 30 dias: interpretar_data devolve None e o lançamento cairia em outra data, em silêncio.
    Confere cada item ("50 dia 5 e 30 dia 31"): um dia ruim impede gravar todos."""
    for seg in segmentos(tokens):
        if interpretar_data(seg, hoje) is not None:
            continue
        for i, t in enumerate(seg[:-1]):
            if t == "dia" and seg[i + 1].isdigit():
                return int(seg[i + 1])  # inclui "dia 31 de novembro": data explícita inválida
        for t in seg:
            m = re.fullmatch(r"(\d{1,2})/\d{1,2}(?:/\d{2,4})?", t)  # "31/11"
            if m:
                return int(m.group(1))
    return None


def _valor_invalido(centavos: int) -> bool:
    return not 0 < centavos <= LIMITE_CENTAVOS


class Dialogo:
    def __init__(self, armazem: Armazem, classificador, base: BaseConhecimento, lexico: Lexico,
                 limiares: Limiares, encaminhamentos: Path | None = None):
        self.arm, self.clf, self.base, self.lexico, self.lim = armazem, classificador, base, lexico, limiares
        self.encaminhamentos = Path(encaminhamentos) if encaminhamentos else None

    # ---------- entrada do turno ----------

    def decidir(self, t: Turno, estado: Estado) -> tuple[Resposta, Estado]:
        # 1. entrada inválida: nada de letra ou número (vazia, emoji, pontuação)
        if not any(c.isalnum() for c in t.pre.normalizado):
            t.trilha.append(Passo("regra", {"regra": "entrada_invalida"}))
            return self._fim(t, estado, respostas.AJUDA_CURTA, "perguntar")
        # 2. pendência do turno anterior
        if estado.pendencia:
            saida = self._pendencia(t, estado)
            if saida:
                return saida
            t.trilha.append(Passo("regra", {"regra": "pendencia_descartada", "tipo": estado.pendencia["tipo"]}))
            estado = replace(estado, pendencia=None)
        # 3. segurança, antes do classificador
        motivo = _seguranca(t.pre.tokens)
        if motivo:
            t.trilha.append(Passo("regra", {"regra": "seguranca", "motivo": motivo}))
            return self._fim(t, estado, respostas.SEGURANCA[motivo], "encaminhar", "fora_escopo", 1.0, motivo=motivo)
        # 3b. editar lançamento não existe: avisa antes de classificar (a intenção seria qualquer uma)
        if not _quer_apagar(t.pre.tokens) and _quer_editar(t.pre.tokens, self.lexico, "?" in t.texto):
            t.trilha.append(Passo("regra", {"regra": "editar_fora_do_escopo"}))
            return self._fim(t, estado, respostas.EDICAO, "responder")
        # 4. classificador, limiar e margem
        i = self._classificar(t)
        margem = i.top3[0][1] - i.top3[1][1]
        if i.confianca < self.lim.abster:
            t.trilha.append(Passo("regra", {"regra": "confianca_baixa", "confianca": round(i.confianca, 3), "limiar": self.lim.abster}))
            return self._fim(t, estado, respostas.CONFIANCA_BAIXA, "abster", i.nome, i.confianca, motivo="confianca_baixa")
        if i.confianca < self.lim.intencao or margem < self.lim.margem:
            t.trilha.append(Passo("regra", {"regra": "pergunta_esclarecimento", "confianca": round(i.confianca, 3),
                                            "margem": round(margem, 3), "limiar": self.lim.intencao,
                                            "margem_minima": self.lim.margem}))
            opcoes = [i.top3[0][0], i.top3[1][0]]
            pend = {"tipo": "esclarecer", "opcoes": opcoes, "tentativas": 0, "texto": t.texto}
            return self._fim(t, replace(estado, pendencia=pend), respostas.pergunta_esclarecer(opcoes),
                             "perguntar", i.nome, i.confianca)
        return self._executar(t, estado, i.nome, i.confianca)

    def _classificar(self, t: Turno) -> Intencao:
        if t._intencao is None:
            t._intencao = self.clf.prever(t.pre.normalizado)
            t.trilha.append(Passo("classificador", {
                "intencao": t._intencao.nome, "confianca": round(t._intencao.confianca, 3),
                "top3": [(n, round(p, 3)) for n, p in t._intencao.top3], "limiares": self.lim.origem}))
        return t._intencao

    # ---------- 2. pendências ----------

    def _pendencia(self, t: Turno, estado: Estado) -> tuple[Resposta, Estado] | None:
        """Resolve a pendência e devolve a resposta, ou None para descartá-la e seguir ao passo 3."""
        p = estado.pendencia
        livre = replace(estado, pendencia=None)
        if p["tipo"] == "confirmar_apagar":
            nao = t.ent.negacao or t.pre.tokens[0] in _CANCELA  # negação sempre vence: nunca apaga na dúvida
            if nao:
                t.trilha.append(Passo("regra", {"regra": "apagar_cancelado"}))
                return self._fim(t, livre, respostas.CANCELADO, "responder", "apagar_lancamento", 1.0)
            if _leitura_escolha(t.pre.tokens) is not None:  # "1", "sim 1", "o 2" depois de "Apago ...?": nunca vira registro nem confirma
                t.trilha.append(Passo("regra", {"regra": "numero_na_confirmacao_de_apagar"}))
                return self._fim(t, estado, respostas.SIM_OU_NAO, "perguntar", "apagar_lancamento", 1.0)
            sem_verbo = [x for x in t.pre.tokens if x not in _VERBO_APAGAR]  # "sim, apaga", "pode apagar"
            if sem_verbo and _AGRADECE & set(sem_verbo) and all(x in _SIM or x in _CORTESIA for x in sem_verbo):
                t.trilha.append(Passo("regra", {"regra": "agradecimento_na_confirmacao_de_apagar"}))  # "ok obrigado" não é "sim"
                return self._fim(t, estado, respostas.SIM_OU_NAO, "perguntar", "apagar_lancamento", 1.0)
            if _so_confirmacao(sem_verbo) and "?" not in t.texto:  # "certo?" é pergunta, não confirmação
                removido = self.arm.apagar(p["id"])
                t.trilha.append(Passo("acao", {"acao": "apagar", "id": p["id"], "apagado": removido is not None}))
                texto = respostas.apagado(removido) if removido else "Esse lançamento já não existe mais."
                return self._fim(t, livre, texto, "responder", "apagar_lancamento", 1.0, {"tipo": "apagado", "lancamento": removido})
            return None
        if p["tipo"] == "escolher_apagar":
            return self._escolher_apagar(t, estado, p)
        if p["tipo"] == "falta_valor":
            return self._completar_valor(t, estado, p)
        if p["tipo"] == "esclarecer":
            return self._resolver_esclarecimento(t, estado, p)
        return None

    def _escolher_apagar(self, t: Turno, estado: Estado, p: dict):
        """Resposta à lista de lançamentos: o número escolhe (e ainda pede o "sim"); não cancela."""
        livre = replace(estado, pendencia=None)
        leitura = _leitura_escolha([x for x in t.pre.tokens if x not in _VERBO_APAGAR])  # "estorna 2", "cancela o 2" escolhem o 2
        if t.ent.negacao or (t.pre.tokens[0] in _CANCELA and leitura is None):  # "cancela" sozinho cancela a pendência
            t.trilha.append(Passo("regra", {"regra": "apagar_cancelado"}))
            return self._fim(t, livre, respostas.CANCELADO, "responder", "apagar_lancamento", 1.0)
        if leitura is None:
            if (not _REGISTRO & set(t.pre.tokens)
                    and any(x.isdigit() and 1 <= int(x) <= len(p["ids"]) for x in t.pre.tokens)):
                return self._reperguntar(t, estado, p, f"Escolha um número de 1 a {len(p['ids'])}, ou diga não.")  # "2 no uber"
            return None  # outra frase: descarta a pendência e processa normal (apagar nunca vira registro, ver _registrar)
        nums, vals = leitura
        if len(nums) + len(vals) > 1:
            return self._reperguntar(t, estado, p, "Escolha só um dos lançamentos: responda um número.")
        if vals:  # "o de 33,44": casa pelo valor, se for um só
            lista = {x["id"]: x for x in self.arm.listar()}
            n = [i for i, id_ in enumerate(p["ids"], 1) if id_ in lista and lista[id_]["amount_cents"] == vals[0]]
            if len(n) != 1:
                return self._reperguntar(t, estado, p, f"Não achei só um lançamento com esse valor. Responda o número, de 1 a {len(p['ids'])}.")
            n = n[0]
        else:
            n = nums[0]
        if not 1 <= n <= len(p["ids"]):
            return self._reperguntar(t, estado, p, f"Escolha um número de 1 a {len(p['ids'])}, ou diga não.")
        alvo = next((x for x in self.arm.listar() if x["id"] == p["ids"][n - 1]), None)
        if alvo is None:
            return self._fim(t, livre, "Esse lançamento já não existe mais.", "responder", "apagar_lancamento", 1.0)
        t.trilha.append(Passo("regra", {"regra": "apagar_escolhido", "id": alvo["id"]}))
        return self._fim(t, replace(livre, pendencia={"tipo": "confirmar_apagar", "id": alvo["id"]}),
                         respostas.confirmar_apagar(alvo, 1), "confirmar", "apagar_lancamento", 1.0)

    def _reperguntar(self, t: Turno, estado: Estado, p: dict, texto: str):
        """Escolha inválida: pergunta de novo uma vez; na segunda, cancela sem gravar nem apagar."""
        if p.get("tentativas", 0) == 0:
            t.trilha.append(Passo("regra", {"regra": "escolha_repetida", "tentativas": 1}))
            return self._fim(t, replace(estado, pendencia={**p, "tentativas": 1}), texto, "perguntar", "apagar_lancamento", 1.0)
        t.trilha.append(Passo("regra", {"regra": "apagar_cancelado"}))
        return self._fim(t, replace(estado, pendencia=None), respostas.CANCELADO, "responder", "apagar_lancamento", 1.0)

    def _completar_valor(self, t: Turno, estado: Estado, p: dict):
        meta = p["intencao"] == "simular_meta"
        if meta:
            vals = valores(t.pre.tokens, ano_apos_de=True)  # já ignora o ano ("juntar 5000 em 2027")
            novo = Item(tipo="gasto", valor_centavos=vals[0][1]) if vals else None
        else:
            novo = t.ent.itens[0] if t.ent.itens else None
        if novo is None or novo.valor_centavos is None:
            return None  # sem valor na resposta: foi outra pergunta
        if _seguranca(t.pre.tokens) or t.ent.negacao:
            return None  # descarta a pendência; o passo 3 / a regra de negação tratam a mensagem
        if not _so_valor(t.pre.tokens) and _leitura_escolha(t.pre.tokens) is not None:
            return None  # "o 2", "sim 1", "1 e 2": só números e cortesia, não é o valor pedido
        if not _so_valor(t.pre.tokens):
            nova = self._classificar(t)  # só segue se a frase for do mesmo assunto da pendência
            if nova.nome != p["intencao"] or nova.confianca < self.lim.intencao:
                return None  # "qual o campeão de 2022", "posso gastar 300?", "recebi 500": descarta e processa normal
        if not meta and len(t.ent.itens) > 1:  # "gastei 30 e 20" a "Quanto foi?": não escolhe um e perde o outro; pergunta e mantém a pendência
            vals = [i.valor_centavos for i in t.ent.itens if i.valor_centavos is not None]
            t.trilha.append(Passo("regra", {"regra": "varios_valores_na_pendencia", "valores": vals}))
            return self._fim(t, estado, respostas.varios_valores(vals), "perguntar", p["intencao"], 1.0)
        livre = replace(estado, pendencia=None)
        t.trilha.append(Passo("regra", {"regra": "valor_da_pendencia", "valor": novo.valor_centavos}))
        if p["intencao"] == "simular_meta":
            if "aporte" in p:  # o aporte veio antes; este valor é a meta
                return self._simular(t, livre, [p["aporte"]], "simular_meta", 1.0, alvo=novo.valor_centavos)
            return self._simular(t, livre, [novo.valor_centavos], "simular_meta", 1.0)
        dia = _dia_inexistente(t.pre.tokens, t.hoje)
        if dia is not None:  # "foi 80 dia 31" em mês de 30 dias: não grava em outra data
            t.trilha.append(Passo("regra", {"regra": "dia_inexistente", "dia": dia}))
            return self._fim(t, livre, respostas.dia_inexistente(dia), "perguntar", p["intencao"], 1.0)
        itens = [_item_de_dict(i) for i in p["itens"]]
        falta = next(i for i in itens if i.valor_centavos is None)
        if novo.categoria and falta.categoria and novo.categoria != falta.categoria:
            return None  # "gastei 30 no uber" depois de "fui no mercado": é um registro novo
        falta.valor_centavos = novo.valor_centavos
        falta.ambiguo = False
        for campo in ("categoria", "forma_pagamento", "data"):
            if getattr(falta, campo) is None:
                setattr(falta, campo, getattr(novo, campo))
        return self._registrar(t, livre, itens, p["intencao"], 1.0)

    def _resolver_esclarecimento(self, t: Turno, estado: Estado, p: dict):
        livre = replace(estado, pendencia=None)
        i = _escolha(t.pre, p["opcoes"])
        if i is not None:
            escolhida = p["opcoes"][i]
            t.trilha.append(Passo("regra", {"regra": "esclarecimento_resolvido", "escolhida": escolhida}))
            pre0 = preprocessar(p["texto"])  # segue com a mensagem ORIGINAL e a intenção escolhida
            original = replace(t, texto=p["texto"], pre=pre0, ent=extrair_entidades(pre0, t.hoje, self.lexico))
            return self._executar(original, livre, escolhida, 1.0)
        nova = self._classificar(t)
        if nova.confianca >= self.lim.intencao:
            return None  # mudança de assunto
        if p["tentativas"] == 0:
            t.trilha.append(Passo("regra", {"regra": "esclarecimento_repetido", "tentativas": 1}))
            nova_pend = {**p, "tentativas": 1}
            return self._fim(t, replace(estado, pendencia=nova_pend),
                             respostas.pergunta_esclarecer(p["opcoes"], repetida=True), "perguntar")
        t.trilha.append(Passo("regra", {"regra": "esclarecimento_falhou", "tentativas": 2}))
        return self._fim(t, livre, respostas.ESCLARECIMENTO_FALHOU, "encaminhar", motivo="esclarecimento_falhou")

    # ---------- 5 a 8: coerência e ação ----------

    def _executar(self, t: Turno, estado: Estado, nome: str, conf: float) -> tuple[Resposta, Estado]:
        if nome in ("registrar_gasto", "registrar_entrada"):
            return self._registrar_do_texto(t, estado, nome, conf)
        if nome == "apagar_lancamento":
            return self._apagar(t, estado, nome, conf)
        if nome == "duvida_financeira":
            return self._duvida(t, estado, nome, conf)
        if nome == "fora_escopo":
            t.trilha.append(Passo("regra", {"regra": "fora_escopo"}))
            return self._fim(t, estado, respostas.FORA_ESCOPO, "encaminhar", nome, conf, motivo="fora_escopo")
        if nome == "consultar_gastos":
            return self._consultar_gastos(t, estado, nome, conf)
        if nome == "consultar_limite":
            return self._consultar_limite(t, estado, nome, conf)
        if nome == "simular_meta":
            return self._simular(t, estado, [c for _, c in valores(t.pre.tokens)], nome, conf)
        t.trilha.append(Passo("acao", {"acao": "ajuda"}))  # saudacao_ajuda
        return self._fim(t, estado, respostas.AJUDA, "responder", nome, conf)

    def _registrar_do_texto(self, t, estado, nome, conf):
        tipo = "gasto" if nome == "registrar_gasto" else "entrada"
        if t.ent.negacao:  # "não gastei nada hoje": não é um lançamento
            t.trilha.append(Passo("regra", {"regra": "negacao"}))
            return self._fim(t, estado, respostas.nao_registrei(), "responder", nome, conf)
        if _so_valor(t.pre.tokens) or _leitura_escolha(t.pre.tokens) is not None:  # "80", "o 2", "1 e 2": sem descrição, não grava
            t.trilha.append(Passo("regra", {"regra": "so_valor_sem_pendencia"}))
            return self._fim(t, estado, "O que foi esse valor? Diga assim: gastei 80 no mercado.", "perguntar", nome, conf)
        dia = _dia_inexistente(t.pre.tokens, t.hoje)
        if dia is not None:  # shortcut: só avisa, sem pendência; o usuário repete com a data certa
            t.trilha.append(Passo("regra", {"regra": "dia_inexistente", "dia": dia}))
            return self._fim(t, estado, respostas.dia_inexistente(dia), "perguntar", nome, conf)
        itens = [self._ajustar_tipo(i, tipo) for i in t.ent.itens]
        if not itens:  # "fui no mercado": tem contexto, falta o valor
            achado = self.lexico.buscar_categoria(t.pre.tokens, tipo)
            itens = [Item(tipo=tipo, categoria=achado[0] if achado else None,
                          forma_pagamento=self.lexico.buscar_pagamento(t.pre.tokens),
                          data=interpretar_data(t.pre.tokens, t.hoje),
                          descricao=achado[1].capitalize() if achado else descricao_livre(t.pre))]
        return self._registrar(t, estado, itens, nome, conf)

    @staticmethod
    def _ajustar_tipo(item: Item, tipo: str) -> Item:
        """A intenção decide o tipo; categoria do tipo oposto ("Salário" num gasto) vira "Outros"."""
        if item.tipo == tipo:
            return item
        mesma = item.categoria is not None and (item.categoria in CATEGORIAS_ENTRADA) == (tipo == "entrada")
        return replace(item, tipo=tipo, categoria=item.categoria if mesma else None)

    def _registrar(self, t, estado, itens: list[Item], nome: str, conf: float):
        if _quer_apagar(t.pre.tokens):  # guarda única: todo caminho que grava passa por aqui; apagar nunca vira registro
            t.trilha.append(Passo("regra", {"regra": "verbo_de_apagar", "intencao_original": nome}))
            return self._apagar(t, replace(estado, pendencia=None), "apagar_lancamento", conf)
        if _quer_editar(t.pre.tokens, self.lexico, "?" in t.texto):  # idem: "corrige o lançamento 30" a "Quanto foi?" não grava
            t.trilha.append(Passo("regra", {"regra": "editar_fora_do_escopo"}))
            return self._fim(t, estado, respostas.EDICAO, "responder")
        if _e_pergunta(t.texto, t.pre.tokens):
            t.trilha.append(Passo("regra", {"regra": "pergunta_nao_e_registro"}))
            return self._fim(t, estado, respostas.PERGUNTA_NAO_REGISTRO, "responder", nome, conf)
        falta = next((i for i in itens if i.valor_centavos is None), None)
        if falta:
            t.trilha.append(Passo("regra", {"regra": "falta_valor", "ambiguo": falta.ambiguo}))
            pend = {"tipo": "falta_valor", "intencao": nome, "itens": [_item_para_dict(i) for i in itens]}
            texto = respostas.pergunta_valor(falta.ambiguo, falta.descricao)
            return self._fim(t, replace(estado, pendencia=pend), texto, "perguntar", nome, conf)
        if any(_valor_invalido(i.valor_centavos) for i in itens):
            t.trilha.append(Passo("regra", {"regra": "valor_fora_da_faixa", "valores": [i.valor_centavos for i in itens]}))
            return self._fim(t, estado, respostas.valor_invalido(), "responder", nome, conf)
        if any(i.data and i.data > t.hoje for i in itens):
            gasto = sum(i.valor_centavos for i in itens if i.tipo == "gasto")
            sim = acoes.posso_gastar(self.arm, gasto, t.hoje) if gasto else None
            t.trilha.append(Passo("regra", {"regra": "data_futura"}))
            return self._fim(t, estado, respostas.data_futura(gasto, sim), "responder", nome, conf)
        registrados = acoes.registrar(self.arm, itens, t.hoje)
        t.trilha.append(Passo("acao", {"acao": "registrar", "ids": [r["id"] for r in registrados]}))
        return self._fim(t, estado, respostas.registrado(registrados), "responder", nome, conf,
                         {"tipo": "registro", "lancamentos": registrados}, registrados)

    def _apagar(self, t, estado, nome, conf):
        termos = [x for x in t.pre.tokens if x not in _PARA_APAGAR and x not in _VERBO_APAGAR and not x[0].isdigit()]
        if termos:
            achados = acoes.localizar_para_apagar(self.arm, termos)
        else:  # "apaga o último lançamento": o criado por último
            achados = sorted(self.arm.listar(), key=lambda x: x["created_at"], reverse=True)
        achados = [a for a in achados if _casa_valor(a, t.ent.valor_centavos, t.pre.tokens)]
        data = interpretar_data(t.pre.tokens, t.hoje)  # "o uber de ontem": só o lançamento daquele dia/período
        de, ate = (data, data) if data else (t.ent.periodo or (None, None))
        if de:
            achados = [a for a in achados if de.isoformat() <= a["occurred_on"] <= ate.isoformat()]
        t.trilha.append(Passo("acao", {"acao": "localizar_para_apagar", "termos": termos, "achados": len(achados)}))
        if not achados:
            return self._fim(t, estado, respostas.NAO_ACHEI, "responder", nome, conf)
        if len(achados) > 1 and _valor_inteiro(t.ent.valor_centavos, t.pre.tokens):
            lista = achados[:5]  # shortcut: 5 opções no máximo, o resto o usuário afina com data ou valor exato
            linhas = " ".join(f"{n}) {respostas.lancamento(a)}." for n, a in enumerate(lista, 1))
            pend = {"tipo": "escolher_apagar", "ids": [a["id"] for a in lista]}
            return self._fim(t, replace(estado, pendencia=pend), f"Achei {len(achados)} lançamentos: {linhas} Qual apago? Responda o número.",
                             "perguntar", nome, conf)
        alvo = achados[0]  # nunca apaga aqui: só depois do "sim"
        pend = {"tipo": "confirmar_apagar", "id": alvo["id"]}
        return self._fim(t, replace(estado, pendencia=pend), respostas.confirmar_apagar(alvo, len(achados)),
                         "confirmar", nome, conf)

    def _duvida(self, t, estado, nome, conf):
        achados = self.base.buscar(t.pre.normalizado, k=1)
        item, score = achados[0] if achados else (None, 0.0)
        t.trilha.append(Passo("conhecimento", {"item": item["id"] if item else None, "similaridade": round(score, 3),
                                               "limiar": self.lim.kb}))
        if item is None or score < self.lim.kb:
            return self._fim(t, estado, respostas.SEM_RESPOSTA, "abster", nome, conf, motivo="sem_resposta_na_base")
        return self._fim(t, estado, respostas.conhecimento(item), "responder", nome, conf,
                         {"tipo": "conhecimento", "id": item["id"], "fonte": item["fonte"]})

    def _consultar_gastos(self, t, estado, nome, conf):
        de, ate = t.ent.periodo or estado.ultimo_periodo or (t.hoje.replace(day=1), t.hoje)
        cat = t.ent.categoria
        total = acoes.total(self.arm, de, ate, "gasto", cat)
        maior = None if cat else acoes.maior_categoria(self.arm, de, ate)
        t.trilha.append(Passo("acao", {"acao": "total", "de": de.isoformat(), "ate": ate.isoformat(), "categoria": cat}))
        return self._fim(t, replace(estado, ultimo_periodo=(de, ate)), respostas.gastos(total, de, ate, cat, maior),
                         "responder", nome, conf, {"tipo": "total", "valor_centavos": total, "periodo": [de.isoformat(), ate.isoformat()]})

    def _consultar_limite(self, t, estado, nome, conf):
        valor = t.ent.valor_centavos
        if valor is not None:  # "posso gastar 300?": só simula, não grava
            if _valor_invalido(valor):
                t.trilha.append(Passo("regra", {"regra": "valor_fora_da_faixa", "valores": [valor]}))
                return self._fim(t, estado, respostas.valor_invalido(), "responder", nome, conf)
            p = acoes.posso_gastar(self.arm, valor, t.hoje)
            t.trilha.append(Passo("acao", {"acao": "posso_gastar", **p}))
            return self._fim(t, estado, respostas.posso_gastar(p), "responder", nome, conf, {"tipo": "simulacao", **p})
        r = acoes.limite_restante(self.arm, t.hoje)
        t.trilha.append(Passo("acao", {"acao": "limite_restante", **r}))
        return self._fim(t, estado, respostas.limite(r), "responder", nome, conf, {"tipo": "limite", **r})

    def _simular(self, t, estado, vals: list[int], nome: str, conf: float, alvo: int | None = None):
        if not vals:
            t.trilha.append(Passo("regra", {"regra": "falta_valor", "ambiguo": False}))
            pend = {"tipo": "falta_valor", "intencao": nome, "itens": []}
            return self._fim(t, replace(estado, pendencia=pend), respostas.PERGUNTA_APORTE, "perguntar", nome, conf)
        todos = vals + ([alvo] if alvo else [])
        if any(_valor_invalido(v) for v in todos):
            t.trilha.append(Passo("regra", {"regra": "valor_fora_da_faixa", "valores": todos}))
            return self._fim(t, estado, respostas.valor_invalido(), "responder", nome, conf)
        perfil = self.arm.perfil()
        if alvo:  # o aporte veio num turno e a meta no seguinte
            aporte, guardado = vals[0], 0
        elif len(vals) >= 2:  # shortcut: o menor valor é o aporte mensal e o maior é a meta; melhorar lendo "por mês"
            aporte, alvo, guardado = min(vals), max(vals), 0
        else:  # um valor só: é o aporte, e a meta vem do perfil
            aporte, alvo, guardado = vals[0], perfil.get("goal_target_cents") or 0, perfil.get("goal_saved_cents") or 0
        if not alvo:
            t.trilha.append(Passo("regra", {"regra": "falta_valor", "ambiguo": False, "falta": "alvo"}))
            pend = {"tipo": "falta_valor", "intencao": nome, "itens": [], "aporte": aporte}
            return self._fim(t, replace(estado, pendencia=pend), respostas.PERGUNTA_ALVO, "perguntar", nome, conf)
        n = acoes.meses_ate_meta(alvo, guardado, aporte)
        t.trilha.append(Passo("acao", {"acao": "meses_ate_meta", "aporte": aporte, "alvo": alvo, "guardado": guardado, "meses": n}))
        return self._fim(t, estado, respostas.meta(n, aporte, alvo, guardado), "responder", nome, conf,
                         {"tipo": "meta", "meses": n, "aporte_centavos": aporte, "alvo_centavos": alvo})

    # ---------- saída ----------

    def _fim(self, t: Turno, estado: Estado, texto: str, decisao: Decisao, intencao: str | None = None,
             conf: float = 0.0, cartao: dict | None = None, registrados: list[dict] | None = None,
             motivo: str = "") -> tuple[Resposta, Estado]:
        if decisao in ("abster", "encaminhar"):
            self._encaminhar(t, motivo)
        t.trilha.append(Passo("decisao", {"decisao": decisao, "intencao": intencao, "limiares": self.lim.origem}))
        resposta = Resposta(texto=texto, decisao=decisao, intencao=intencao, confianca=conf, entidades=t.ent,
                            cartao=cartao, registrados=registrados or [], trilha=t.trilha)
        return resposta, estado

    def _encaminhar(self, t: Turno, motivo: str) -> None:
        """Encaminhamento simulado (T14): grava {quando, texto, motivo} para a equipe humana."""
        if not self.encaminhamentos:
            return
        self.encaminhamentos.parent.mkdir(parents=True, exist_ok=True)
        linha = {"quando": t.hoje.isoformat(), "texto": t.texto, "motivo": motivo}
        with open(self.encaminhamentos, "a", encoding="utf-8") as f:
            f.write(json.dumps(linha, ensure_ascii=False) + "\n")
