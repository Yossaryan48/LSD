mic.cmd plan SPEC --out DIR creates a verified archive. Add --validate-lsd for schema 2 or --build-id ID for schema 3. Optional --benchmark-id ID adds a reference budget.

mic.cmd plan --verify DIR checks file hashes and regenerates rows offline. --allow-legacy permits missing checksums only. No authentication, hardware validation or budget recalculation. Specialist identity exports remain unsealed.

Regression: python -m unittest discover -s tests -q
