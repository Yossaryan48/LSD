# Parallel scheduler
python -m mic.schedule --db DB --plan SEALED_PLAN_ID --dry-run

Default/status: counts unique jobs only. Explicit --execute launches baseline simulations on a migrated registry. --resume adds FAILED/INTERRUPTED below three attempts. No automatic recovery. Defaults: --workers 4 --hours 8 --max-jobs 100000 --timeout 1200 --ram 4 --disk 10. GiB floors checked at dispatch, not reservations. Hours limit new launches. One scheduler per host. Ctrl+C requests best-effort tree shutdown. Worker exceptions halt dispatch and leave unresolved leases for inspection. Confirm all processes stopped before manual recover. Validation runs outside write lock; over 300 s may lose lease. Tests use Python children only. Not yet validated with LSD.
