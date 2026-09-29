# LOIS — Logical Foundations of Intelligent Systems (Логические основы интеллектуальных систем)

Course labs. Group 321701: Romanov K.V. et al.

## Contents

### `5_1/` — Lab 1: forward fuzzy inference (variant 3)
Python implementation of direct fuzzy inference with the boundary-product t-norm (min) and
Łukasiewicz implication `min(1, 1 - a + b)`.
- `main.py` — entry point (`FuzzyKBProcessor`: read KB → parse → infer → write results)
- `parser.py` — fuzzy KB parser; `inference.py` — `FuzzyInferenceEngine`
- `grammar.py` — `GrammarValidator` checking KB format against a formal grammar (uses `regex`)
- `test1..4.txt` — input KBs; `test*_result.txt` — generated outputs (`precision=` supported)
- `report/` — draw.io diagrams of every function + report `.odt` files
- Run from inside the directory (test paths are relative): `python main.py`

### `5_2/` — Lab 2: reverse fuzzy inference (variant 4)
Inverse fuzzy inference based on fuzzy composition
`min({1} ∨ {sum({max({0} ∨ {xi+yi-1})|i})})`; solves for input vectors given an output set
via branch-and-bound over intervals with `eps`/`precision` settings (`inference.py`).
Same module layout as `5_1` (`main.py`, `parser.py`, `grammar.py`, `report/`).
- Run from inside the directory: `python main.py` (processes `test1,2,4,5.txt`)

### `6_1/mrzvis/` — Java/Maven pipeline simulation (lab variant 6)
Interactive tick-by-tick simulation of a computing pipeline: integer quotient of pairs of
4-bit numbers by non-restoring division (without restoring the partial remainder).
- `pom.xml` — artifactId `lois`, groupId `com.bsuir.lois`, Java 21, JUnit 4.11, lanterna 3.1.1
- `com.bsuir.App` — main class; `Pipeline`/`Stage`/`PipelineManager` — pipeline engine;
  `ConsoleIO` — console I/O and tabular state output; `Pair`/`BinaryNumber`/`Config` — data/config
- Build & test: `mvn test`; no exec plugin configured — run compiled main with
  `mvn compile` then `java -cp target/classes com.bsuir.App`

### `6_2/` — fuzzy matrix computation & data-graph timing (NumPy)
- `2.py` — computes fuzzy matrix `C` (Łukasiewicz implication/conjunction, t-norms) from random
  matrices `A, B, E, G`; traces the computation graph layer by layer (operation ranks,
  `L_sum`, `L_avg`, parallelism degree `D = L_sum / L_avg`). Interactive: asks operation
  times on stdin — run `python 2.py` (needs `numpy`)
- `2.gwf` — accompanying graph in GWF 2.0 XML format (SCg-style graph)

### Prolog
- `LOIS2V2.pl` — SWI-Prolog, lab 2 variant 13: the "tracks" puzzle — swap stars and circles
  on an 8-position graph by moving pieces along `road/2` links into free cells.
  Run: `swipl LOIS2V2.pl`, then query `solve.` (prints each move)

### Reports
- `LOIS1ROMANOV.odt`, `LOIS_lab2_report_draft.odt` — lab reports
