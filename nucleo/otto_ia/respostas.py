"""Modelos de texto em pt-BR. Funções puras: recebem valores prontos e devolvem a frase."""
from __future__ import annotations

from datetime import date

ROTULOS = {
    "saudacao_ajuda": "ver a ajuda",
    "registrar_gasto": "registrar um gasto",
    "registrar_entrada": "registrar uma entrada",
    "consultar_gastos": "consultar seus gastos",
    "consultar_limite": "ver seu limite",
    "simular_meta": "simular uma meta",
    "apagar_lancamento": "apagar um lançamento",
    "duvida_financeira": "tirar uma dúvida de finanças",
    "fora_escopo": "falar de outro assunto",
}

AJUDA = ("Sou o Otto, seu assistente de finanças pessoais. Posso registrar gastos e entradas "
         "(\"gastei 32 no uber ontem\"), consultar quanto você gastou (\"quanto gastei este mês?\"), "
         "mostrar seu limite, simular metas (\"se eu guardar 300 por mês, quando junto 3000?\"), "
         "apagar um lançamento e tirar dúvidas de educação financeira.")
AJUDA_CURTA = "Não entendi. Tente algo como \"gastei 32 no uber ontem\" ou \"quanto gastei este mês?\"."


def brl(centavos: int) -> str:
    """1234567 -> 'R$ 12.345,67'."""
    reais, cent = divmod(abs(centavos), 100)
    texto = f"R$ {reais:,}".replace(",", ".") + f",{cent:02d}"
    return f"-{texto}" if centavos < 0 else texto


def data_br(d: date | str) -> str:
    d = date.fromisoformat(d) if isinstance(d, str) else d
    return d.strftime("%d/%m/%Y")


def meses(n: int) -> str:
    return "1 mês" if n == 1 else f"{n} meses"


def pergunta_esclarecer(opcoes: list[str], repetida: bool = False) -> str:
    a, b = (ROTULOS[o] for o in opcoes)
    inicio = "Ainda não entendi." if repetida else "Não tenho certeza do que você quer."
    return f"{inicio} Você quer (1) {a} ou (2) {b}? Responda 1 ou 2."


def lancamento(t: dict) -> str:
    return f"{t['description']} {brl(t['amount_cents'])} em {data_br(t['occurred_on'])} ({t['category']})"


def registrado(registrados: list[dict]) -> str:
    quase = [t for t in registrados if t["category"] in ("Outros", "Outros ganhos")]
    texto = "Registrei: " + "; ".join(lancamento(t) for t in registrados) + "."
    return texto + (" Não identifiquei a categoria de algum item; ficou em \"Outros\"." if quase else "")


def pergunta_valor(ambiguo: bool, descricao: str = "") -> str:
    if ambiguo:
        return "Vi mais de um número e não sei qual é o valor. Quanto foi?"
    return f"Quanto foi{' (' + descricao + ')' if descricao else ''}? Diga só o valor."


def valor_invalido() -> str:
    return "Esse valor não vale: use algo maior que R$ 0,00 e até R$ 1.000.000,00. Não registrei nada."


def nao_registrei() -> str:
    return "Certo, não registrei nada."


def dia_inexistente(dia: int) -> str:
    return (f"Este mês não tem dia {dia}, então não registrei nada. Em que data foi? "
            "Mande de novo com a data certa, por exemplo \"ontem\" ou \"dia 30\".")


def data_futura(gasto_centavos: int, sim: dict | None) -> str:
    base = "Isso é uma data futura, então não registrei nada."
    if not sim:
        return base
    cabe = "cabe" if sim["cabe"] else "não cabe"
    return (f"{base} Fiz uma simulação: gastar {brl(gasto_centavos)} {cabe} no seu limite de agora "
            f"(sobrariam {brl(sim['restante_depois'])}). Quando acontecer, é só me contar.")


def confirmar_apagar(t: dict, achados: int) -> str:
    extra = f" (achei {achados}; este é o mais recente)" if achados > 1 else ""
    return f"Apago {lancamento(t)}{extra}? Responda sim ou não."


def apagado(t: dict) -> str:
    return f"Apaguei: {lancamento(t)}."


def periodo_texto(de: date, ate: date) -> str:
    return data_br(de) if de == ate else f"{data_br(de)} a {data_br(ate)}"


def gastos(total: int, de: date, ate: date, categoria: str | None, maior: tuple[str, int] | None) -> str:
    onde = f" com {categoria}" if categoria else ""
    texto = f"Você gastou {brl(total)}{onde} de {periodo_texto(de, ate)}."
    return texto + (f" A maior categoria foi {maior[0]} ({brl(maior[1])})." if maior else "")


def limite(r: dict) -> str:
    if not r["limite"]:
        return "Você ainda não definiu um limite mensal."
    return (f"Seu limite mensal é {brl(r['limite'])}. Você já gastou {brl(r['gasto'])} "
            f"({r['usado_pct']}%) e restam {brl(r['restante'])}.")


def posso_gastar(p: dict) -> str:
    if p["cabe"]:
        return f"Pode: gastar {brl(p['valor'])} cabe no seu limite e ainda sobrariam {brl(p['restante_depois'])}. Não registrei nada."
    return (f"Não cabe: com {brl(p['valor'])} você passaria {brl(-p['restante_depois'])} do limite "
            f"(hoje restam {brl(p['restante_antes'])}). Não registrei nada.")


def meta(meses_n: int, aporte: int, alvo: int, guardado: int) -> str:
    if meses_n == 0:
        return "Você já tem o valor da meta."
    ja = f" (já tem {brl(guardado)})" if guardado else ""
    return f"Guardando {brl(aporte)} por mês, você chega a {brl(alvo)}{ja} em {meses(meses_n)}."


def conhecimento(item: dict) -> str:
    return f"{item['resposta']} Fonte: {item['fonte']}."


FORA_ESCOPO = "Eu só ajudo com o seu dinheiro. Para esse assunto, procure outra fonte."
SEGURANCA = {
    "investimento": "Não recomendo investimentos. Procure um profissional certificado. Posso explicar conceitos, como Selic ou CDI.",
    "credito": "Não indico crédito nem empréstimo. Procure seu banco ou um profissional. Posso explicar como os juros funcionam.",
    "terceiros": "Só falo dos seus próprios dados. Dados de outras pessoas, não.",
}
SEM_RESPOSTA = "Não tenho isso na minha base. Registrei sua pergunta para a equipe humana."
CONFIANCA_BAIXA = "Não entendi o que você quis dizer. Registrei sua mensagem para a equipe humana."
ESCLARECIMENTO_FALHOU = "Não consegui entender mesmo assim. Registrei sua mensagem para a equipe humana."
CANCELADO = "Tudo bem, não apaguei nada."
NAO_ACHEI = "Não achei nenhum lançamento assim. Diga o nome, como \"apaga o netflix\"."
PERGUNTA_APORTE = "Quanto você consegue guardar por mês? Diga só o valor."
PERGUNTA_ALVO = "Quanto você quer juntar? Diga o valor da meta, por exemplo \"guardar 300 por mês para juntar 3000\"."

EDICAO = "Ainda não sei editar um lançamento. Para corrigir, apague (ex.: \"apaga o uber de 30\") e registre de novo."
SIM_OU_NAO = "Para apagar, responda sim ou não."
PERGUNTA_NAO_REGISTRO = ("Isso parece uma pergunta, então não registrei nada. "
                         "Para registrar, diga por exemplo \"gastei 30 no uber\".")


def varios_valores(centavos: list[int]) -> str:
    lista = " e ".join(brl(c) for c in centavos)
    return (f"Vi mais de um valor ({lista}) e não sei qual é o desta compra. Responda só o valor certo; "
            "se foram vários gastos, registre um por vez.")
