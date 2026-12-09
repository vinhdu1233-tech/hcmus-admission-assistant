# AI upgrade — ai-r1 (1.2.0)

Baseline: 3afc1fb64b92a3799f89a8f2833f30e120534124.
100 member screenshot cases reconstructed, benchmarked with AI_PROVIDER=none.
Before/after workflow produces JSON evidence. Existing F1 SLO suite remains unchanged.
The five Word banks are observational (not gold labels); export their cases to a local JSON bank and use scripts/replay_member_cases.py. A response marked answered is NOT proof of correctness.

## Implemented changes
- Structured count/list/yes-no/program detail/reverse combination queries, exact code and name/alias resolution, source-bound facts and safe missing-data messages.
- Follow-up context for named programs; account-owned thread context JSON persists in Product SQLite (migration, no new table). Legacy anonymous sessions still bounded in RAM. Context from old threads without structured state cannot be reconstructed automatically.
- Local model intent classifier for unknown utterances; local Ollama URL allowlist, schema/label validation; no model-generated SQL.
- Optional BGE-M3 vector retrieval via Ollama /api/embed; in-memory corpus cache + reciprocal rank fusion with BM25. Default off until model installed; fallback on timeout or malformed response. Similarity threshold provisional.
- Account-scoped F3 checklist/calendar/inbox reads and explicit confirmation before additive reminder creation. Confirmation expires after 5 minutes; version/date/ownership rechecked. Does not submit an official application or auto-accept official changes.
- Additional 39 x 23 membership checks, context and safety regressions, mocked semantic/provider tests, actual account API and reminder tests.
- F1 database and official source list remain unchanged. Tuition, historical scores and other unverified facts must not be guessed.

## Run on Mac / Windows native Ollama
1. git pull --ff-only on feat/week1-auth-calendar-monitoring.
2. Start native Ollama and run ollama pull qwen3:4b and ollama pull bge-m3.
3. In local .env set AI_SEMANTIC_ROUTING=1, AI_EMBEDDINGS=1, OLLAMA_EMBED_MODEL=bge-m3.
4. docker compose -f compose.product.yml -f compose.ollama-native.yml up -d --build --force-recreate
5. Check http://localhost:8080/api/config for ai-r1 / 1.2.0. Do not remove volumes.
6. Test F1 first, then F2, then account-owned F3. If slow, set AI_EMBEDDINGS=0 and recreate, keeping BM25.

## Replay and grade
Place downloaded JSON bank in /tmp inside guide using docker compose ... cp.
Run python -m scripts.replay_member_cases --dataset /tmp/HCMUS_AI_Member_and_Extra_Cases.json --output /tmp/ai-review.json --provider none
Run a selected set with --provider ollama --case-id M5-001 (or --limit 10); local inference can be slow. Account fixture cases are skipped by this router-only script, tested separately via product API tests.
Use human review for correctness, relevance, factual grounding, context, safe clarification and missing data. The screenshot benchmark is machine-graded; the other cases are not automatically credited.
Do not tune on a final holdout set. Create independent new paraphrases grouped by semantic intent; freeze expected outcomes before running.

## Remaining validation
CI runs with the real admissions seed and disabled/mocked LLM. Real Qwen/BGE inference quality, machine-specific latency, free-text hallucination rate, Windows and macOS browser acceptance, user study and independent holdout grading still require actual evaluation. No claim that 500/600 member scenarios passed.

## AI-r2 / 1.3.0
- Natural social/study replies use local Ollama JSON output with length and content guards, and deterministic fallback. No unrestricted open-domain agent.
- Multi-facet questions combine validated admission operations and curated knowledge; recommendations apply combination and annual-fee filters before ranking.
- Curated `knowledge_2026.json`: 39 admissions records linked to annual tuition (group-component rates distinguished), six 2026 aggregate cutoff scores from the official textual announcement, scholarship policy summary and five enriched program/career profiles. Other existing official profiles may be reused for curriculum summaries. No guarantee of full coverage of historical scores or detailed course-by-course curricula.
- Controlled academic preference labels persist in the owned chat thread; negative preference corrections and explicit forget/reset supported. Preferences are thread-scoped and are not full transcript or cross-account memory.
- In .env, set AI_NATURAL_CONVERSATION=1 alongside existing native Ollama flags. /api/config now reports 1.3.0 / ai-r2. Rebuild without deleting volume.
- Local model responses still require physical-machine assessment. CI verifies structured data, regressions and mocked provider, not human conversational quality.

### Knowledge coverage update (2026-12-09)
- All 39 published 2026 method-2 cutoff records transcribed in both 30- and 100-point scales; official admissions image and university duplicate cross-checked. Ministry codes KD/NN/TT map to internal _DKD/_NN/_TT. Scores include priority/bonus; no prediction or other-method conversion.
- All 39 admissions records have career summaries and a source URL. Scope distinguishes program, group, faculty, related program and curriculum-derived guidance. Some newly offered English-enhanced math/data programs use the corresponding group source; career directions are not job-placement statistics or guarantees. No independent full curriculum or labor-market audit.
- `tests/test_knowledge_complete.py` verifies coverage, both scales, ministry code aliases, careers, source links and unavailable year/method. Old missing-score regression now uses an intentionally incomplete fixture.
- Source: https://tuyensinh.hcmus.edu.vn/2026-diem-chuan/ and the official full table image, plus each program's referenced HCMUS page.
