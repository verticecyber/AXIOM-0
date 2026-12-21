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
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STAGING = ROOT / ".docs-build" / "src"
CONFIG = ROOT / ".docs-build" / "mkdocs.yml"

STATUS_LINE = (
    'Fases 17–25 \x60CLOSED_VERIFIED\x60; Fase 26 \x60CLOSED_VERIFIED\x60 após reauditoria independente do HEAD 72d9a2960f06ae21e040cca13798c457bb50283f (R14 6b8d6d3; BF26-R14-VAL-01 e gate R15 corrigido). Parecer: docs/project/auditoria-fase26/AX-PHASE26-017_VEREDITO_INDEPENDENTE_R15.md. '
    'No HEAD R15 acima: F26 40/40; make test 353 + 220, zero falhas/skip; F24+F26 54/54 sob -W error::ResourceWarning; builds strict com SOURCE_DATE_EPOCH=0 e 1893456000 reproduziram o sitemap commitado desse HEAD byte a byte (SHA-256 895510de6317db26b56405ce206ed0b3ae2770686bb208abecd6efcc87c2e2aa). Nenhum código de produção mudou. '
    'Fase 27 CLOSED_VERIFIED nesta publicação (AX-FUZZ-PROPERTY, NO_OUTPUT_PROPERTY): aprovada por reauditoria peer independente do HEAD 24abd7e95567764ebd880d17c78b354cded1df7a (suíte dedicada 13 OK; adversarial 233 OK; F24+F26 54 OK sob -W error::ResourceWarning; principal 366 verde após --unshallow no clone do auditor). Parecer: docs/project/auditoria-fase27/AX-PHASE27-002_VEREDITO_PEER_R1.md. Fase 28 CLOSED_VERIFIED nesta publicação (AX-FIRST-CONTACT): aprovada por reauditoria peer independente do HEAD 7338103d46ce3e9a419f85e536a15f20e19a4bd5 (clone completo, suíte dedicada 7 OK; make test 373 + 240 OK exit 0 zero skips; F24+F26 54 OK sob -W error::ResourceWarning; ./axiom 100755, recibos tipados e mapa de versões conferidos pelo peer). Parecer: docs/project/auditoria-fase28/AX-PHASE28-002_VEREDITO_PEER_R1.md. Fase 29 CLOSED_VERIFIED nesta publicação (AX-DIAGNOSTICS, AX-LSP-SMT-001): aprovada por reauditoria peer independente do HEAD c9be9b4fdf2b80882329795c46de15c5adcaf06f (clone completo, suítes F29+F26+F27+F28 72 OK; make test 385 + 252 OK zero skips; F24+F26 54 OK sob -W error::ResourceWarning; BF29-PEER-01 do CONSTRUCT fechado). Parecer: docs/project/auditoria-fase29/AX-PHASE29-002_VEREDITO_PEER_R1.md. Fase 30 CLOSED_VERIFIED nesta publicação (AX-CONTEXT-JOURNAL, ERR_CONTEXT_BUDGET_TOO_SMALL): aprovada por reauditoria peer independente do HEAD 1ed7f85ea11072268841b601761b01b628e9ef79 (clone completo, suítes F30+F29+F26+F27+F28 84 OK; make test 397 + 264 OK zero skips; F24+F26 54 OK sob -W error::ResourceWarning; sweep de orçamento e journal reexecutados pelo peer). Parecer: docs/project/auditoria-fase30/AX-PHASE30-002_VEREDITO_PEER_R1.md. Fase 31 CLOSED_VERIFIED nesta publicação (AX-EDIT-ALGEBRA, SUGGESTED_EDIT_OP): aprovada por reauditoria peer independente do HEAD 6164fcd74b519910e2fab93360af87148f65d949 (clone completo, suítes F31+F30+F29+F26+F27+F28 97 OK; make test 410 + 277 OK zero skips; F24+F26 54 OK sob -W error::ResourceWarning; rejeições de worker/token e adulteração de clearance reexecutadas pelo peer). Parecer: docs/project/auditoria-fase31/AX-PHASE31-002_VEREDITO_PEER_R1.md. Fase 32 CLOSED_VERIFIED nesta publicação (AX-NEGOTIATE, ERR_INVALID_CHALLENGE_PROOF): aprovada por reauditoria peer independente R2 do HEAD 69a8cb897cadc1cbb953341dbe4f6f2dbd954cf2 (parecer: docs/project/auditoria-fase32/AX-PHASE32-002_VEREDITO_PEER_R2.md); máquina de estados de negociação !AXIOM-MSG v0.3 in-process, canal autenticado modelado por flag (authenticated_channel=True), transporte mTLS real (handshake TLS/validação de certificado) fora do escopo da Fase 32, verificação zero-trust de CHALLENGE_SPEC no Z3 do arquiteto com quota anti-bluff, counter-budget com fill provado, escalação ?ask estruturada e revisão de política assinada registrada no journal. Limites do veredito R2: sem canal mTLS real, Pages não verificado, resíduos declarados fora do critério; Fase 33 CLOSED_VERIFIED nesta publicação (AX-TRANSPORT-REAL): aprovada por reauditoria peer independente R2 do HEAD 4c30ed3b29c379fe2e4a260eaf70d7a9e136939d (parecer: docs/project/auditoria-fase33/AX-PHASE33-002_VEREDITO_PEER_R2.md); canal mTLS real TLS>=1.3 com CERT_REQUIRED e binding por SHA-256 do certificado do peer vinculado ao DID (verify_peer_binding fail-closed antes de qualquer frame), negociação bilateral sobre socket TLS com binding registrado no journal (generator.channel), e cliente MCP real subprocesso stdio (initialize/tools/list/tools/call contra axiom mcp). As cinco correções obrigatórias do R2 foram aplicadas nesta promoção (validador único de escalação, paths PEM tipados, timeout MCP validado, MtlsBinding fechado por construção). Limites do veredito R2: PKI efêmera de loopback, par TLS em threads, MCP contra o servidor do próprio repo, Pages não verificado, runs live pendentes; Fase 34 CLOSED_VERIFIED nesta publicação (AX-NEGOTIATE-MP): aprovada por reauditoria peer independente R1 do HEAD 5c2fda961913719a1f7f291a340bd925374d3794 (parecer: docs/project/auditoria-fase34/AX-PHASE34-002_VEREDITO_PEER_R1.md); negociação bilateral entre processos separados sobre mTLS TCP real com PKI do operador e binding cunhado nas duas pontas (verify_peer_binding), driver axiom negotiate com journal assinado do arquiteto; Fases 26–33 CLOSED_VERIFIED herdadas. Limites do veredito R1: sem garantia de freshness cross-session (frames sem nonce além do target; replay de challenge/accept da mesma spec aceito, sem ganho de privilégio), repointing de binding via object.__setattr__ falha na validação por snapshot (introspecção/token privado permanece resíduo in-process declarado), processos loopback na mesma máquina, Pages não verificado, runs live pendentes; Fase 35 CLOSED_VERIFIED nesta publicação (AX-DOC-EXAMPLES): aprovada por reauditoria peer independente R2 do HEAD 348685d2d677a27aefa08cad8809c21df12c159e (parecer: docs/project/auditoria-fase35/AX-PHASE35-002_VEREDITO_PEER_R2.md); documentação completa atualizada inclusive no site, com seção Exemplos práticos e 30 casos de uso reais executáveis em examples/casos_de_uso/ verificados pela CLI completa ponto a ponto da linguagem e travados por manifesto (fontes, comandos de fluxo e status do índice); Fases 26–34 CLOSED_VERIFIED herdadas. Limites do veredito R2: deploy no Pages não verificado, fluxo negotiate coberto pela suíte F34; Fase 36 PLANNED. Runs live sob AX-EVAL-PROTO-001 seguem pendência externa, fail-closed unavailable até haver endpoint.'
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


def banner(src_rel: str) -> str:
    selo, quarantine = classify(src_rel)
    lines = [
        f'!!! info "Selo: {selo} · Fonte no repositório: `{src_rel}`"',
        f"    Status atual do projeto: {STATUS_LINE}",
    ]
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


def stage_markdown(src_rel: str, dst_rel: str, rewrites: dict | None = None):
    text = (ROOT / src_rel).read_text(encoding="utf-8", errors="replace")
    for old, new in (rewrites or {}).items():
        text = text.replace(old, new)
    dst = STAGING / dst_rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(banner(src_rel) + text, encoding="utf-8")
    selo, _ = classify(src_rel)
    PAGES.append({"src": src_rel, "dst": dst_rel,
                  "title": title_of(text, Path(src_rel).stem), "selo": selo})


def stage_wrapped(src_rel: str, dst_rel: str, lang: str, search: bool = True):
    """Artefato não-Markdown (patch, log, .py, .ax, .txt) vira página."""
    text = (ROOT / src_rel).read_text(encoding="utf-8", errors="replace")
    fence = "``````" if "`````" in text else "`````"
    front = "" if search else "---\nsearch:\n  exclude: true\n---\n\n"
    body = (f"{front}# {Path(src_rel).name}\n\n{banner(src_rel)}"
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
    stage_markdown("docs/index.md", "comece/visao-geral.md", {
        "(quickstart.md)": "(quickstart.md)",
        "(isa-reference.md)": "(../linguagem/isa-reference.md)",
        "(security.md)": "(../verificacao/security.md)",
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

    # assets SVG
    for svg in (ROOT / "docs" / "assets").glob("*.svg"):
        dst = STAGING / "assets" / svg.name
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(svg, dst)

    # ---- home + índice do arquivo completo (gerados)
    write_home()
    write_arquivo_index(arquivo_pages)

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
  Documentação completa do AXIOM-0 (0.9.0-alpha research preview):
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
  palette:
    scheme: default
    primary: white
    accent: blue grey
  features:
    - navigation.sections
    - navigation.top
    - navigation.footer
    - navigation.indexes
    - toc.follow
    - search.suggest
    - search.highlight
    - search.share
    - content.code.copy
    - content.action.view
plugins:
  - search:
      lang: [pt, en]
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


EXTRA_CSS = """/* AXIOM-0 docs — minimalista, sóbrio, sério (direção do mantenedor). */
:root {
  --md-primary-fg-color: #ffffff;
  --md-primary-bg-color: #1a1a18;
  --md-accent-fg-color: #3d4a57;
  --md-typeset-a-color: #2f4a63;
  --md-default-bg-color: #fbfbf9;
  --md-default-fg-color: #1a1a18;
  --md-default-fg-color--light: #5c5c56;
  --md-code-bg-color: #f2f1ec;
}
body { font-family: ui-sans-serif, system-ui, -apple-system, "Segoe UI",
  Roboto, "Helvetica Neue", sans-serif; }
code, pre, kbd { font-family: ui-monospace, SFMono-Regular, Menlo,
  Consolas, monospace; }
.md-grid { max-width: 76rem; }
.md-typeset { font-size: .82rem; line-height: 1.7; }
.md-typeset h1 { font-weight: 650; letter-spacing: -.01em; color: #1a1a18; }
.md-typeset h2 { font-weight: 650; letter-spacing: -.01em;
  border-bottom: 1px solid #e3e1da; padding-bottom: .3em; }
.md-header { border-bottom: 1px solid #e3e1da; box-shadow: none; }
.md-tabs { background: #fff; color: #1a1a18; border-bottom: 1px solid #e3e1da; }
.md-typeset table:not([class]) { font-size: .78rem; }
.md-typeset .admonition, .md-typeset details {
  border: 1px solid #e3e1da; border-left: 3px solid #3d4a57;
  box-shadow: none; background: #fff; }
.md-typeset .admonition.warning { border-left-color: #8a6d1f; }
a:focus-visible, button:focus-visible {
  outline: 2px solid #3d4a57; outline-offset: 2px; }
"""


def write_home() -> None:
    total = len(PAGES) + 2
    text = f"""# Documentação AXIOM-0

**Intent as Contract. Proof as Compiler.** Documentação completa da
linguagem e do protocolo inter-agentes AXIOM-0, no padrão de manual de
linguagem: comece aqui, referência, verificação, governança e o arquivo
completo `AX-*`, indexado e pesquisável. Direção visual do mantenedor:
minimalista, sóbrio, sério.

!!! info "Status honesto, sem maquiagem"
    {STATUS_LINE} Ressalvas declaradas: uma falha operacional de
    latência de cache em WSL `/mnt/c` (`test_phase3`, 5,78ms vs teto de
    5,0ms), workflows de CI ainda não ativados no caminho real,
    linhagem dos zips do Drive não verificável a partir do clone e
    ataque em runtime ao `.cache_secret` não executado. Fonte única:
    [Status e remediação](comece/status.md).

## Como esta documentação está organizada

| Seção | O que contém | Selo predominante |
| :--- | :--- | :--- |
| [Comece aqui](comece/visao-geral.md) | Visão geral, quickstart, status, README, contribuição e segurança | normativo |
| [Linguagem](linguagem/isa-reference.md) | ISA e gramática de cápsulas, dados algébricos, domínios numéricos e fuel, GBNF tipado | normativo |
| [Referência da linguagem e ISA](referencia/spec-v0-9-semantic-draft.md) | Spec semântica v0.9 vigente, primer, gramática GBNF e especificações `AX-*` | normativo / histórico |
| [Verificação formal](verificacao/security.md) | Modelo de segurança, QF_BV bit-preciso, multi-teoria/CEGIS, evals e benchmarks | normativo + evidência |
| [Taint & Capabilities](arquivo/index.md) | Trilha completa da Fase 20: relatórios das rodadas 1–4, prompts de re-auditoria e veredito externo | evidência |
| [Runtime e backends](runtime/autonomous-multi-backend.md) | Backends, FFI/Wasm, async/streams, registry/net/replay, swarm e lens | normativo |
| [Agentes: MCP, LSP e protocolo](agentes/mcp-lsp-query.md) | Interface para agentes, notas operacionais e `llms.txt` | normativo |
| [Governança e auditoria](arquivo/index.md) | `AX-GOV-001`, ADRs, manifesto, paper e auditoria adversarial da v2.0.0 | governança / evidência |
| [Projeto e roadmap](arquivo/index.md) | Plano mestre, blueprint do site e workflows de CI | plano |
| [Arquivo completo AX-*](arquivo/index.md) | Todos os documentos e artefatos do projeto, indexados por fonte | todos os selos |

## Selos de cada página

- **normativo** — spec e documentação vigente da `0.9.0-alpha`.
- **evidência** — relatório, veredito, prompt de re-auditoria ou artefato
  de uma fase; vale pelo que foi executado e declarado.
- **histórico — baseline v2.0.0 quarentenada** — documento anterior ao
  rebaixamento; claims não são o estado atual e a página traz o aviso.
- **plano** — roadmap, blueprint, ADR ou manifesto; intenção registrada,
  não capacidade entregue.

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
    (STAGING / "index.md").write_text(text, encoding="utf-8")


def write_arquivo_index(arquivo_pages: list[dict]) -> None:
    lines = [
        "# Arquivo completo AX-* — índice",
        "",
        "Todos os documentos e artefatos de documentação do repositório,",
        "indexados por fonte, com o selo de cada página. Use a busca do",
        "topo para texto completo (patches e logs brutos ficam fora do",
        "índice de busca, mas estão listados e acessíveis aqui).",
        "",
        f"Status atual: {STATUS_LINE}",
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
