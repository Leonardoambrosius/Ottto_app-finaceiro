"""Empacota a entrega A3 em dist/otto-a3-AAAAMMDD.zip (só biblioteca padrão)."""
import argparse
import re
import subprocess
import sys
import zipfile
from datetime import date
from pathlib import Path

INCLUIR = ["README.md", "nucleo", "docs/a3"]
EXCLUIR_DIRS = {".venv", ".dados", "__pycache__", ".pytest_cache", "node_modules",
                ".next", ".git", "operacao", "src", "dist"}
PADROES = [
    ("chave Anthropic/OpenAI", r"sk-[A-Za-z0-9_-]{8,}"),
    ("chave AWS", r"AKIA[0-9A-Z]{12,}"),
    ("chave privada", r"-----BEGIN"),
    ("service_role", r"service_role|SUPABASE_SERVICE"),
    ("token GitHub", r"ghp_[A-Za-z0-9]{8,}|github_pat_[A-Za-z0-9_]{8,}"),
    ("CPF", r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b"),
    ("cartao 16 digitos", r"(?<![\d.])\b\d{16}\b(?!\.\d)|\b\d{4}([ -])\d{4}\1\d{4}\1\d{4}\b"),
    ("JWT", r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\."),
    ("senha/secret atribuído", r"(?i)(?:password|senha|secret)\w*\s*=\s*[\"']?[^\s\"',;)]+"),
]
PADROES = [(n, re.compile(p)) for n, p in PADROES]


# shortcut: valores de exemplo notórios usados em fixtures de teste; lista fixa, ampliar se surgirem outros
FALSOS = {"123.456.789-09", "12345678909", "4111 1111 1111 1111", "4111111111111111"}


class SegredoEncontrado(Exception):
    pass


def listar(raiz: Path):
    """Arquivos incluídos (sem filtrar .env: a varredura precisa vê-los)."""
    for item in INCLUIR:
        base = raiz / item
        if base.is_file():
            yield base
        elif base.is_dir():
            for p in sorted(base.rglob("*")):
                rel = p.relative_to(raiz).parts
                if p.is_file() and not EXCLUIR_DIRS & set(rel) and p.suffix != ".pyc":
                    yield p


OFFICE = {".xlsx", ".docx", ".pptx"}


def varrer_texto(rel: str, texto: str) -> list[str]:
    achados = []
    for i, linha in enumerate(texto.splitlines(), 1):
        for nome, rx in PADROES:
            for m in rx.finditer(linha):
                if m.group(0) not in FALSOS:
                    achados.append(f"{rel}:{i}: {nome} ({m.group(0)[:3]}***)")
    return achados


def _decodificar(dados: bytes) -> str | None:
    if dados.startswith((b"\xff\xfe", b"\xfe\xff")):
        return dados.decode("utf-16", "replace")
    if b"\0" in dados:
        return None  # shortcut: binário não é varrido, quando surgir binário no pacote revisar
    return dados.decode("utf-8", "replace")


def varrer(raiz: Path, arquivos, hist: str | None = None):
    achados = []
    for p in arquivos:
        rel = p.relative_to(raiz).as_posix()
        if p.name.startswith(".env"):
            achados.append(f"{rel}: arquivo .env")
            continue
        if p.suffix.lower() in OFFICE and zipfile.is_zipfile(p):
            with zipfile.ZipFile(p) as z:
                for info in z.infolist():
                    texto = _decodificar(z.read(info))
                    if texto is not None:
                        achados += varrer_texto(f"{rel}!{info.filename}", texto)
            continue
        texto = _decodificar(p.read_bytes())
        if texto is not None:
            achados += varrer_texto(rel, texto)
    if hist:
        achados += varrer_texto("docs/a3/historico-commits.txt", hist)
    if achados:
        raise SegredoEncontrado("Possível segredo, ZIP não gerado:\n" + "\n".join(achados))


def historico(raiz: Path, com_email: bool) -> str | None:
    if not (raiz / ".git").exists():
        return None
    fmt = "%h %an %ae %ad %s" if com_email else "%h %an %ad %s"
    r = subprocess.run(["git", "log", f"--format={fmt}", "a3"], cwd=raiz,
                       capture_output=True, text=True, encoding="utf-8")
    if r.returncode != 0:
        return None
    return r.stdout


def empacotar(raiz: Path, saida: Path, data: str | None = None, com_email=False) -> Path:
    raiz = Path(raiz)
    arquivos = list(listar(raiz))
    hist = historico(raiz, com_email)
    varrer(raiz, arquivos, hist)
    saida = Path(saida)
    saida.mkdir(parents=True, exist_ok=True)
    zpath = saida / f"otto-a3-{data or date.today().strftime('%Y%m%d')}.zip"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for p in arquivos:
            z.write(p, p.relative_to(raiz).as_posix())
        if hist is not None:
            z.writestr("docs/a3/historico-commits.txt", hist)
    return zpath


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--com-email", action="store_true", help="inclui e-mail dos autores no histórico")
    ap.add_argument("--raiz", default=str(Path(__file__).resolve().parent.parent))
    a = ap.parse_args(argv)
    raiz = Path(a.raiz)
    try:
        z = empacotar(raiz, raiz / "dist", com_email=a.com_email)
    except SegredoEncontrado as err:
        print(err, file=sys.stderr)
        return 1
    with zipfile.ZipFile(z) as zf:
        nomes = zf.namelist()
    topo = sorted({n.split("/")[0] for n in nomes})
    print(f"ZIP: {z}\nArquivos: {len(nomes)}\nTamanho: {z.stat().st_size / 1024:.1f} KB\nPastas de topo: {', '.join(topo)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
