import os

# Test dijalankan di dalam Compose; database test ada di service db.
os.environ.setdefault(
    "DATABASE_URL", "postgresql+psycopg://keuangan:keuangan@db:5432/keuangan_test"
)
