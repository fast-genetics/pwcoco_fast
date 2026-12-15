# The held-out set of 15 December 2026, as committed

This folder is the independent reviewer's held-out set for pwcoco_fast, committed once it was spent
(it has been run on two binaries; see `docs/VALIDATION.md`, "Held-out review").

Copied unchanged: `README.md` (how the set was made), `REPORT.md` (the first run), `MANIFEST_SHA256.txt`,
`scripts/`, `plan/` and `manifest/`. `manifest/manifest.json` is byte for byte the file whose SHA-256,
`85251c29d8456341480c1d7b32e67101bc374a57e2f3bae546214dbb888943e8`, was posted before the tool was run.

Shortened: `verdict/` (first run, binary `808c2e80…`) and `verdict2/` (second run, binary `ac5bb446…`).
Each file keeps the run's `summary`, every call that is not identical and not explained by named corrections
(`diffs`, with the reviewer's diagnosis of each difference), and the ids of the calls whose default-mode
differences the Notes explain (`allowed_ids`). Left out: the per-call `results` (exit status, hashes and
standard error of all 932 calls in each run) and the diagnoses of the allowed calls, about 6 MB of JSON
that the summaries and the manifest make redundant; they can be made again with `scripts/verdict.py`.

Not here: the inputs. The synthetic ones are made again by `scripts/prep.py` and `scripts/plan.py`
(seeded; `manifest/inputs_sha256.txt` has the SHA-256 of every file); the public ones are named by source
in `README.md` (1000 Genomes EUR panels of chromosomes 19-22, GWAS Catalog and eQTL Catalogue files of 11
loci) and are not copied.

The scripts were read for locations before committing: they take every location from arguments or from
the environment (`HELD_ROOT`, `HELD_DATA`, `PW_BIN`, `HELD_OUT`), and the only fixed paths are scratch
folders under `/tmp` and the executables of the original's image (`/opt/pwcoco/...`,
`container/original/`). Nothing was changed.
