---
title: release.yml.txt
tier: archive
lang: pt
source: docs/project/ci-workflows/release.yml.txt
html: documentacao/projeto/release-yml/index.html
---

# release.yml.txt

```
name: Release Wheel & Assets
on:
 push:
 tags: ["v*"]
permissions: {contents: write}
jobs:
 release-artifacts:
 runs-on: ubuntu-latest
 steps:
 - uses: actions/checkout@v4
 - uses: actions/setup-python@v5
 with: {python-version: "3.11"}
 - run: pip install build wheel setuptools && python setup.py sdist bdist_wheel && pip install . && python -B -m unittest discover -s tests -p "test_*.py" -v
 - uses: softprops/action-gh-release@v2
 with: {files: "dist/*"}
```
