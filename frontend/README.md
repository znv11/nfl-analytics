# NFL Analytics Frontend

React + Vite frontend for the app.

## Run

```bash
npm install
npm run dev
```

It calls the FastAPI backend through `/api`, so start that too, from the project root:

```bash
python3 -m uvicorn api.main:app --reload
```

## Pages

| Path | Shows |
|---|---|
| `/` | Search across NFL players, the 2026 draft class and 2026 preview players |
| `/player/:name` | Career stats, contract, Next Gen Stats, college stats, availability and 2026 context. Accepts a name or a stable player key |
| `/teams` | All 32 teams with roster coverage and schedule context |
| `/team/:abbr` | One team's 2026 roster preview and schedule |
| `/rookies` | The 2026 draft class or the 2025 rookies |
| `/preview` | Players whose 2026 team or status still needs checking |

## Rules the code follows

- Links use the stable `player_key` when there is one. Exact key and name matches always win over fuzzy matches.
- Cards with no data are hidden.
- Preview rows show their confidence and whether they need checking.

After changing search or links, run `python3 scripts/audit_player_identity.py` from the project root.
