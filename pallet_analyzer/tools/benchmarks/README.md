# PMA Benchmark Harness

Run deterministic benchmark sweeps across a manifest pack.

## Usage

```bash
cd pallet_analyzer
python tools/benchmarks/run_benchmark.py --manifests ./tests/fixtures --output-dir ./tools/benchmarks/out --offline-stub
```

## Outputs

- `bench_results.json`
- `bench_results.csv`
- stdout summary JSON

## Notes

- `--offline-stub` avoids live comps calls and is deterministic for CI/local loops.
- Without `--offline-stub`, it uses current API behavior and guardrails.

