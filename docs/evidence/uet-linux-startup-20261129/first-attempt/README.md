# First Linux startup observation

Source `af0bea96`, run `46239086437`, job `141271587940` completed Success.
The adjacent JSON values were extracted unchanged from the three explicit
markers in that job's authenticated GitHub log. The actual pinned encoder and
bank-bound index loaded in 13.394506556 seconds. This is intermediate evidence.

The existing image's inherited HEALTHCHECK was not disabled in this diagnostic;
Docker spawned three failed loopback HTTP probes while no server was intended
to listen. The helper's `sockets_opened: 0` describes its own no-listener code
path, not all container processes; the broader wrapper wording was inaccurate.
The health failures are retained in container-inspect.json. Do not claim HTTP
health PASS or clean startup-only resource isolation from this first run.

The diagnostic-only correction adds --no-healthcheck and captures its actual
Docker configuration. It changes no production image, retrieval or generation.
Fresh runner asset downloads warm the host page cache: cgroup charged-memory
peak can be below process RSS due to page-cache accounting and is not a minimum
host RAM requirement. Retain both quantities and do not relabel this as a host
cold-cache startup or public-host capacity certification.

No admissions question, provider generation call or held-out query was sent.
The next run is a justified harness correction, not a retry of locked questions
or a restart caused by an observation timeout.
