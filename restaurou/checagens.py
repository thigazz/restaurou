"""As checagens. Cada uma devolve uma lista de Achado; o pior nível manda no código de saída."""
from __future__ import annotations

import fnmatch
import os
import random
import statistics
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

from .arquivo import Arquivo, ErroArquivo, sha256_arquivo
from .regras import ErroEntrada, Regras

OK, ALERTA, FALHA = "ok", "alerta", "falha"
ORDEM = {OK: 0, ALERTA: 1, FALHA: 2}


@dataclass(frozen=True)
class Backup:
    caminho: Path
    tamanho: int
    quando: datetime  # data de modificação do arquivo (cópia ou sincronização pode alterá-la)


@dataclass(frozen=True)
class Achado:
    nivel: str
    checagem: str
    mensagem: str


@dataclass
class Resultado:
    achados: list[Achado]
    backups: list[Backup]

    @property
    def pior(self) -> str:
        return max((a.nivel for a in self.achados), key=ORDEM.get, default=OK)


def coletar(pasta: Path, padrao: str) -> list[Backup]:
    if not Path(pasta).is_dir():
        raise ErroEntrada(f"pasta de backups não encontrada: {pasta}")
    achados = []
    for p in sorted(Path(pasta).glob(padrao)):
        if p.is_file():
            st = p.stat()
            achados.append(Backup(p, st.st_size, datetime.fromtimestamp(st.st_mtime)))
    return sorted(achados, key=lambda b: b.quando)


def _legivel(horas: float) -> str:
    return f"{horas:.0f} h" if horas < 48 else f"{horas / 24:.1f} dias"


def checar_idade(ultimo: Backup, agora: datetime, r: Regras) -> list[Achado]:
    horas = (agora - ultimo.quando).total_seconds() / 3600
    if horas < 0:
        return [Achado(ALERTA, "idade", f"{ultimo.caminho.name} está com data no futuro: relógio ou cópia estranha")]
    if horas > r.max_idade_horas:
        return [Achado(FALHA, "idade", f"último backup tem {_legivel(horas)} (limite {r.max_idade_horas:g} h): {ultimo.caminho.name}")]
    return [Achado(OK, "idade", f"último backup tem {_legivel(horas)}: {ultimo.caminho.name}")]


def checar_tamanho(backups: list[Backup], r: Regras) -> list[Achado]:
    ultimo = backups[-1]
    if ultimo.tamanho == 0:
        return [Achado(FALHA, "tamanho", f"{ultimo.caminho.name} está vazio (0 bytes)")]
    anteriores = [b.tamanho for b in backups[-1 - r.janela_historico:-1] if b.tamanho > 0]
    if len(anteriores) < 3:
        return [Achado(OK, "tamanho", "histórico curto demais para comparar tamanho (precisa de 3 backups anteriores)")]
    mediana = statistics.median(anteriores)
    queda = (1 - ultimo.tamanho / mediana) * 100
    if queda >= r.queda_tamanho_pct:
        return [Achado(ALERTA, "tamanho",
                       f"último backup é {queda:.0f}% menor que a mediana recente "
                       f"({ultimo.tamanho / 1e6:.2f} MB contra {mediana / 1e6:.2f} MB): pode estar incompleto")]
    return [Achado(OK, "tamanho", f"tamanho normal ({ultimo.tamanho / 1e6:.2f} MB, mediana {mediana / 1e6:.2f} MB)")]


def checar_lacunas(backups: list[Backup], agora: datetime, r: Regras) -> list[Achado]:
    if not r.exigir_diario:
        return []
    ontem = agora.date() - timedelta(days=1)
    inicio = max(agora.date() - timedelta(days=r.janela_lacunas_dias), backups[0].quando.date())
    com_backup = {b.quando.date() for b in backups}
    faltando: list[date] = []
    d = inicio
    while d <= ontem:
        if d not in com_backup:
            faltando.append(d)
        d += timedelta(days=1)
    if faltando:
        dias = ", ".join(f"{d:%d/%m}" for d in faltando)
        return [Achado(ALERTA, "lacunas", f"{len(faltando)} dia(s) sem backup: {dias}")]
    return [Achado(OK, "lacunas", "nenhum dia sem backup na janela")]


def _caminho_na_origem(origem: Path, nome: str) -> Path | None:
    """Nome vindo de dentro do backup é dado não confiável: nada de '..', caminho absoluto ou symlink."""
    limpo = nome.replace("\\", "/")
    if os.path.isabs(limpo) or ".." in Path(limpo).parts:
        return None
    destino = origem / limpo
    if destino.is_symlink() or not destino.is_file():
        return None
    try:
        destino.resolve().relative_to(origem.resolve())
    except ValueError:
        return None
    return destino


def checar_conteudo(ultimo: Backup, r: Regras, origem: Path | None) -> list[Achado]:
    """Lê o backup inteiro (confere CRC/integridade), confere obrigatórios e compara uma amostra com a origem."""
    limite = r.max_mb_por_arquivo * 1024 * 1024
    achados: list[Achado] = []
    try:
        with Arquivo(ultimo.caminho) as arq:
            nomes = arq.nomes
            if not nomes:
                return [Achado(FALHA, "integridade", "backup abre, mas não tem nenhum arquivo dentro")]
            hashes: dict[str, str] = {}
            grandes: list[str] = []
            for nome in nomes:
                h, _ = arq.hash(nome, limite)
                if h is None:
                    grandes.append(nome)
                else:
                    hashes[nome] = h
    except ErroArquivo as e:
        return [Achado(FALHA, "integridade", f"backup corrompido ou truncado: {e}")]

    achados.append(Achado(OK, "integridade", f"{len(nomes)} arquivo(s) lidos por inteiro, sem erro"))
    if grandes:
        achados.append(Achado(ALERTA, "integridade",
                              f"{len(grandes)} arquivo(s) acima de {r.max_mb_por_arquivo} MB não foram lidos por inteiro: {grandes[0]}"))

    for padrao in r.obrigatorios:
        if not any(fnmatch.fnmatch(n, padrao) for n in nomes):
            achados.append(Achado(FALHA, "obrigatorios", f"nada que combine com '{padrao}' dentro do backup"))
    if r.obrigatorios and not any(a.checagem == "obrigatorios" for a in achados):
        achados.append(Achado(OK, "obrigatorios", f"os {len(r.obrigatorios)} padrão(ões) obrigatório(s) estão no backup"))

    if origem is not None and r.amostra > 0 and hashes:
        rng = random.Random(r.semente)
        sorteados = rng.sample(sorted(hashes), min(r.amostra, len(hashes)))
        iguais = diferentes = mudou = sem_par = 0
        for nome in sorteados:
            alvo = _caminho_na_origem(origem, nome)
            if alvo is None:
                sem_par += 1
            elif sha256_arquivo(alvo) == hashes[nome]:
                iguais += 1
            elif datetime.fromtimestamp(alvo.stat().st_mtime) > ultimo.quando:
                mudou += 1  # mudou depois do backup: esperado
            else:
                diferentes += 1
                achados.append(Achado(FALHA, "restauro",
                                      f"{nome}: conteúdo no backup é diferente da origem, e a origem não mudou depois do backup"))
        if not diferentes:
            extra = f"; {mudou} mudou(aram) depois do backup" if mudou else ""
            extra += f"; {sem_par} sem par na origem" if sem_par else ""
            achados.append(Achado(OK if iguais else ALERTA, "restauro",
                                  f"{iguais} de {len(sorteados)} arquivos da amostra idênticos à origem{extra}"))
    return achados


def verificar(pasta: Path, r: Regras, agora: datetime, origem: Path | None = None) -> Resultado:
    backups = coletar(pasta, r.padrao)
    if not backups:
        return Resultado([Achado(FALHA, "existencia", f"nenhum backup encontrado em {pasta} (padrão '{r.padrao}')")], [])
    ultimo = backups[-1]
    achados = checar_idade(ultimo, agora, r) + checar_tamanho(backups, r) + checar_lacunas(backups, agora, r)
    achados += checar_conteudo(ultimo, r, origem)
    return Resultado(achados, backups)
