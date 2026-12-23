# DAVINCI port tasks

Ordered by dependency; take one subsystem at a time.

1. **Complete:** Phase 0.2 source review, Phase 0.3 dependency closure, Phase 0.4R read-only live Linux capture, Phase 0.5 targeted runtime diagnostics and Phase 1A DAVINCI machine/ADT profile are recorded in `DAVINCI_DEPENDENCY_MAP.md`, `DAVINCI_RUNTIME_CAPTURE.md` and `DAVINCI_STATUS.md`; no hardware support or boot readiness is claimed.
2. Verify ABL/boot image handoff assumptions from published DAVINCI source/documentation; do not infer from SWEET.
3. **Complete (Phase 1A):** DAVINCI machine/ADT profile implemented via `xnu/patches/0082-davinci-machine-profile.patch` and `tools/mkadt.py --machine davinci`: CPU0-only `DAVINCI` XNU config, `DAVINCI.h`, platform expert, single-CPU driver, GICv3 Group 1 timer/IRQ branch, `arm,armv8` CPU0 node, GICD `0x17a00000`/GICR `0x17a60000` (`0x20000` stride), 19.2 MHz timer / virtual PPI 3 -> INTID 19, provisional live-FDT memory ranges with explicit ABL-unverified marking. Display, framebuffer, UFS, SMMU page tables, SMP and early UART remain out of scope.
4. **Next smallest actionable task:** Run the existing XNU workflow with `machine_config=DAVINCI` and fix the first compile/link failure (expected in generic SWEET-only portability guards such as kmem RNG/PRNG/pthread/crypto) without changing SWEET defaults or adding display/UFS/SMMU/SMP/early-UART support.
5. Validate memory map and early XNU startup before enabling interrupts or SMP.
6. Bring up timer/GIC and one secondary CPU only after source-backed topology and firmware interfaces are confirmed.
7. Probe UFS read-only using confirmed controller details; then enable root-volume access.
8. Assess display handoff and touch independently after kernel milestone.

Blockers: DAVINCI XNU compile/link has not been run in this environment (no Apple SDK/buildtree); generic SWEET-only portability guards (kmem RNG, PRNG, pthread, AES/SHA, AMFI/HFS/trust cache) remain SWEET-only and will need DAVINCI enablement; DAVINCI GIC Group 1 NS security state is unverified (no `GICD_TYPER` capture); physical panel manufacturer/model despite the live EA F10 software profile selector (no DCS/ID readback; EDID is driver-generated); original ABL FDT/memory handoff and framebuffer format/stride/ownership; active SMMU context-bank/page-table/IOVA state (debugfs not mounted; sysfs exposes only declared stream IDs, TBU ranges and IOMMU groups); ABL UFS/display handoff compatibility; early UART base conflict (`earlycon=msm_geni_serial,0x880000` vs live console UART `0xa88000`). Live capture is current Linux state only; original ABL state remains unproven. LineageOS and DerpFest Atoll DTS files remain platform references, not DAVINCI board evidence.
