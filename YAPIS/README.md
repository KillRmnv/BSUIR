# YAPIS — Language Processors for Intelligent Systems

PicPro is a domain-specific image-processing language (variant 19). This repository
contains lab works 2–5 of the course: the ANTLR4 grammar, a syntax checker, a semantic
checker, and examples.

## Repository layout

- `docs/lang.md` — language specification (source of truth); `docs/TASKS.md` — lab
  assignments; `docs/plan_1.md` — lab 5 plan (compiler to .NET CIL)
- `grammar/PicPro.g4` — combined ANTLR4 grammar (no actions), lab 2;
  `grammar/antlr-complete.jar` — ANTLR 4.13.2 (gitignored, download from antlr.org)
- `syntax/` — C# syntax checker (lab 3), owns `syntax/Generated/` (generated parser)
- `semantics/` — C# semantic checker (lab 4), reuses the parser via
  `<Compile Include="../syntax/Generated/**/*.cs">`
- `examples/lang/*.picpro` — 7 clean examples (0 errors); `examples/errors/` — 19
  negative syntax examples in 6 groups; `examples/semerrors/` — 17 negative semantic
  examples in 6 groups (each group directory has its own README)

## Requirements

- .NET SDK 10+ (projects target `net10.0`; NuGet package `Antlr4.Runtime.Standard` 4.13.1)
- Java (any recent JDK) for parser regeneration
- Network access for NuGet restore

## Checking examples

Check scripts live in both `syntax/` and `semantics/` (`check.sh` for bash and
`check.ps1` for PowerShell):

```sh
./check.sh                # clean examples (examples/lang/*.picpro); expect exit 0
./check.sh --errors       # negative examples; exit 1 is EXPECTED here
./check.sh <files...>     # specific files, e.g. ./check.sh ../examples/lang/01_types.picpro
```

Exit codes: 0 — no errors found, 1 — errors found. In `--errors` mode exit 1 is the
expected outcome; success means no `OK (ошибок нет)` lines among the negative files.

**Known issue:** `semantics/check.sh` on clean examples exits 1 —
`07_comprehensive.picpro` currently has 2 semantic errors (SEM007 at line 58,
SEM005 at line 197).

## Regenerating the parser

Run from the `YAPIS/` directory:

```sh
java -jar grammar/antlr-complete.jar -Dlanguage=CSharp -package PicPro.Generated \
  -o syntax/Generated -Xexact-output-dir -visitor grammar/PicPro.g4
```

IMPORTANT: without `-Xexact-output-dir` ANTLR writes into `syntax/Generated/grammar/`,
and old copies at the top level cause duplicate-class build errors. Only `.cs` files are
kept in `Generated/` (regeneration also produces `.tokens`/`.interp`, which are not
kept). After regeneration run both `check.sh` scripts.

## Grammar design notes

- Statement terminator is NEWLINE; there are no semicolons
- `>=` / `<=` are dedicated `GTE` / `LTE` tokens declared before `GT` / `LT`
- Lambdas `'( params? ) -> block'` are allowed only as primary expressions, which
  resolves the `->` conflict with the stream operator
- Struct literals `{R:..,G:..,B:..}` and `{x:..,y:..}` share one grammar rule; the
  color/pixel distinction is semantic
- `::` is the stream epilogue; `:` separates branches
