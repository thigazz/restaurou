"""Gera exemplos/gerado/saudavel e exemplos/gerado/problemas com backups fictícios."""
import sys
from pathlib import Path

# O Python põe a pasta do script (exemplos/) no caminho, não a raiz do projeto.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from restaurou.exemplo import gerar  # noqa: E402

base = Path(__file__).parent / "gerado"
for cenario in ("saudavel", "problemas"):
    gerar(base / cenario, cenario)
    print("criado:", base / cenario)
