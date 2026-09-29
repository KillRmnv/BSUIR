# EYAZIS/2_2 — Information Retrieval System (EN/FR)

Dockerized Flask + PostgreSQL (pgvector) + MinIO information retrieval system with
TF-IDF search, EN/FR language identification, dictionary + NMT translation, extractive
summarization, and offline speech synthesis/recognition. Vanilla-JS frontend is served
directly by Flask (no build step).

## Quick start

```bash
docker compose up --build
```

(`docker-compose up --build` also works.)

App: <http://localhost:5000>. On first start the container waits for PostgreSQL, runs all
migrations, seeds the translation dictionary, then indexes the corpus if the database is
empty.

## Services and ports

| Service | Image | Ports | Credentials |
|---------|-------|-------|-------------|
| `app` | built from `Dockerfile` | `5000` → Flask | — |
| `db` | `pgvector/pgvector:pg16` | `5432` → PostgreSQL | `ir_user` / `ir_password`, DB `ir_system` |
| `minio` | `quay.io/minio/minio` | `9000` (S3 API), `9001` (web console) | `minioadmin` / `minioadmin`, bucket `documents` |

Reset everything: `docker compose down -v && docker compose up --build`.

## Architecture

The backend is **packaged**, not flat. Everything runs with `backend/` as the import root
(`WORKDIR /app`, `COPY backend/ .`):

```
backend/
├── app.py              # create_app(): Flask app, blueprint registration, error handlers
├── start.sh            # entrypoint: wait for PG → migrate → seed dictionary → run app
├── requirements.txt
├── controllers/        # HTTP layer (blueprints)
│   ├── search.py  documents.py  lang_detection.py  watcher.py  admin.py
│   ├── translation.py  summarization.py  tts.py  stt.py
├── services/           # business logic (document, search, init, lang, translation,
│   │                   # summarization, tts, stt, watcher, errors)
├── search/             # document_processor (TF-IDF, VOCAB/IDF), search_engine, evaluator
├── data/               # database_manager.py, migrate.py, migrations/*.sql, stt_commands.json
├── storage/            # s3_client.py — MinIO object storage
├── doc_loader/         # document_loader.py — extension-based text extraction
├── lang_detection/     # EN/FR identification (ngram, alphabet, neural) + corpus builders
├── translator/         # dictionary engine, NMT (Helsinki-NLP/opus-mt-en-fr), POS, syntax
├── summarizer/         # summary_engine.py — 'extraction' and 'textrank'
├── watcher/            # watch_handler.py — server side of file-watcher events
├── tts/                # Piper (primary) + eSpeak-NG (fallback)
└── stt/                # Vosk (EN/FR) + command matcher
```

Startup sequence (`backend/start.sh`): `pg_isready` loop → `python /app/data/migrate.py` →
`python /app/translator/seed_dictionary.py` → `python /app/app.py`.

Frontend: 10 static HTML pages under `frontend/` — `index`, `upload`, `documents`,
`metrics`, `classify`, `summarize`, `translate`, `tts`, `stt`, `help` — plus `css/` and
`js/`. Flask serves them with `static_folder="frontend"` and `static_url_path=""`.

## Corpus

- `documents/` (project root) — **15 English `.txt` files** (~7800 words total). The
  Dockerfile copies them to `/app/documents`, and `services/init_service.py` indexes them
  from `os.path.join(base_dir, "documents")` on first start when the DB has no documents.
- `documents_fr/` — **6 French `.txt` files**. They are `COPY`'d into the image at
  `/app/documents_fr` but **no Python code references `documents_fr`**, so they are never
  auto-loaded; upload them through the UI if you need them.
- Running `python backend/app.py` **outside Docker indexes nothing**: the code resolves the
  corpus relative to `backend/` and looks for `backend/documents/`, which does not exist.

## Storage model

| Store | Holds |
|-------|-------|
| PostgreSQL | metadata, embeddings, vocabulary/IDF, dictionaries, watcher clients, summaries |
| MinIO (bucket `documents`) | the actual document text/files, referenced by `documents.s3_key` |

Migration `006_s3_key` added `s3_key`; migration `008_drop_content` dropped the
`documents.content` column — content lives in MinIO only. (`GET /api/documents/<id>/download`
fetches bytes from S3 and falls back to `content` only for rows that still have it.)

## Key constraint: `vector_dim = 5000`

The vector dimension is hardcoded in four places and **must stay in sync**:

| Location | Line |
|----------|------|
| `backend/app.py` | 21 |
| `backend/search/search_engine.py` | 21 |
| `backend/data/migrations/001_init.sql` | 13 and 20 |
| `backend/watcher/watch_handler.py` | 75 |

## Vocabulary / IDF

`VOCAB` and `IDF` are module globals in `backend/search/document_processor.py`. They are
**persisted in PostgreSQL** (migration `002_vocab_idf`) and loaded back on startup in
`backend/app.py:68-73`. They are rebuilt from the corpus **only when the documents table is
empty** (`services/init_service.py::ensure_corpus`), otherwise the saved values are reused.

## API reference

40 routes are declared across `backend/controllers/*.py` (plus the two static-file routes
`/` and `/<path>`).

### Search, metrics, statistics — `controllers/search.py`

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/api/search` | Vector search — `{query, top_k}` |
| POST | `/api/metrics` | Evaluate search quality from `{queries_results}` |
| GET | `/api/stats` | Document count |

### Documents — `controllers/documents.py`

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/api/documents` | List indexed documents |
| GET | `/api/documents/<id>` | Document detail, optional `?query=` for highlighting |
| DELETE | `/api/documents/<id>` | Delete a document |
| GET | `/api/documents/<id>/download` | Download the original text (from MinIO) |
| POST | `/api/upload` | Index raw text — `{title, content}` |
| POST | `/api/upload-file` | Upload a file (`.txt .md .log .csv .pdf .docx .html .htm .rtf`) |

### Language identification — `controllers/lang_detection.py`

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/api/lang/status` | Is the model trained? + metadata |
| POST | `/api/lang/train` | Train all three methods from `training/*.txt` |
| POST | `/api/lang/classify` | Classify one file upload or JSON `{text}` |
| POST | `/api/lang/classify-batch` | Classify all `test_html/` docs, return accuracy |

### Translation — `controllers/translation.py`

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/api/translate` | Rule/dictionary EN→FR translation |
| POST | `/api/translate-nmt` | Neural MT (`Helsinki-NLP/opus-mt-en-fr`) |
| POST | `/api/translate/pos` | POS tagging for `{text, lang}` |
| POST | `/api/translate/parse` | Syntax parse for `{text, lang}` |
| GET | `/api/translate/dict` | List dictionary entries (`limit`/`offset`) |
| POST | `/api/translate/dict` | Add one entry |
| GET | `/api/translate/dict/search` | Search entries (`?q=`) |
| POST | `/api/translate/dict/bulk` | Bulk add `entries` |
| POST | `/api/translate/dict/bootstrap` | Seed/rebuild the dictionary |
| POST | `/api/translate/dict/delete` | Delete an entry by `id` |
| POST | `/api/translate/freq` | Frequency list for a text |
| POST | `/api/translate/export` | Export translation as `.txt` attachment |

### Summarization — `controllers/summarization.py`

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/api/summarize` | Summarize raw text — `{text, method, n_sentences, lang}` |
| POST | `/api/summarize-doc` | Summarize a stored document — `{doc_id, method, n_sentences}` |

`method` must be `extraction` (TF-IDF sentence extraction) or `textrank` (default).

### TTS — `controllers/tts.py`

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/api/tts/status` | Engine availability (Piper / eSpeak-NG) |
| GET | `/api/tts/voices` | Voice list |
| POST | `/api/tts/detect-lang` | Detect language of `{text}` |
| POST | `/api/tts/synthesize` | Synthesize — `{text, voice, lang, rate, volume, pitch, engine}` |

### STT — `controllers/stt.py`

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/api/stt/status` | Engine availability (Vosk models) |
| GET | `/api/stt/commands` | List voice commands |
| POST | `/api/stt/commands` | Update the command set |
| POST | `/api/stt/commands/reset` | Restore defaults (`data/stt_commands.json`) |
| POST | `/api/stt/recognize` | Recognize an uploaded WAV — form fields `wav`, `lang`, `doc_id` |

### File watcher — `controllers/watcher.py`

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/api/watch-event` | Receive create/modify/delete events from clients |
| GET/POST | `/api/watch-clients` | List / register watcher clients |

### Admin — `controllers/admin.py`

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/api/init-db` | Run migrations + (re)load the corpus |
| GET | `/api/help` | Theory glossary (TF-IDF, cosine, precision/recall/F1, …) + navigation guide |

## Language detection (EN vs FR)

Implemented in `backend/lang_detection/`. Three methods, final answer by majority vote
(`lang_methods.classify_text_all`, `agreed` = all three agree):

- **N-gram** — Cavnar & Trenkle out-of-place distance on char 1–5 profiles (`lang_ngram.py`)
- **Alphabet** — French diacritics + marker words with a tuned threshold (`lang_alphabet.py`)
- **Neural** — LogisticRegression over char TF-IDF 1–5 (`lang_detect.py`; needs scikit-learn)

Profiles live in `lang_detection/lang_profiles/`; the neural `.pkl` is gitignored and
retrained automatically. `lang_text.py` extracts `<body>` text and keeps FR-aware
characters — separate from the English-only search text cleaner.

Training/test corpora are generated offline (deterministic, seed 7):

```bash
cd backend
python -m lang_detection.build_lang_corpus      # → lang_detection/training/{en,fr}.txt + test_html/
python -m lang_detection.train_lang_model train # needs scikit-learn (present in the Docker image)
python -m lang_detection.train_lang_model batch # per-method accuracy + confusion + ms/doc
```

Run these as modules from `backend/`; invoking the scripts directly from
`backend/lang_detection/` fails with `ModuleNotFoundError: No module named 'lang_detection'`.
On the host, `train`/`batch` also require `scikit-learn`, `spacy`, `nltk` to be installed.

The same classification runs inside Docker via `/api/lang/*`. Model training also happens
automatically at startup if the profiles are missing (`services/init_service.py::ensure_lang_model`).

## Speech: TTS and STT

- **TTS** (`backend/tts/`): offline synthesis with **Piper** (neural, primary) and
  **eSpeak-NG** (formant, fallback). Voices are downloaded at image build time to
  `/app/tts_models` (`fr_FR-siwis-medium`, `fr_FR-tom-medium`, `en_US-amy-medium`,
  `en_US-lessac-medium`). UI page: `frontend/tts.html`.
- **STT** (`backend/stt/`): **Vosk** models `vosk-model-small-en-us-0.15` and
  `vosk-model-small-fr-0.22` downloaded to `/app/vosk_models` at build time. Decoding is
  constrained to the command vocabulary in `backend/data/stt_commands.json` (EN + FR
  phrases, editable through `POST /api/stt/commands`). UI page: `frontend/stt.html`.

## Translation

`backend/translator/` provides two paths:

- **Dictionary/rule engine** (`translator/translation_engine.py`, `translator/dictionary.py`)
  — word-by-word EN→FR with POS agreement (articles, gender, plural), a seeded dictionary
  (`seed_dictionary.py`, target 30000+ entries, run by `start.sh`), plus a phrase dictionary
  for multi-word expressions (table from migration `007`).
- **Neural MT** (`nmt_engine.py`) — `Helsinki-NLP/opus-mt-en-fr`, downloaded at image build.

Dictionary tables are partitioned by POS group and use `pg_trgm` for fuzzy search
(migration `009`). UI page: `frontend/translate.html`.

## Summarization

`backend/summarizer/summary_engine.py` — extractive summaries, two methods:
`extraction` (TF-IDF sentence scoring) and `textrank` (default). A summary is also
generated at index time and stored in `documents.summary` (migration `003`).
UI page: `frontend/summarize.html`.

## File watcher

`file_watcher/` is a standalone CLI client that monitors a local directory and pushes
create/modify/delete events to `/api/watch-event` for automatic re-indexing.

```bash
cd file_watcher
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt     # watchdog, requests
python watch_client.py /path/to/dir
```

`venv/` is gitignored (repo `.gitignore` has `venv/`), so the environment must be created
locally. The watcher venv is independent of the backend.

| Flag | Description | Default |
|------|-------------|---------|
| `directory` | Directory to monitor (required) | — |
| `-s, --server` | IR server URL | `$IR_SERVER_URL` or `http://localhost:5000` |
| `-c, --client-id` | Unique client identifier | hostname |
| `-r, --recursive` | Watch subdirectories recursively | off |
| `-e, --ext` | Comma-separated extensions | `.txt,.md,.pdf,.docx,.html,.rtf,.csv,.log` |
| `-d, --debounce` | Debounce interval (seconds) | `2.0` |
| `-f, --state-file` | State file path | `<dir>/.watch_state.json` |
| `--no-register` | Skip client registration on startup | off |

The client keeps `.watch_state.json` (`{path: {mtime, size}}`) and on startup sends only
the diff (new → `created`, changed → `modified`, missing → `deleted`); during runtime
`watchdog` delivers live events. Server side: `backend/watcher/watch_handler.py`.

`test_documents/` contains six `.txt` files you can point the watcher at for a quick test.

## Development notes

- **Style guide**: [`CODESTYLE.md`](CODESTYLE.md) — imports only at the top of the file,
  blueprint `errorhandler` instead of per-route try/except, PostgreSQL for
  metadata/indexes and S3 (MinIO) for document texts (never `TEXT NOT NULL` columns),
  4-space indents, 120-char lines, Python 3.11+, type hints on public functions.
- **No test suite, no linter, no formatter is configured** — no `pytest`/`ruff`/`flake8`
  config and no `tests/` directory exist. Verify changes by running the app manually.
- The Docker image (`Dockerfile`) is Python 3.11-slim and pre-downloads: spaCy
  `en_core_web_sm` + `fr_core_news_sm`, the NMT model, NLTK data, Piper voices, Vosk
  models, and installs `espeak-ng` and `postgresql-client`.
- Database credentials are set in `docker-compose.yml` and read by the app via `DB_HOST`,
  `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`; MinIO via `MINIO_*` variables.
- Migrations are plain numbered SQL files in `backend/data/migrations/` run by the custom
  runner `backend/data/migrate.py` (tracked in the `schema_migrations` table) — not Alembic.
  Current set: `001_init`, `002_vocab_idf`, `003_file_watchers`, `004_add_lang`,
  `005_translation`, `006_s3_key`, `007_phrase_dictionary`, `008_drop_content`,
  `009_dictionary_partitioning`.

## Report (`EYAZIS_report/`)

LaTeX course report (`course_report.tex`) with PlantUML diagrams — including
`architecture_stt/tts`, `sequence_stt/tts/translate`, `sequence_summarize*`,
`sequence_lang_*`, `db_schema`, `architecture`.

```bash
cd EYAZIS_report

# PDF (needs TeX Live + graphviz; run twice for cross-references, or use latexmk)
pdflatex -interaction=nonstopmode course_report.tex
pdflatex -interaction=nonstopmode course_report.tex
# latexmk -pdf course_report.tex     # auto-runs until stable
# latexmk -C                         # clean aux files

# Regenerate diagrams (sources in plantuml/, PNGs in png/)
java -jar /path/to/plantuml.jar -tpng plantuml/*.puml -o png/
```
