from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

from . import __version__
from .checagens import ALERTA, FALHA, verificar
from .regras import ErroEntrada, carregar
from .relatorio import salvar_html, texto


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="restaurou", description="Prova que o backup existe, é recente e restaura.")
    ap.add_argument("pasta", type=Path, help="pasta onde os backups são guardados")
    ap.add_argument("--origem", type=Path, help="pasta original, para comparar uma amostra de arquivos")
    ap.add_argument("--regras", type=Path, help="TOML com as regras")
    ap.add_argument("--saida", type=Path, default=Path("saida"))
    ap.add_argument("--agora", help="data/hora de referência (AAAA-MM-DDTHH:MM), útil em teste")
    ap.add_argument("--semente", type=int, help="fixa o sorteio da amostra")
    ap.add_argument("--version", action="version", version=__version__)
    a = ap.parse_args(argv)
    try:
        agora = datetime.fromisoformat(a.agora) if a.agora else datetime.now()
        regras = carregar(a.regras)
        if a.semente is not None:
            regras.semente = a.semente
        if a.origem is not None and not a.origem.is_dir():
            raise ErroEntrada(f"pasta de origem não encontrada: {a.origem}")
        r = verificar(a.pasta, regras, agora, a.origem)
        a.saida.mkdir(parents=True, exist_ok=True)
        salvar_html(r, a.saida / "relatorio.html", agora, a.pasta)
    except (ErroEntrada, ValueError, OSError) as e:
        print(f"erro: {e}", file=sys.stderr)
        return 3
    print(texto(r))
    print(f"\nrelatório em {a.saida}/relatorio.html")
    return {FALHA: 2, ALERTA: 1}.get(r.pior, 0)
