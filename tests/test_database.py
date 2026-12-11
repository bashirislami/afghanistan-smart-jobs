from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

import main


def test_sqlite_database_health_and_job_search(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DATABASE_URL", "")
    monkeypatch.setattr(main, "DB_PATH", str(tmp_path / "test.db"))
    main.init_db()

    item = {
        "fingerprint": "test-fingerprint-001",
        "title": "Nurse",
        "organization": "Test Organization",
        "province": "Daykundi",
        "category": "Health",
        "education": "Nursing diploma",
        "experience": "2 years",
        "deadline": None,
        "salary": "",
        "apply_email": "",
        "apply_url": "",
        "source_name": "Test",
        "source_url": "https://example.com/job/1",
        "description": "Test vacancy",
        "published_at": None,
        "raw_text": "Test vacancy",
    }

    inserted, updated = main.upsert_jobs([item])
    assert inserted == 1
    assert updated == 0
    assert main.health()["jobs"] == 1

    result = main.get_jobs(q="Nurse", province="Daykundi", limit=10)
    assert result["count"] == 1
    assert result["jobs"][0]["title"] == "Nurse"
