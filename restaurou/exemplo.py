"""Gera pastas de backup FICTÍCIAS para testar e demonstrar. Dados aleatórios com semente fixa."""
from __future__ import annotations

import os
import random
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

AGORA_EXEMPLO = datetime(2026, 12, 4, 8, 0)


def _conteudo(nome: str, tamanho: int) -> bytes:
    return random.Random(nome).randbytes(tamanho)  # incompressível, para o tamanho do zip refletir o conteúdo


ARQUIVOS = {"clientes.db": 200_000, "vendas.csv": 100_000, "docs/contrato.txt": 20_000}


def gerar(destino: Path, cenario: str, agora: datetime = AGORA_EXEMPLO) -> tuple[Path, Path]:
    """Cria destino/origem e destino/backups. Devolve (origem, backups).

    saudavel: um zip por dia, todos completos, o último de hoje às 02:00.
    problemas: backups pararam há 3 dias, faltam 2 dias no meio e o último veio sem o clientes.db.
    """
    origem, backups = Path(destino) / "origem", Path(destino) / "backups"
    for nome, tam in ARQUIVOS.items():
        alvo = origem / nome
        alvo.parent.mkdir(parents=True, exist_ok=True)
        alvo.write_bytes(_conteudo(nome, tam))
        antigo = (agora - timedelta(days=30)).timestamp()
        os.utime(alvo, (antigo, antigo))
    backups.mkdir(parents=True, exist_ok=True)

    ultimo_dia = 0 if cenario == "saudavel" else 3
    for dias_atras in range(ultimo_dia + 10, ultimo_dia - 1, -1):
        if cenario == "problemas" and dias_atras in (ultimo_dia + 5, ultimo_dia + 4):
            continue
        quando = (agora - timedelta(days=dias_atras)).replace(hour=2, minute=0)
        zip_path = backups / f"empresa_{quando:%Y-%m-%d}.zip"
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
            for nome, tam in ARQUIVOS.items():
                if cenario == "problemas" and dias_atras == ultimo_dia and nome == "clientes.db":
                    continue
                z.writestr(nome, _conteudo(nome, tam))
        os.utime(zip_path, (quando.timestamp(), quando.timestamp()))
    return origem, backups
