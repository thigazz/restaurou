import os
import tarfile
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from restaurou.arquivo import Arquivo, ErroArquivo
from restaurou.checagens import ALERTA, FALHA, OK, Backup, checar_tamanho, verificar
from restaurou.cli import main
from restaurou.exemplo import AGORA_EXEMPLO, gerar
from restaurou.regras import ErroEntrada, Regras, carregar

RAIZ = Path(__file__).resolve().parents[1]
AGORA = AGORA_EXEMPLO


def nivel(res, checagem):
    return [a.nivel for a in res.achados if a.checagem == checagem]


def test_cenario_saudavel(tmp_path):
    origem, backups = gerar(tmp_path, "saudavel")
    r = Regras(padrao="*.zip", exigir_diario=True, obrigatorios=["clientes.db"], semente=1)
    res = verificar(backups, r, AGORA, origem)
    assert res.pior == OK
    assert nivel(res, "restauro") == [OK]


def test_cenario_problemas(tmp_path):
    origem, backups = gerar(tmp_path, "problemas")
    r = Regras(exigir_diario=True, obrigatorios=["clientes.db"])
    res = verificar(backups, r, AGORA, origem)
    assert res.pior == FALHA
    assert nivel(res, "idade") == [FALHA]
    assert nivel(res, "tamanho") == [ALERTA]
    assert nivel(res, "lacunas") == [ALERTA]
    assert FALHA in nivel(res, "obrigatorios")


def test_pasta_vazia(tmp_path):
    res = verificar(tmp_path, Regras(), AGORA)
    assert res.pior == FALHA and nivel(res, "existencia") == [FALHA]


def test_pasta_inexistente():
    with pytest.raises(ErroEntrada):
        verificar(Path("/nao/existe"), Regras(), AGORA)


def test_zip_truncado_e_falha(tmp_path):
    _, backups = gerar(tmp_path, "saudavel")
    ultimo = sorted(backups.glob("*.zip"))[-1]
    dados = ultimo.read_bytes()
    ultimo.write_bytes(dados[: len(dados) // 2])
    os.utime(ultimo, (AGORA.timestamp() - 3600, AGORA.timestamp() - 3600))
    res = verificar(backups, Regras(), AGORA)
    assert nivel(res, "integridade") == [FALHA]


def test_zip_com_byte_corrompido_falha_no_crc(tmp_path):
    destino = tmp_path / "b"
    destino.mkdir()
    z = destino / "a.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_STORED) as f:
        f.writestr("x.txt", b"A" * 1000)
    bruto = bytearray(z.read_bytes())
    bruto[50] ^= 0xFF  # dentro do conteúdo armazenado
    z.write_bytes(bytes(bruto))
    os.utime(z, (AGORA.timestamp(), AGORA.timestamp()))
    res = verificar(destino, Regras(), AGORA)
    assert nivel(res, "integridade") == [FALHA]


def test_zip_vazio_e_falha(tmp_path):
    z = tmp_path / "a.zip"
    zipfile.ZipFile(z, "w").close()
    os.utime(z, (AGORA.timestamp(), AGORA.timestamp()))
    assert nivel(verificar(tmp_path, Regras(), AGORA), "integridade") == [FALHA]


def test_arquivo_de_zero_bytes(tmp_path):
    z = tmp_path / "a.zip"
    z.write_bytes(b"")
    os.utime(z, (AGORA.timestamp(), AGORA.timestamp()))
    res = verificar(tmp_path, Regras(), AGORA)
    assert nivel(res, "tamanho") == [FALHA] and nivel(res, "integridade") == [FALHA]


def test_tar_gz_ok(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.txt").write_text("oi")
    bk = tmp_path / "bk"
    bk.mkdir()
    with tarfile.open(bk / "b.tar.gz", "w:gz") as t:
        t.add(tmp_path / "src" / "a.txt", arcname="a.txt")
    os.utime(bk / "b.tar.gz", (AGORA.timestamp(), AGORA.timestamp()))
    res = verificar(bk, Regras(obrigatorios=["a.txt"]), AGORA)
    assert res.pior == OK


def test_tar_gz_truncado(tmp_path):
    bk = tmp_path / "bk"
    bk.mkdir()
    (tmp_path / "a.bin").write_bytes(os.urandom(200_000))
    with tarfile.open(bk / "b.tar.gz", "w:gz") as t:
        t.add(tmp_path / "a.bin", arcname="a.bin")
    p = bk / "b.tar.gz"
    p.write_bytes(p.read_bytes()[:50_000])
    os.utime(p, (AGORA.timestamp(), AGORA.timestamp()))
    assert nivel(verificar(bk, Regras(), AGORA), "integridade") == [FALHA]


def test_conteudo_diferente_da_origem_e_falha(tmp_path):
    origem, backups = gerar(tmp_path, "saudavel")
    (origem / "vendas.csv").write_bytes(b"outra coisa")
    antigo = (AGORA - timedelta(days=20)).timestamp()
    os.utime(origem / "vendas.csv", (antigo, antigo))
    res = verificar(backups, Regras(amostra=10), AGORA, origem)
    assert FALHA in nivel(res, "restauro")


def test_origem_alterada_depois_do_backup_nao_e_falha(tmp_path):
    origem, backups = gerar(tmp_path, "saudavel")
    (origem / "vendas.csv").write_bytes(b"editado hoje")
    os.utime(origem / "vendas.csv", (AGORA.timestamp(), AGORA.timestamp()))
    res = verificar(backups, Regras(amostra=10), AGORA, origem)
    assert FALHA not in nivel(res, "restauro")


def test_nome_malicioso_dentro_do_backup_nao_sai_da_origem(tmp_path):
    origem = tmp_path / "origem"
    origem.mkdir()
    (tmp_path / "segredo.txt").write_text("fora da origem")
    bk = tmp_path / "bk"
    bk.mkdir()
    z = bk / "a.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("../segredo.txt", b"fora da origem")
        f.writestr("/etc/passwd", b"x")
    os.utime(z, (AGORA.timestamp(), AGORA.timestamp()))
    res = verificar(bk, Regras(amostra=10), AGORA, origem)
    restauro = [a for a in res.achados if a.checagem == "restauro"]
    assert restauro and "0 de 2" in restauro[0].mensagem and restauro[0].nivel == ALERTA
    assert not any(a.nivel == FALHA for a in restauro)


def test_limite_de_leitura_nao_le_arquivo_gigante(tmp_path):
    z = tmp_path / "a.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as f:
        f.writestr("zeros.bin", b"\0" * (3 * 1024 * 1024))  # comprime a quase nada
    os.utime(z, (AGORA.timestamp(), AGORA.timestamp()))
    res = verificar(tmp_path, Regras(max_mb_por_arquivo=1), AGORA)
    assert ALERTA in nivel(res, "integridade")


def test_queda_de_tamanho_precisa_de_historico():
    base = AGORA - timedelta(days=5)
    poucos = [Backup(Path("a"), 100, base), Backup(Path("b"), 10, base + timedelta(days=1))]
    assert checar_tamanho(poucos, Regras())[0].nivel == OK


def test_regras_exemplo_validas():
    r = carregar(RAIZ / "regras.exemplo.toml")
    assert r.obrigatorios == ["clientes.db", "vendas.csv"] and r.exigir_diario


def test_regras_opcao_desconhecida(tmp_path):
    p = tmp_path / "r.toml"
    p.write_text("idade_maxima = 3\n")
    with pytest.raises(ErroEntrada, match="desconhecida"):
        carregar(p)


def test_formato_desconhecido_so_prova_leitura(tmp_path):
    p = tmp_path / "dump.sql"
    p.write_text("select 1;")
    os.utime(p, (AGORA.timestamp(), AGORA.timestamp()))
    with Arquivo(p) as a:
        assert a.tipo == "cru" and a.hash("dump.sql", 10**6)[0]
    with pytest.raises(ErroArquivo):
        Arquivo(tmp_path / "nao_existe.zip")


def test_cli_codigos_de_saida(tmp_path, capsys):
    origem, ok = gerar(tmp_path / "a", "saudavel")
    _, ruim = gerar(tmp_path / "b", "problemas")
    comum = ["--agora", "2026-12-04T08:00", "--saida", str(tmp_path / "s")]
    assert main([str(ok), "--origem", str(origem), *comum]) == 0
    assert main([str(ruim), *comum]) == 2
    assert main([str(tmp_path / "nao_existe"), *comum]) == 3
    assert main([str(ok), "--agora", "ontem", "--saida", str(tmp_path / "s")]) == 3
    assert (tmp_path / "s" / "relatorio.html").exists()


def test_html_escapa_nomes_do_backup(tmp_path):
    bk = tmp_path / "bk"
    bk.mkdir()
    z = bk / "a.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("x.txt", b"1")
    os.utime(z, (AGORA.timestamp(), AGORA.timestamp()))
    main([str(bk), "--regras", _toml(tmp_path, 'obrigatorios = ["<script>*"]'),
          "--agora", "2026-12-04T08:00", "--saida", str(tmp_path / "s")])
    html = (tmp_path / "s" / "relatorio.html").read_text(encoding="utf-8")
    assert "<script>" not in html and "&lt;script&gt;" in html


def _toml(tmp_path, texto):
    p = tmp_path / "r.toml"
    p.write_text(texto + "\n")
    return str(p)


def _html(res, tmp_path, pasta=None):
    from restaurou.relatorio import salvar_html
    salvar_html(res, tmp_path / "r.html", AGORA, pasta)
    return (tmp_path / "r.html").read_text(encoding="utf-8")


def test_html_plural_e_um_backup(tmp_path):
    from restaurou.checagens import Achado, Resultado
    um = Backup(Path("a.zip"), 1234, AGORA)
    pagina = _html(Resultado([Achado(OK, "idade", "ok")], [um]), tmp_path)
    assert "1 backup encontrado na pasta" in pagina and "1 checagem ok" in pagina
    assert "1 backups" not in pagina and "1 checagens" not in pagina


def test_html_sem_backups_nao_desenha_grafico(tmp_path):
    from restaurou.checagens import Achado, Resultado
    pagina = _html(Resultado([Achado(FALHA, "existencia", "nenhum")], []), tmp_path)
    assert "barras" not in pagina.split("</style>")[1]
    assert "0 backups encontrados" in pagina


def test_html_escapa_pasta_e_nome_de_backup(tmp_path):
    from restaurou.checagens import Achado, Resultado
    mau = Backup(Path('x"><img src=x>.zip'), 10, AGORA)
    pagina = _html(Resultado([Achado(OK, "idade", "ok")], [mau]), tmp_path, Path("<b>pasta</b>"))
    corpo = pagina.split("</style>")[1]
    assert "<img" not in corpo and "<b>pasta" not in corpo and "&lt;b&gt;pasta" in corpo


def test_tamanho_legivel():
    from restaurou.relatorio import tamanho_legivel
    assert tamanho_legivel(0) == "0 B" and tamanho_legivel(117_500) == "114,7 KB"
    assert tamanho_legivel(5 * 1024**4) == "5,0 TB"
