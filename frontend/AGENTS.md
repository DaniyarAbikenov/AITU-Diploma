<!-- LOVABLE:BEGIN -->
> [!IMPORTANT]
> This project is connected to [Lovable](https://lovable.dev). Avoid rewriting
> published git history — force pushing, or rebasing/amending/squashing commits
> that are already pushed — as it rewrites history on Lovable's side and the
> user will likely lose their project history.
>
> Commits you push to the connected branch sync back to Lovable and show up in
> the editor, so keep the branch in a working state.
<!-- LOVABLE:END -->

## Project rules
- All API access goes through `src/shared/api/client.ts` (`api` + `q` queryOptions; the request itself is `http.ts`); `VITE_API_MODE=real` switches from the in-memory mock (`src/shared/api/mock.ts`) to the backend — keeps screens independent of backend readiness.
- `src/shared/api/v1/types.ts` is generated from `docs/api/openapi-v1.json` (`npm run api:types`), never edited by hand. `src/shared/api/types.ts` gives its types short names; the few written by hand are narrower than the contract or exist only in the interface. `src/shared/api/v2/types.ts` is generated from `docs/api/openapi-v2.yaml` (`npm run api:types`), never edited by hand and not used by screens yet.
- Charts use ECharts via `src/shared/ui/charts.tsx` only (lazy, browser-only, colors resolved from CSS tokens) — echarts breaks SSR if imported directly.
- Every forecast UI shows a range and `EstimateNote` (as_of date; the model version is not shown to users) — product honesty requirement.
- Pure business rules (DTI thresholds, payments, formatting) live in `src/shared/lib/*.ts` with tests next to them.
