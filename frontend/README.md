# Claims check: frontend

React + TypeScript (Vite). Runs on built-in sample data by default.

```bash
npm install
npm run dev        # http://localhost:5173
npm test           # vitest
npm run typecheck && npm run lint && npm run build
```

**Real API:** start the backend on `localhost:8000`, then `VITE_API=http npm run dev`. The dev server proxies `/api` to it.

## Where things are
- `src/api/types.ts`: every shape in `context/api.md`. `src/api/client.ts`: the `Api` interface.
- `src/api/http.ts` and `src/api/sample/`: its two implementations. Screens get one from context and never know which.
- `src/pages/`: Claims (list + drawer), Payers, Document, Proposal review.

## Sample data
33 claims copied from `data/`. Their findings and fixes are illustrative and fixed (no rules engine here).
Add bulletin in sample mode: text with "unchanged" → no rule change; "weekly" → needs a new rule type; anything else → a proposal whose quote check fails.
