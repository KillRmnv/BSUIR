# BSUIR Academic Projects Repository

This repository contains academic projects and laboratory works from various
courses at BSUIR (Belarusian State University of Informatics and
Radioelectronics). Each top-level directory corresponds to a subject or
course; run instructions live in the README of each project.

## Directory Structure

- **AIPOS** — Hardware and Software of Networks
  - Lab manuals and lectures (`материалы/`), plus a lab-5 caching HTTP proxy
    in Python (`5 лаба/server.py`, GET cache TTL 60 s)

- **AOIS** — Hardware Support of Intelligent Systems
  - Currently an empty, uninitialized git submodule pointer (no `.gitmodules`);
    no files are present in this checkout

- **EYAZIS** — English Language Processing
  - `1/` — word collocation dictionary desktop app (Python 3.10+, PyQt6,
    spaCy, SQLAlchemy)
  - `2_2/` — Dockerized Flask + PostgreSQL (pgvector) + MinIO information
    retrieval system: TF-IDF search, EN/FR language identification,
    translation, summarization, TTS/STT
  - `Лабораторные работы-20260203/` — course assignment PDFs (labs 1–6)

- **LOIS** — Logical Foundations of Intelligent Systems
  - Fuzzy-logic inference labs in Python (`5_1/`, `5_2/`), SWI-Prolog puzzle
    lab (`LOIS2V2.pl`), Java/Maven lab (`6_1/mrzvis`), NumPy matrix lab
    (`6_2/`), reports as ODT

- **MOIS** — Mathematical Foundations of Intelligent Systems
  - OSTIS semantic-code formalization files: SC-code (`*.scs`) and graphical
    GWF networks (`*.gwf`), plus lecture slides

- **OIIS** — Fundamentals of Image and Signal Processing
  - Six Python labs: recursive FFT, PIL filtering, OpenCV brightness
    adjustment, image segmentation, stereo anaglyph, OpenCV template
    matching on a map

- **OS** — Operating Systems Laboratory Works
  - Five labs: file search in bash, process management (C++ `fork`/`exec`),
    multithreading with semaphores, custom memory manager (CMake/C99),
    FAT-style file system simulator (CMake/C++20)

- **OTIS** — Graph Theory Visualization Tool
  - Qt/C++ (qmake) graph editor: Eulerian cycles, spanning-tree extraction,
    all-paths and shortest-path queries, interactive canvas

- **PBZ** — Three projects
  1. Database design (supplier–parts–projects schema in SQL, `1/`)
  2. Library management system — Micronaut 4 + Thymeleaf web app with
     PostgreSQL stored procedures and Flyway migrations (`PBZ2/`)
  3. Ontology development — OWL/RDF ontologies with SPARQL queries plus a
     Java 17 Jena/Openllet console tool (`PBZ3/`)

- **PPOIS** — Object-Oriented Programming in Software Systems
  - Ten lecture PDFs, four multi-file C++ labs (sets, document management,
    airport simulation, graph with iterators; GoogleTest suites), Java/Maven
    Law Registry System (`PPOIS1/`), JavaFX Customer Processing System
    (`PPOIS2/`)

- **PZIIS** — Information Security
  - Lab 3: code security analysis notes (`3/3.1.md`, `3/3.2.md`) and a
    pure-JDK console app storing accounts with salted PBKDF2 hashes and
    AES/GCM-encrypted card numbers (`3/app/`)

- **SIMZIS** — Information Security Laboratory Works
  - C++/Python crypto labs: password generator and brute-force analysis,
    table transposition cipher, Diffie–Hellman key exchange, RSA with
    digital signatures; docx reports on firewalls, OpenSSL and Snort

- **StatOIV** — Statistical Analysis and Data Processing (СОИВ)
  - Python scripts for weather classification/clustering/regression and
    student-habits analysis, plus `test_task/` — a sales-data research
    assignment (EDA, clustering, forecasting, Jupyter notebook deliverable)

- **TIISPIS** — Technologies of Intelligent Processing in Information Systems
  - OSTIS/SCs knowledge base for the "Science" domain with wit.ai/NIKA
    classification export (`lab1/`), Graphviz semantic-network diagrams
    (`PZ2`–`PZ4.graphviz`)

- **TWIMS** — Probability Theory and Mathematical Statistics (ТВМС)
  - Learning materials only: `лекции.pdf`, `практика.pdf`

- **YAPIS** — Language Processors for Intelligent Systems
  - The PicPro image-language (variant 19): ANTLR4 grammar, C# syntax and
    semantic checkers (.NET 10), language spec, and positive/negative example
    programs; lab 5 (compiler to .NET CIL) planned — see `YAPIS/README.md`

## Common Technologies

- Languages: Python, Java, C++, C#, Bash, Prolog, SQL/SPARQL
- Frameworks and libraries: PyQt6, Flask, Micronaut, JavaFX, Qt, spaCy,
  SQLAlchemy, ANTLR4, NumPy, pandas, scikit-learn, OpenCV, Pillow, matplotlib
- Databases and storage: PostgreSQL (pgvector), SQLite, MinIO, stored
  procedures, Flyway
- Build systems: Maven, CMake, QMake, .NET SDK, Docker Compose
- Testing: GoogleTest (C++ labs), JUnit (Java labs)

## Running Projects

There is no repository-wide build or CI. Each project directory carries its
own README with concrete build/run commands; start with
`<project>/README.md`. Files `*.pdf`, `*.doc`, `*.docx` are stored via
Git LFS — install `git-lfs` before cloning if you need them.

## Notes

All projects are developed for educational purposes as part of BSUIR
coursework. They demonstrate practical implementation of the subjects
covered in the respective courses.
