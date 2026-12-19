# SQLite registry v1

mic.cmd registry [--db PATH] init | status | list | show ID | import DIR [--allow-legacy] | verify

Initialize first. Default runtime/registry/ks_mic.sqlite3. One archive per transaction; inserted counts all new rows. Schema 1/2 links have NULL job. Legacy is indexed separately, never scheduled. Temporary copy requires disk space. Verify checks SQLite, references and row counts, not external files. No execution.

Regression: python -m unittest discover -s tests -q
