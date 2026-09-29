# PPOIS Course Repository

This repository contains educational materials, lab works, and course projects for the PPOIS (Object-Oriented Programming in Software Systems) course.

## Contents

### Lecture Materials
- Basic OOP concepts
- Abstract data types
- Memory management
- Modularity
- Fault tolerance in software systems
- Generic programming
- Structure of standard class library
- Functional programming style
- Multitasking programming
- Automata-based programming (`10. Автоматное программирование.pdf`)

### Laboratory Works

#### Lab 1: Set Implementation in C++
Implementation of set operations with custom Element and Set classes.
- Element class definition
- Set class with operations (+, *, -, etc.) and power set functionality
- Supporting files: input handling, UI, test files

#### Lab 2: Document Management System in C++
C++ application for managing documents with employee roles and workflows.
- Employee hierarchy with different roles (Administrator, Bookkeeper, Lawyer, etc.)
- Document workflow management
- JSON serialization/deserialization
- Comprehensive test suite

#### Lab 3: Airport Simulation in C++
Object-oriented simulation of airport operations.
- Classes: Aircraft, Airline, Airport, Flight, Passenger, Baggage, etc.
- Various airport zones and services (Security, Maintenance, Gate control)
- Time management with SysDate class

#### Lab 4: Graph Implementation in C++
Generic graph implementation with iterator patterns.
- Graph class with adjacency list representation
- VertexIterator, EdgeIterator and EdgeIncedentIterator for traversal
- GraphTest.cpp (GoogleTest) for verification


#### PPOIS 1: Law Registry System (Java)
State machine-based application for managing legal cases and investigations.
- Built with Maven (report: `PPOIS1/report.md`)
- Uses JSON for data persistence
- Implements state machine pattern for different departments:
  - Control Centre
  - Enforcement Department
  - HR Department
  - Investigation Department
  - Police
  - Public Safety Department
- Features: Case management, suspect tracking, law registry, department workflows

#### PPOIS 2: Customer Processing System (JavaFX)
Desktop application for customer data management.
- Built with JavaFX for GUI (report: `PPOIS2/Report.md`, with screenshots)
- Supports multiple data sources: SQLite, XML
- MVC architecture with controllers for:
  - Adding customers
  - Deleting customers
  - Searching customers
  - Main application control
- Features: Customer search, data validation, multiple storage backends

## Technologies Used
- C++: Labs 1-4 (Modern C++ with STL)
- Java: PPOIS 1 and PPOIS 2 (Core Java)
- JavaFX: PPOIS 2 (GUI framework)
- Maven: Build automation for Java projects
- JSON: Data persistence in PPOIS 1
- SQLite/XML: Data storage options in PPOIS 2
- nlohmann/json: JSON library for C++ in Lab 2

## Building and Running

### C++ Labs (Labs 1-4)
There is no build system; each lab is a multi-file project. The test
binaries use GoogleTest (system package `gtest`), Lab 2 also needs the
header-only `nlohmann/json` library. Verified commands (run from `PPOIS/`):

```bash
# Lab 1
g++ -std=c++17 -o lab1 lab1/*.cpp -lgtest

# Lab 2 (cpp/ — sources, src/ — headers, test/ — GoogleTest suite)
cd lab2 && g++ -std=c++17 -o lab2 cpp/*.cpp test/main.cpp -lgtest && cd ..

# Lab 3
cd lab3 && g++ -std=c++17 -o lab3 src/*.cpp test/mainTest.cpp -lgtest && cd ..

# Lab 4
g++ -std=c++17 -o lab4 lab4/VertexIterator.cpp lab4/EdgeIterator.cpp \
    lab4/EdgeIncedentIterator.cpp lab4/GraphTest.cpp -lgtest
```

### Java Projects
#### PPOIS 1
```bash
cd PPOIS1
mvn clean package        # produces target/PPOIS1-1.0-SNAPSHOT.jar (not executable)
mvn exec:java -Dexec.mainClass=by.romanov.ppois.Main
# or run by.romanov.ppois.Main from the IDE
```

#### PPOIS 2
```bash
cd PPOIS2
mvn clean package
mvn javafx:run           # main class: ppois.romanov.Main
```

## Learning Objectives Demonstrated
- Object-oriented design principles (encapsulation, inheritance, polymorphism)
- Data structures and algorithms
- Design patterns (State Machine, MVC, Iterator)
- File I/O and data persistence
- Multi-language software development
- Testing methodologies
- GUI development (JavaFX)
- Database integration (SQLite)

## Notes
All code is developed for educational purposes as part of the PPOIS course curriculum.