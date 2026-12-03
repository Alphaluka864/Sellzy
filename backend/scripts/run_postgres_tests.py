"""Run the whole test suite against a real (embedded) PostgreSQL:  python scripts/test_postgres.py   (needs: pip install pgserver)"""
import subprocess, sys, tempfile, os
import pgserver, psycopg

data = tempfile.mkdtemp(prefix="pgdata")
srv = pgserver.get_server(data)
uri = srv.get_uri()
with psycopg.connect(uri, autocommit=True) as conn:
    conn.execute("CREATE DATABASE sellzy_test")
test_uri = uri.replace("/postgres?", "/sellzy_test?") if "/postgres?" in uri else uri.rsplit("/", 1)[0] + "/sellzy_test"
print("Testing against", test_uri.split("@")[-1])
code = subprocess.call([sys.executable, "-m", "pytest", "-q", "-x"], env={**os.environ, "TEST_DATABASE_URL": test_uri})
srv.cleanup()
sys.exit(code)
