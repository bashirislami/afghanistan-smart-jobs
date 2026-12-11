# Cloudflare deployment package

Python Workers + FastAPI + D1 + Workers Static Assets.

- Worker entrypoint: `src/main.py`
- Wrangler config: `wrangler.jsonc`
- D1 migration: `migrations/0001_init.sql`
- Static frontend: repository `frontend/`

Set the real D1 database ID in wrangler.jsonc before deploying. Set ADMIN_TOKEN and optional OPENAI_API_KEY as Worker secrets, never as vars or committed source.
