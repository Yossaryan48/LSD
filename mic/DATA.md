# Data v1
Install optional dependency: python -m pip install pyarrow
Run python -m mic.data --db DB --plan PLAN_ID --out runtime/datasets/NEW_NAME

Read-only migrated registry. One complete sealed schema 3 plan; latest attempts must be COMPLETED with local evidence. No simulation or economic revalidation. Trust registry and run manifests; hashes detect drift, not provenance. Reject duplicate jobs and inconsistent headers. Observations: job_id, period (1-based CSV row), finite float64 columns. Join metadata on job_id, long text parameters on parameter_id. SHA-256 covers three tables and dataset manifest. Use a new destination. Run python -m unittest discover -s tests -q; without PyArrow the round-trip test skips.
