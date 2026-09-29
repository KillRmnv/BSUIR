# Operating Systems Laboratory Works

This repository contains the laboratory works for the Operating Systems course. Each lab focuses on different aspects of operating systems concepts and implementations.

`OC.pdf` in this directory is the course material (PDF).

## Lab 1: File Search and Filtering
**File:** `lab1/lab1.sh`

A bash script that searches for files in a specified directory based on:
- File size range (minimum and maximum size)
- File owner username
- Outputs matching files to a specified file with details including path, filename, and size

**Usage:** the script takes five arguments — minimum size, maximum size, owner name, directory to search, and the output file:

```bash
sh lab1/lab1.sh 1 1000 kirillromanoff /path/to/directory out.txt
```

(A concrete working example is given in a comment at the end of the script: `sh lab1.sh 1 1000 kirillromanoff /home/kirillromanoff/University ui.txt`.)

**Key Concepts:**
- Bash scripting
- File system traversal using `find`
- File attribute extraction using `stat`
- Conditional filtering based on file properties
- Output redirection and formatting

## Lab 2: Process Management
**Files:**
- `lab2/lab2.cpp` - forks child processes, prints PID/PPID with a timestamp, waits for children with `waitpid`, then runs `ps` via `execl`
- `lab2/lab2_1.cpp` - builds a process tree given as a list of process numbers and prints the status of each process in a loop
- `lab2/lab2_2.cpp` - the same process-tree construction, plus changing to a directory given by the user (`chdir`) and running `ls -l` via `execl`

Each source file has its own `main()`, so the three programs must be compiled separately (a wildcard build such as `lab2/*.cpp` fails with "multiple definition of main"). Prebuilt binaries `lab2`, `lab2_1` and `lab2_2` are also present in `lab2/`.

Demonstrates process creation, management, and inter-process communication using:
- `fork()` system call to create child processes
- Process identification (PID, PPID)
- Process waiting mechanisms
- Execution of system commands (`ps`, `ls`) using `execl`

**Key Concepts:**
- Process creation and lifecycle
- Parent-child process relationships
- Process synchronization with `waitpid`
- Executing programs from within a process
- Basic inter-process communication concepts

## Lab 3: Multithreading and Synchronization
**File:** `lab3/1.cpp`

Implements a producer-consumer pattern using C++ threads and semaphores for synchronization:
- Producer thread calculates mathematical function values (sin(x))
- Consumer thread writes results to a file
- Logger thread monitors and logs processing times
- Thread-safe queue implementation using semaphores

**Key Concepts:**
- Multithreading with std::thread
- Thread synchronization using semaphores
- Producer-consumer problem solution
- Shared resource protection
- Inter-thread communication

## Lab 4: Custom Memory Manager
**Files:**
- `lab4/mmemory.h` - Header file with data structures and function declarations
- `lab4/mmemory.c` - Implementation of memory manager functions
- `lab4/test.c` - Comprehensive test suite and performance experiments
- `lab4/CMakeLists.txt` - CMake build (C99, target `test`)

Implements a custom memory manager with:
- Dynamic memory allocation and deallocation
- Memory block tracking and management
- Memory coalescing (merging adjacent free blocks)
- Read and write operations on managed memory
- Performance testing under various conditions

**Key Concepts:**
- Manual memory management
- Free list implementation
- Memory fragmentation and coalescing
- Allocation strategies (first-fit)
- Memory safety and boundary checking
- Performance measurement and analysis

## Lab 5: File System Simulation
**Files:**
- `lab5/Test.cpp` - Entry point: `main()` runs the performance test and then opens the interactive menu (`fs.menu.display()`)
- `lab5/main.cpp` - `FileSystem`/`Catalog` implementations (create/delete/copy/read files, cluster table) and `Menu::display()`
- `lab5/FileSystem.h` - Header file with class declarations (`Menu`, `Claster`, `File`, `FatTable`, `FileSystem`, `FileSystem::Catalog`)
- `lab5/CMakeLists.txt` - CMake build (C++20, `cmake_minimum_required(VERSION 3.30)`, target `untitled2`)

Simulates a file system with FAT (File Allocation Table) concepts:
- Cluster-based storage allocation
- File creation, deletion, reading, writing, and copying
- File attributes (read/write permissions)
- Cluster table management
- Memory allocation for storage space
- Menu-driven interface for file system operations

**Key Concepts:**
- File allocation table (FAT) simulation
- Cluster-based storage management
- File metadata handling (creation date, permissions)
- Sequential and random file access
- Space allocation and deallocation strategies
- File system integrity maintenance

## Building and Running

Run the commands below from the `OS/` directory. Each lab block is self-contained: if you use the `cd lab4` / `cd lab5` variants, return to `OS/` before starting the next block.

```bash
# Lab 1 (bash) — arguments: min size, max size, owner, directory, output file
sh lab1/lab1.sh 1 1000 kirillromanoff /path/to/directory out.txt

# Lab 2 — three separate programs, one per file (each has its own main())
g++ -std=c++11 lab2/lab2.cpp   -o lab2/lab2
g++ -std=c++11 lab2/lab2_1.cpp -o lab2/lab2_1
g++ -std=c++11 lab2/lab2_2.cpp -o lab2/lab2_2
./lab2/lab2

# Lab 3 — single source file, needs pthreads
g++ -std=c++11 -pthread lab3/1.cpp -o lab3/prog
./lab3/prog

# Lab 4 — CMake (C99, target "test")
cd lab4 && cmake -B build && cmake --build build && ./build/test
# or without CMake:
gcc -std=c99 lab4/mmemory.c lab4/test.c -o lab4/test && ./lab4/test

# Lab 5 — CMake (C++20, CMake >= 3.30, target "untitled2")
cd lab5 && cmake -B build && cmake --build build && ./build/untitled2
# or without CMake:
g++ -std=c++20 lab5/main.cpp lab5/Test.cpp -o lab5/untitled2 && ./lab5/untitled2
```

Prebuilt binaries are already checked in for Lab 2 (`lab2/lab2`, `lab2/lab2_1`, `lab2/lab2_2`) and Lab 3 (`lab3/1`, `lab3/test_program`), and CMake build outputs exist in `lab4/cmake-build-debug/` and `lab5/cmake-build-debug/`, so those labs can also be run without compiling.

## Learning Outcomes

Through these laboratory works, students gain practical experience with:
1. System-level programming in bash and C/C++
2. Process and thread management
3. Synchronization primitives and inter-process communication
4. Memory management techniques and challenges
5. File system organization and implementation details
6. Performance analysis and optimization considerations
