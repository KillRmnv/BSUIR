# SIMZIS Laboratory Works

This repository contains laboratory works completed for the SIMZIS (Information Security) course. Each lab focuses on different aspects of cryptography and information security.

## Laboratory Work 1: Password Generator and Brute Force Analysis

**File:** `1/SIMZIS1.cpp`

This lab implements:
- Password generator using Cyrillic alphabet and digits (76 characters total)
- Frequency distribution visualization of generated passwords
- Brute force attack time estimation for three scenarios:
  - Server environment
  - Local machine
  - Ideal conditions
- Output of theoretical cracking time in seconds, minutes, hours, and days

## Laboratory Work 2: Table Transposition Cipher

**File:** `2/SIMZIS2.cpp`

This lab implements:
- Table transposition cipher for encryption and decryption
- Input of plaintext, table dimensions (length and width)
- Encryption by reading table columns sequentially
- Decryption by trying all possible table dimensions that match ciphertext length
- Padding with random bytes and asterisks for incomplete blocks

## Laboratory Work 3: Image Encryption

**File:** `3/lw3.docx` (report only — no source code)

This lab involved:
- Encrypting the proposed images with the `EModes.exe` utility using AES and DES in all available modes
- Studying how cipher block size and mode affect security and performance
- Recommendations on choosing an algorithm and mode per image type (computer drawing, diagram, texture, photos with few or many details)

## Laboratory Work 4: Diffie-Hellman Key Exchange

**File:** `4/SIMZIS4.cpp`

This lab implements:
- Diffie-Hellman key exchange protocol
- Primitive root calculation modulo a prime number
- Shared secret computation between two parties (Alice and Bob)
- Verification that both parties compute the same shared secret

## Laboratory Work 5: RSA Cryptosystem with Digital Signatures

**File:** `5/SIMZIS5.py`

This lab implements:
- RSA encryption and decryption system
- Digital signature creation and verification
- Prime number generation using sympy library
- Public exponent selection from Fermat numbers (3, 5, 17, 257, 65537)
- Text-to-number conversion using bit shifting and ASCII values
- Key generation, encryption/decryption, and signing/verification functions

## Laboratory Work 6: Network Firewall Technology

**File:** `lw6.docx` (report, repository root — no source code)

This lab involved:
- Studying network firewall technology
- Creating two virtual machines with Windows 10
- Configuring policies for data reception, exchange, and sharing of common resources

## Laboratory Work 7: OpenSSL Cryptographic Library

**File:** `lw7.docx` (report, repository root — no source code)

This lab involved:
- Installing OpenSSL on a virtual machine or Windows 7/8/10
- Exploring the library's capabilities (using the "?" command)
- Testing the speed of various encryption algorithms
- Creating cryptographic keys
- Performing encryption and decryption of arbitrary files using:
  * Various symmetric algorithms
  * Various asymmetric algorithms
- Hashing various files using different algorithms (including md5 and sha1)
- Creating a self-signed X509 certificate
- Studying the certificate's components and their purpose
- Report contents:
  * Performance testing results
  * Encryption times (comparative evaluation of DES and AES, AES and RSA)
  * Obtained hash values
  * Certificate with component descriptions

## Laboratory Work 8: Network Traffic Analysis with Snort

**File:** `lw8.docx` (report, repository root — no source code)

This lab involved:
- Starting a virtual machine on the main computer and changing the computer name to a unique one
- Installing Snort
- Running Snort in sniffer or logging mode with various detail levels
- Accessing the local network (executing ping, launching browser or explorer, saving a file to the host machine)
- Stopping Snort and determining which IP ports and addresses were accessed
- Using \windows\system32\etc\service to identify used system services
- Viewing the contents of intercepted packets
- Using additional literature to decipher the output header contents
- Report contents:
  * Examples of packets
  * List of detected protocols and services

## Documentation

- `Методические_указания_ЛР_ИБ_Захаров.docx` - Methodical guidelines for the laboratory works (in Russian)
- Reports: `1/Отчёт.odt`, `2/Отчёт.odt`, `4/Отчёт.odt`, `5/Отчёт.odt` (OpenDocument), `3/lw3.docx`, `lw6.docx`, `lw7.docx`, `lw8.docx` (Word)

## Common Features

- Source code is available for Labs 1, 2 and 4 (C++) and Lab 5 (Python); Labs 3, 6, 7 and 8 are report-only
- Visual Studio Code workspace configurations (`.vscode` at the repository root and in `2/`, `4/`, `5/`)
- Build directories with prebuilt binaries where applicable (`2/build/program`, `4/build/SIMZIS4`, `1/a.out`, `1/SIMZIS`)

## Building and Running

Run the commands from the `SIMZIS/` directory. Labs 2 and 4 have VS Code build tasks (`2/.vscode/tasks.json`, `4/.vscode/tasks.json`) that compile with `g++ -g -O0 -std=c++17` into `<lab>/build/program`; Lab 1 has no task of its own and is built with the same flags.

```bash
# Lab 1 (no VS Code task; same flags as the other C++ labs)
mkdir -p 1/build
g++ -g -O0 -std=c++17 -o 1/build/program 1/SIMZIS1.cpp
./1/build/program

# Lab 2 — VS Code task "build" (all *.cpp of the lab folder into build/program)
mkdir -p 2/build
g++ -g -O0 -std=c++17 -o 2/build/program 2/SIMZIS2.cpp
./2/build/program

# Lab 4 — VS Code task "build"
mkdir -p 4/build
g++ -g -O0 -std=c++17 -o 4/build/program 4/SIMZIS4.cpp
./4/build/program

# Lab 5 — Python (VS Code task "Run Python File")
python 5/SIMZIS5.py
```

Labs 3, 6, 7 and 8 have no source code to build, only their reports.

All programs are interactive: Labs 1, 2 and 4 read their input from stdin (password length, phrase, table dimensions, prime number, ...), and Lab 5 prompts for a number to encrypt.

## Requirements

- C++17 compiler (for Labs 1, 2, 4)
- Python 3.x with sympy library (for Lab 5)
- UTF-8 locale support for proper Cyrillic character handling

## Notes

The works demonstrate practical implementation of cryptographic algorithms and protocols, focusing on understanding their mechanics, strengths, and limitations through hands-on coding exercises.
