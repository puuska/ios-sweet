# DAVINCI porting assessment

## Scope and evidence

This is a source comparison, not a hardware test. SWEET documentation describes the current implementation; its addresses and driver assumptions are not evidence for DAVINCI. DAVINCI reference sources are Xiaomi's published [`davinci-p-oss` kernel](https://github.com/MiCode/Xiaomi_Kernel_OpenSource/tree/davinci-p-oss) and the [LineageOS SM6150 kernel](https://github.com/LineageOS/android_kernel_xiaomi_sm6150). The project target is Mi 9T / davinci, SM7150-AA, ARM64, Adreno 618. Confirm the exact board revision and panel/touch variants from a public DAVINCI DT before coding.

## Comparison

| Area | SWEET implementation | DAVINCI assessment |
| --- | --- | --- |
| XNU patches | xnu-8796 patch series includes generic build compatibility, HFS/root, userspace, HID plumbing, and SWEET platform-specific changes. | Generic XNU and userspace patches may be reusable after compiling against a DAVINCI machine configuration. Patches embedding SWEET identity, MMIO, topology, or peripheral logic require review or replacement. |
| Boot shim | AArch64 freestanding shim; `shim/build.sh` packages Android boot image v2 and uses the stock SWEET boot DTB path. | Reuse loader and payload format only after confirming ABL accepts the generated header, load addresses, DTB handoff, and kernel entry conventions on DAVINCI. Bootloader unlock/temporary boot capability is not established by this source review. |
| Apple Device Tree | `tools/mkadt.py` builds synthetic ADT with SWEET address map, memory, GIC, CPU topology, display, and UFS node; iPhone X product identity is retained. | ADT generator structure and iPhone X userland-facing product properties are candidates for reuse. Every hardware node/property and machine name must be sourced from DAVINCI DT; `xiaomi,sweet`, CPU topology, interrupt IDs, and MMIO cannot carry over by assumption. |
| Memory | Generator has low-memory and `--highmem` maps based on SWEET live FDT/carve-outs; shim/MMU and XNU patches assume SWEET mappings. | DAVINCI RAM ranges/reservations and secure carve-outs must come from its published DT and boot DT. Physical map, DMA placement, and early framebuffer mapping remain unknown here. |
| CPU/interrupt | XNU patches support PSCI SMP and GICv3. Shim probes fixed GICD `0x17a00000`, GICR `0x17a60000` and assumes timer PPI INTID 19; ADT encodes SWEET topology. | ARM64/PSCI/GICv3 concepts can be reused only if DAVINCI DT and firmware confirm them. CPU affinities, enabled cores, PSCI conduit/calls, GIC bases/redistributor layout, and timer PPI must be checked against DAVINCI source/DT. Do not copy the addresses or INTID. |
| Framebuffer | Early console and `AppleCLCD` userspace service copy to SWEET ABL framebuffer at `0x9c000000`, 1080x2400, stride 4320; iOS presented size is 1125x2436. | Software rendering and console approach may be reusable. ABL framebuffer address/format/stride, DAVINCI native mode, panel variant and handoff lifetime are not established. No DAVINCI display driver/DSI initialization exists in this repo. |
| UFS | Shim and XNU use SWEET UFSHCI at `0x01d84000`; XNU driver takes over an ABL-initialized host and implements partition/root I/O. | Generic UFSHCI/SCSI block code is potentially reusable if compatible, but host address, clocks/resets/PHY, power, DMA addressing and ABL host state need DAVINCI DT/source confirmation. A cold-start Qualcomm UFS controller driver is absent. |
| Touch | SWEET-specific Goodix GT9896 over GENI I2C, with SWEET QUP/rail/IRQ assumptions (documented address `0xa84000`). | Xiaomi DAVINCI DTS declares Goodix GT9889 on GENI SE7, address `0x5d`, with its own GPIO and regulator wiring (details below). Protocol and XNU HID event service can be reused only after controller-specific validation. |
| Build workflow | XNU builds on GitHub macOS with Xcode 15.4 / `iig`, pinned blacktop build script, and Apple clang/KDK inputs; shim uses `aarch64-linux-gnu-gcc`, binutils, `mkbootimg`; image tooling is Linux/Python and external filesystem tools. | Phase 1B switches the XNU workflow to `macos-26-intel` and selects/verifies Xcode 15.4 iig (`DriverKit-286`) via `tools/select-xcode15.sh`; the probe reported Xcode 26.6 / `DriverKit-440`, and Xcode 15.4 compatibility on macOS 26.6 remains unverified. Full XNU compile/link has not run yet. |

## Findings

## DAVINCI hardware source inventory (Phase 0.2)

**Pinned source evidence:** Xiaomi `davinci-p-oss` at `c218005419cfebd4332773623d464588752d7b11` contains the target board DTS and overlays. LineageOS `lineage-23.2` at `e03e5ba22586be70673afb5d3c3f70510524e658` and DerpFest `HEAD` at `45740ef8e1b846261117cfb9fce6e5d4a61c0a43` contain Atoll platform DTS families; those are cross-checks only, not DAVINCI-specific board evidence. Paths and line numbers below refer to the Xiaomi snapshot. The root DTS includes `sdmmagpie.dtsi` and `davinci-sdmmagpie.dtsi` (`arch/arm64/boot/dts/qcom/davinci-sdmmagpie.dts:16-17`); the latter includes Xiaomi common, pinctrl and camera files (`davinci-sdmmagpie.dtsi:6-8`).

| Component | Compatible / registers / IRQ | Clocks, resets, power, DMA/IOMMU | DAVINCI evidence and SWEET comparison |
| --- | --- | --- | --- |
| Board DTS/DTSI, memory/CPU | `davinci-sdmmagpie.dts:16-21` identifies the QRD root and includes the SoC + DAVINCI files. `sdmmagpie.dtsi:59-310` declares CPU0-7 with PSCI; `:474-480` declares PSCI. The skeleton memory node is zero-sized (`skeleton64.dtsi:14`), so runtime RAM size/ranges are not established by this static source. `sdmmagpie.dtsi:506+` has reserved-memory carve-outs. | RAM population and live reservations remain bootloader/runtime dependent. | Do not assume the zero-size skeleton is the runtime map. Resolve live FDT or a documented device-specific memory map before configuring XNU.
| UFS host and PHY | `sdmmagpie.dtsi:2336-2358`: PHY resource `0x1d87000/0xddc`; host compatible `qcom,ufshc`, `0x1d84000/0x3000`, IRQ tuple `<0 265 0>`, PHY link. `xiaomi-sdmmagpie-common.dtsi:90-118` enables/configures PHY and host supply dependencies. | Host has 8 clocks, two-path bus votes and `GCC_UFS_PHY_BCR` reset (`sdmmagpie.dtsi:2359-2440`); board overlay adds HBA GDSC, VCC/VCCQ2 and reference-clock supplies. Crypto points to ICE. No direct host `dmas`/`iommus` property is declared. | The host/PHY configuration and reset are declared by DTS, but DMA addressing and ABL host state remain unverified; see Phase 0.3 map.
| Display controller / DSI / panel | SDE MDP is `0x0ae00000` with SPI 83 and SMMU stream IDs (`sdmmagpie-sde.dtsi:16-47`). DSI0/1 controllers are `0xae94000`/`0xae96000` with local interrupt indices 4/5; PHY blocks are `0xae94400`/`0xae96400` (`:404-460,502-539`). DAVINCI overlay enables two Samsung F10 panel candidates (`davinci-sdmmagpie.dtsi:209-228`); display DTS associates both (`sdmmagpie-sde-display.dtsi:293-313,365-366`). | Panel supplies and TE/reset GPIOs are board sourced; MDP/DSI clocks and power domain are in SoC SDE DTS. | Source confirms candidate nodes, not which panel is installed in a particular unit. No boot framebuffer address or live handoff mode is established here.
| GENI / I2C / touchscreen | `sdmmagpie-qupv3.dtsi:314-332`: SE7 is `qcom,i2c-geni` at `0xa84000/0x4000`, SPI 354, with clocks, pinctrl and GPI DMA. DAVINCI enables SE7 and declares `goodix@5d`, compatible `goodix,gt9889`, I2C address `0x5d`, TLMM IRQ 9 and reset GPIO 8 (`davinci-sdmmagpie.dtsi:141-169`). | Board node specifies PM6150L L6 touch supply, AVDD GPIO 5 and pinctrl states. | Corrects SWEET-only GT9896 assumption: this source describes GT9889. A distinct fingerprint Goodix node also exists (`davinci-sdmmagpie.dtsi:132-139`); do not conflate it with touchscreen.
| GIC / timer | `sdmmagpie.dtsi:775-784`: GICv3 distributor `0x17a00000/0x10000`, redistributor `0x17a60000/0x100000`, one region and `0x20000` stride. `:822-828` timer has four PPI specifiers `<1,2,3,0>` and 19.2 MHz clock. | PDC node at `:787+`; firmware/security state remains unverified. | These values happen to align with SWEET's hard-coded GIC base, but this report treats them as DAVINCI DTS evidence only; timer tuples are not equivalent to SWEET's claimed INTID 19. Verify interrupt numbering/semantics before reuse.
| Clocks / power domains | Relevant consumer clocks, supplies and the MDP SMMU declaration are now sourced for several core blocks. | A complete reset, RPMh domain, regulator and DMA/IOMMU dependency closure has not yet been collected. | Three repositories establish their branches/commits; LineageOS and DerpFest Atoll data remains platform comparison only and must not be used to fill missing DAVINCI board properties.

The source files above are now locally available, so the former generic indexed SM6150 UFS snippet is superseded and should not be used as evidence. LineageOS and DerpFest snapshots were inspected only for family-level Atoll definitions; no source value from those trees is promoted to a DAVINCI fact.

## Phase 0.3: hardware dependency closure

The targeted DMA/IOMMU, display-panel and memory review is recorded in [DAVINCI_DEPENDENCY_MAP.md](DAVINCI_DEPENDENCY_MAP.md). Source-level findings include the MDP's Apps SMMU stream IDs/mask, SE7 GPI DMA1 mapping, UFS core reset/interconnect/rails, SDE/DSI power and clock dependencies, and the static reserved-memory list. The map labels the evidence confidence and separates DTS declarations from runtime state.

The panel check found upstream `samsung,ams639rq08` support and a DAVINCI tested-by report in the linked LKML patch. The pinned Xiaomi DTS has no such compatible string: it defines EA/EB F10 1080x2340 command-mode nodes, while all three board DT overlays mark SW43404 video active; the base DAVINCI DTS also marks `dsi_sim_vid_display` active. This does not identify the panel in a specific Mi 9T. The final shipped DTBO and panel ID remain unknown.

For memory, `skeleton64.dtsi` leaves a zero-sized memory node for bootloader population. The SoC DTS contains fixed carve-outs and a `cont_splash` reserved region, but no ABL runtime DRAM map or framebuffer pixel format/stride/handoff details. No ABL behavior is inferred from these Linux DTS declarations.

### Reusable

- XNU-8796 baseline, build compatibility work, HFS+/root-volume logic, iOS userland staging, HID event-service integration, and generic software framebuffer presentation are candidates, subject to a DAVINCI compile/boot validation.
- Payload container/ADT serialization tools and shim loader structure are reusable in principle; their platform data is not.
- UFS SCSI/descriptor logic may be reusable after matching DAVINCI's UFS controller and firmware handoff.

### Hardware-specific or missing

- Replace SWEET machine identity, DT contents, CPU topology, GIC/timer configuration, RAM ranges, framebuffer facts, UFS base/state, and all touch/button power and bus setup.
- Phase 1A adds a DAVINCI board expert and CPU0 driver, but framebuffer/display initialization, UFS controller initialization, touch driver binding, SMP and a validated boot shim configuration remain absent.
- Wi-Fi, Bluetooth, cellular, audio, sensors, GPU, camera, fingerprint and other peripheral drivers are outside current SWEET support and remain separate porting work.

### Unknown register addresses and facts

The report does not transfer SWEET addresses to DAVINCI. DTS values now identified include GIC distributor/redistributors, UFSHCI/PHY, GENI SE7/touch, and MDP/DSI controller blocks. The Phase 0.3 map records the scoped DMA/IOMMU and power dependencies. Still unknown: live ABL DRAM/FDT map, exact shipped DTBO/panel selection, active SMMU context state and runtime IOVA mappings, framebuffer handoff format/stride, and whether ABL leaves UFS/display initialized compatibly.

## Bootloader compatibility

SWEET's workflow assumes Xiaomi ABL accepts a boot image v2 passed with `fastboot boot`, preserves its live DT and framebuffer, and leaves UFS operational. Those are SWEET-specific observations in project docs. DAVINCI ABL version, unlock state, temporary boot support, image header expectations, load/ramdisk/DTB offsets, DTB selection, and peripheral handoff need independent evidence. The later authorized Phase 0.4R capture records Linux runtime state only and does not resolve original ABL behavior.

## First possible XNU boot milestone

The first meaningful milestone is XNU entering `arm_init` on DAVINCI, printing an early framebuffer marker or equivalent persistent diagnostic, then completing platform expert initialization and parsing a correct single-CPU topology without exception. This precedes memory allocator, interrupt, storage, and userspace claims. It requires a DAVINCI-compatible ADT and verified RAM map; it is not demonstrated yet. Follow with timer/GIC interrupt, then UFS read-only enumeration, then root filesystem.

## Sources

- [Xiaomi kernel source, davinci-p-oss branch](https://github.com/MiCode/Xiaomi_Kernel_OpenSource/tree/davinci-p-oss)
- [LineageOS Xiaomi SM6150 kernel source](https://github.com/LineageOS/android_kernel_xiaomi_sm6150)
- Repository-local comparison: `tools/mkadt.py`, `shim/{build.sh,shim.c,mmu.h,ufs.c}`, `.github/workflows/xnu.yml`, and relevant XNU patches `0010`, `0016`–`0018`, `0028`, `0030`, `0034`, `0060`, `0062`–`0065`, `0078`.
- Generic platform cross-reference only (not DAVINCI board evidence): [Android kernel/msm `sm6150.dtsi`](https://android.googlesource.com/kernel/msm/%2B/3a0ce433045a110fa946504329e0bad4194d1b43/arch/arm64/boot/dts/qcom/sm6150.dtsi).

## Phase 0.4R live capture update

A read-only rooted capture from the connected DAVINCI Linux system is recorded in [DAVINCI_RUNTIME_CAPTURE.md](DAVINCI_RUNTIME_CAPTURE.md); the capture directory is local evidence and must not be committed. The live Linux FDT and command line select the Samsung EA F10 command-mode software profile, with a matching 1080x2340 60 Hz DRM mode. The same flattened tree carries a conflicting generic simulator `dsi-display-active` flag, so the profile selection is strong Linux evidence but physical panel manufacturer remains unverified. `samsung,ams639rq08` is not present in the captured FDT.

The live FDT provides two DRAM banks and concrete firmware/modem/splash reservations; `/proc/iomem` and meminfo show current Linux reservations and usable memory. This is post-boot Linux state, not an ABL map. The tree confirms UFSHCI at `0x1d84000`, GICv3 and ARMv8 timer declarations; Linux logs confirm GIC redistributors. Runtime IOMMU groups include GPI DMA and MDSS rotator, while live page tables/IOVAs remain unavailable because debugfs was not mounted. The report does not claim XNU or ABL compatibility from these observations.

## Phase 0.5 runtime diagnostic update (2026-12-23)

Targeted read-only ADB queries (single device, root via `su -c id`, no `adb root`, no debugfs mount, no device write) closed the remaining diagnostic gaps exposed by this kernel; details are in [DAVINCI_RUNTIME_CAPTURE.md](DAVINCI_RUNTIME_CAPTURE.md) and [DAVINCI_DEPENDENCY_MAP.md](DAVINCI_DEPENDENCY_MAP.md).

- **Panel:** the Linux software profile is consistently `dsi_ss_fhd_ea_f10_cmd_display` across bootargs, the `msm_drm` module parameter, DRM `panel_info` and the driver-generated EDID (vendor `QCM`, descriptor `ss ea fhd cmd`). This identifies the SS FHD EA F10 command-mode profile (1080x2340@60, 24 bpp, four lanes) but not the physical panel maker/model. No DCS/ID readback, panel device link, MIPI-DSI device or panel-specific boot property is exposed; the EA DT node has `qcom,mdss-dsi-panel-id = <0>`. Physical identity and the original ABL DTBO selection remain blockers.
- **SMMU:** Apps SMMU (`qcom,qsmmu-v500` at `0x15000000`, `qcom,skip-init`, `qcom,use-3-lvl-tables`) has eight TBUs bound to `qsmmuv500-tbu` with declared stream-ID ranges covering 0x000-0x1fff; `/sys/kernel/iommu_groups` enumerates 46 groups including SDE/MDP, rotator, GPI DMA and QUP clients. Debugfs is not mounted and no sysfs interface exposes context-bank registers, page-table bases or active IOVAs. Declared stream IDs/groups are usable as dependencies; active context-bank/IOVA state is still unknown and Linux state cannot prove ABL state.
- **Framebuffer:** no fbdev exists; only DRM. SurfaceFlinger reports 1080x2340@60 compositor layers in `RGBA_8888_UBWC` with 4352-byte stride, but this is not the kernel scanout framebuffer. Live FDT `cont_splash_region` is `0x9c000000` + `0x01700000` and DFPS data is `0x9d700000` (different from the static DTS `0x02300000`/`0x9e300000`), and the selected EA panel node does not enable `qcom,cont-splash-enabled`; `/proc/iomem` has no named framebuffer resource. Kernel framebuffer address/format/stride/ownership and ABL handoff remain unestablished.
- **Correction:** Phase 0.4R misattributed Goodix's DMA path. Goodix is on SE7 `i2c@0xa84000` with `gpi_dma1` (stream `0x4d6`); SE0 `i2c@0x880000` is disabled and uses `gpi_dma0` (stream `0x216`).
- **Boundary:** live bootargs `earlycon=msm_geni_serial,0x880000` conflicts with the live console UART `qcom,qup_uart@0xa88000` (`serial0` alias); verify before selecting an early UART base.

Implication for the port: the panel profile is sufficient to model the display mode/timing later, but the first XNU milestone should not depend on display/framebuffer or SMMU mappings. The next implementation step is a DAVINCI ADT/machine profile for single-core `arm_init` using confirmed RAM/GIC/timer inputs, leaving display, SMMU, UFS and early-console wiring out until their blockers are resolved.

## Phase 1A DAVINCI machine/ADT profile (2026-12-23)

Phase 1A adds an isolated `MACHINE_CONFIG=DAVINCI` target and ADT selector while preserving the default SWEET profile and all existing XNU patches. No display, framebuffer, UFS, SMMU page-table, SMP or early-UART implementation was added.

- **XNU profile:** `xnu/patches/0082-davinci-machine-profile.patch` adds `config/MASTER.arm64.davinci`, `pexpert/pexpert/arm64/DAVINCI.h`, `ARM64_BOARD_CONFIG_DAVINCI` (`MAX_CPUS=1`) in `board_config.h`, 64-byte cache-line settings in `proc_reg.h`, a DAVINCI `ml_enable_monitor()` stub, and `DAVINCI` in `makedefs/MakeInc.def` with plain-arm64 `-march=armv8.2-a+crypto`. The SWEET master-config feature list was copied for DAVINCI but `mockfs`/`sweet_hfs` were removed so DAVINCI does not select SWEET-staged HFS sources.
- **CPU/platform:** `DavinciPlatformExpert.cpp` matches `xiaomi,davinci`; `DavinciCPU.cpp` matches `arm,armv8` and registers CPU0 only (`MPIDR 0`, logical CPU0) via the legacy IOCPU interface and SGI1 self-test. `KernelConfigTables.cpp` and `iokit/conf/files.arm64` carry DAVINCI-guarded entries. No PSCI CPU_ON, secondary CPU, suspend/resume or SMP code was added.
- **GIC/timer:** `pe_fiq.c` and `sleh.c` have DAVINCI GICv3 Group 1 NS branches using GICD `0x17a00000`/size `0x10000`, GICR `0x17a60000`/size `0x100000`, `GICR_PE_SIZE=0x20000`, `DAVINCI_VTIMER_INTID=19`, and `DAVINCI_IPI_SGI=1`. The timer mapping is verified against the live DAVINCI FDT (`interrupts = <GIC_PPI 1>, <GIC_PPI 2>, <GIC_PPI 3>, <GIC_PPI 0>`, virtual = PPI 3 -> INTID 16+3=19) and the existing XNU parser, which requires the ADT `virtual-timer-intid` u32 to be a PPI in `[16,32)`. The Group 1 NS security state itself still needs on-device verification.
- **ADT:** `tools/mkadt.py --machine davinci` emits CPU0 (`arm,armv8`, `reg=0`, `timebase-frequency=19200000`, L2/L3 sizes `0x20000`/`0x100000` from the DAVINCI source DTS), a GIC node with relative reg `<0x16a00000 0x10000 0x16a60000 0x100000>` and `virtual-timer-intid=19`, `/arm-io` containing only `gic`, and no `sweet-fbcon`, `sweet-ufs`, `disp0` or `buttons`. The iPhone X `D22AP`/`iPhone10,3` userland identity and SIP-relaxation policy are retained.
- **Memory:** the default provisional range is `0xb0000000 + 0x4ff00000` after the live-FDT `ramdump_fb` reservation (`0xaf000000 + 0x1000000`) and panic-log carve-out; `--highmem` uses the captured upper bank `0x100000000 + 0xfcc00000` minus the panic log. `/chosen` records `davinci,memory-handoff = "provisional-live-fdt; abl-unverified"` and `davinci,dram-banks` with the captured live-FDT banks. The lower static reservations remain preserved below the exposed range; original ABL memory handoff is still unknown.
- **Validation:** `tools/test_davinci_profile.py` passes all 6 tests (SWEET baseline hashes unchanged, DAVINCI structure/properties, highmem range, QEMU rejection, CLI selector, static `0082` profile/feature-list check); `tools/validate-repo.py` passes 82 patches and all Python/shell syntax checks; `0082` applies after `0001-0081` in patch-order simulation. Full XNU compile/link was not run here because no Apple SDK/buildtree is available; the next step is a `machine_config=DAVINCI` CI build.

Porting implication: this establishes the machine/ADT skeleton and CPU0/GIC/timer wiring, not boot readiness. Generic SWEET-only portability code (kmem RNG, PRNG, pthread, AES/SHA providers, AMFI/HFS/trust cache) still needs DAVINCI enablement before an actual boot test; GIC Group 1 NS behavior, ABL handoff and all display/UFS/SMMU/SMP work remain open.

## Phase 1B build infrastructure (2026-12-27)

- XNU CI targets `macos-26-intel`, selected from probe results (Intel i7-8700B, 4 CPUs, 132 GiB free disk, macOS 26.6, Xcode 26.6, iig `DriverKit-440`); the image has no tested Xcode 15.4.
- `tools/select-xcode15.sh` requires Xcode 15.4 and `iig` `DriverKit-286`, rejecting Xcode 16 iig (`IORPC.kernelContent`). It can use `XCODE15_DEVELOPER_DIR` or install 15.4 via `xcodes` when `install_xcode15=true` (Apple ID secrets required; 2FA may block unattended installs).
- The probe did not test Xcode 15.4; `DriverKit-286` compatibility on `macos-26-intel` / macOS 26.6 remains unverified.
- DAVINCI link fix: `bsd/dev/sweet_sample.c` is now `ARM64_BOARD_CONFIG_SWEET`-guarded (patch `0054`; `0055` offsets updated), removing the DAVINCI reference to SWEET-only `sweet_sample_task` without changing SWEET behavior. Regression test added.
- Xcode 15.4 cache: `xnu.yml` restores/saves only `/Applications/Xcode-15.4.0.app` with a stable `macos-26-intel` / `15.4.0` / `15F31d` / `DriverKit-286` key. Valid hits skip Upterm/install but run full validation; misses/invalid caches reinstall and save before `Build`. Size measurement and the 10 GB cache-limit alternatives are recorded in `DAVINCI_STATUS.md`.
- Existing workflow inputs/defaults (`macos_version=13.5`, `kernel_config=DEVELOPMENT`, `machine_config=SWEET`, `keep_going=true`) are unchanged; no SWEET profile data were modified. No build was dispatched.
- Next: run the DAVINCI workflow build and address the first compile/link failure.
