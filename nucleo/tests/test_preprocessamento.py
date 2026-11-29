from otto_ia.preprocessamento import preprocessar


def test_exemplo_da_spec():
    assert preprocessar("Gastei TRINTA e dois conto no Uber!!").normalizado == "gastei 32 reais no uber"


def test_acentos_removidos():
    assert preprocessar("Cartão de crédito, saúde").normalizado == "cartao de credito saude"


def test_real_brasileiro_vira_numero():
    p = preprocessar("paguei R$ 1.234,56 no aluguel")
    assert "1234.56" in p.tokens
    assert p.normalizado == "paguei 1234.56 reais no aluguel"


def test_decimal_simples_e_milhar():
    assert preprocessar("32,50").normalizado == "32.50"
    assert preprocessar("1.234").normalizado == "1234"


def test_extenso_com_e_sem_conector():
    assert preprocessar("vinte reais").normalizado == "20 reais"
    assert preprocessar("cento e cinquenta e tres reais").normalizado == "153 reais"
    assert preprocessar("dois mil").normalizado == "2 mil"


def test_artigo_um_nao_vira_numero():
    assert preprocessar("gastei com um uber").normalizado == "gastei com um uber"
    assert preprocessar("um real").normalizado == "1 reais"


def test_k_e_mil_preservados():
    assert preprocessar("3k").normalizado == "3k"
    assert preprocessar("2 mil").normalizado == "2 mil"


def test_negativo_preservado():
    assert preprocessar("gastei -50").normalizado == "gastei -50"


def test_vazio_ou_so_simbolos_nao_quebra():
    for s in ["", "   ", "!!!", "😀😀"]:
        p = preprocessar(s)
        assert p.normalizado == "" and p.tokens == []


def test_data_dd_mm_preservada():
    assert preprocessar("gastei 20 dia 12/11").tokens == ["gastei", "20", "dia", "12/11"]


def test_mil_apos_digito_multiplica_e_e_seguinte_soma():
    assert preprocessar("gastei 2 mil e 500 no mercado").normalizado == "gastei 2500 no mercado"
    assert preprocessar("gastei 2 mil e quinhentos").normalizado == "gastei 2500"
    assert preprocessar("mil e duzentos").normalizado == "1200"
