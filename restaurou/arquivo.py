"""Abre zip, tar(.gz/.bz2/.xz) e gz sem extrair nada em disco.

Ler o conteúdo em memória, em blocos, evita o problema clássico de extração
(nome de arquivo com '../' escrevendo fora da pasta) e deixa o limite de leitura simples.
"""
from __future__ import annotations

import gzip
import hashlib
import tarfile
import zipfile
import zlib
from pathlib import Path

BLOCO = 1024 * 1024


class ErroArquivo(Exception):
    """O arquivo de backup não pôde ser lido (corrompido, truncado ou de formato estranho)."""


class Arquivo:
    def __init__(self, caminho: Path):
        self.caminho = Path(caminho)
        nome = self.caminho.name.lower()
        self._zip = self._tar = None
        try:
            if nome.endswith(".zip"):
                self.tipo = "zip"
                self._zip = zipfile.ZipFile(self.caminho)
                self._nomes = [i.filename for i in self._zip.infolist() if not i.is_dir()]
            elif nome.endswith((".tar", ".tar.gz", ".tgz", ".tar.bz2", ".tar.xz")):
                self.tipo = "tar"
                self._tar = tarfile.open(self.caminho, "r:*")
                self._membros = {m.name: m for m in self._tar.getmembers() if m.isfile()}
                self._nomes = list(self._membros)
            elif nome.endswith(".gz"):
                self.tipo = "gz"
                self._nomes = [self.caminho.name[:-3]]
            else:
                self.tipo = "cru"  # só dá para provar que o arquivo é legível
                self._nomes = [self.caminho.name]
        except (zipfile.BadZipFile, tarfile.TarError, EOFError, zlib.error, OSError) as e:
            self.fechar()
            raise ErroArquivo(f"não abre como {self.caminho.suffix or 'arquivo'}: {e}") from None

    def fechar(self) -> None:
        for h in (self._zip, self._tar):
            if h is not None:
                h.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.fechar()

    @property
    def nomes(self) -> list[str]:
        return self._nomes

    def _abrir(self, nome: str):
        if self.tipo == "zip":
            return self._zip.open(nome)
        if self.tipo == "tar":
            return self._tar.extractfile(self._membros[nome])
        if self.tipo == "gz":
            return gzip.open(self.caminho, "rb")
        return open(self.caminho, "rb")

    def hash(self, nome: str, limite: int) -> tuple[str | None, int]:
        """sha256 do membro. Devolve (None, lido) se passou do limite (não verificado por inteiro).

        Ler até o fim também confere o CRC do zip e a integridade do gz/tar.
        """
        h, lido = hashlib.sha256(), 0
        try:
            with self._abrir(nome) as f:
                while bloco := f.read(BLOCO):
                    lido += len(bloco)
                    if lido > limite:
                        return None, lido
                    h.update(bloco)
        except (zipfile.BadZipFile, tarfile.TarError, EOFError, zlib.error, OSError) as e:
            raise ErroArquivo(f"{nome}: {e}") from None
        return h.hexdigest(), lido


def sha256_arquivo(caminho: Path) -> str:
    h = hashlib.sha256()
    with open(caminho, "rb") as f:
        while bloco := f.read(BLOCO):
            h.update(bloco)
    return h.hexdigest()
