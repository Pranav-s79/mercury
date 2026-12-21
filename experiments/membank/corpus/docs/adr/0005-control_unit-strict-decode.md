# ADR 0005: strict decode, illegal means no side effects

Status: accepted
Date: 2026-10-08

## Context
A lenient decoder is smaller, but turns bad code into silent wrong results.

## Options
- Decode only the bits needed to tell legal instructions apart.
- Match every defined field and trap on the rest.

## Decision
Match every defined field. When illegal is set, a final block forces all
state-changing controls low.

## Consequences
The decode cone is bigger and every reserved encoding needs a test. Core
relies on the override and does not gate controls with illegal a second time.

Linked from: control_unit/DEC-3, control_unit/DEC-4
