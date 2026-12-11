"""Regras de verificação. Tudo tem um padrão razoável; o TOML só muda o que for preciso."""
from __future__ import annotations

import tomllib
from dataclasses import dataclass, field, fields
from pathlib import Path


class ErroEntrada(Exception):
    """Pasta, arquivo de regras ou opção com problema. A mensagem diz qual."""


@dataclass
class Regras:
    padrao: str = "*"                 # quais arquivos da pasta contam como backup (glob)
    max_idade_horas: float = 26       # backup mais novo não pode ser mais velho que isso
    queda_tamanho_pct: float = 50     # alerta se o último for X% menor que a mediana recente
    janela_historico: int = 7         # quantos backups anteriores entram na mediana
    exigir_diario: bool = False       # se true, dia sem backup vira alerta
    janela_lacunas_dias: int = 14
    amostra: int = 5                  # quantos arquivos comparar com a origem
    semente: int | None = None        # fixa o sorteio da amostra (útil em teste)
    max_mb_por_arquivo: int = 500     # limite de leitura por arquivo (proteção contra zip bomb)
    obrigatorios: list[str] = field(default_factory=list)  # padrões que PRECISAM estar no backup


def carregar(caminho: Path | None) -> Regras:
    if caminho is None:
        return Regras()
    try:
        with open(caminho, "rb") as f:
            cfg = tomllib.load(f)
    except (OSError, tomllib.TOMLDecodeError) as e:
        raise ErroEntrada(f"arquivo de regras inválido: {e}") from None
    validos = {f.name for f in fields(Regras)}
    desconhecidas = set(cfg) - validos
    if desconhecidas:
        raise ErroEntrada("opção desconhecida nas regras: " + ", ".join(sorted(desconhecidas)))
    r = Regras(**cfg)
    if r.janela_historico < 1 or r.amostra < 0 or r.max_mb_por_arquivo < 1:
        raise ErroEntrada("regras com número fora do intervalo (janela_historico>=1, amostra>=0)")
    if not 0 < r.queda_tamanho_pct <= 100:
        raise ErroEntrada("queda_tamanho_pct precisa estar entre 0 e 100")
    return r
