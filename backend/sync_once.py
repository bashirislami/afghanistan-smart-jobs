"""Run once from cron/task scheduler to refresh ACBAR vacancies daily."""
from main import scrape_acbar, upsert_jobs, init_db

if __name__ == '__main__':
    init_db()
    jobs = scrape_acbar(max_pages=6, max_details=120)
    inserted, updated = upsert_jobs(jobs)
    print({'fetched': len(jobs), 'inserted': inserted, 'updated': updated})
