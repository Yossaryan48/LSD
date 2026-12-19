# Recovery extension 1 (registry v1)
Back up the closed database first. Use python -m mic.recovery DB migrate once; repeat is safe. Use status for attempt counts. Sealed jobs only. No process launch.

claim --job ID --owner NAME returns token. Pass the same flags plus --token TOKEN to start, heartbeat, fail or finish --directory RUN. Heartbeat before 300 seconds. Finish checks runner inputs and calls the economic validator under a write lock; use short validations. Errors roll back: inspect artifacts before fail. INVALID and COMPLETED block retries. Three attempts maximum.

Only run recover after confirming expired workers have stopped. Expiry does not stop processes. Recovery marks expired leases INTERRUPTED; retry starts a new attempt, not a simulation checkpoint. Use a separate output directory per attempt. No automatic scheduler. Tests mock validation.
