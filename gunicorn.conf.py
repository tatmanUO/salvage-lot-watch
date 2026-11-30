"""Deployment knobs; tune against measured CPU, memory and database capacity."""
import os
bind='0.0.0.0:8000'
worker_class='gthread'
workers=int(os.getenv('WEB_CONCURRENCY',str(min(4,os.cpu_count() or 2))))
threads=int(os.getenv('WEB_THREADS','8'))
backlog=1024
keepalive=5
timeout=120
graceful_timeout=30
max_requests=5000
max_requests_jitter=500
worker_tmp_dir='/dev/shm'

def post_worker_init(worker):
    try:
        from app import accounts_db
        from user_activity import initialize
        initialize(accounts_db)
    except Exception as exc:
        worker.log.warning('Activity index setup deferred: %s', type(exc).__name__)
    if os.getenv('PREWARM_CACHE','true').lower()!='true':return
    try:
        import app as application
        from parser_reference import reference_data
        reference_data(application.lots)
        with application.app.test_request_context('/api/filter-options'):
            application.filter_options()
    except Exception as exc:
        worker.log.warning('Reference-cache warmup deferred: %s',type(exc).__name__)
