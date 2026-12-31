# Polycalc implementation and runtime measurements

Each release covers the recorded calculator implementations, execution variants, host classes and protocols only. Consult release.json for provenance, quality.json for coverage and checksums.json for integrity. There are no published observations, DOI or research findings supplied with the software.

The same public projection is available in SQLite and in per-table JSON, JSONL, CSV, Arrow IPC file and Parquet formats. A Hugging Face configuration selects one Parquet table. The train split is a packaging convention. Records from the same run are dependent. Do not randomly divide repetitions into training and evaluation sets.

Use for engineering investigations and reproducible systems research. Avoid language superiority claims, operator identification and comparisons across cohorts. Selection of compilers, machines, code styles and functional coverage can dominate results. Never treat missing observations as zero. Cite the software revision, dataset tag, checksums manifest digest and any run and measurement IDs used. Keep invalid and unavailable records visible when reporting exclusions.

## Ethics and rights

Only publish reviewed, consented machine observations. Run IDs, hardware classes, revision hashes and timestamps can allow linkage even without account names. Do not use them to identify people. Review combination risk, authorization, attribution and licensing before public distribution. No license grant is implied. The repository template keeps deposition closed until rights are resolved. No proprietary source, raw stderr or runtime command should be included. See METHODS.md for assumptions, DATA_DICTIONARY.md for joins and REPRODUCTION.md for audit instructions.
