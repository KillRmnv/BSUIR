# TIISPIS — Technologies of Intelligent Processing in Information Systems (ТИИПИС)

## Contents

### `lab1/` — OSTIS knowledge base, "Science" domain (SCs-code)
Declarative ontology for sc-machine (≥ 0.9.0): 219 `.scs` + 52 `.gwf` files, no build step —
files are loaded by sc-machine at runtime. Includes labs 1–3 material (see `lab1/AGENTS.MD`).
- `science_domain.scs` — main ontology (960 lines): classes, relations, instances with
  bilingual `nrel_main_idtf` (ru/en) identifiers
- `kb/extra/section_subject_domain_science/` — split-out KB: `concepts/` (science classes),
  `concepts/instances/` (scientists, discoveries, journals…), `relations/` (`nrel_author_of`,
  `nrel_discovered_by`, …), and `classification/` — wit.ai export (`app.json`, `intents/`,
  `entities/`, `utterances/`) plus SCs messages/rules, `report.md`, `WIT_AI_GUIDE.md`
- `section_subject_domain_of_{messages,dialogues,actions_and_tasks,intelligent_study_systems,ostis_system_interfaces}/`
  — dialog control with logic rules (`.gwf`), message/phrase classes, the NIKA tutor
  (`nika.scs`, `NIKA_interface.gwf`)
- `non_subject_domain_concepts/wit/` — wit.ai/NIKA integration concepts
  (`concept_wit_entity`, `nrel_wit_ai_idtf`, possible-class concepts)
- `pattern/` — reusable `.scs`/`.gwf` patterns (class, instance, nrel, rule, phrase);
  `docs/` — SCs-code reference (`SCs-code-sc-machine.md`); `test/` — wit.ai app export

### Semantic-network diagrams (Graphviz)
- `PZ2.graphviz` — semantic network of a banking domain: classes vs. instances (ovals/boxes),
  hierarchy ("разновидность"), structural ("содержит"), attributive and functional links
- `PZ3.graphviz` — frame system of the same domain: record nodes, "АКО" inheritance,
  participant/scenario slots (bank, manager, client, credit scenario)
- `PZ4.graphviz` — production-system inference graph: rules П1–П8 with priorities and
  facts/actions Д1–Д8, two branches (express/standard) converging on goal Д8

### Viewing `.graphviz` files
Any Graphviz viewer works, e.g. `xdot PZ2.graphviz`, or render to an image:
`dot -Tsvg PZ2.graphviz -o PZ2.svg`.
