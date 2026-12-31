# Reproduction and review guide

Preserve the private V3 batch plan, checkpoint envelopes, environment.json, requirements.lock, generated reproduce.ps1, all recipe files, exact source checkout including local changes, runtime installations and dependency caches in restricted storage. Do not expose these files through the public API. The public batch hash is derived from the protocol and private run ID. The collection operator resolves it back to the private ID. A public projection alone cannot restore source, toolchains or a private configuration.

Use the matching checkout and Python 3.12 environment. Verify workload and source hashes and device settings before running. Resolve tool names to trusted executables first. Specify a pins map per variant, for example {"python3":"3.12.0"} only if that exact version is expected. Pin names refer to runtime and compiler tokens. The adapter checks declared pins before build and again after preparation. Public versions generally require a recognized banner and a single two- or three-part numeric match. GHC version banners and strictly formatted four-part javac or Java version banners are recognized. Bare four-part values are rejected. Ambiguous or path-bearing banners can prevent pin matching. Review wrapper and distribution identity separately. The Python lock pins direct scientific dependencies, not transitive build dependencies. Preserve a full package freeze and toolchain-specific locks separately.

An optional oci_digest on the recipe records the operator's declared sha256 image digest. Set oci_manifest to a local image manifest path to verify the byte digest and descriptor structure and preserve a parsed private copy. Keep the original bytes for replay. Verify actual layers, architecture and image execution externally. No container is automatically built, pulled or started. Working-directory separation and an environment policy alone cannot guarantee isolation. Use a dedicated offline VM for untrusted workloads. The optional LocalSandbox factory can be replaced with an audited backend.

After current measurement work ends, from the repository root use

~~~powershell
py -3.12 -m benchmarks.v3 manifest $PrivateRunId
py -3.12 -m benchmarks.v3 run $TrustedRecipe --resume $PrivateRunId
py -3.12 -m benchmarks.v3 run $TrustedRecipe --reproduce $PrivateRunId
py -3.12 -m benchmarks.v3 run $TrustedRecipe --reproduce $PrivateRunId --allow-platform-change
~~~

Resume skips completed checkpoints including failures. Reproduce starts a new batch. It reports differing hardware, OS and environment field names, and checks recipe, policy, Git revision, files, lock snapshot, cases and config. Dynamic memory and current frequency may change. Only the explicit platform option permits other host differences except commit. For another machine transfer a reviewed private parent plan into its original batch directory on that host. Input archives are never themselves used as executable commands. Only a separately supplied trusted recipe is executable.

For manual review use the review command with a public database, projected run_id and a private JSON assessment. Require run_id, evidence_hash, reviewer, assessment (accepted) and a substantive rationale of at least 40 characters. Independently check the commit, source files, actual runtime/compiler flags, matched pins, raw measurements, process isolation, workload outputs, statistical assumptions and discrepancy logs first. A second review with --independent also requires replica (a different Verified run ID), replica_hash, independent_operator set to true, a nonempty machine_evidence reference and a reviewer distinct from both original reviewers after Unicode NFKC normalization, trimming and case folding. Keep unique stable operator IDs. Verify the independent operator and machine externally. Preserve receipts privately. The review command is a trusted operator action and is unavailable over HTTP.

