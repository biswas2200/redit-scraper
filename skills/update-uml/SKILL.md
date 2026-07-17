---
name: update-uml
description: Ensures that any architectural or class additions/modifications are reflected in the LLD and HLD UML diagrams.
---

# Update UML Diagrams

Whenever you modify existing classes, create new classes, or alter system components in the application, you MUST update the corresponding UML documentation:

1. **Low-Level Design (LLD)**: Open `plan/LLD.md`. Add or modify the class definitions, fields, methods, and relationships in the Mermaid `classDiagram` to accurately reflect your code changes.
2. **High-Level Design (HLD)**: If your changes introduce a new system-level component or alter how major components interact, open `plan/HLD.md` and update the Mermaid `flowchart`.
3. **Proactive Updates**: Perform these updates proactively as part of your normal development workflow. You do not need to ask the user for permission to keep these architectural diagrams in sync with the codebase.
