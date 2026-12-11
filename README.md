# Afghanistan Smart Jobs

A Dari-first job discovery platform for Afghanistan, with a central API, vacancy database, and ACBAR import adapter.

**راهنمای کامل به دری:** [README_FA.md](README_FA.md)

## Project layout
- `frontend/index.html` — integrated web interface
- `frontend/integration.js` — shared API integration for vacancy search and chat
- `backend/main.py` — FastAPI backend, SQLite database, ACBAR scraper
- `backend/.env.example` — environment variable template (never commit real secrets)
- `docker-compose.yml` — local/container deployment

## Current scope
ACBAR is the only implemented external vacancy adapter in this package. Jobs.af and UN Careers are not connected yet. AI-generated answers require a server-side API key. Video chat is not yet a real-time photorealistic talking-avatar service.

See the Dari README for setup, security, and limitations.
