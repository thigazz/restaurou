# Restaurou?

Prova que o backup existe, é recente e de fato restaura. Você aponta a pasta onde os backups ficam e ele diz se dá para confiar neles, com um relatório de uma tela. Roda no seu computador e não depende de nenhum serviço.

## O problema

Backup que nunca foi testado é só esperança. O cenário clássico em empresa pequena: o agendador parou há semanas, ou o job continua rodando mas gera um zip quase vazio, ou o arquivo está corrompido, e ninguém descobre até o dia em que precisa restaurar. Ferramentas de backup avisam "concluído", mas quase nenhuma confere depois se o resultado é legível e completo. Existem soluções corporativas de verificação de backup. Este projeto é para quem tem uma pasta com zips e nenhum orçamento para isso.

## O que faz

- Confere a **idade** do backup mais recente
- Detecta **queda de tamanho** em relação à mediana dos backups recentes (backup incompleto costuma ser muito menor)
- Aponta **dias sem backup** na janela escolhida
- Lê o backup **inteiro** (zip, tar, tar.gz, gz), o que confere CRC e acusa arquivo truncado ou corrompido
- Exige que certos arquivos estejam dentro (`clientes.db`, por exemplo)
- Sorteia uma **amostra** de arquivos e compara o hash com a pasta original, separando "o backup está errado" de "o arquivo mudou depois do backup"
- Gera `relatorio.html` (tema claro/escuro, sem dependências nem JavaScript) e devolve código de saída que serve em agendador (cron, Agendador de Tarefas)

## Como fica o relatório

O terminal mostra o resumo e o `relatorio.html` mostra o veredito em destaque, o tamanho dos últimos backups (a queda aparece na hora) e o que cada checagem encontrou. Segue o tema claro ou escuro do sistema e funciona no celular.

| Backup com problemas | Backup saudável |
| --- | --- |
| ![Relatório de um backup com falhas](docs/img/relatorio-problemas.png) | ![Relatório de um backup saudável](docs/img/relatorio-saudavel.png) |

## Como rodar

Python 3.11 ou mais novo. Não há dependências para usar.

```bash
git clone https://github.com/thigazz/restaurou.git
cd restaurou
python exemplos/gerar_exemplos.py        # cria backups FICTÍCIOS em exemplos/gerado/
python -m restaurou exemplos/gerado/saudavel/backups \
    --origem exemplos/gerado/saudavel/origem --regras regras.exemplo.toml \
    --agora 2026-12-04T08:00 --semente 1
```

Saída do cenário `saudavel`:

```
ok     idade        último backup tem 6 h: empresa_2026-12-04.zip
ok     tamanho      tamanho normal (0.32 MB, mediana 0.32 MB)
ok     lacunas      nenhum dia sem backup na janela
ok     integridade  3 arquivo(s) lidos por inteiro, sem erro
ok     obrigatorios os 2 padrão(ões) obrigatório(s) estão no backup
ok     restauro     3 de 3 arquivos da amostra idênticos à origem

Backup confiável nesta verificação
```

Saída do cenário `problemas` (backups pararam, faltam dias e o último veio sem o `clientes.db`):

```
FALHA  idade        último backup tem 3.2 dias (limite 26 h): empresa_2026-12-01.zip
ALERTA tamanho      último backup é 62% menor que a mediana recente (0.12 MB contra 0.32 MB): pode estar incompleto
ALERTA lacunas      4 dia(s) sem backup: 26/11, 27/11, 02/12, 03/12
ok     integridade  2 arquivo(s) lidos por inteiro, sem erro
FALHA  obrigatorios nada que combine com 'clientes.db' dentro do backup
ok     restauro     2 de 2 arquivos da amostra idênticos à origem

Backup NÃO é confiável: não conte com ele até corrigir
```

Com seus dados:

```bash
cp regras.exemplo.toml regras.toml        # ajuste padrão, limites e obrigatórios
python -m restaurou D:\Backups --origem D:\Empresa --regras regras.toml
```

`--agora` e `--semente` existem para o exemplo ser reproduzível. No uso normal, não precisa.

Códigos de saída: `0` tudo ok, `1` há alerta, `2` há falha, `3` erro de entrada (pasta inexistente, regras inválidas).

Testes: `pip install -r requirements.txt && pytest`

## Stack e por quê

Python só com biblioteca padrão (`zipfile`, `tarfile`, `gzip`, `hashlib`, `tomllib`, `statistics`, `argparse`). Quem usa não instala nada, e o servidor de backup costuma ser uma máquina que ninguém quer encher de dependência. O conteúdo do backup é lido em blocos e nunca extraído em disco: isso evita o problema clássico de nomes como `../` escrevendo fora da pasta e deixa fácil impor um limite de leitura contra arquivos que explodem ao descomprimir. `pytest` e GitHub Actions para os testes.

## Arquitetura

```
pasta de backups ─> coletar ─> checar_idade / tamanho / lacunas ─┐
                        └────> checar_conteudo (arquivo.py) ─────┤─> Resultado ─> texto / HTML / código de saída
pasta de origem (opcional) ─> comparação por amostra ───────────┘
regras.py (TOML) alimenta todas as checagens
```

Cada checagem é uma função pura que devolve `Achado(nivel, checagem, mensagem)`, com nível `ok`, `alerta` ou `falha`. O pior nível decide o código de saída. `arquivo.py` esconde as diferenças entre zip, tar e gz atrás de duas operações: listar nomes e calcular o hash lendo por inteiro.

## Como construir (resumo)

1. Listar os backups da pasta com data e tamanho, e a checagem de idade
2. Mediana de tamanho dos últimos N backups e alerta de queda
3. Dias sem backup na janela
4. Abstração de arquivo (zip, tar, gz) com leitura em blocos e hash, tratando corrupção como resultado e não como crash
5. Obrigatórios e amostra comparada com a origem, tratando nome vindo do backup como dado não confiável
6. Relatório em texto e HTML (escapando tudo), regras em TOML e código de saída
7. Gerador de backups fictícios, testes (inclusive zip truncado, CRC quebrado e nome malicioso) e GitHub Actions

## Limitações

- A data do backup vem da data de modificação do arquivo. Cópia ou sincronização pode alterá-la
- A amostra só compara arquivos que **estão** no backup. Arquivo que deveria estar e não está só é pego se você o listar em `obrigatorios`
- Backup criptografado ou em formato proprietário (Veeam, Acronis, imagem de disco) não é aberto. Fica só a checagem de idade e tamanho
- Provar que os arquivos são idênticos à origem não prova que o sistema sobe com eles (um banco de dados pode restaurar e estar inconsistente)
- Não faz restauração de verdade em outro ambiente
- Testado só com dados fictícios gerados pelo próprio projeto

## Ideias de evolução

- Listar o que existe na origem e não está no backup
- Alerta por e-mail ou Telegram quando o código de saída não for 0
- Histórico em SQLite e gráfico de tamanho ao longo do tempo
- Suporte a backups em pasta de rede e em nuvem (S3 compatível)
- Restauro de verdade para uma pasta temporária e execução de um comando de verificação (por exemplo, abrir o banco)

## Licença

MIT
