# Error-analysis sample: coding report

108 cases, one per model × diagram type × tier × failure class, each with one primary code.

## Primary codes per model

| Model | C1 | C2 | C3 | S1 | S2 | S3 | S4 | S5 | M | Cases |
|---|---|---|---|---|---|---|---|---|---|---|
| qwen3.5-27b | 3 | 3 | 4 | 4 | 0 | 0 | 2 | 0 | 0 | 16 |
| qwen3.5-397b-a17b | 5 | 3 | 0 | 2 | 0 | 2 | 3 | 0 | 1 | 16 |
| qwen3.5-9b | 5 | 3 | 4 | 2 | 0 | 2 | 0 | 0 | 0 | 16 |
| gpt-5.2 | 8 | 0 | 0 | 1 | 0 | 3 | 3 | 1 | 0 | 16 |
| gemini-3.1-pro | 5 | 2 | 0 | 2 | 1 | 0 | 3 | 0 | 0 | 13 |
| qwen3.5-2b | 3 | 4 | 2 | 5 | 1 | 1 | 0 | 0 | 0 | 16 |
| claude-opus-4-6 | 7 | 0 | 0 | 1 | 5 | 2 | 0 | 0 | 0 | 15 |
| All | 36 | 15 | 10 | 17 | 7 | 10 | 11 | 1 | 1 | 108 |

## Primary codes by failure class, diagram type and tier

| Stratum | C1 | C2 | C3 | S1 | S2 | S3 | S4 | S5 | M | Cases |
|---|---|---|---|---|---|---|---|---|---|---|
| Compile fail | 36 | 15 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | 54 |
| Compiled low-structural | 0 | 0 | 7 | 17 | 7 | 10 | 11 | 1 | 1 | 54 |
| Class diagrams | 15 | 11 | 0 | 16 | 1 | 7 | 3 | 1 | 0 | 54 |
| Sequence diagrams | 21 | 4 | 10 | 1 | 6 | 3 | 8 | 0 | 1 | 54 |
| Tier 1 | 9 | 4 | 2 | 3 | 1 | 5 | 1 | 1 | 0 | 26 |
| Tier 2 | 9 | 3 | 3 | 3 | 2 | 3 | 4 | 0 | 0 | 27 |
| Tier 3 | 8 | 5 | 3 | 7 | 1 | 1 | 1 | 0 | 1 | 27 |
| Tier 4 | 10 | 3 | 2 | 4 | 3 | 1 | 5 | 0 | 0 | 28 |

## Secondary codes (cases)

S3 32, S2 18, S5 15, note 13, S1 10, S6 10, S4 4, C3 1

## Flagged cases

none
