# Lab 3.1 — Account records in RAM (hash + cipher)

Pure-JDK console application (no dependencies).
`username`/`note` are stored in the clear; `password` is stored only as
salt + hash (PBKDF2WithHmacSHA256); the card number is stored only as
ciphertext (AES/GCM). Secret plaintext is never persisted, and `char[]`
buffers are wiped with `Arrays.fill` in a `finally` block.

## Build and run (Arch and Void alike)

Only a JDK 17+ is required (tested on 21):

```bash
chmod +x run.sh
./run.sh              # interactive menu
./run.sh --build-only # compile only
./run.sh --demo       # 3 demo records; takes all 3 heap dumps itself and exits
./run.sh --stress 10000
```

Sources are compiled to `./out` (gitignored); `run.sh` uses
`javac -encoding UTF-8`.

Void Linux (QEMU VM):

```bash
sudo xbps-install -Su
sudo xbps-install openjdk21
./run.sh
```

## Three dumps for the report (task item 4)

Option A — demo mode (the application takes the dumps itself):

```bash
./run.sh --demo
# output: "=== DEMO MODE (pid=NN) ===", then
# "Снимаю дамп dumps/after_create.hprof ..." (and after_update / after_delete),
# finally "=== DEMO DONE ===" — the process exits.
# Ready-made files: dumps/after_create.hprof, dumps/after_update.hprof,
# dumps/after_delete.hprof
```

Option B — manual dumps, only in interactive mode (the process stays alive
while the menu is open):

```bash
./run.sh            # terminal 1, note the PID from "PID процесса: ..."
jcmd <pid> GC.heap_dump dumps/interactive.hprof   # terminal 2
jmap -histo <pid> | head -30   # class histogram for the report
jstat -gc <pid> 1000           # GC metrics
```

Note: `*.hprof` is listed in `.gitignore`, so a fresh clone has no ready-made
dumps — regenerate them with `./run.sh --demo`. The `dumps/` directory also
holds Eclipse MAT index artifacts (`*.index`, `*.threads`).

Analysis (on the host, not in a headless VM): Eclipse MAT / VisualVM —
search for `app.UserRecord`, verify the absence of plaintext passwords/cards
(search for strings `S3cret`, `4111`), and confirm that only hashes/ciphertext
are present.

## What to put in the report

1. Problem statement. 2. Application description (model, menu).
3. Code security analysis: `char[]` + wipe, salted PBKDF2 with 210k
   iterations, AES/GCM (not ECB), key via `KeyGenerator` + `SecureRandom`,
   input validation, constant-time comparison, wiping on update/delete, no
   secrets in logs/`toString`/exceptions. 4. Memory/CPU (`jstat`,
   `MemoryMXBean`, stress mode). 5. Analysis of the three dumps (table:
   what was searched → what was found).

See also the sibling task notes: [`../3.1.md`](../3.1.md) (code security
analysis), [`../3.2.md`](../3.2.md) (assessment methodology) and
[`../queries.md`](../queries.md) (jcmd / IDEA memory-view snippets).
