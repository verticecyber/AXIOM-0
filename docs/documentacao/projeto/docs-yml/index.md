---
title: docs.yml.txt
tier: archive
lang: pt
source: docs/project/ci-workflows/docs.yml.txt
html: documentacao/projeto/docs-yml/index.html
---

# docs.yml.txt

```
# Deploy Documentation (GitHub Pages) — migração quando workflows forem ativados
#
# Estado atual (2026-12-13): Pages serve branch main, pasta /docs, e o
# HTML da documentação é gerado localmente por
# scripts/build_documentacao.py e commitado em docs/documentacao/
# (fallback declarado, porque o GitHub App não tem permissão
# `workflows` para ativar este arquivo no caminho real).
#
# Migração: o mantenedor copia este arquivo para
# .github/workflows/docs.yml (sem .txt), commita com a própria conta e
# troca a source do Pages para "GitHub Actions". A partir daí o build
# roda no CI a cada push em main e docs/documentacao/ commitado pode
# ser removido do repositório.
name: Deploy Documentation (GitHub Pages)
on:
  push: {branches: ["main"]}
permissions: {contents: read, pages: write, id-token: write}
jobs:
  build-and-deploy:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: {python-version: "3.11"}
      - run: pip install mkdocs-material
      - name: Build complete documentation (strict)
        run: python3 scripts/build_documentacao.py --output site/documentacao
      - name: Assemble site root (landing + assets + docs)
        run: |
          cp docs/index.html site/index.html
          cp -r docs/assets site/assets
          touch site/.nojekyll
      - uses: actions/upload-pages-artifact@v3
        with: {path: site}
      - uses: actions/deploy-pages@v4
```
