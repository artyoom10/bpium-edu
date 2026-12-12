import pytest

from scripts.backup_db import connection_options, pgpass_line
from scripts.check_secrets import problems

DSN = "host=127.0.0.1 port=55432 user=bpium_owner dbname=bpium_edu password=example-only"


@pytest.mark.parametrize(
    "change",
    [
        "host=192.0.2.1",
        "hostaddr=192.0.2.1",
        "port=5432",
        "user=bpium_app",
        "dbname=bpium_test",
        "service=foreign",
    ],
)
def test_backup_rejects_noncanonical_connections(change):
    with pytest.raises(ValueError):
        connection_options(DSN + " " + change)


def test_password_file_entry_and_backup_guard():
    options = connection_options(DSN)
    assert options["dbname"] == "bpium_edu"
    assert pgpass_line("a:b") == "127.0.0.1:55432:*:bpium_owner:a\\:b\n"
    with pytest.raises(ValueError):
        pgpass_line("invalid\nline")
    for path in ["production.dump", "test.backup", "secrets.pgpass"]:
        assert problems(path, b"")
    assert problems("archive.sql", b"PGDMP" + bytes(10))
