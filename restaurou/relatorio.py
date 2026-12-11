"""Saída em texto e HTML. Todo texto que vem de dentro do backup é escapado no HTML."""
from __future__ import annotations

import html
from datetime import datetime
from pathlib import Path

from .checagens import ALERTA, FALHA, OK, Resultado

ROTULO = {OK: "ok    ", ALERTA: "ALERTA", FALHA: "FALHA "}
VEREDITO = {OK: "Backup confiável nesta verificação", ALERTA: "Backup com pontos de atenção",
            FALHA: "Backup NÃO é confiável: não conte com ele até corrigir"}
SUBTITULO = {OK: "Tudo o que foi checado passou.",
             ALERTA: "Nada está quebrado, mas vale olhar os alertas.",
             FALHA: "Corrija as falhas antes de depender deste backup."}
GLIFO = {OK: "✓", ALERTA: "!", FALHA: "✕"}
NOME_NIVEL = {OK: "ok", ALERTA: "alerta", FALHA: "falha"}
BARRAS_MAX = 14


def plural(n: int, singular: str, varios: str) -> str:
    return f"{n} {singular if n == 1 else varios}"


def tamanho_legivel(b: int) -> str:
    valor = float(b)
    for unidade in ("B", "KB", "MB", "GB", "TB"):
        if valor < 1024 or unidade == "TB":
            texto = f"{valor:.0f}" if unidade == "B" else f"{valor:.1f}".replace(".", ",")
            return f"{texto} {unidade}"
        valor /= 1024
    return f"{b} B"


def texto(r: Resultado) -> str:
    linhas = [f"{ROTULO[a.nivel]} {a.checagem:<12} {a.mensagem}" for a in r.achados]
    linhas.append("")
    linhas.append(VEREDITO[r.pior])
    return "\n".join(linhas)


def _contagem(r: Resultado) -> str:
    n = {nivel: sum(1 for a in r.achados if a.nivel == nivel) for nivel in (FALHA, ALERTA, OK)}
    partes = []
    if n[FALHA]:
        partes.append(plural(n[FALHA], "falha", "falhas"))
    if n[ALERTA]:
        partes.append(plural(n[ALERTA], "alerta", "alertas"))
    partes.append(plural(n[OK], "checagem ok", "checagens ok"))
    return " · ".join(partes)


def _grafico(r: Resultado) -> str:
    """Barras do tamanho dos últimos backups. A última recebe a cor do veredito de tamanho."""
    recentes = r.backups[-BARRAS_MAX:]
    if not recentes:
        return ""
    maior = max(b.tamanho for b in recentes) or 1
    nivel_ultimo = next((a.nivel for a in r.achados if a.checagem == "tamanho"), r.pior)
    colunas = []
    for i, b in enumerate(recentes):
        ultimo = i == len(recentes) - 1
        altura = max(b.tamanho / maior * 100, 3)
        dica = html.escape(f"{b.caminho.name}: {tamanho_legivel(b.tamanho)} em {b.quando:%d/%m/%Y %H:%M}")
        classe = f"barra n-{NOME_NIVEL[nivel_ultimo]}" if ultimo else "barra"
        colunas.append(
            f'<div class="col" title="{dica}"><div class="{classe}" style="height:{altura:.1f}%"></div>'
            f'<span class="dia">{b.quando:%d}</span></div>')
    de, ate = recentes[0].quando, recentes[-1].quando
    periodo = f"em {ate:%d/%m}" if len(recentes) == 1 else f"de {de:%d/%m} a {ate:%d/%m}"
    qtd = plural(len(recentes), "backup", "backups")
    resumo = html.escape(f"Tamanho de {qtd}, {periodo}. O mais recente tem {tamanho_legivel(recentes[-1].tamanho)}.")
    return (f'<section class="cartao" aria-labelledby="t-grafico"><h2 id="t-grafico">Tamanho dos últimos backups</h2>'
            f'<div class="barras" role="img" aria-label="{resumo}">{"".join(colunas)}</div>'
            f'<p class="legenda">{qtd}, {periodo}. '
            f'O mais recente: {html.escape(tamanho_legivel(recentes[-1].tamanho))}.</p></section>')


CSS = """
:root{color-scheme:light dark;--bg:#f5f5f7;--cartao:#fff;--texto:#1d1d1f;--suave:#6e6e73;--linha:#d2d2d7;
--ok:#1a7f37;--ok-bg:#dafbe1;--alerta:#7d4e00;--alerta-bg:#fff2c2;--falha:#a40e26;--falha-bg:#ffe3e0;
--ok-f:#34c759;--alerta-f:#ff9f0a;--falha-f:#ff3b30;--barra:#c7c7cc;--saida:cubic-bezier(.23,1,.32,1)}
@media (prefers-color-scheme:dark){:root{--bg:#000;--cartao:#1c1c1e;--texto:#f5f5f7;--suave:#a1a1a6;--linha:#38383a;
--ok:#56d364;--ok-bg:#12301b;--alerta:#e3b341;--alerta-bg:#33290b;--falha:#ff7b72;--falha-bg:#3d1618;--ok-f:#30d158;--alerta-f:#ffb340;--falha-f:#ff6961;--barra:#48484a}}
@media (prefers-contrast:more){:root{--linha:currentColor}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--texto);font:100%/1.5 system-ui,-apple-system,"Segoe UI",sans-serif;
-webkit-font-smoothing:antialiased}
main{max-width:46rem;margin:0 auto;padding:clamp(1rem,4vw,2.5rem) clamp(1rem,4vw,1.5rem) 3rem}
.topo{display:flex;flex-wrap:wrap;justify-content:space-between;gap:.25rem 1rem;color:var(--suave);font-size:.875rem;margin-bottom:1rem}
.topo b{color:var(--texto);font-weight:600;letter-spacing:.01em}
.pasta{overflow-wrap:anywhere}
.cartao{background:var(--cartao);border:1px solid var(--linha);border-radius:1.25rem;padding:1.25rem 1.5rem;margin-bottom:1rem}
.veredito{display:flex;flex-wrap:wrap;gap:1rem;align-items:flex-start}
.veredito>div:last-child{flex:1 1 12rem;min-width:0;overflow-wrap:anywhere}
.selo{flex:none;width:3rem;height:3rem;border-radius:50%;display:grid;place-items:center;font-size:1.5rem;font-weight:700}
.veredito h1{margin:0;font-size:clamp(1.5rem,5vw,2.125rem);line-height:1.1;letter-spacing:-.022em;font-weight:700;overflow-wrap:anywhere}
.veredito p{margin:.5rem 0 0;color:var(--suave)}
.n-ok{background:var(--ok-bg);color:var(--ok)}.n-alerta{background:var(--alerta-bg);color:var(--alerta)}.n-falha{background:var(--falha-bg);color:var(--falha)}
h2{margin:0 0 .75rem;font-size:.8125rem;font-weight:600;letter-spacing:.04em;text-transform:uppercase;color:var(--suave)}
.barras{display:flex;align-items:flex-end;gap:.25rem;height:7.5rem;padding-inline:.5rem;container-type:inline-size}
.col{flex:1 1 0;min-width:0;height:100%;display:flex;flex-direction:column;justify-content:flex-end;align-items:center;gap:.25rem}
.barra{width:100%;border-radius:.375rem .375rem .125rem .125rem;background:var(--barra);min-height:.1875rem}
.barra.n-ok{background:var(--ok-f)}.barra.n-alerta{background:var(--alerta-f)}.barra.n-falha{background:var(--falha-f)}
.dia{font-size:.6875rem;color:var(--suave);font-variant-numeric:tabular-nums;line-height:1}
@container (max-width:26rem){.col:nth-child(even):not(:last-child) .dia{display:none}}
.legenda{margin:.75rem 0 0;color:var(--suave);font-size:.875rem}
ul{list-style:none;margin:0;padding:0}
.item{display:flex;flex-wrap:wrap;gap:.5rem .75rem;align-items:flex-start;padding:.75rem 0;border-top:1px solid var(--linha)}
.item:first-child{border-top:0;padding-top:0}.item:last-child{padding-bottom:0}
.pilula{flex:none;min-width:4.75rem;text-align:center;border-radius:62.5rem;padding:.125rem .625rem;font-size:.75rem;font-weight:700;
letter-spacing:.03em;text-transform:uppercase;white-space:nowrap}
.texto{min-width:0;flex:1 1 10rem}
.check{display:block;overflow-wrap:anywhere;font-size:.8125rem;color:var(--suave);font-variant-numeric:tabular-nums}
.msg{overflow-wrap:anywhere}
.rodape{color:var(--suave);font-size:.8125rem;text-align:center;margin-top:1.5rem}
@keyframes sobe{from{opacity:0;transform:translateY(.5rem)}to{opacity:1;transform:none}}
.entra{animation:sobe 280ms var(--saida) both;animation-delay:calc(var(--i,0) * 45ms)}
@media (prefers-reduced-motion:reduce){.entra{animation:none}}
@media print{body{background:#fff}.entra{animation:none}.cartao{break-inside:avoid}}
"""


def _item(a, i: int) -> str:
    return (f'<li class="item entra" style="--i:{min(i + 3, 9)}"><span class="pilula n-{NOME_NIVEL[a.nivel]}">'
            f'<span aria-hidden="true">{GLIFO[a.nivel]}</span> {NOME_NIVEL[a.nivel]}</span>'
            f'<div class="texto"><span class="check">{html.escape(a.checagem)}</span>'
            f'<span class="msg">{html.escape(a.mensagem)}</span></div></li>')


def salvar_html(r: Resultado, caminho: Path, agora: datetime, pasta: Path | None = None) -> None:
    itens = "".join(_item(a, i) for i, a in enumerate(r.achados))
    onde = f'<span class="pasta">{html.escape(str(pasta))}</span>' if pasta else "<span></span>"
    pagina = f"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Restaurou? {html.escape(NOME_NIVEL[r.pior])}</title><style>{CSS}</style></head><body><main>
<div class="topo"><span><b>Restaurou?</b> · {agora:%d/%m/%Y %H:%M}</span>{onde}</div>
<section class="cartao veredito entra" style="--i:0"><div class="selo n-{NOME_NIVEL[r.pior]}" aria-hidden="true">{GLIFO[r.pior]}</div>
<div><h1>{html.escape(VEREDITO[r.pior])}</h1><p>{html.escape(SUBTITULO[r.pior])} {html.escape(_contagem(r))}.</p></div></section>
<div class="entra" style="--i:1">{_grafico(r)}</div>
<section class="cartao entra" style="--i:2" aria-labelledby="t-achados"><h2 id="t-achados">O que foi checado</h2><ul>{itens}</ul></section>
<p class="rodape">{plural(len(r.backups), "backup encontrado", "backups encontrados")} na pasta</p>
</main></body></html>"""
    Path(caminho).write_text(pagina, encoding="utf-8")
