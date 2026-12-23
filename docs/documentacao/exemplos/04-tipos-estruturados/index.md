---
title: Tipos estruturados
tier: example
lang: pt
source: docs/project/04_Exemplos_e_Casos_de_Uso/04_tipos_estruturados.md
html: documentacao/exemplos/04-tipos-estruturados/index.html
---

# Tipos estruturados

Registros, uniões, Decimal com escala e bits: o tipo carrega a semântica que a prova usa.

## 17 — Registro estruturado (CONSTRUCT/PROJECT)

Problema real. Agrupar coordenadas nomeadas e lê-las de volta sem perder a ligação campo↔valor.

```
!AXIOM v0.1 @core

@type #Ponto
  BASE: Record[x: Int64, y: Int64]

@node #soma_coordenadas
  IN: [x: Int64, y: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: x >= 0 AND x <= 1000000 AND y >= 0 AND y <= 1000000
    POST: OUT >= 0 AND OUT <= 2000000
    TEST: [10, 32] => 42
  BODY:
    %ponto = CONSTRUCT #Ponto [x: x, y: y]
    %cx = PROJECT [%ponto, x]
    %cy = PROJECT [%ponto, y]
    %soma = ADD [%cx, %cy]
    RET %soma
```

Verificar: `axiom check examples/casos_de_uso/17_registro_ponto.ax --json` → esperado `PROVED`.

O que a prova garante. O round-trip CONSTRUCT→PROJECT devolve exatamente x e y; a soma é provada nos limites da PRE.

Pontos da linguagem: `@type Record`, `CONSTRUCT`, `PROJECT`.

Experimente. Projete um campo inexistente: a validação estática rejeita antes da prova SMT.

## 18 — União Approved/Rejected tipada

Problema real. Devolver sucesso ou recusa tipados no mesmo canal, sem códigos mágicos misturados ao valor.

```
!AXIOM v0.1 @core

@node #aprovar_limite
  IN: [valor: Int64]
  OUT: Union[Approved: Int64, Rejected: Enum[ForaDoLimite]]
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: valor >= 0 AND valor <= 1000000
    POST: (OUT is Approved(v)) => (v >= 0 AND v <= 1000000)
  BODY:
    %guard = GUARD (valor <= 10000) ELSE RET Rejected.ForaDoLimite
    RET Approved(valor)
```

Verificar: `axiom check examples/casos_de_uso/18_uniao_aprovado.ax --json` → esperado `PROVED`.

O que a prova garante. Fora do limite sai Rejected.ForaDoLimite pelo canal de rejeição; aprovado carrega o valor dentro de [0,1000000] provado na POST condicional.

Pontos da linguagem: `Union`, `Enum`, `GUARD rejeição tipada`, `RET Approved(v)`.

Experimente. Inspecione a POST: (OUT is Approved(v)) =&gt; ... — o contrato fala só do ramo aprovado, como deve ser.

## 19 — Fatura Decimal com imposto

Problema real. Aplicar 10% de imposto sobre subtotal monetário sem erro de ponto flutuante.

```
!AXIOM v0.1 @finance

@node #fatura_com_imposto
  IN: [subtotal: Decimal<2>]
  OUT: Decimal<2>
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: subtotal >= 0.00 AND subtotal <= 100000.00
    POST: OUT >= 0.00 AND OUT <= 110000.00
    TEST: [200.0] => 220.0
  BODY:
    %imposto = DMUL [subtotal, 0.10]
    %total = DADD [subtotal, %imposto]
    RET %total
```

Verificar: `axiom check examples/casos_de_uso/19_decimal_fatura.ax --json` → esperado `PROVED`.

O que a prova garante. Aritmética Decimal&lt;2&gt; (escalada inteira no Z3) prova o total em [0, 110000.00] e o TEST confere centavos exatos.

Pontos da linguagem: `Decimal<2>`, `DMUL/DADD`, `TEST monetário`.

Experimente. Compare com Float64: lá o recibo mostra número+bits; aqui a escala é parte do tipo.

## 20 — Desconto Decimal com DSUB

Problema real. Aplicar 15% de desconto preservando centavos e nunca negativar o preço.

```
!AXIOM v0.1 @finance

@node #preco_com_desconto
  IN: [preco: Decimal<2>]
  OUT: Decimal<2>
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: preco >= 0.00 AND preco <= 100000.00
    POST: OUT >= 0.00 AND OUT <= 100000.00
    TEST: [50.0] => 42.5
  BODY:
    %desconto = DMUL [preco, 0.15]
    %final = DSUB [preco, %desconto]
    RET %final
```

Verificar: `axiom check examples/casos_de_uso/20_decimal_desconto.ax --json` → esperado `PROVED`.

O que a prova garante. DSUB sobre valores provados mantém OUT em [0, 100000.00]; TEST [50.0] =&gt; 42.5 exato.

Pontos da linguagem: `Decimal<2>`, `DMUL+DSUB`.

Experimente. Aumente o fator para 1.5 e veja a POST de não-negatividade deixar de ser provada.

## 21 — Extração de campo por máscara de bits

Problema real. Extrair os 12 bits baixos de um cabeçalho de pacote (0x0FFF) de forma auditável.

```
!AXIOM v0.1 @systems

@node #extrair_campo_bits
  IN: [pacote: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: pacote >= 0 AND pacote <= 65535
    POST: OUT >= 0 AND OUT <= 4095
    TEST: [20736] => 256
  BODY:
    %campo = BAND [pacote, 4095]
    RET %campo
```

Verificar: `axiom check examples/casos_de_uso/21_mascara_bits.ax --json` → esperado `PROVED`.

O que a prova garante. BAND com 4095 prova OUT em [0,4095] para qualquer pacote da PRE; TEST [20736] =&gt; 256 confere o campo.

Pontos da linguagem: `@systems`, `BAND`, `UInt32 Int64 bounds`.

Experimente. Troque a máscara por 255 e confira a nova faixa provada [0,255].
