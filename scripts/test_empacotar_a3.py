import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import empacotar_a3 as e


def projeto(tmp_path):
    r = tmp_path / "proj"
    (r / "nucleo/otto_ia").mkdir(parents=True)
    (r / "nucleo/otto_ia/a.py").write_text("x = 1\n")
    (r / "nucleo/requirements.txt").write_text("pytest\n")
    (r / "docs/a3").mkdir(parents=True)
    (r / "docs/a3/m.md").write_text("doc\n")
    (r / "README.md").write_text("# oi\n")
    for ruim in ["nucleo/.venv", "nucleo/.dados", "nucleo/otto_ia/__pycache__",
                 "nucleo/.pytest_cache", "operacao", "src", "dist", ".git"]:
        (r / ruim).mkdir(parents=True, exist_ok=True)
        (r / ruim / "x.txt").write_text("lixo\n")
    (r / "nucleo/otto_ia/b.pyc").write_bytes(b"\0\1")
    (r / "package.json").write_text("{}")
    return r


def nomes(z):
    return set(zipfile.ZipFile(z).namelist())


def test_zip_contem_o_essencial_e_exclui_o_resto(tmp_path):
    r = projeto(tmp_path)
    z = e.empacotar(r, r / "dist", "20260101")
    assert z.name == "otto-a3-20260101.zip"
    n = nomes(z)
    assert {"README.md", "nucleo/requirements.txt", "nucleo/otto_ia/a.py", "docs/a3/m.md"} <= n
    for ruim in n:
        partes = ruim.split("/")
        assert not {".venv", ".dados", "__pycache__", ".pytest_cache", "operacao", "src", "dist", ".git"} & set(partes)
        assert not ruim.endswith(".pyc") and ruim != "package.json"


@pytest.mark.parametrize("conteudo", [
    "k = 'sk-ant-api03-abcdefghijklmnopqrstuvwx'",
    "k = AKIAABCDEFGHIJKLMNOP",
    "-----BEGIN RSA PRIVATE KEY-----",
    "role = service_role",
    "SUPABASE_SERVICE_KEY=abc",
    "t = ghp_abcdefghijklmnopqrstuvwxyz0123456789",
    "cpf 987.654.321-00",
    "cartao 5500000000000004",
])
def test_segredo_plantado_aborta_sem_zip(tmp_path, conteudo):
    r = projeto(tmp_path)
    (r / "nucleo/otto_ia/c.py").write_text(conteudo + "\n")
    with pytest.raises(e.SegredoEncontrado) as exc:
        e.empacotar(r, r / "dist", "20260101")
    assert "c.py:1" in str(exc.value)
    assert not list((r / "dist").glob("*.zip"))


def test_env_aborta(tmp_path):
    r = projeto(tmp_path)
    (r / "nucleo/.env").write_text("A=1\n")
    with pytest.raises(e.SegredoEncontrado):
        e.empacotar(r, r / "dist", "20260101")


def test_valor_e_mascarado(tmp_path):
    r = projeto(tmp_path)
    (r / "README.md").write_text("k=sk-ant-api03-SEGREDOSEGREDOSEGREDO\n")
    with pytest.raises(e.SegredoEncontrado) as exc:
        e.empacotar(r, r / "dist", "20260101")
    assert "SEGREDOSEGREDO" not in str(exc.value)


def test_historico_git_sem_email_por_padrao(tmp_path):
    r = projeto(tmp_path)
    g = lambda *a: subprocess.run(["git", *a], cwd=r, check=True, capture_output=True)
    g("init", "-q", "-b", "a3")
    g("-c", "user.name=Fulano", "-c", "user.email=f@x.com", "add", "README.md")
    g("-c", "user.name=Fulano", "-c", "user.email=f@x.com", "commit", "-qm", "primeiro")
    z = e.empacotar(r, r / "dist", "20260101")
    h = zipfile.ZipFile(z).read("docs/a3/historico-commits.txt").decode()
    assert "Fulano" in h and "primeiro" in h and "f@x.com" not in h
    z2 = e.empacotar(r, r / "dist", "20260102", com_email=True)
    assert "f@x.com" in zipfile.ZipFile(z2).read("docs/a3/historico-commits.txt").decode()


def test_valor_falso_notorio_de_fixture_passa(tmp_path):
    r = projeto(tmp_path)
    (r / "nucleo/otto_ia/c.py").write_text("cpf 123.456.789-09 cartao 4111 1111 1111 1111\n")
    assert e.empacotar(r, r / "dist", "20260101").exists()


@pytest.mark.parametrize("conteudo", [
    "cpf 123.456.789-09 e real 987.654.321-00",
    "4111111111111111 real 5500000000000004",
])
def test_falso_notorio_nao_esconde_valor_real_na_mesma_linha(tmp_path, conteudo):
    r = projeto(tmp_path)
    (r / "nucleo/otto_ia/c.py").write_text(conteudo + "\n")
    with pytest.raises(e.SegredoEncontrado):
        e.empacotar(r, r / "dist", "20260101")


def _office(caminho, interno="word/document.xml", texto="<w:t>cpf 987.654.321-00</w:t>"):
    with zipfile.ZipFile(caminho, "w") as z:
        z.writestr(interno, texto)


@pytest.mark.parametrize("ext", ["docx", "xlsx", "pptx"])
def test_office_zip_e_varrido_por_dentro(tmp_path, ext):
    r = projeto(tmp_path)
    _office(r / f"docs/a3/x.{ext}")
    with pytest.raises(e.SegredoEncontrado) as exc:
        e.empacotar(r, r / "dist", "20260101")
    assert f"x.{ext}" in str(exc.value)


def test_office_limpo_passa(tmp_path):
    r = projeto(tmp_path)
    _office(r / "docs/a3/x.docx", texto="<w:t>ola</w:t>")
    assert e.empacotar(r, r / "dist", "20260101").exists()


def test_texto_utf16_com_bom_e_varrido(tmp_path):
    r = projeto(tmp_path)
    (r / "docs/a3/u.txt").write_bytes("k = sk-ant-api03-abcdefghijkl\n".encode("utf-16"))
    with pytest.raises(e.SegredoEncontrado):
        e.empacotar(r, r / "dist", "20260101")


@pytest.mark.parametrize("conteudo", [
    "t = eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.abc",
    "password=hunter2",
    'SENHA = "abc123"',
    "secret=xyz",
])
def test_jwt_e_atribuicao_de_senha(tmp_path, conteudo):
    r = projeto(tmp_path)
    (r / "nucleo/otto_ia/c.py").write_text(conteudo + "\n")
    with pytest.raises(e.SegredoEncontrado):
        e.empacotar(r, r / "dist", "20260101")


def test_atribuicao_vazia_passa(tmp_path):
    r = projeto(tmp_path)
    (r / "nucleo/otto_ia/c.py").write_text('password=""\nsenha =\n')
    assert e.empacotar(r, r / "dist", "20260101").exists()


def test_historico_com_segredo_aborta(tmp_path):
    r = projeto(tmp_path)
    g = lambda *a: subprocess.run(["git", *a], cwd=r, check=True, capture_output=True)
    g("init", "-q", "-b", "a3")
    g("-c", "user.name=F", "-c", "user.email=f@x.com", "add", "README.md")
    g("-c", "user.name=F", "-c", "user.email=f@x.com", "commit", "-qm", "chave sk-ant-api03-abcdefghijkl")
    with pytest.raises(e.SegredoEncontrado) as exc:
        e.empacotar(r, r / "dist", "20260101")
    assert "historico-commits.txt" in str(exc.value)
    assert not list((r / "dist").glob("*.zip"))


def test_decimal_longo_de_planilha_nao_e_cartao(tmp_path):
    r = projeto(tmp_path)
    _office(r / "docs/a3/x.xlsx", "xl/worksheets/sheet1.xml", "<v>0.8846153846153846</v>")
    assert e.empacotar(r, r / "dist", "20260101").exists()
