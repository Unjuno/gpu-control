# ADR 0451: Share RunPod plan and receipt fixtures across lifecycle tests

The general lifecycle suite was a fourth consumer of the exact approved
RunPod plan already shared by plan-persistence, adapter-contract, and result
tests. Lifecycle and result suites also built the same submission receipt.
Keep both fixtures with the approved RunPod plan test owner, migrate the
consumers, and enforce sole ownership. Test assertions remain at their domain
boundaries; production lifecycle behavior is unchanged.
