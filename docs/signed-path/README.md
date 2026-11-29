# Signed data path (earlier prototype)

Before the collector existed, `prover.py` streamed telemetry to the node over a WebSocket as signed, hash-chained,
nonce-bound windows (Ed25519), and `ivo.py` played the outside verifier, checking the node's signed verdicts.
The node still accepts this stream at `/ingest`; the keys and signatures live in [`node/signing.py`](../../node/signing.py).

It is kept because signing is the project's main open problem: today's collector sends unsigned telemetry.
Run from the repo root: `python docs/signed-path/prover.py --help`.
