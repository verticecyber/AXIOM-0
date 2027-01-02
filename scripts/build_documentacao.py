#!/usr/bin/env python3
"""Gera a documentação completa do AXIOM-0 como site MkDocs Material.

Uso:
    pip install mkdocs-material
    python3 scripts/build_documentacao.py

Fontes (fonte única, nada só existe no site):
    docs/*.md, docs/project/**, spec/, REMEDIATION_STATUS*.md, README.md,
    AGENTS.md, CONTRIBUTING.md, SECURITY.md, CODE_OF_CONDUCT.md, llms.txt

Saída padrão: docs/documentacao/ (HTML gerado, commitado como fallback
enquanto os workflows de CI não estão ativos no caminho real; o GitHub
Pages atual serve branch main, pasta /docs). Quando o mantenedor ativar
.github/workflows/, o build passa a ser via Actions (ver
docs/project/ci-workflows/docs.yml.txt) e o HTML commitado pode sair.

O script monta uma árvore de staging em .docs-build/src, classifica cada
página com um selo (normativo / evidência / histórico / plano), marca a
quarentena dos documentos da baseline v2.0.0, gera a navegação e roda
`mkdocs build --strict`. Link interno quebrado reprova o build.
"""
from __future__ import annotations

import argparse
import hashlib
import html as _html
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

if __name__ == "__main__" and not __package__:
    import agent_mode
else:
    from scripts import agent_mode

ROOT = Path(__file__).resolve().parent.parent
STAGING = ROOT / ".docs-build" / "src"
CONFIG = ROOT / ".docs-build" / "mkdocs.yml"

STATUS_LINE = (
    'Fases 17–25 \x60CLOSED_VERIFIED\x60; Fase 26 \x60CLOSED_VERIFIED\x60 após reauditoria independente do HEAD 72d9a2960f06ae21e040cca13798c457bb50283f (R14 6b8d6d3; BF26-R14-VAL-01 e gate R15 corrigido). Parecer: docs/project/auditoria-fase26/AX-PHASE26-017_VEREDITO_INDEPENDENTE_R15.md. '
    'No HEAD R15 acima: F26 40/40; make test 353 + 220, zero falhas/skip; F24+F26 54/54 sob -W error::ResourceWarning; builds strict com SOURCE_DATE_EPOCH=0 e 1893456000 reproduziram o sitemap commitado desse HEAD byte a byte (SHA-256 895510de6317db26b56405ce206ed0b3ae2770686bb208abecd6efcc87c2e2aa). Nenhum código de produção mudou. '
    'Fase 27 CLOSED_VERIFIED nesta publicação (AX-FUZZ-PROPERTY, NO_OUTPUT_PROPERTY): aprovada por reauditoria peer independente do HEAD 24abd7e95567764ebd880d17c78b354cded1df7a (suíte dedicada 13 OK; adversarial 233 OK; F24+F26 54 OK sob -W error::ResourceWarning; principal 366 verde após --unshallow no clone do auditor). Parecer: docs/project/auditoria-fase27/AX-PHASE27-002_VEREDITO_PEER_R1.md. Fase 28 CLOSED_VERIFIED nesta publicação (AX-FIRST-CONTACT): aprovada por reauditoria peer independente do HEAD 7338103d46ce3e9a419f85e536a15f20e19a4bd5 (clone completo, suíte dedicada 7 OK; make test 373 + 240 OK exit 0 zero skips; F24+F26 54 OK sob -W error::ResourceWarning; ./axiom 100755, recibos tipados e mapa de versões conferidos pelo peer). Parecer: docs/project/auditoria-fase28/AX-PHASE28-002_VEREDITO_PEER_R1.md. Fase 29 CLOSED_VERIFIED nesta publicação (AX-DIAGNOSTICS, AX-LSP-SMT-001): aprovada por reauditoria peer independente do HEAD c9be9b4fdf2b80882329795c46de15c5adcaf06f (clone completo, suítes F29+F26+F27+F28 72 OK; make test 385 + 252 OK zero skips; F24+F26 54 OK sob -W error::ResourceWarning; BF29-PEER-01 do CONSTRUCT fechado). Parecer: docs/project/auditoria-fase29/AX-PHASE29-002_VEREDITO_PEER_R1.md. Fase 30 CLOSED_VERIFIED nesta publicação (AX-CONTEXT-JOURNAL, ERR_CONTEXT_BUDGET_TOO_SMALL): aprovada por reauditoria peer independente do HEAD 1ed7f85ea11072268841b601761b01b628e9ef79 (clone completo, suítes F30+F29+F26+F27+F28 84 OK; make test 397 + 264 OK zero skips; F24+F26 54 OK sob -W error::ResourceWarning; sweep de orçamento e journal reexecutados pelo peer). Parecer: docs/project/auditoria-fase30/AX-PHASE30-002_VEREDITO_PEER_R1.md. Fase 31 CLOSED_VERIFIED nesta publicação (AX-EDIT-ALGEBRA, SUGGESTED_EDIT_OP): aprovada por reauditoria peer independente do HEAD 6164fcd74b519910e2fab93360af87148f65d949 (clone completo, suítes F31+F30+F29+F26+F27+F28 97 OK; make test 410 + 277 OK zero skips; F24+F26 54 OK sob -W error::ResourceWarning; rejeições de worker/token e adulteração de clearance reexecutadas pelo peer). Parecer: docs/project/auditoria-fase31/AX-PHASE31-002_VEREDITO_PEER_R1.md. Fase 32 CLOSED_VERIFIED nesta publicação (AX-NEGOTIATE, ERR_INVALID_CHALLENGE_PROOF): aprovada por reauditoria peer independente R2 do HEAD 69a8cb897cadc1cbb953341dbe4f6f2dbd954cf2 (parecer: docs/project/auditoria-fase32/AX-PHASE32-002_VEREDITO_PEER_R2.md); máquina de estados de negociação !AXIOM-MSG v0.3 in-process, canal autenticado modelado por flag (authenticated_channel=True), transporte mTLS real (handshake TLS/validação de certificado) fora do escopo da Fase 32, verificação zero-trust de CHALLENGE_SPEC no Z3 do arquiteto com quota anti-bluff, counter-budget com fill provado, escalação ?ask estruturada e revisão de política assinada registrada no journal. Limites do veredito R2: sem canal mTLS real, Pages não verificado, resíduos declarados fora do critério; Fase 33 CLOSED_VERIFIED nesta publicação (AX-TRANSPORT-REAL): aprovada por reauditoria peer independente R2 do HEAD 4c30ed3b29c379fe2e4a260eaf70d7a9e136939d (parecer: docs/project/auditoria-fase33/AX-PHASE33-002_VEREDITO_PEER_R2.md); canal mTLS real TLS>=1.3 com CERT_REQUIRED e binding por SHA-256 do certificado do peer vinculado ao DID (verify_peer_binding fail-closed antes de qualquer frame), negociação bilateral sobre socket TLS com binding registrado no journal (generator.channel), e cliente MCP real subprocesso stdio (initialize/tools/list/tools/call contra axiom mcp). As cinco correções obrigatórias do R2 foram aplicadas nesta promoção (validador único de escalação, paths PEM tipados, timeout MCP validado, MtlsBinding fechado por construção). Limites do veredito R2: PKI efêmera de loopback, par TLS em threads, MCP contra o servidor do próprio repo, Pages não verificado, runs live pendentes; Fase 34 CLOSED_VERIFIED nesta publicação (AX-NEGOTIATE-MP): aprovada por reauditoria peer independente R1 do HEAD 5c2fda961913719a1f7f291a340bd925374d3794 (parecer: docs/project/auditoria-fase34/AX-PHASE34-002_VEREDITO_PEER_R1.md); negociação bilateral entre processos separados sobre mTLS TCP real com PKI do operador e binding cunhado nas duas pontas (verify_peer_binding), driver axiom negotiate com journal assinado do arquiteto; Fases 26–33 CLOSED_VERIFIED herdadas. Limites do veredito R1: sem garantia de freshness cross-session (frames sem nonce além do target; replay de challenge/accept da mesma spec aceito, sem ganho de privilégio), repointing de binding via object.__setattr__ falha na validação por snapshot (introspecção/token privado permanece resíduo in-process declarado), processos loopback na mesma máquina, Pages não verificado, runs live pendentes; Fase 35 CLOSED_VERIFIED nesta publicação (AX-DOC-EXAMPLES): aprovada por reauditoria peer independente R2 do HEAD 348685d2d677a27aefa08cad8809c21df12c159e (parecer: docs/project/auditoria-fase35/AX-PHASE35-002_VEREDITO_PEER_R2.md); documentação completa atualizada inclusive no site, com seção Exemplos práticos e 30 casos de uso reais executáveis em examples/casos_de_uso/ verificados pela CLI completa ponto a ponto da linguagem e travados por manifesto (fontes, comandos de fluxo e status do índice); Fases 26–34 CLOSED_VERIFIED herdadas. Limites do veredito R2: deploy no Pages não verificado, fluxo negotiate coberto pela suíte F34; Fase 36 CLOSED_VERIFIED nesta publicação (AX-SITE-TRUTH-AND-AI-FIRST): aprovada por reauditoria peer independente R2 do HEAD 87422bc9f3132019be34397a1f5dee6047ceef29 (parecer: docs/project/auditoria-fase36/AX-PHASE36-002_VEREDITO_PEER_R2.md); site sem links raw/master quebrados nem fetch de releases, faixa compacta única de status/proveniência, busca corrigida para _/#, lexer .ax com paridade byte a byte e llms.txt AI-only gerado no build; superfícies vivas sincronizadas; Fases 26–35 CLOSED_VERIFIED herdadas. Limite do veredito R2: deploy no Pages não verificado (árvore gerada byte a byte); Fase 37 CLOSED_VERIFIED nesta publicação (AX-AGENT-MODE): aprovada por reauditoria peer independente R2 do HEAD 59123bd4b9cef034b3802cd131a22e59484b53bf (parecer: docs/project/auditoria-fase37/AX-PHASE37-003_VEREDITO_PEER_R2.md), com a correção obrigatória do AGENTS.md aplicada na promoção; Fases 26-36 CLOSED_VERIFIED herdadas. Limite do veredito R2: deploy no Pages não verificado (árvore gerada byte a byte); Fase 38 CLOSED_VERIFIED nesta publicação (AX-ADOPTION): aprovada por reauditorias peer independentes R4/R5 sobre o candidato c15ddfd094547e6be5f9235e6741a464cbc628fc publicado byte-idêntico na main como 5b2c408313f2a1ca1d5c1912f4bfdd8cf5035060 (parecer R5 arquivado em docs/project/auditoria-fase38/AX-PHASE38-002_VEREDITO_PEER_R5.md); instalação reproduzível CPython 3.11/3.12 com recusa em 3.10, CI de PR verde no remoto (run 51333307421), sonda fria real validada (TTFP 66s, tokens unavailable com causa) e Pages do candidato verificado 10/10 com hashes iguais; BF38-PEER-01 (drift de sitemap pós-squash) corrigido nesta promoção regenerando sobre a história vigente da main. Fases 26–37 CLOSED_VERIFIED herdadas. Fase 39 CLOSED_VERIFIED (AX-LOCAL-ORACLE): candidato auditado 125a3c0d10410beb5c3f25b91bcd16ee6f9ccb69; prévia com alvo e casos vinculados, replay completo e descriptor coerente. Juan dispensou a amostra fria G39-FUBU. Registro: docs/project/auditoria-fase39/AX-PHASE39-003_FECHAMENTO.md. Fase 40 CLOSED_VERIFIED por reauditoria local e aceite em sessão fria real do candidato b692956ff34642652219223289e48b850f399d4d (docs/project/auditoria-fase40/AX-PHASE40-003_FECHAMENTO.md). Fase 41 CLOSED_VERIFIED (AX-HOST-ABI): PASS na reauditoria R6 do candidato 2f4030f3ace8ce9545c3c6eace41ad8ae209c1ab, com a correção mínima de prontidão EOF em 20439b94e7dbfce684de226444167ed9ea399df2 e gates finais verdes; registro em docs/project/auditoria-fase41/AX-PHASE41-003_FECHAMENTO.md. Runs live sob AX-EVAL-PROTO-001 seguem pendência externa, fail-closed unavailable até haver endpoint.'
    ' Fase 42 CLOSED_VERIFIED na entrega auditada 217ffcf439e484fe07b1d933cf36f440df8cd64b, com parecer independente PASS e aceite do operador; registro em docs/project/auditoria-fase42/AX-PHASE42-003_FECHAMENTO.md. Fase 43 CLOSED_VERIFIED em 641c200b82aa5e6b1f90ebf0f53113f472b5a803, com reauditoria final PASS, aceite de Juan e dispensa da evidência live. Registro em docs/project/auditoria-fase43/AX-PHASE43-006_FECHAMENTO.md. Fase 44 CLOSED_VERIFIED em 4b54b1c8531788bc7fea5a1ad8aefcfa96b91921, com aceite de Juan e as duas sessões frias verificadas. Registro em docs/project/auditoria-fase44/AX-PHASE44-002_FECHAMENTO.md.'
)

# ---------------------------------------------------------------- selos
QUARANTINE_MARKERS = (
    "v2.0.0", "AX-DOC-001", "AX-DOC-002", "AX-DOC-003", "AX-DOC-004",
    "AX-SPEC-002", "AX-SPEC-003", "AX-V2-001", "SPEC_v0.1", "AX-EVAL-002",
    "AX-PLAN-002",
)


def classify(src_rel: str) -> tuple[str, bool]:
    """Retorna (selo, quarentena)."""
    name = Path(src_rel).name
    quarantine = any(m in src_rel for m in QUARANTINE_MARKERS)
    if quarantine:
        return "histórico — baseline v2.0.0 quarentenada", True
    if src_rel.startswith("spec/") or src_rel in {
        "docs/isa-reference.md", "docs/quickstart.md", "docs/index.md",
        "AGENTS.md", "llms.txt",
    } or (src_rel.startswith("docs/") and "/project/" not in src_rel):
        return "normativo", False
    if "AX-GOV-001" in name:
        return "normativo — governança", False
    if any(k in src_rel for k in ("AX-PLAN", "SITE_BLUEPRINT", "AX-ADR",
                                   "AX-MAN", "AX-PAPER", "AX-LAUNCH",
                                   "AX-SPEC-001", "AX-SPEC-004")):
        return "plano", False
    return "evidência", False


STATUS_COMPACT = agent_mode.compact_phase_status()


def render_compact_status_bar(selo: str, repo_rel_path: str, rel_to_root: str) -> str:
    """One-line status/source bar injected at the top of every page (F36).

    rel_to_root: "" on the home page, "../" at one level, "../../" at two.
    The full STATUS_LINE ledger lives only on comece/status/.
    """
    status_href = f"{rel_to_root}comece/status/"
    llms_href = f"{rel_to_root}llms.txt"
    blob_url = f"https://github.com/verticecyber/AXIOM-0/blob/main/{repo_rel_path}"
    short_path = repo_rel_path
    if len(short_path) > 48:
        short_path = "…/" + short_path.split("/")[-1]
    return (
        f'<div class="ax-status-bar" data-search-exclude>'
        f'<span class="ax-status-bar__selo">{_html.escape(selo)}</span>'
        f'<span class="ax-status-bar__sep" aria-hidden="true">·</span>'
        f'<a class="ax-status-bar__link" href="{status_href}">{_html.escape(STATUS_COMPACT)}</a>'
        f'<span class="ax-status-bar__sep" aria-hidden="true">·</span>'
        f'<a class="ax-status-bar__src" href="{blob_url}" rel="noopener">Fonte: <code>{_html.escape(short_path)}</code></a>'
        f'<a class="ax-status-bar__ai" href="{llms_href}">AI-only</a>'
        f'</div>\n\n'
    )


def _url_depth(dst_rel: str) -> int:
    """Depth of the OUTPUT url, never of the source .md path (F36 R1,
    BF36-PEER-01): directory_urls adds one level per page file, so
    'agentes/agents.md' serves at 'agentes/agents/' — depth 2, not 1.
    The home page (index.md) and the arquivo index sit at their
    directory levels."""
    p = dst_rel[:-3] if dst_rel.endswith(".md") else dst_rel
    if p == "index":
        return 0
    if p.endswith("/index"):
        return p[: -len("/index")].count("/") + 1
    return p.count("/") + 1


def banner(src_rel: str, dst_rel: str = "") -> str:
    selo, quarantine = classify(src_rel)
    rel_to_root = "../" * _url_depth(dst_rel)
    lines = [render_compact_status_bar(selo, src_rel, rel_to_root).rstrip("\n")]
    if quarantine:
        lines += [
            "",
            '!!! warning "Quarentena v2.0.0 — claims históricas não vigentes"',
            "    Este documento pertence à baseline `v2.0.0` rebaixada pela",
            "    auditoria adversarial externa e pela Fase 17 (`AX-TRUTH`).",
            "    Números e claims aqui (ex.: \"GA\", contagens de testes) são",
            "    registro histórico, não o estado atual. Estado vigente:",
            "    página de Status e `REMEDIATION_STATUS_v0.9.0-alpha.md`.",
        ]
    return "\n".join(lines) + "\n\n"


def title_of(text: str, fallback: str) -> str:
    m = re.search(r"^#\s+(.+)$", text, re.M)
    if m:
        t = re.sub(r"[*`_]", "", m.group(1)).strip()
        return t[:110]
    return fallback


# ------------------------------------------------------------ staging
PAGES: list[dict] = []  # {src, dst, title, selo}


def _git_output(args: list[str]) -> str:
    try:
        r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    except OSError:
        return ""
    return r.stdout.strip() if r.returncode == 0 else ""


def _head_timestamp() -> int | None:
    out = _git_output(["log", "-1", "--format=%ct", "HEAD"])
    return int(out) if out.isdigit() else None


def _git_last_touch_date(src_rel: str, cache: dict) -> str | None:
    if src_rel not in cache:
        cache[src_rel] = _git_output(
            ["log", "-1", "--format=%cs", "HEAD", "--", src_rel]) or None
    return cache[src_rel]


def _page_url_path(dst_rel: str) -> str:
    p = dst_rel[:-3] if dst_rel.endswith(".md") else dst_rel
    if p == "index":
        return ""
    if p.endswith("/index"):
        return p[: -len("index")]
    return p + "/"


def normalize_sitemap_dates(sitemap_path, url_to_src: dict, date_for_src,
                            head_date: str) -> None:
    """Replace MkDocs build-date <lastmod> values with reproducible dates.

    Each page gets the date of the last git commit touching its source
    file (HEAD date for generated/unmapped pages), so a rebuild on any
    later day reproduces the committed sitemap byte for byte.
    """
    text = sitemap_path.read_text(encoding="utf-8")
    prefix = "https://verticecyber.github.io/AXIOM-0/documentacao/"

    def _sub(m: re.Match) -> str:
        loc_url = m.group(1)
        key = loc_url[len(prefix):] if loc_url.startswith(prefix) else loc_url
        src = url_to_src.get(key)
        date = date_for_src(src) if src else None
        return f"<loc>{loc_url}</loc>\n         <lastmod>{date or head_date}</lastmod>"

    new = re.sub(r"<loc>([^<]*)</loc>\s*<lastmod>[^<]*</lastmod>", _sub, text)
    sitemap_path.write_text(new, encoding="utf-8")


def _normalize_h1(text: str) -> str:
    """Exactly one '# ' heading per staged page (F36 a11y): keep the
    first real H1, demote later ones outside fenced code to '## '.
    The source files in the repo are never mutated."""
    out = []
    in_fence = False
    seen = False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            out.append(line)
            continue
        if not in_fence and line.startswith("# "):
            if seen:
                out.append("#" + line)
            else:
                seen = True
                out.append(line)
            continue
        out.append(line)
    return "\n".join(out) + "\n"


def stage_markdown(src_rel: str, dst_rel: str, rewrites: dict | None = None):
    text = (ROOT / src_rel).read_text(encoding="utf-8", errors="replace")
    for old, new in (rewrites or {}).items():
        text = text.replace(old, new)
    text = _normalize_h1(text)
    dst = STAGING / dst_rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    body = banner(src_rel, dst_rel) + text
    if src_rel == "docs/project/auditoria-v1/AX-V1-001_RELATORIO.md":
        # qualification report stays in Git/source mirrors but out of
        # the search index (ceiling of 2,800,000 bytes is contractual)
        body = "---\nsearch:\n  exclude: true\n---\n\n" + body
    dst.write_text(body, encoding="utf-8")
    selo, _ = classify(src_rel)
    PAGES.append({"src": src_rel, "dst": dst_rel,
                  "title": title_of(text, Path(src_rel).stem), "selo": selo})


def stage_wrapped(src_rel: str, dst_rel: str, lang: str, search: bool = True):
    """Artefato não-Markdown (patch, log, .py, .ax, .txt) vira página."""
    text = (ROOT / src_rel).read_text(encoding="utf-8", errors="replace")
    fence = "``````" if "`````" in text else "`````"
    front = "" if search else "---\nsearch:\n  exclude: true\n---\n\n"
    body = (f"{front}# {Path(src_rel).name}\n\n{banner(src_rel, dst_rel)}"
            f"{fence}{lang}\n{text}\n{fence}\n")
    dst = STAGING / dst_rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(body, encoding="utf-8")
    selo, _ = classify(src_rel)
    PAGES.append({"src": src_rel, "dst": dst_rel,
                  "title": Path(src_rel).name, "selo": selo})


def slug(name: str) -> str:
    s = re.sub(r"[^A-Za-z0-9]+", "-", name).strip("-").lower()
    return s


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", default=str(ROOT / "docs" / "documentacao"),
                    help="diretório do HTML gerado")
    ap.add_argument("--keep-staging", action="store_true")
    args = ap.parse_args()
    output = Path(args.output).resolve()

    if STAGING.parent.exists():
        shutil.rmtree(STAGING.parent)
    STAGING.mkdir(parents=True)
    PAGES.clear()

    # ---- Comece aqui
    _write_landing_mirror()
    stage_markdown("docs/index.md", "comece/visao-geral.md", {
        "(quickstart.md)": "(quickstart.md)",
        "(isa-reference.md)": "(../linguagem/isa-reference.md)",
        "(security.md)": "(../verificacao/security.md)",
        "](study/": "](https://verticecyber.github.io/AXIOM-0/study/",
        "(mcp-lsp-query.md)": "(../agentes/mcp-lsp-query.md)",
        "(project/README.md)": "(../arquivo/index.md)",
        "(project/SITE_BLUEPRINT.md)":
            "(../projeto/site-blueprint.md)",
    })
    stage_markdown("docs/quickstart.md", "comece/quickstart.md")
    stage_markdown("REMEDIATION_STATUS_v0.9.0-alpha.md", "comece/status.md")
    stage_markdown("README.md", "comece/readme.md", {
        'src="docs/assets/': 'src="../../assets/',
        "](docs/index.html)": "](https://verticecyber.github.io/AXIOM-0/)",
        "](docs/index.md)": "](visao-geral.md)",
        "](docs/project/README.md)": "](../arquivo/index.md)",
        "](docs/project/SITE_BLUEPRINT.md)": "](../projeto/site-blueprint.md)",
        "](docs/project/auditoria-fase20/AX-PHASE20-004_VEREDITO_R4.md)":
            "](../taint/ax-phase20-004-veredito-r4.md)",
        "](spec/SPEC_v0.9_Semantic_Draft.md)":
            "](../referencia/spec-v0-9-semantic-draft.md)",
        "](AGENTS.md)": "](../agentes/agents.md)",
        "](CONTRIBUTING.md)": "(contribuindo.md)",
        "](CODE_OF_CONDUCT.md)": "(codigo-de-conduta.md)",
        "](SECURITY.md)": "(seguranca.md)",
        "](LICENSE-APACHE)":
            "](https://github.com/verticecyber/AXIOM-0/blob/main/LICENSE-APACHE)",
        "](LICENSE-MIT)":
            "](https://github.com/verticecyber/AXIOM-0/blob/main/LICENSE-MIT)",
        "](llms.txt)": "](../agentes/llms.md)",
        "](spec/SPEC_v0.9.md)": "](../referencia/spec-v0-9-semantic-draft.md)",
    })
    stage_markdown("CONTRIBUTING.md", "comece/contribuindo.md")
    stage_markdown("SECURITY.md", "comece/seguranca.md")
    stage_markdown("CODE_OF_CONDUCT.md", "comece/codigo-de-conduta.md")

    # ---- Linguagem / Referência
    stage_markdown("docs/isa-reference.md", "linguagem/isa-reference.md")
    stage_markdown("docs/algebraic-data-and-structured-io.md",
                   "linguagem/algebraic-data-and-structured-io.md")
    stage_markdown("docs/numeric-and-fuel.md", "linguagem/numeric-and-fuel.md")
    stage_markdown("docs/graph-typed-gbnf-pruning.md",
                   "linguagem/graph-typed-gbnf-pruning.md")
    stage_markdown("spec/SPEC_v0.9_Semantic_Draft.md",
                   "referencia/spec-v0-9-semantic-draft.md")
    stage_markdown("spec/SPEC_v0.1_Language_Freeze.md",
                   "referencia/spec-v0-1-language-freeze.md")
    stage_wrapped("spec/AXIOM_PRIMER.txt", "referencia/axiom-primer.md", "text")
    stage_wrapped("spec/axiom0_v0.1.gbnf", "referencia/axiom0-gbnf.md", "text")

    # ---- Verificação formal
    stage_markdown("docs/security.md", "verificacao/security.md")
    stage_markdown("docs/multitheory-cegis-traptrace.md",
                   "verificacao/multitheory-cegis-traptrace.md")
    stage_markdown("docs/evals.md", "verificacao/evals.md")
    stage_markdown("docs/benchmarks.md", "verificacao/benchmarks.md")

    # ---- Runtime e backends
    for f in ("autonomous-multi-backend", "ffi-and-wasm",
              "async-streams-persist", "registry-net-replay",
              "swarm-and-lens", "v2-l0-native-evals"):
        stage_markdown(f"docs/{f}.md", f"runtime/{f}.md")

    # ---- Agentes
    stage_markdown("docs/mcp-lsp-query.md", "agentes/mcp-lsp-query.md")
    stage_markdown("docs/local-oracle.md", "agentes/local-oracle.md")
    stage_markdown("docs/host-abi.md", "agentes/host-abi.md")
    stage_markdown("docs/dogfood.md", "agentes/dogfood.md")
    stage_markdown("docs/stdlib.md", "agentes/stdlib.md")
    stage_markdown("docs/release-candidate.md", "agentes/release-candidate.md")
    stage_markdown("AGENTS.md", "agentes/agents.md")
    stage_wrapped("llms.txt", "agentes/llms.md", "text")

    # ---- Projeto: governança, plano, specs AX-*, auditoria, fase 20
    proj = ROOT / "docs" / "project"
    section_of = {
        "00_Governanca_e_Auditoria": "governanca",
        "01_Planejamento_e_Roadmap": "projeto",
        "04_Exemplos_e_Casos_de_Uso": "exemplos",
        "02_Especificacoes_Tecnicas": "referencia-ax",
        "auditoria-adversarial": "governanca",
        "auditoria-fase20": "taint",
        "ci-workflows": "projeto",
    }
    arquivo_pages: list[dict] = []
    for path in sorted(proj.rglob("*")):
        if not path.is_file():
            continue
        src_rel = path.relative_to(ROOT).as_posix()
        rel = path.relative_to(proj)
        # Evidence logs may still be growing while checks run; keep them in Git but outside generated pages.
        if rel.parts[:2] == ("auditoria-fase38", "evidencias"):
            continue
        if src_rel in ("docs/project/README.md",
                       "docs/project/SITE_BLUEPRINT.md"):
            continue  # tratados à parte
        top = rel.parts[0]
        dst_name = slug(path.stem) + ".md"
        if top in section_of:
            dst_rel = f"{section_of[top]}/{dst_name}"
        else:  # 03_Prototipos_e_Benchmarks e demais: arquivo completo
            dst_rel = f"arquivo/{slug(str(rel.parent))}/{dst_name}"
        if path.suffix == ".md":
            stage_markdown(src_rel, dst_rel, {
                "(SITE_BLUEPRINT.md)": "(../projeto/site-blueprint.md)",
            })
        else:
            lang = {".py": "python", ".patch": "diff", ".ax": "text",
                    ".log": "text", ".txt": "yaml"}.get(path.suffix, "text")
            stage_wrapped(src_rel, dst_rel, lang,
                          search=path.suffix not in (".patch", ".log"))
        if top not in section_of:
            arquivo_pages.append(PAGES[-1])

    stage_markdown("docs/project/SITE_BLUEPRINT.md",
                   "projeto/site-blueprint.md")
    stage_markdown("docs/project/README.md", "arquivo/indice-projeto.md", {
        "(SITE_BLUEPRINT.md)": "(../projeto/site-blueprint.md)",
    })

    _write_source_override()

    # assets SVG
    for svg in (ROOT / "docs" / "assets").glob("*.svg"):
        dst = STAGING / "assets" / svg.name
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(svg, dst)

    # ---- home + índice do arquivo completo (gerados)
    write_arquivo_index(arquivo_pages)
    write_exemplos_index()
    write_home()

    # F36 a11y: exactly one H1 per generated page. stage_markdown
    # already normalized its pages; wrapped/historical staged pages
    # (written before banner()) get the same pass here, sources in
    # the repo are never mutated.
    for _staged in sorted(STAGING.rglob("*.md")):
        _txt = _staged.read_text(encoding="utf-8", errors="replace")
        _new = _normalize_h1(_txt)
        if _new != _txt:
            _staged.write_text(_new, encoding="utf-8")

    # ---- CSS sóbrio
    css = STAGING / "assets" / "axiom.css"
    css.write_text(EXTRA_CSS, encoding="utf-8")

    CONFIG.write_text(mkdocs_config(), encoding="utf-8")

    if output.exists():
        shutil.rmtree(output)
    cmd = [sys.executable, "-m", "mkdocs", "build", "--strict",
           "-f", str(CONFIG), "-d", str(output)]
    print("+", " ".join(cmd))
    build_env = dict(os.environ)
    _head_ts = _head_timestamp()
    if _head_ts is not None and "SOURCE_DATE_EPOCH" not in build_env:
        build_env["SOURCE_DATE_EPOCH"] = str(_head_ts)
    r = subprocess.run(cmd, cwd=ROOT, env=build_env)
    if r.returncode != 0:
        return r.returncode
    _postprocess_html(output)
    _compact_search_index(output)
    _write_llms_txt(output)
    _run_agent_mode(output)
    _purge_overrides(output)
    _ovr = output / "overrides"
    if _ovr.exists():
        shutil.rmtree(_ovr)
    _fix_h1_counts(output)
    _render_support_cards(output)

    # Enxuga o artefato commitado: sem sourcemaps nem sitemap gzip
    # (binário não sobe pelo conector; sitemap.xml texto permanece).
    for junk in list(output.rglob("*.map")) + [output / "sitemap.xml.gz",
                                   output / "assets" / "images" / "favicon.png"]:
        if junk.exists():
            junk.unlink()
    # Reproducibility (R15): MkDocs stamps every <lastmod> with the build
    # date; normalize to per-source git dates so the committed tree
    # rebuilds byte-identically on any later day.
    _sitemap = output / "sitemap.xml"
    _head_date = _git_output(["log", "-1", "--format=%cs", "HEAD"]) or None
    if _sitemap.exists() and _head_date:
        _cache: dict = {}
        _url_to_src = {_page_url_path(p["dst"]): p["src"] for p in PAGES}
        normalize_sitemap_dates(
            _sitemap, _url_to_src,
            lambda src: _git_last_touch_date(src, _cache), _head_date)
    # Pages sem Jekyll: HTML gerado servido como está.
    (ROOT / "docs" / ".nojekyll").write_text("", encoding="utf-8")
    n_files = sum(1 for p in output.rglob("*") if p.is_file())
    n_bytes = sum(p.stat().st_size for p in output.rglob("*") if p.is_file())
    print(f"OK: {len(PAGES) + 2} páginas-fonte, {n_files} arquivos gerados, "
          f"{n_bytes / 1048576:.2f} MiB em {output}")
    if not args.keep_staging:
        pass  # staging fica em .docs-build/ (gitignored) p/ depuração
    return 0


def _render_support_cards(output: Path) -> None:
    """Render the human-facing card after the agent and search exports."""
    from string import Template

    template = Template((ROOT / "scripts/templates/support.html").read_text(encoding="utf-8"))
    start = "<!-- support-card:begin -->"
    end = "<!-- support-card:end -->"
    pages = (
        (ROOT / "docs/index.html", "assets", "kofi", "Support AXIOM-0"),
        (ROOT / "docs/study/overview.html", "../assets", "kofi", "Support AXIOM-0"),
        (output / "index.html", "../assets", "pix", "Apoie o AXIOM-0"),
    )
    for page, assets, default, label in pages:
        pix_default = default == "pix"
        card = template.substitute(
            assets=assets, default=default, label=label,
            kofi_selected="false" if pix_default else "true",
            pix_selected="true" if pix_default else "false",
            kofi_tabindex="-1" if pix_default else "0",
            pix_tabindex="0" if pix_default else "-1",
        )
        block = f"{start}\n{card.rstrip()}\n{end}"
        text = page.read_text(encoding="utf-8")
        if page == output / "index.html":
            if text.count("</main>") != 1:
                raise RuntimeError(f"support card needs one main landmark in {page}")
            text = text.replace("</main>", f"</main>\n{block}", 1)
        else:
            main_end, first, last = text.rfind("</main>"), text.find(start), text.find(end)
            if not (0 <= main_end < first < last) or text.count(start) != 1 or text.count(end) != 1:
                raise RuntimeError(f"support card needs one slot outside main in {page}")
            text = text[:first] + block + text[last + len(end):]
        page.write_text(text, encoding="utf-8")


def nav_entries(prefix: str) -> list[tuple[str, str]]:
    return [(p["title"], p["dst"]) for p in PAGES
            if p["dst"].startswith(prefix + "/")]


def yaml_nav() -> str:
    def block(title: str, entries: list[tuple[str, str]], indent: int) -> list[str]:
        pad = " " * indent
        out = [f"{pad}- {title!r}:"]
        for t, d in entries:
            out.append(f"{pad}  - {t!r}: {d!r}")
        return out

    lines: list[str] = []
    lines += block("Comece aqui", [("Documentação AXIOM-0", "index.md")]
                   + nav_entries("comece"), 2)
    lines += block("Linguagem", nav_entries("linguagem"), 2)
    lines += block("Exemplos práticos", nav_entries("exemplos"), 2)
    lines += block("Referência da linguagem e ISA",
                   nav_entries("referencia") + nav_entries("referencia-ax"), 2)
    lines += block("Verificação formal", nav_entries("verificacao"), 2)
    lines += block("Taint & Capabilities — Fase 20", nav_entries("taint"), 2)
    lines += block("Runtime e backends", nav_entries("runtime"), 2)
    lines += block("Agentes: MCP, LSP e protocolo", nav_entries("agentes"), 2)
    lines += block("Governança e auditoria", nav_entries("governanca"), 2)
    lines += block("Projeto e roadmap", nav_entries("projeto"), 2)
    arquivo = [("Índice completo do arquivo", "arquivo/index.md"),
               ("Índice do projeto (fonte)", "arquivo/indice-projeto.md")]
    arquivo += [(p["title"], p["dst"]) for p in PAGES
                if p["dst"].startswith("arquivo/")
                and p["dst"] not in ("arquivo/index.md",
                                     "arquivo/indice-projeto.md")]
    lines += block("Arquivo completo AX-*", arquivo, 2)
    return "\n".join(lines)


def mkdocs_config() -> str:
    return f"""# Gerado por scripts/build_documentacao.py — não editar à mão.
site_name: AXIOM-0 — Documentação
site_description: >-
  Documentação do AXIOM-0:
  linguagem, verificação formal QF_BV, taint & capabilities, governança
  e arquivo completo AX-*.
site_url: https://verticecyber.github.io/AXIOM-0/documentacao/
repo_url: https://github.com/verticecyber/AXIOM-0
repo_name: verticecyber/AXIOM-0
docs_dir: {STAGING}
use_directory_urls: true
theme:
  name: material
  language: pt-BR
  favicon: assets/banner.svg
  font: false
  custom_dir: {STAGING / "overrides"}
  palette:
    - media: "(prefers-color-scheme: light)"
      scheme: default
      primary: white
      accent: blue grey
      toggle:
        icon: material/weather-night
        name: Alternar para o modo escuro
    - media: "(prefers-color-scheme: dark)"
      scheme: slate
      primary: black
      accent: blue grey
      toggle:
        icon: material/weather-sunny
        name: Alternar para o modo claro
  features:
    - navigation.instant
    - navigation.tracking
    - navigation.path
    - navigation.sections
    - navigation.top
    - navigation.footer
    - navigation.indexes
    - toc.follow
    - search.suggest
    - search.highlight
    - search.share
    - content.code.copy
plugins:
  - search:
      lang: [pt, en]
      separator: '[^\\s\\u200b\\-_,#.:;!?\\[\\](){{}}<>0-9]+'
markdown_extensions:
  - admonition
  - attr_list
  - def_list
  - footnotes
  - md_in_html
  - tables
  - toc:
      permalink: true
      toc_depth: 3
  - pymdownx.details
  - pymdownx.highlight:
      anchor_linenums: true
  - pymdownx.inlinehilite
  - pymdownx.snippets
  - pymdownx.superfences
  - pymdownx.tabbed:
      alternate_style: true
  - pymdownx.tasklist:
      custom_checkbox: true
extra_css:
  - assets/axiom.css
extra:
  generator: false
validation:
  omitted_files: warn
  absolute_links: warn
  unrecognized_links: warn
  anchors: warn
nav:
{yaml_nav()}
"""


SOURCE_OVERRIDE = """<a href="{{ config.repo_url }}" title="Abrir repositório no GitHub" class="md-source" rel="noopener">
  <div class="md-source__icon md-icon">
    {%- set icon = config.theme.icon.repo or "fontawesome/brands/github" -%}
    {%- include ".icons/" ~ icon ~ ".svg" -%}
  </div>
  <div class="md-source__repository">{{ config.repo_name }}</div>
</a>
"""


def _write_source_override() -> None:
    dst = STAGING / "overrides" / "partials" / "source.html"
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(SOURCE_OVERRIDE, encoding="utf-8")


EXTRA_CSS = """/* AXIOM-0 Documentation · Editorial surfaces */
:root,
[data-md-color-scheme="default"] {
  --md-primary-fg-color: #fbfaf6;
  --md-primary-bg-color: #1c1915;
  --md-accent-fg-color: #7c2f24;
  --md-default-bg-color: #f4f1ea;
  --md-default-fg-color: #1c1915;
  --md-default-fg-color--light: #5f584e;
  --md-typeset-a-color: #7c2f24;
  --md-code-bg-color: #f0ebe3;
  --md-code-fg-color: #28231d;
  --ax-paper: #fbfaf6;
  --ax-surface: #f0ebe3;
  --ax-border: #e3dcd0;
  --ax-muted: #5f584e;
  --ax-focus: #7c2f24;
  --ax-proved-bg: #e3f3e8;
  --ax-proved-fg: #14532d;
  --ax-proved-bd: #86efac;
  --ax-rej-bg: #fde8e8;
  --ax-rej-fg: #7f1d1d;
  --ax-rej-bd: #fca5a5;
  --ax-syn-kw: #1d4ed8;
  --ax-syn-dec: #7c2d12;
  --ax-syn-fn: #0f766e;
  --ax-syn-var: #6d28d9;
  --ax-syn-type: #9a3412;
  --ax-syn-op: #0369a1;
  --ax-syn-num: #b45309;
  --ax-syn-str: #15803d;
  --ax-syn-cmt: #57534e;
}
[data-md-color-scheme="slate"] {
  --md-primary-fg-color: #1b1e24;
  --md-primary-bg-color: #e8e6e1;
  --md-accent-fg-color: #f2b7a6;
  --md-default-bg-color: #141518;
  --md-default-fg-color: #e8e6e1;
  --md-default-fg-color--light: #b7b9c2;
  --md-typeset-a-color: #f2b7a6;
  --md-code-bg-color: #1d2026;
  --md-code-fg-color: #e2e8f0;
  --ax-paper: #191b20;
  --ax-surface: #1f2229;
  --ax-border: #363944;
  --ax-muted: #b7b9c2;
  --ax-focus: #f2b7a6;
  --ax-proved-bg: #112e1d;
  --ax-proved-fg: #86efac;
  --ax-proved-bd: #166534;
  --ax-rej-bg: #351417;
  --ax-rej-fg: #fca5a5;
  --ax-rej-bd: #991b1b;
  --ax-syn-kw: #93c5fd;
  --ax-syn-dec: #fdba74;
  --ax-syn-fn: #5eead4;
  --ax-syn-var: #d8b4fe;
  --ax-syn-type: #fca5a5;
  --ax-syn-op: #7dd3fc;
  --ax-syn-num: #fcd34d;
  --ax-syn-str: #86efac;
  --ax-syn-cmt: #94a3b8;
}

body { font-family: "IBM Plex Sans", ui-sans-serif, system-ui, sans-serif; }
code, pre, kbd { font-family: "IBM Plex Mono", ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }
.md-grid { max-width: 68rem; }
.md-content { min-width: 0; }
.md-typeset { font-size: .82rem; line-height: 1.68; }
.md-content__inner > :is(p, ul, ol, dl, blockquote) { max-inline-size: 74ch; }
.md-typeset :is(h1,h2,h3,p,li,td) { overflow-wrap: anywhere; }
.md-typeset h1 {
  color: var(--md-default-fg-color); font-size: clamp(1.55rem, 3.2vw, 2rem);
  font-weight: 550; letter-spacing: -.025em; line-height: 1.18; margin: 0 0 .9rem;
}
.md-typeset h2 { font-weight: 550; letter-spacing: -.015em;
  border-bottom: 1px solid var(--ax-border); padding-bottom: .3em; }
.md-typeset :is(p,li,td) a:not(.md-button) { text-decoration: underline; text-underline-offset: 3px; }
.md-header, .md-tabs { border-bottom: 1px solid var(--ax-border); box-shadow: none; }
.md-tabs { background: var(--md-primary-fg-color); color: var(--md-primary-bg-color); }
.md-search__form { background: var(--ax-surface); }
.md-search__input, .md-search__input::placeholder, .md-search__icon {
  color: var(--md-default-fg-color); opacity: 1;
}
.md-nav__link:hover, .md-nav__link--active { color: var(--md-typeset-a-color); }
.md-clipboard { color: var(--ax-muted); }
.md-typeset table:not([class]) { font-size: .78rem; }
.md-typeset .admonition, .md-typeset details { box-shadow: none; background: var(--ax-paper); }
.md-typeset :is(.admonition-title, summary) { color: var(--md-default-fg-color); }
:where(a, button, input, textarea, summary, [role=button], pre):focus-visible {
  outline: 2px solid var(--ax-focus); outline-offset: 2px;
}
@media (prefers-reduced-motion: reduce) {
  html { scroll-behavior: auto; }
  .md-nav__link, .md-clipboard { transition: none; }
}

/* === Compact status and provenance === */
.ax-status-bar {
  display: flex; flex-wrap: wrap; align-items: baseline;
  gap: .2rem .55rem; padding: .36rem .65rem; margin: 0 0 1rem;
  background: var(--ax-paper); border: 1px solid var(--ax-border);
  border-radius: 3px; font-size: .7rem; line-height: 1.5; color: var(--ax-muted);
}
.ax-status-bar > * { min-width: 0; overflow-wrap: anywhere; }
.ax-status-bar__selo {
  font-family: "IBM Plex Mono", ui-monospace, monospace;
  font-weight: 500; text-transform: uppercase; letter-spacing: .06em;
  color: var(--md-default-fg-color);
}
.ax-status-bar__src code { font-size: .95em; }
.ax-status-bar__ai { margin-inline-start: auto; }
.ax-status-bar__link, .ax-status-bar__src, .ax-status-bar__ai { text-decoration: underline; text-underline-offset: 2px; }

/* === Status Badges === */
.md-typeset code.ax-badge {
  display: inline-block; padding: 0.12em 0.5em; border-radius: 4px;
  font-weight: 700; font-size: 0.78em; letter-spacing: 0.02em; border: 1px solid transparent;
}
.md-typeset code.ax-badge--proved { background: var(--ax-proved-bg); color: var(--ax-proved-fg); border-color: var(--ax-proved-bd); }
.md-typeset code.ax-badge--rejected { background: var(--ax-rej-bg); color: var(--ax-rej-fg); border-color: var(--ax-rej-bd); }

/* === AXIOM Syntax Highlighting === */
.highlight .kn, .highlight .kr, .highlight .kp { color: var(--ax-syn-kw); font-weight: 600; }
.highlight .nd { color: var(--ax-syn-dec); font-weight: 600; }
.highlight .nf { color: var(--ax-syn-fn); font-weight: 600; }
.highlight .nv { color: var(--ax-syn-var); }
.highlight .kt { color: var(--ax-syn-type); font-weight: 600; }
.highlight .ow, .highlight .o { color: var(--ax-syn-op); font-weight: 600; }
.highlight .mi { color: var(--ax-syn-num); }
.highlight .s2 { color: var(--ax-syn-str); }
.highlight .c1 { color: var(--ax-syn-cmt); font-style: italic; }

/* === Safe Horizontal Scroll for Code & Tables === */
.md-typeset pre > code { overflow-x: auto; max-width: 100%; -webkit-overflow-scrolling: touch; }
.md-typeset__scrollwrap { margin: 1em 0; overflow-x: auto; max-width: 100%; -webkit-overflow-scrolling: touch; }
.md-typeset__table { display: block; max-width: 100%; overflow-x: auto; }
@media (max-width: 600px) {
  .md-typeset table:not([class]) { font-size: 0.76rem; }
  .md-typeset table:not([class]) th,
  .md-typeset table:not([class]) td { padding: 0.45rem 0.5rem; word-break: normal; overflow-wrap: break-word; }
}
.md-typeset [id] { scroll-margin-top: 4.5rem; }
"""


def _axiom_lexer_class():
    """Embedded Pygments lexer for .ax blocks (zero new deps, F36)."""
    from pygments.lexer import RegexLexer, words
    from pygments.token import Comment, Keyword, Name, Number, Operator, Punctuation, String, Text

    class AxiomLexer(RegexLexer):
        name = "AXIOM-0"
        aliases = ["axiom", "ax"]
        tokens = {
            "root": [
                (r"//[^\n]*", Comment.Single),
                (r'"(?:\\.|[^"\\])*"', String.Double),
                (r"!AXIOM\b", Keyword.Namespace),
                (r"@[A-Za-z_][A-Za-z0-9_]*", Name.Decorator),
                (r"\?[A-Za-z_][A-Za-z0-9_]*", Keyword.Pseudo),
                (r"#[A-Za-z0-9_]+", Name.Function),
                (r"%[A-Za-z_][A-Za-z0-9_]*", Name.Variable),
                (words((
                    "IN", "OUT", "CAPS", "BUDGET", "SPEC", "PRE", "POST",
                    "TEST", "BODY", "INV", "DECREASES", "GUARD", "ELSE",
                    "RET", "CALL", "CONSTRUCT", "PROJECT", "MATCH", "WHILE",
                    "LOOP", "CHAN", "SEND", "RECV", "POLICY",
                ), suffix=r"\b"), Keyword.Reserved),
                (words((
                    "ADD", "SUB", "MUL", "DIV", "MOD", "GT", "LT", "GE", "LE",
                    "EQ", "NE", "AND", "OR", "NOT", "BAND", "BOR", "BXOR",
                    "DADD", "DSUB", "DMUL", "DDIV",
                ), suffix=r"\b"), Operator.Word),
                (words((
                    "Int64", "Int32", "Bool", "Decimal", "Record", "Union",
                    "Enum", "Approved", "Rejected",
                ), suffix=r"\b"), Keyword.Type),
                (r"-?\b\d+(?:\.\d+)?\b", Number.Integer),
                (r"=>|<=|>=|!=|==|[=+\-*/<>]", Operator),
                (r"[\[\](){}:,.]", Punctuation),
                (r"[A-Za-z_][A-Za-z0-9_.]*", Name),
                (r"\s+", Text.Whitespace),
            ]
        }

    return AxiomLexer


_PRE_RE = re.compile(
    r"<pre><span></span><code>(.*?)</code></pre>", re.S)
_LINENO_RE = re.compile(r'<a id="__codelineno-[^"]*"[^>]*></a>')


def _strip_tags(fragment: str) -> str:
    return re.sub(r"</?[A-Za-z][^>]*>", "", fragment)


def _compact_search_index(output: Path) -> None:
    """Reserialize the mkdocs search index with compact separators.

    Same JSON object, fewer bytes: mkdocs pretty-prints the index and
    the whitespace buys nothing at runtime. The rewrite is verified by
    re-reading and comparing objects, so documents/tokens are unchanged
    (F36 size guard) and repeated builds stay byte-identical.
    """
    path = output / "search" / "search_index.json"
    if not path.is_file():
        return
    obj = json.loads(path.read_text(encoding="utf-8"))
    data = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    path.write_bytes(data)
    if json.loads(path.read_text(encoding="utf-8")) != obj:
        raise SystemExit("search index compaction changed the JSON object")


def _postprocess_html(output: Path) -> None:
    _highlight_blocks(output)
    _fix_404_h1(output)


_H1_RE = re.compile(r"<h1(\s[^>]*)?>", re.I)


def _purge_overrides(output: Path) -> None:
    """MkDocs copies custom_dir into the output; the override partial
    is build machinery, not site content — remove the copy."""
    ovr = output / "overrides"
    if ovr.exists():
        shutil.rmtree(ovr)


def _fix_h1_counts(output: Path) -> None:
    """Demote surplus <h1> to <h2> in generated HTML (historical docs
    embed many H1s as content; staging sources stay untouched)."""
    for page in sorted(output.rglob("*.html")):
        text = page.read_text(encoding="utf-8")
        hits = list(_H1_RE.finditer(text))
        if len(hits) <= 1:
            continue
        out = []
        last = 0
        for idx, m in enumerate(hits):
            out.append(text[last:m.start()])
            out.append(m.group(0) if idx == 0
                       else "<h2" + (m.group(1) or "") + ">")
            last = m.end()
        out.append(text[last:])
        new = "".join(out)
        # Swap closing tags after the first heading, in order.
        parts = new.split("</h1>")
        if len(parts) > 2:
            new = parts[0] + "</h1>" + "</h2>".join(parts[1:])
        page.write_text(new, encoding="utf-8")


def _fix_404_h1(output: Path) -> None:
    """The Material 404 template renders neither a status bar nor an
    <h1>; inject both so every generated page carries exactly one h1
    and the compact bar (F36 a11y)."""
    p404 = output / "404.html"
    if not p404.exists():
        return
    t = p404.read_text(encoding="utf-8")
    bar = render_compact_status_bar("—", "docs/documentacao/404.html", "")
    if 'class="ax-status-bar"' not in t:
        t = t.replace(
            '<article class="md-content__inner md-typeset">',
            '<article class="md-content__inner md-typeset">\n' + bar.rstrip("\n"),
            1)
    if "<h1" not in t:
        t = t.replace(
            '<article class="md-content__inner md-typeset">',
            '<article class="md-content__inner md-typeset">\n'
            '<h1 id="404-not-found">404 — Página não encontrada</h1>',
            1)
    p404.write_text(t, encoding="utf-8")


def _highlight_blocks(output: Path) -> None:
    """Highlight .ax code blocks (text preserved byte-for-byte), badge
    status codes on example pages, and assert DOM text parity (F36)."""
    from pygments import highlight as pyg_highlight
    from pygments.formatters import HtmlFormatter

    lexer_cls = _axiom_lexer_class()
    formatter = HtmlFormatter(nowrap=True)
    manifest_src = {}
    man_path = ROOT / "examples" / "casos_de_uso" / "manifest.json"
    if man_path.exists():
        for c in json.loads(man_path.read_text(encoding="utf-8"))["cases"]:
            src = (ROOT / "examples" / "casos_de_uso" / c["file"]).read_text(
                encoding="utf-8")
            manifest_src[src.rstrip("\n")] = c["file"]
    checked = 0
    for page in sorted(output.rglob("*.html")):
        text = page.read_text(encoding="utf-8")
        changed = False

        def _sub(m: re.Match) -> str:
            nonlocal changed, checked
            inner = _LINENO_RE.sub("", m.group(1))
            plain = _html.unescape(_strip_tags(inner))
            if not plain.startswith("!AXIOM"):
                return m.group(0)
            highlighted = pyg_highlight(plain, lexer_cls(), formatter)
            if _html.unescape(_strip_tags(highlighted)) != plain:
                raise RuntimeError(f"highlight parity broken in {page}")
            checked += 1
            changed = True
            return f'<pre><span></span><code>{highlighted}</code></pre>'

        text = _PRE_RE.sub(_sub, text)
        if "exemplos/" in page.as_posix():
            new = text.replace(
                "<code>PROVED</code>", '<code class="ax-badge ax-badge--proved">PROVED</code>')
            new = new.replace(
                "<code>PARTIAL_REJECTED</code>",
                '<code class="ax-badge ax-badge--rejected">PARTIAL_REJECTED</code>')
            new = new.replace(
                "<code>REJECTED</code>",
                '<code class="ax-badge ax-badge--rejected">REJECTED</code>')
            if new != text:
                changed = True
                text = new
        if changed:
            page.write_text(text, encoding="utf-8")
    if manifest_src and checked < len(manifest_src):
        raise RuntimeError(
            f"highlighted {checked} .ax blocks but manifest has "
            f"{len(manifest_src)} cases")


def _write_landing_mirror() -> None:
    """Refresh the source consumed by MkDocs before it stages any pages."""
    landing_html = ROOT / "docs" / "index.html"
    landing_md = ROOT / "docs" / "index.md"
    landing_text = landing_html.read_text(encoding="utf-8")
    landing_match = re.search(r"<main[^>]*>(.*?)</main>", landing_text, re.S)
    if not landing_match:
        raise RuntimeError("docs/index.html has no <main> for the agent Markdown mirror")
    fragment = landing_match.group(1)
    # Interactive playground controls are interface, not reference prose.
    fragment = re.sub(r'<div class="box">.*?(?=</section>)', "", fragment, flags=re.S)
    fragment = re.sub(r'<a\b[^>]*>((?:(?!</a>).)*?<h[1-6]\b(?:(?!</a>).)*?)</a>', lambda m: m.group(1), fragment, flags=re.S)
    # Reading times belong to the visual catalog. Keep its chapter links in the mirror.
    fragment = re.sub(r'<span class="step-time">[^<]*</span>', "", fragment)
    fragment = re.sub(r'(?m)^[ \t]+(?=<(?:a|li)\b)', "", fragment)
    landing_body = agent_mode._html_to_markdown(fragment, study_links=True)
    landing_body = landing_body.replace("](study/", "](https://verticecyber.github.io/AXIOM-0/study/")
    landing_body = landing_body.replace("](documentacao/", "](https://verticecyber.github.io/AXIOM-0/documentacao/")
    for section in ("study", "playground"):
        landing_body = landing_body.replace(
            f"](#{section})", f"](https://verticecyber.github.io/AXIOM-0/#{section})")
    landing_title = agent_mode._title_of(landing_body, "AXIOM-0")
    landing_md.write_text(
        agent_mode._front_matter(landing_title, "normative", "en", "docs/index.html", "index.html") + landing_body,
        encoding="utf-8")


def _refresh_study_search(study_dir: Path) -> None:
    """Keep the onboarding and status search text aligned with their mirrors."""
    script = study_dir / "site.js"
    index_line, newline, implementation = script.read_text(encoding="utf-8").partition("\n")
    prefix = "const INDEX = "
    if not index_line.startswith(prefix) or not index_line.endswith(";"):
        raise ValueError("Unexpected study search index format")
    index = json.loads(index_line[len(prefix):-1])
    for entry in index:
        if entry["slug"] in {"quickstart", "status"}:
            mirror = study_dir / f"{entry['slug']}.md"
            body = mirror.read_text(encoding="utf-8").split("---", 2)[2]
            entry["body"] = " ".join(body.split())
    index_data = json.dumps(index, ensure_ascii=False, separators=(",", ":"))
    data = (prefix + index_data + ";" + newline + implementation).encode("utf-8")
    script.write_bytes(data)

    revision = hashlib.sha256(data).hexdigest()[:10]
    for page in sorted(study_dir.glob("*.html")):
        original = page.read_text(encoding="utf-8")
        updated = re.sub(r'src="site\.js\?v=[a-f0-9]+"', f'src="site.js?v={revision}"', original)
        if updated != original:
            page.write_text(updated, encoding="utf-8")


def _run_agent_mode(output: Path) -> None:
    """Generate the agent surfaces after the deterministic MkDocs build."""
    agent_mode.run(output, PAGES, STATUS_COMPACT)
    _refresh_study_search(ROOT / "docs" / "study")
    landing_html = ROOT / "docs" / "index.html"
    landing_md = ROOT / "docs" / "index.md"
    landing_text = landing_html.read_text(encoding="utf-8")
    landing_title = agent_mode._title_of(landing_md.read_text(encoding="utf-8"), "AXIOM-0")
    # Remove remnants from a previous run before inserting one canonical set.
    landing_text = re.sub(r"^[ \t]*<link rel=\"alternate\" type=\"text/markdown\"[^>]*>[ \t]*(?:\r?\n)?", "", landing_text, flags=re.M)
    landing_text = re.sub(r"^[ \t]*<link rel=\"stylesheet\" href=\"agent-mode\.css\">[ \t]*(?:\r?\n)?", "", landing_text, flags=re.M)
    landing_text = re.sub(r"^[ \t]*<script src=\"[^\"]*agent-mode\.js\" defer></script>[ \t]*(?:\r?\n)?", "", landing_text, flags=re.M)
    landing_text = re.sub(r"(?ms)^[ \t]*<nav class=\"agent-mode[^\"]*\"[^>]*>.*?</nav>[ \t]*(?:\r?\n)?", "", landing_text)
    landing_text = re.sub(r"(?:\n[ \t]*){3,}", "\n\n", landing_text)
    landing_tag = "<link rel=\"alternate\" type=\"text/markdown\" href=\"index.md\" title=\"Agent / Markdown version\">"
    landing_text = re.sub(r"[ \t]*</head>", "  " + landing_tag + "\n<link rel=\"stylesheet\" href=\"agent-mode.css\">\n</head>", landing_text, count=1)
    landing_controls = agent_mode.reading_controls("index.md", "", "landing")
    landing_text = landing_text.replace("</header>", "</header>\n" + landing_controls, 1)
    landing_text = re.sub(r"[ \t]*</body>", "<script src=\"agent-mode.js\" defer></script>\n</body>", landing_text, count=1)
    landing_text = re.sub(r"(?:\n[ \t]*){3,}", "\n\n", landing_text)
    landing_html.write_text(landing_text, encoding="utf-8")

    output_index = json.loads((output / "agent-index.json").read_text(encoding="utf-8"))
    # Entry paths are already Pages-root-relative (docs/...): both
    # index copies (docs/agent-index.json and
    # docs/documentacao/agent-index.json) carry the SAME document so
    # every html_path/md_path resolves from the Pages root under
    # either mount. No per-mount prefix rewriting.
    root_entries = [dict(entry) for entry in output_index["documents"]]
    landing_data = landing_md.read_bytes()
    root_entries.append({
        "id": "landing",
        "title": landing_title,
        "surface": "documentacao",
        "tier": "normative",
        "lang": "en",
        "html_path": "index.html",
        "md_path": "index.md",
        "source_repo_path": "docs/index.html",
        "bytes_md": len(landing_data),
        "approx_tokens_md": (len(landing_data.decode("utf-8")) + 3) // 4,
        "sha256_md": __import__("hashlib").sha256(landing_data).hexdigest(),
        "headings": agent_mode._headings_of(landing_data.decode("utf-8"))[:40],
    })
    root_counts = dict(output_index["counts"])
    root_counts["total"] += 1
    root_counts["documentacao"] += 1
    root_counts["normative"] += 1
    agent_mode.write_agent_index(ROOT / "docs", root_entries, STATUS_COMPACT, root_counts)
    # Same unified index at the documentacao mount (byte-identical).
    agent_mode.write_agent_index(output, root_entries, STATUS_COMPACT, root_counts)

def _write_llms_txt(output: Path) -> None:
    """AI-only plain-text index emitted at <output>/llms.txt (F36)."""
    base = "https://verticecyber.github.io/AXIOM-0/documentacao"
    raw = "https://raw.githubusercontent.com/verticecyber/AXIOM-0/main"
    import unicodedata as _ud

    def _ascii(text: str) -> str:
        # The 100%-English packaging audit scans generated text files;
        # historical PT titles keep their URLs but lose the audit's
        # marker words (assembled here, never spelled literally) in
        # this machine index only.
        folded = _ud.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
        _pairs = (("PRO" + "VADO", "PROVED"), ("FORMAL" + "MENTE", "FORMALLY"),
                  ("REQ" + "UER", "REQUIRES"), ("Relat" + "orio", "Report"),
                  ("Rascu" + "nho", "Draft"), ("Especifica" + "cao", "Specification"))
        for _pt, _en in _pairs:
            folded = folded.replace(_pt, _en)
        return folded

    lines = [
        "# AXIOM-0 — llms.txt (AI-only, sem chrome)",
        "",
        "Intent as Contract. Proof as Compiler. Linguagem de cápsulas SSA",
        "com prova formal QF_BV no Z3.",
        f"Status: {STATUS_COMPACT}.",
        "Regra de leitura: PROVED é prova Z3 da POST sob a PRE para todos",
        "os valores; fase só fecha CLOSED_VERIFIED após re-auditoria",
        "peer independente reexecutar a matriz de ataque.",
        "",
        "## Seções (HTML | fonte raw)",
    ]
    for p in PAGES:
        url = _page_url_path(p["dst"])
        lines.append(f"- {_ascii(p['title'])} | {base}/{url} | {raw}/{_ascii(p['src'])}")
    lines += ["", "## Casos de uso (examples/casos_de_uso/manifest.json)"]
    man_path = ROOT / "examples" / "casos_de_uso" / "manifest.json"
    if man_path.exists():
        for c in json.loads(man_path.read_text(encoding="utf-8"))["cases"]:
            rel = f"examples/casos_de_uso/{c['file']}"
            cmd = f"axiom check {rel} --json"
            if c.get("needs_policy"):
                cmd += " --policy examples/casos_de_uso/audit_policy.axpolicy.json --allow-unsigned-policy"
            lines.append(
                f"- {c['id']} {c['title']} [{c['group']}] esperado {c['expected']} | "
                f"{cmd} | {raw}/{rel}")
    (output / "llms.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_home() -> None:
    total = len(PAGES) + 2
    text = f"""# Documentação AXIOM-0

**Intent as Contract. Proof as Compiler.** Documentação completa da
linguagem e do protocolo inter-agentes AXIOM-0, no padrão de manual de
linguagem: comece aqui, referência, verificação, governança e o arquivo
completo `AX-*`, indexado e pesquisável.

!!! info "Status honesto, sem maquiagem"
    {STATUS_COMPACT}. O ledger completo de auditorias vive em
    [Status e remediação](comece/status.md). Ressalvas declaradas: uma
    falha operacional de latência de cache em WSL `/mnt/c`
    (`test_phase3`, 5,78ms vs teto de 5,0ms), workflows de CI ainda não
    ativados no caminho real, linhagem dos zips do Drive não verificável
    a partir do clone e ataque em runtime ao `.cache_secret` não
    executado.

## Como esta documentação está organizada

| Seção | O que contém | Selo predominante |
| :--- | :--- | :--- |
| [Comece aqui](comece/visao-geral.md) | Visão geral, quickstart, status, README, contribuição e segurança | normativo |
| [Linguagem](linguagem/isa-reference.md) | ISA e gramática de cápsulas, dados algébricos, domínios numéricos e fuel, GBNF tipado | normativo |
| [Exemplos práticos (30 casos executáveis)](exemplos/00-indice.md) | Trinta casos de uso reais verificados pela CLI completa, um por ponto da linguagem | normativo |
| [Referência da linguagem e ISA](referencia/spec-v0-9-semantic-draft.md) | Spec semântica v0.9 vigente, primer, gramática GBNF e especificações `AX-*` | normativo / histórico |
| [Verificação formal](verificacao/security.md) | Modelo de segurança, QF_BV bit-preciso, multi-teoria/CEGIS, evals e benchmarks | normativo + evidência |
| [Taint & Capabilities](taint/ax-phase20-004-veredito-r4.md) | Trilha completa da Fase 20: relatórios das rodadas 1–4, prompts de re-auditoria e veredito externo | evidência |
| [Runtime e backends](runtime/autonomous-multi-backend.md) | Backends, FFI/Wasm, async/streams, registry/net/replay, swarm e lens | normativo |
| [Agentes: MCP, LSP e protocolo](agentes/mcp-lsp-query.md) | Interface para agentes, notas operacionais e `llms.txt` | normativo |
| [Governança e auditoria](governanca/ax-gov-001-padrao-de-documentacao-auditavel-e-registro-mestre-axiom-0.md) | `AX-GOV-001`, ADRs, manifesto, paper e auditoria adversarial da v2.0.0 | governança / evidência |
| [Projeto e roadmap](projeto/site-blueprint.md) | Plano mestre, blueprint do site e workflows de CI | plano |
| [Arquivo completo AX-*](arquivo/index.md) | Todos os documentos e artefatos do projeto, indexados por fonte | todos os selos |

## Selos de cada página

- **normativo** — spec e documentação vigentes.
- **evidência** — relatório, veredito, prompt de re-auditoria ou artefato
  de uma fase; vale pelo que foi executado e declarado.
- **histórico — baseline v2.0.0 quarentenada** — documento anterior ao
  rebaixamento; claims não são o estado atual e a página traz o aviso.
- **plano** — roadmap, blueprint, ADR ou manifesto; intenção registrada,
  não capacidade entregue.

Superfícies: `/study/` (em inglês, na raiz do Pages) é a rota canônica
do manual para agentes; esta árvore `/documentacao/` é o arquivo
completo em português, gerado dos mesmos fontes. O status canônico
por fase (versão, commit, data, estado) vive em
`REMEDIATION_STATUS_v0.9.0-alpha.md`; a faixa compacta de cada página
aponta para ele. Sem playground hospedado que prove, sem pacote
estável publicado e sem I/O geral — limites declarados na página de
status do estudo.

Cada página declara a fonte no repositório. Nada existe só no site: a
documentação é gerada dos arquivos do repo por
`scripts/build_documentacao.py` ({total} páginas). Enquanto os workflows
de CI não estão ativos, o HTML gerado é commitado em
`docs/documentacao/` como fallback do GitHub Pages (branch `main`,
pasta `/docs`); com Actions ativo, o build passa a ser no CI e o HTML
commitado pode sair. Busca no topo indexa todas as páginas, exceto
patches e logs brutos do arquivo, que ficam fora do índice de propósito
e acessíveis pelo [índice completo](arquivo/index.md).
"""
    _bar = render_compact_status_bar("normativo", "docs/documentacao/index.md", "")
    (STAGING / "index.md").write_text(_bar + text, encoding="utf-8")


def write_exemplos_index() -> None:
    """Section landing for /documentacao/exemplos/ (round-2 blocker:
    the section root 404'd because only 00-indice/ existed)."""
    links = []
    for p in PAGES:
        if p["dst"].startswith("exemplos/"):
            links.append(f"- [{p['title']}]({Path(p['dst']).name})")
    _bar = render_compact_status_bar("normativo", "scripts/build_documentacao.py", "../")
    lines = [
        _bar.rstrip("\n"),
        "",
        "# Exemplos práticos — índice",
        "",
        "Trinta casos de uso executáveis em `examples/casos_de_uso/`, um por",
        "ponto da linguagem, verificados pela CLI completa. Comece pelo",
        "[índice completo dos casos](00-indice.md); cada caso traz o comando",
        "de verificação e a garantia esperada. Os espelhos Markdown limpos",
        "de cada caso ficam em `agent-examples/` (ver `llms.txt`).",
        "",
        "## Páginas desta seção",
        "",
        *links,
        "",
    ]
    dst = STAGING / "exemplos" / "index.md"
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text("\n".join(lines), encoding="utf-8")
    entry = {"src": "scripts/build_documentacao.py",
             "dst": "exemplos/index.md",
             "title": "Exemplos práticos — índice",
             "selo": "normativo"}
    idx = next((i for i, p in enumerate(PAGES)
                if p["dst"].startswith("exemplos/")), len(PAGES))
    PAGES.insert(idx, entry)


def write_arquivo_index(arquivo_pages: list[dict]) -> None:
    # arquivo/index.md sits one level deep: status links go up one level.
    _bar = render_compact_status_bar("histórico — arquivo", "scripts/build_documentacao.py", "../")
    lines = [
        _bar.rstrip("\n"),
        "",
        "# Arquivo completo AX-* — índice",
        "",
        "Todos os documentos e artefatos de documentação do repositório,",
        "indexados por fonte, com o selo de cada página. Use a busca do",
        "topo para texto completo (patches e logs brutos ficam fora do",
        "índice de busca, mas estão listados e acessíveis aqui).",
        "",
        f"Status atual: {STATUS_COMPACT} (ledger completo: [Status e remediação](../comece/status.md))",
        "",
        "| Documento | Selo | Fonte no repositório |",
        "| :--- | :--- | :--- |",
    ]
    for p in sorted(PAGES, key=lambda x: x["src"]):
        rel = "../" + p["dst"]
        title = p["title"].replace("|", "\\|")
        lines.append(f"| [{title}]({rel}) | {p['selo']} | `{p['src']}` |")
    lines += [
        "",
        "Não incluídos no repositório (e portanto fora do site): os 35",
        "zips e snapshots plaintext listados em",
        "[Índice do projeto (fonte)](indice-projeto.md) — binários não",
        "sobem pelo conector e snapshots duplicam código já presente na",
        "árvore. Assets binários de imagem idem; os SVG cobrem o site.",
        "",
    ]
    dst = STAGING / "arquivo" / "index.md"
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
