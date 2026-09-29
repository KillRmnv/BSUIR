# OTIS - Graph Theory Visualization Tool

OTIS is a Qt-based application for creating, manipulating, and analyzing graphs. The tool provides interactive visualization of graph theory concepts and algorithms.

## Features

- **Interactive Graph Creation**: add nodes by double-clicking the canvas with the "Манипулятор" (Manipulator) tool; create edges and arcs with the toolbar tools
- **Graph Algorithms** (chosen from the canvas context menu):
  - Eulerian cycle enumeration
  - Spanning-tree extraction per strongly connected component: `Tree::Trees()` (`graph.h`) splits the graph into its SCCs, builds a spanning tree inside each one and redraws the whole graph as a forest
  - Binary-tree extraction: `BinTree` does the same but additionally limits every node to at most two children
  - Shortest distance between two nodes (BFS) and enumeration of all paths between them
- **Visual Feedback**:
  - Stepwise highlighting of the current path/cycle: its edges are repainted red, the previous step's edges go back to black; **Space** shows the next result, **Esc** aborts
  - Node labeling and identification
  - Interactive manipulation of graph elements
- **Multiple Graphs**: tabbed interface — each graph lives in its own tab, created with the "Создать новый граф" toolbar action
- **Context Menus**: node right-click menu for editing/deletion and path queries, canvas right-click menu for algorithm selection

## Project Structure

- `main.cpp` - Application entry point
- `mainwindow.h/cpp` - `Tab` (canvas: scene, view, canvas context menu, Space/Esc stepping) and `MainWindow` (toolbar and tab management)
- `mainwindow.ui` - Qt Designer form for the main window
- `graph.h` - Graph data structure and algorithm implementations (Eulerian cycles, strongly connected components, `Tree`/`BinTree`, `ShortestPath`, `AllPaths`)
- `graphnode.h/cpp` - Visual graph node component (QGraphicsEllipseItem) with label, context menu and dragging
- `arc.h/cpp` - Directed arc rendering (arrowhead), deletion and color-change handling
- `edge.h/cpp` - Undirected edge rendering (subclass of `Arc`, line without arrowhead)
- `TOOL.h/TOOL.cpp` - Global tool state manager (current-tool enum) and its global instance
- `test.pro`, `test.pro.user` - qmake project file and Qt Creator user settings
- `graphicobject.cpp` - Unused leftover: it includes `graphicobject.h`, which is not present in the repository, and it is not listed in `test.pro`

## Usage

1. **Creating Nodes**: select the "Манипулятор" (Manipulator) tool and double-click on the canvas
2. **Creating Edges/Arcs**:
   - Left-click a node with the Manipulator tool — it turns red and becomes the start node
   - Choose "Создать ребро" or "Создать дугу" from the toolbar
   - Left-click another node to create the connection
3. **Running Algorithms** (Eulerian cycles, tree, binary tree):
   - Right-click on an **empty** area of the canvas to open the context menu
   - Select "Эйлеровы циклы", "Дерево" or "Бинарное дерево"
   - Results are stepped through manually (a `QEventLoop` waits for a key): **Space** — show the next cycle/result, **Esc** — abort and repaint everything black; when no results are left, a message box reports it
4. **Path Finding** (Manipulator tool active):
   - Left-click the start node — it turns red
   - Right-click the **target** node and choose "Пути" (all paths) or "кратчайшее расстояние"
   - "Пути" steps through the found paths exactly like the algorithms above; "кратчайшее расстояние" shows the BFS distance as a number in a message box (no path is drawn)
5. **Manipulating Elements**:
   - Drag nodes to reposition them
   - Right-click a node: "Изменит идентификатор" (edit label), "Удалить" (removes the node together with its incident arcs), "Изменить цвет"
   - Edges and arcs have **no** context menu of their own — remove them (and nodes) with the "Удаление" (Deleter) tool by left-clicking them
   - Toolbar also offers "Вывести информацию о графе" (vertex/edge counts and Eulerian-cycle flag) and "Создать новый граф" (new tab)

## Technical Details

- Built with Qt framework using the Graphics View architecture
- Custom Graph class with adjacency list representation
- Algorithm implementations based on DFS/BFS and strongly connected components
- Manual result stepping implemented with `QEventLoop` and signal-slot communication (colors are flipped between red and black, there is no timer/animation)
- Tabbed interface for multiple graph instances

## Requirements

- Qt 5.x or later (Qt Widgets)
- C++ compiler with C++11 support (`CONFIG += c++11` in `test.pro`)
- qmake and make

## Building

The project includes a Qt project file (`test.pro`). To build:

```bash
qmake test.pro
make
```

## Notes

This is an educational project focused on graph theory visualization. The implementation prioritizes clarity of algorithm demonstration over production-level optimization.

`graph.h` contains `#pragma omp` directives, but they are inert: `test.pro` does not add `-fopenmp`, so the compiler ignores them and the code runs single-threaded.
