# Claims check: frontend

React + TypeScript (Vite). Uses the backend in `../backend`.

```bash
npm install
npm run dev        # http://localhost:5173
npm test           # vitest
npm run typecheck && npm run lint && npm run build
```

Start the backend first (`uv run ingest`, `uv run api`, see `../backend/README.md`). The dev server proxies `/api` to `localhost:8000`.

**Without a backend:** `VITE_API=sample npm run dev`.

## Where things are
- `src/api/types.ts`: every shape in `context/api.md`. `src/api/client.ts`: the `Api` interface.
- `src/api/http.ts` and `src/api/sample/`: its two implementations. Screens get one from context and never know which.
- `src/pages/`: Claims (list + drawer), Payers, Document, Proposal review.

## Sample data
34 claims copied from `data/`. Their findings and fixes are illustrative and fixed (no rules engine here).
One pending proposal (P1). Add bulletin in sample mode always gives "no rule change".

## Demo on the claims screen
Not submitted starts without results: press **Validate** to show them (state kept per browser tab; **Reset demo** starts over). After that, select claims (or all of them) and **Submit**: it only shows what would be sent. Nothing is sent.
