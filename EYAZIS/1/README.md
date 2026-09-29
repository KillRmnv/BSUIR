# Word Collocation Dictionary — Assignment 3

A PyQt6 desktop application for processing English texts and building a dictionary of
word collocations (multi-word expressions) with lemmas, parts of speech and frequencies.

## Features

- **Load texts** from files: TXT, RTF, PDF, DOCX
- **Process text** to extract lemmas and their parts of speech (spaCy `en_core_web_sm`)
- **Extract collocations** and count how often each one occurs
- **Manage the dictionary**: browse, filter, edit, delete
- **Synthesize collocations** — generate new phrases from random words by POS pattern
- **Benchmark testing** — timing of processing, search and filtering operations
- **Import / export** the dictionary as TXT or CSV
- **Terminology** reference and in-app help tabs

## Requirements

- Python 3.10+
- PyQt6
- spaCy with the `en_core_web_sm` model
- SQLAlchemy
- pdfplumber, python-docx, striprtf

### Dependency note (read before installing)

The dependency file in this directory is named **`requiremnts.txt`** (the filename typo is
present on disk and is kept as-is):

```bash
pip install -r requiremnts.txt
```

There is **no** `requirements.txt` file, so any instructions that mention that name will fail.

Of the 13 packages listed in `requiremnts.txt`, only 6 are actually imported by the code:

| Used | Declared but unused |
|------|---------------------|
| `PyQt6`, `spacy`, `SQLAlchemy`, `pdfplumber`, `python-docx`, `striprtf` | `nltk`, `lemminflect`, `pandas`, `tqdm`, `rich`, `wordfreq` |

The unused ones are declared only; installing them is harmless but not required.

## Supported input formats

| Extension | Reader | Status |
|-----------|--------|--------|
| `.txt` | `readers/txt_reader.py` | works |
| `.rtf` | `readers/rtf_reader.py` (`striprtf`) | works |
| `.pdf` | `readers/pdf_reader.py` (`pdfplumber`) | works |
| `.docx` | `readers/doc_reader.py` (`python-docx`) | works |
| `.doc` | `readers/doc_reader.py` | **declared, but fails at runtime** |

`.doc` is listed in `DocReader.supported_extensions` and in the file-dialog filters, but the
implementation uses `python-docx`, which only understands the modern OOXML `.docx` format.
Legacy binary `.doc` files therefore make `DocReader.read()` raise an `IOError` as soon as
`python-docx` fails to parse them. Use `.docx` (or convert the file first).

## Setup

1. Clone the repository and enter `EYAZIS/1/`.

2. Create and activate a virtual environment:

```bash
python -m venv venv
source venv/bin/activate   # Linux/macOS
# or
venv\Scripts\activate      # Windows
```

3. Install the dependencies (note the filename):

```bash
pip install -r requiremnts.txt
```

4. Download the spaCy model:

```bash
python -m spacy download en_core_web_sm
```

## Running

Both entry points work from `EYAZIS/1/`:

```bash
python run.py
```

```bash
python -m word_collocation_dict.main
```

## User guide

### Important note

**The database is wiped on every application start** — `MainWindow.__init__` calls
`db.clear_all_dictionary()` (`word_collocation_dict/ui/main_window.py:97`). The SQLite file
`collocation_dict.db` is recreated/emptied each launch, so use **Export** to keep your
results.

### Tab "File Loading" (Загрузка файла)

1. **Choose a file**: click *Open file* in the toolbar or *Browse...* on the tab
2. **Load**: click *Load file* — the text appears in the text area
3. **Edit**: adjust the text if needed
4. **Process**: click *Process text* at the bottom of the tab — words and collocations are
   added to the dictionary (this runs in a `QThread` so the UI does not freeze)

### Tab "Dictionary" (Словарь)

Browse and manage the extracted words.

**Filters:**
- **Search** — prefix filter on the lemma (applied live as you type)
- **Part of speech** — `NOUN`, `VERB`, `ADJ`, `ADV`, `PROPN`
- **Collocation count** — exact number of collocations attached to the word

**Word actions:**
- **Add word** — dialog to add a lemma manually: enter the lemma, pick a POS from
  `NOUN, VERB, ADJ, ADV, PROPN`; duplicates are rejected
- Select a word to see its collocations
- Double-click a cell to edit the lemma or POS
- **Delete word** — removes the word and all of its collocations

**Collocation actions:**
- **Add collocation** — dialog for a new phrase (e.g. `buy a book`):
  - if the collocation already exists, its frequency is incremented by 1
  - spaCy identifies the content words (nouns, verbs, adjectives, adverbs); function words
    (articles `a/the`, prepositions, …) are filtered out automatically
  - for each new word a POS dialog opens (you can accept spaCy's suggestion or choose
    another POS)
  - a specific word can be skipped with *Skip*
- **Delete collocation** — removes the selected collocation

Deleting a word also deletes all collocations that reference it.

### Tab "Synthesis" (Синтез)

Generate new collocations:

1. Load lemmas into the morphological dictionary:
   - *Load from current text* — from the text on the *File Loading* tab
   - *Load from dictionary* — from the words already in the database
2. Click *Synthesize collocation*
3. The result appears in the field below

### Tab "Testing" (Тестирование)

Three built-in benchmarks (`word_collocation_dict/benchmark/performance_tester.py`):

- **Text processing test** — timings on texts of different lengths
- **Search test** — speed of word lookup and collocation retrieval
- **Filter test** — speed of POS filtering and text filtering

Results are printed with millisecond precision.

### File operations (menu "File")

Available in the toolbar via the **«Файл ▼»** button:

- **Import dictionary** — load a dictionary from a file (replaces the current one)
- **Add to dictionary** — merge a dictionary file into the current one
- **Export dictionary** — save the current dictionary (TXT, CSV)
- **Clear dictionary** — delete all words and collocations

### Tab "Terminology" (Терминология)

A glossary of linguistic terms: lemma, lexeme, word form; parts of speech
`NOUN, VERB, ADJ, ADV, PROPN`; collocation, frequency, synthesis.

### Tab "Help" (Помощь)

A short in-app usage reminder.

## Project structure

```
EYAZIS/1/
├── run.py                        # launcher (adds project root to sys.path)
├── requiremnts.txt               # dependencies — filename typo preserved on disk
├── collocation_dict.db           # SQLite database (wiped at each launch)
├── word_collocation_dict.zip     # archive copy of the package
├── 1.txt, test.txt, test.pdf     # sample input files
├── README.md
├── report/                       # assignment deliverable:
│   ├── eyazis.docx               #   the written report (DOCX)
│   ├── *.png, фулл, …            #   diagrams and screenshots (several files are
│   │                             #   PNG data without a .png extension)
│   └── .$…обработка тексиа.drawio.bkp  # draw.io backup
└── word_collocation_dict/
    ├── __init__.py
    ├── main.py                   # application entry point (QApplication)
    ├── benchmark/                # performance testing
    │   ├── __init__.py
    │   └── performance_tester.py
    ├── database/                 # SQLAlchemy models / DB access
    │   ├── __init__.py
    │   └── models.py
    ├── processors/               # text processing
    │   ├── __init__.py
    │   ├── text_processor.py     # lemma + POS extraction (spaCy)
    │   └── synthesizer.py        # collocation synthesis by POS patterns
    ├── readers/                  # per-format file readers
    │   ├── __init__.py
    │   ├── base_reader.py
    │   ├── txt_reader.py
    │   ├── rtf_reader.py
    │   ├── pdf_reader.py
    │   ├── doc_reader.py         # .doc + .docx (python-docx only — see formats above)
    │   └── reader_factory.py
    ├── storage/                  # import / export
    │   ├── __init__.py
    │   ├── interfaces.py
    │   ├── exporters.py          # TXT + CSV exporters
    │   ├── importers.py
    │   └── factory.py
    └── ui/                       # GUI
        ├── __init__.py
        ├── ui_controller.py      # toolbar, «Файл ▼» menu, help/terminology tabs
        ├── main_window.py        # window, tab bar, QThread processing
        └── mixins/
            ├── __init__.py
            ├── file_tab_mixin.py         # "File Loading" tab
            ├── dictionary_view_mixin.py  # dictionary browsing and filtering
            ├── dictionary_edit_mixin.py  # add/remove words and collocations
            ├── dictionary_tab_mixin.py   # combined (view + edit)
            ├── synthesizer_tab_mixin.py  # "Synthesis" tab
            └── storage_mixin.py          # import / export / clear
```

All eight packages (`word_collocation_dict` itself and `benchmark`, `database`,
`processors`, `readers`, `storage`, `ui`, `ui/mixins`) contain `__init__.py`.

## Architecture

The application follows a separation-of-concerns design:

- **Mixins** (`ui/mixins/`) — each owns one feature:
  - `FileTabMixin` — file loading and text processing
  - `DictionaryViewMixin` — browsing, filtering, rendering the dictionary
  - `DictionaryEditMixin` — adding/deleting words and collocations
  - `DictionaryTabMixin` — combined mixin (inherits View and Edit)
  - `SynthesizerTabMixin` — collocation synthesis
  - `StorageMixin` — import / export / clear
- **PerformanceTester** (`benchmark/`) — a standalone benchmarking class
- **MVC-like layout**:
  - Model: `database/models.py`
  - View: `ui/`
  - Controller: logic in the mixins and `main_window.py`

## Implementation notes

- **Threading** — text processing runs in a `QThread` (`ProcessingThread` in
  `ui/main_window.py`) so the UI never blocks
- **Live filtering** — dictionary filters are applied in real time
- **Modular format support** — adding a new file format means adding one reader class and
  registering it in `reader_factory.py`
- **Export formats** — `.txt`/`.text` and `.csv` (see `storage/exporters.py`)

## License

MIT. Note that there is **no `LICENSE` file** in this project (or anywhere in `EYAZIS/`);
the MIT intent is stated here only.
