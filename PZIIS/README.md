# PZIIS — Information Security (ПЗИИС)

Coursework for the Information Security discipline. Current content is
lab 3 — code security analysis of a developed application:

- [`3/3.1.md`](3/3.1.md) — Part 1: security analysis of the application's code
- [`3/3.2.md`](3/3.2.md) — Part 2: methodology for assessing code security
- [`3/queries.md`](3/queries.md) — snippets for inspecting JVM memory
  (IDEA memory view, finding the Java process, `jcmd GC.heap_dump`)
- [`3/app/`](3/app/) — the application under analysis: a pure-JDK console
  program that stores account records in RAM, keeping passwords only as
  salted PBKDF2 hashes and card numbers only as AES/GCM ciphertext

```bash
cd 3/app
./run.sh            # interactive menu
./run.sh --demo     # demo scenario; takes its own heap dumps and exits
./run.sh --stress   # load test
```

See [`3/app/README.md`](3/app/README.md) for details. The `3/app/dumps/`
directory holds heap dumps (`*.hprof`, gitignored) together with Eclipse MAT
index artifacts (`*.index`, `*.threads`).
