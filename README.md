# Company Policy Assistant

A small FastAPI backend for asking questions about company PDFs. Start with the 90-minute walkthrough in WALKTHROUGH.md. This is a practice build with 20 of the 25 requested operations. The evaluator awards marks separately.

## Run with uv

Use Python 3.12. Work in the extracted project root alongside main.py. Keep your previous copy and its Git history. Copy your existing local .env into this new folder or create it from .env.example. Add a fresh Gemini key locally. Keep the old, shared Gemini key out of this project.

```bash
uv sync --locked
uv run python -m unittest discover -s tests -v
uv run uvicorn main:app --reload
```

Open http://127.0.0.1:8000/docs. Offline tests substitute fake credentials. Starting the server needs the real values below. The server reads .env automatically.

| Required variable | Value |
|---|---|
| SUPABASE_URL | Project URL, including https |
| SUPABASE_PUBLISHABLE_KEY | Publishable key for that same project |
| GEMINI_API_KEY | Fresh server-side Google AI Studio key |

Optional environment overrides are defined in app/config/settings.py. Defaults are SUPABASE_STORAGE_BUCKET=documents, MAX_UPLOAD_SIZE_BYTES=4000000, SIGNED_URL_EXPIRY_SECONDS=300, CHUNK_SIZE=1800, CHUNK_OVERLAP=180, SIMILARITY_THRESHOLD=0.45, EMBEDDING_MODEL=gemini-embedding-2, FLASH_MODEL=gemini-3.8-flash and GEMINI_TIMEOUT=25. Reprocess all PDFs after changing the embedding model. The SQL column requires 768 dimensions. The threshold is a starting value to tune against real questions.

## Supabase setup

Enable the Data API and email/password sign-in. Disable email confirmation for this test project. The app uses a publishable key and each user's token. It needs no service-role key.

- **Existing database with 001–008 already applied** — If this is the old version with two project triggers, use upgrades/replace_triggers.sql once, then switch the backend to this version. Skip the script if the policy "Create own employee profile" is already present. No existing records need to be copied or recreated.
- **Empty database** — Run the eight SQL files in migrations in numerical order. Skip the upgrades folder. The vector extension is installed in the extensions schema. Supabase supplies the auth and storage schemas.
- **Accounts** — Sign up two test accounts. If an admin already exists, keep it. Otherwise use the SQL Editor to promote exactly one account after checking its ID in Authentication → Users.

```sql
update public.profiles set role = 'admin'
where id = 'REPLACE_WITH_TEST_USER_UUID' returning id, role;
```

## Try it in Swagger

1. Call GET /health. Expect database connected. Sign in as the admin. Click Authorize and paste the access token alone.
2. POST /api/v1/documents accepts repeated files and one category. Upload only the five original policy PDFs numbered 01–05. For different categories, submit separate requests. The full multipart body must fit in 4,000,000 bytes. Each PDF is processed during this request. Inspect each result even after HTTP 201.
3. GET /api/v1/documents?status=ready should list five documents. For a failed document, check error_message, fix the cause and POST /api/v1/documents/{id}/reprocess. Uploading the same file again returns 409.
4. Switch Swagger to the employee token. Try POST /api/v1/search with the first JSON body and POST /api/v1/chat with the second.

```json
{"query":"How are hotel limits determined?", "top_k":5}
```

```json
{"question":"How are hotel limits determined?", "conversation_id":null}
```

5. Ask a follow-up such as “What about a different city?” with the returned conversation_id. GET /api/v1/conversations/{id} should show four messages. With another account the same ID should return 404. An employee upload should return 403.
6. Test a question unrelated to company policies. Expect the exact fallback with an empty sources array. Compare a supported answer to the cited PDF page using GET /api/v1/documents/{id}/download.

## Profile creation and timestamps

Use the FastAPI signup endpoint. Supabase Auth creates the account first. Python then inserts the matching profile with the new access token. If the second request fails, sign in and open GET /api/v1/auth/me to retry it. Direct Auth registrations also get a profile on their first protected request. The database limits new profiles to the current ID and email and supplies the employee role.

Python updates updated_at for edits, retries and failures. The existing save_chunks function explicitly writes the timestamp when it marks the document ready. Direct SQL edits outside this API must set updated_at themselves.

## Terminal logging

Run the normal Uvicorn command. No dependency or database changes are needed. Set LOG_LEVEL=DEBUG, INFO, WARNING or ERROR in .env and restart to change verbosity. INFO is the default. Logs go to standard error. No log file is created. Each response has a generated X-Request-ID header. Find that ID in square brackets in your terminal to trace the request through the services.

The application logs route templates, response status, elapsed time, document UUIDs, counts and selected exception types. It excludes query strings, headers, request and response bodies, filenames, PDF text, prompts, tokens and raw provider errors. Avoid turning on separate HTTP wire logging.

For upload issues, check each file's status and the last Gemini batchEmbedContents line. A batch can return HTTP 201 while a particular file failed. HTTP 429 can indicate a quota or rate limit. A ReadTimeout means the client did not receive data in time. An invalid response format means the service response did not match the parser's expectations. A 503 returned by this app can represent any of those conditions.

To test only the embedding service with a short sample, run the command below from the project root. This sends a small request to Gemini and may count against quota. It prints the dimension, never the credential.

```bash
uv run python -c 'from app.services.gemini import embed; print(len(embed(["test"])[0]))'
```

Expect 768. Once working, use the admin reprocess endpoint for each failed document. Do not re-upload a stored PDF with the same checksum.

## When something fails

- **401** — Sign in again or exchange the current refresh token. Replace both tokens after refresh.
- **Missing RPC** — Check migration order and that the running app points to the same Supabase project. Migration 006 exposes the function defined privately in 004.
- **503 on upload or chat** — Check Gemini model access, quota and timeout. Chat runs two independent requests for retrieval and generation. Search returns [] without contacting Gemini if there is no ready document matching the filters. To test embeddings, first check that there is a ready document. In the server terminal look for Gemini batchEmbedContents (embedding) or generateContent (answer). Logs include the HTTP status or error type and omit the key and request body.
- **Storage permissions** — Check the private bucket and SQL policies in 005. The Python dependency passes the verified JWT to Storage and PostgREST.

## Boundaries

The five omitted operations are PDF replacement, admin chunk listing, conversation rename, conversation delete and message feedback. Version stays at 1. Text extraction is designed for readable PDFs with simple tables. No OCR. Very long rows may split. Recent context uses at most four messages. History and lists are designed for the small test dataset and subject to Supabase response limits.

Storage and PostgreSQL are separate services. A network failure between operations can require manual cleanup. An interrupted process can leave a processing row. Only mark it failed after checking that the request has stopped. Database chunk writes are transactional. Synchronous upload and up to three attempts per Gemini call can exceed a hosting timeout. Verify the live deployment separately.

The practical also requires actual Git work, public Vercel docs, test logins and five ready documents. This archive excludes .env, .git, .venv, the policy PDFs and any evaluator material. Merge into your own repository after review. Preserve real commit history and do not commit secrets.
