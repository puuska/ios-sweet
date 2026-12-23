# DAVINCI Phase 0.4R runtime capture

Date: 2026-12-23 UTC. Device reported by user as Xiaomi Mi 9T (`davinci`), DerpFest 17, rooted over USB ADB. This document and capture describe the running Linux system only.

## Validation and method

- `adb devices -l` reported exactly one attached device in `device` state. The device identifier was deliberately omitted.
- `adb shell su -c id` returned `uid=0`; no `adb root` was used and no authorization popup appeared.
- Reads were performed through ADB and `su`; there was no reboot, fastboot, flashing, partition write, build, kernel/shim edit, or device configuration change.
- `/sys/firmware/fdt` was readable (540,027 bytes). It was decoded with host `dtc`. `/sys/firmware/devicetree/base` was available and also captured/decoded. `/proc/device-tree` fallback was unnecessary.
- Kept FDT artifacts are `devicetree/fdt.redacted.dtb`, `devicetree/fdt.redacted.dts`, and `devicetree/base.redacted.dts`. They contain redacted serial, CPU ID and PARTUUID bootargs. The unredacted temporary raw FDT and decoded text were removed from `/tmp` after analysis. The binary in this directory is a recompiled redacted FDT, not the exact original bytes.
- Captured `/proc/iomem`, `/proc/meminfo`, `/proc/cmdline`, `/proc/bootconfig`; filtered dmesg; IOMMU group paths; available SMMU/debugfs status; display/DRM/backlight attributes; and a filtered set of boot/board/display properties. Bootconfig was unavailable (empty/unreadable in this kernel interface).
- Debugfs was not mounted; it was not mounted for this capture. No SMMU register, page-table or active IOVA dump was available.
- Capture files are chmod 0600 under a private local directory. Do not commit `runtime-capture/` or publish it. If files are copied elsewhere, preserve the redactions.

## Findings and confidence

- **Panel selection:** high confidence that this Linux boot selected the EA F10 command-mode software profile: the captured FDT bootargs name `dsi_ss_fhd_ea_f10_cmd_display` (`runtime-capture/davinci/devicetree/fdt.redacted.dts:21748`), matching `qcom,dsi-display@29` (`:21366-21373`) and `qcom,mdss_dsi_ss_fhd_ea_f10_cmd` (`:19869-19875`). DRM reports connected DSI-1 at 1080x2340x60 (`runtime-capture/davinci/sysfs/display.txt`). The FDT also sets `qcom,dsi-display-active` on `dsi_sim_vid_display` (`:21058-21066`), which conflicts with the bootargs selector. Physical panel maker/model is therefore not verified. The literal `samsung,ams639rq08` compatible is absent.
- **Panel configuration:** command mode, 24 bpp, burst traffic and four lanes are declared (`:19874-19894`); 1080x2340 at 60 Hz with H/V front/back porch 64 and pulse widths 20 (`:19934-19952`). Initialization and shutdown DCS command arrays are at `:19953-19956`. Panel references `vddio` and `vdda-3p3` supply entry (`:19925`, supply node `:21004-21021`), DSI shared supplies include LAB/IBB, and reset GPIO declaration is at `:19930-19931`. DCS backlight range is 4..2047; sysfs max is 2047, current brightness 0 (`sysfs/display.txt`). These are declarations/status, not proof the rails are currently enabled.
- **DRAM and reserved memory:** current FDT has two banks (`:21768-21772`): base 0x80000000 size 0x80000000, then base 0x100000000 size 0xfcc00000. `/proc/iomem` shows current Linux System RAM extents and holes; `MemTotal` is 5,619,936 kB. FDT contains firmware/secure/modem and other reservations, including modem 0x8b000000 + 0x08400000 (`:21883-21887`) and continuous splash 0x9c000000 + 0x01700000 (`:22005-22009`). Splash reservation does not establish a live framebuffer's pixel format, stride or ownership.
- **UFS:** live FDT declares UFSHCI at 0x1d84000, ICE at 0x1d90000, one lane, IRQ and named clock set (`:4703-4720`). `/proc/iomem` shows UFS/PHY/ICE resources claimed. No UFS host IOMMU stream tuple is declared in the host node; active DMA mapping remains unknown.
- **GIC/timer:** live FDT declares GICv3 (`:480`) and ARMv8 generic timer (`:529`). Filtered dmesg records Linux GIC redistributor discovery for CPUs 1-7. This does not establish XNU configuration or ABL state.
- **DMA/IOMMU:** Goodix is on SE7 `i2c@0xa84000` (`status = "ok"`, phandle `0x2cd`) with TX/RX DMA from `gpi_dma1` (phandle `0x183` = `qcom,gpi-dma@0xa00000`), whose Apps SMMU cell `<0x30 0x4d6 0x00>` is stream ID `0x4d6` with zero mask (`:843-855`). The separate SE0 `i2c@0x880000` is `status = "disabled"` and references `gpi_dma0` (phandle `0x165` = `qcom,gpi-dma@0x800000`), whose stream ID is `0x216` (`:827-840`); do not attribute that mapping to Goodix. Goodix at I2C address 0x5d is `goodix,gt9889` with F10 configuration (`:9247-9276`). SDE's IOMMU tuple is `<0x30 0x800 0x440>` (`:9824-9839`); `/sys/kernel/iommu_groups` contains GPI DMA and MDSS rotator entries. These identify declared contexts and enumerated groups, not current page tables/IOVAs. (Phase 0.5 corrects the Phase 0.4R attribution of this path.)
- **Boot/ABL boundary:** Linux cmdline includes DTB index 0 and DTBO index 1 and the panel selector (`:21748`). This is the command line visible to the running kernel, not an authoritative description of ABL's pre-handoff memory map or overlay-selection algorithm. Current Linux FDT may be modified by bootloader and kernel; original ABL FDT, its reservations, and initialized device state remain unknown.

Detailed dependency closure is in `DAVINCI_DEPENDENCY_MAP.md` under Phase 0.4R.

## Future read-only capture procedure

Use this only on an explicitly authorized device session. Stop before any collection if the checks fail.

1. Run `adb devices -l`; proceed only for exactly one connected entry whose state is `device`. Do not print or retain its serial. Run `adb shell su -c id`; require `uid=0`. Do not use `adb root`. If a root authorization prompt appears, wait for the user to approve it.
2. Create a private host directory with mode 0700. Use only `adb exec-out su -c 'cat …'` or shell reads. Capture the raw `/sys/firmware/fdt` if readable; otherwise recursively read `/sys/firmware/devicetree/base`, falling back to `/proc/device-tree`. Never mount filesystems or debugfs.
3. Capture `/proc/iomem`, `/proc/meminfo`, `/proc/cmdline`, `/proc/bootconfig`; filter `dmesg` to the hardware terms in the Phase 0.4R request; enumerate `/sys/kernel/iommu_groups`; inspect only an already-mounted `/sys/kernel/debug` for SMMU diagnostics; read DRM/panel/backlight sysfs; and query only selected non-identity `ro.boot`, `ro.hardware`, `ro.board` and panel/display properties.
4. Decode DTB on the host if `dtc` is available. Redact serial, IMEI/MEID, MAC, CPU/device IDs, PARTUUIDs, and other unique values from all text, DTS and binary-derived output **before** retaining or sharing it. Recompile a redacted DTS to a redacted DTB if a binary artifact is needed. Remove unsanitized temporary copies securely according to local policy.
5. Record the capture date, exact read sources, unavailable interfaces, and the Linux-versus-ABL boundary. Do not claim physical panel identity from a software profile selector alone, or infer absent ABL values.

This capture reached the requested Phase 0.4R endpoint. The remaining unknowns are the physically installed panel identity, original ABL FDT/memory handoff, framebuffer format/stride and handoff ownership, active SMMU mappings, and ABL's UFS/display initialization state.

The filtered boot-property query returned only generic Qualcomm hardware values (`ro.boot.hardware=qcom`, `ro.hardware=qcom`, `ro.product.board=sm6150`); it exposed no separate panel property (`properties/boot-display-properties.txt`). Filtered dmesg records DSI controller 0 IRQ registration (`logs/dmesg-hardware-filtered.txt:910`).

## Phase 0.5 targeted follow-up capture (2026-12-23)

Scope: close the remaining read-only runtime diagnostic gaps for panel identity, SMMU and framebuffer without repeating Phase 0.4R captures. Before querying, `adb devices` reported exactly one entry in `device` state and `adb shell su -c id` returned `uid=0(root)` (KernelSU context). No `adb root`, debugfs mount, reboot, fastboot, partition access, device write or build was performed. New capture files are mode 0600 under `runtime-capture/davinci/sysfs/`.

### Panel identity

- **DRM connector:** `card0-DSI-1` is `connected`/`enabled`, mode `1080x2340x60x179431`, `dpms=Off`. The vendor connector attribute `/sys/class/drm/card0-DSI-1/panel_info` reports `panel_name=dsi_ss_fhd_ea_f10_cmd_display` (`sysfs/panel-info.txt`, `sysfs/panel-identity-extra.txt`).
- **Panel driver/module sysfs:** `/sys/module/msm_drm/parameters/dsi_display0` reports `dsi_ss_fhd_ea_f10_cmd_display:`. The `msm-dsi-display` driver binds `soc:qcom,dsi-display` and `soc:qcom,dsi-display-secondary`; the device exposes Xiaomi controls (`anti_flicker`, `doze_mode`, `doze_status`, `dynamic_dsi_clock`, `fod_ui`, `hbm`) but no panel-ID attribute. `ae94000.qcom,mdss_dsi_ctrl0` and `ae94400.qcom,mdss_dsi_phy0` expose no panel ID, and `/sys/bus/mipi-dsi/devices` and `/sys/bus/mipi-dsi/drivers` are empty. `panel0-backlight` resolves to `ae00000.qcom,mdss_mdp`, not a panel device.
- **Device links:** `/sys/class/drm/card0-DSI-1/device -> ../../card0`; no panel consumer/supplier link is exposed because the panel remains a DT node rather than a Linux device.
- **EDID:** `/sys/class/drm/card0-DSI-1/edid` is a valid 128-byte EDID (`sysfs/panel-edid-hex.txt`): manufacturer ID `QCM` (0x446d), product `0x0001`, serial `0x00000001`, week 27/year 2006, EDID 1.3, name descriptor `ss ea fhd cmd`. The fixed synthetic-looking fields and descriptor matching the DT panel name indicate a driver-generated EDID, not an independent panel EEPROM read.
- **DSI/DT:** selected `qcom,dsi-display@29` (`devicetree/fdt.redacted.dts:21366-21373`) maps to `qcom,mdss_dsi_ss_fhd_ea_f10_cmd` (`:19869-19875`), which declares panel name `ss ea fhd cmd dsi panel`, `qcom,mdss-dsi-panel-id = <0>`, and model `SS FHD EA CMD PANEL` (`:19870-19872`). The live tree still has a conflicting `qcom,dsi-display-active` flag on `dsi_sim_vid_display` (`:21058-21066`); the effective selector is the bootargs/module parameter.
- **Kernel display logs:** the current dmesg ring buffer starts at uptime ~47,955 s, so boot-time panel probe logs are not retained. Filtered dmesg retains DSI controller 0 IRQ registration (`logs/dmesg-hardware-filtered.txt:910`) but no panel-ID readout.
- **Boot properties:** no panel-specific property; only `ro.boot.hardware=qcom`, `ro.hardware=qcom`, `ro.product.board=sm6150` (`properties/boot-display-properties.txt`). `getprop` has no panel-ID key. Bootargs `msm_drm.dsi_display0=dsi_ss_fhd_ea_f10_cmd_display:` (`:21748`) is the selector.
- **Touch driver attributes:** `panel_color`, `panel_display`, `panel_vendor` are empty and `touch_vendor=0` (`sysfs/panel-identity-extra.txt`); they do not identify the display panel.

Result: the Linux-selected software profile is consistently the SS FHD EA F10 command-mode panel (1080x2340@60, 24 bpp, four lanes). Confidence is **high for the software profile**, but physical panel manufacturer/model is **not independently verified**: no runtime DCS/ID readback is exposed, the EDID is driver-generated, and `samsung,ams639rq08` remains absent. The original ABL DTBO/panel selection and physical identity remain blockers.

### SMMU

- **Declared topology:** live FDT declares Apps SMMU at `0x15000000` (size `0x100000`) with TCU at `0x15182000` (size `0x20`), compatible `qcom,qsmmu-v500`, `#iommu-cells = <2>`, `qcom,skip-init`, `qcom,use-3-lvl-tables`, and `qcom,actlr = <0x800 0x7ff 0x103 0x1000 0x3ff 0x103 0x1460 0x1f 0x303>` (`devicetree/fdt.redacted.dts:13754-13771`). `qcom,skip-init` preserves context banks used by other execution environments; it does not prove ABL's mappings.
- **TBUs:** eight children are declared and bound to `qsmmuv500-tbu` (`sysfs/smmu-extra.txt`): `anoc_1` 0x000-0x3ff, `anoc_2` 0x400-0x7ff, `mnoc_hf_0` 0x800-0xbff, `mnoc_hf_1` 0xc00-0xfff, `mnoc_sf_0` 0x1000-0x13ff, `compute_dsp_0` 0x1400-0x17ff, `adsp` 0x1800-0x1bff, `anoc_1_pcie` 0x1c00-0x1fff (`:13774-13884`). These are declared stream-ID ranges, not hardware context-bank assignments.
- **Runtime interfaces:** `15000000.apps-smmu` is bound to `arm-smmu`; parameters are `disable_bypass=Y`, `force_stage=0`, `tbu_testbus_sel=15`, `tcu_testbus_sel=3`. `/sys/kernel/iommu_groups` has 46 groups; captured devices include `ae00000.qcom,mdss_mdp` (group 8), `ae00000.qcom,mdss_mdp:qcom,smmu_sde_sec_cb` (group 41), rotator secure/unsecure (groups 42/43), `800000.qcom,gpi-dma` (group 5), `a00000.qcom,gpi-dma` (group 6), and QUP wrappers (groups 0/1) (`sysfs/iommu-groups.txt`). Sampled group reserved regions (0,1,5,8,41,42,43) contain only MSI `0x8000000-0x80fffff` (`sysfs/smmu-extra.txt`). `/proc/interrupts` shows arm-smmu context/global fault IRQs with zero counts; this is not mapping evidence.
- **Unavailable:** `/sys/kernel/debug` is not mounted (and was not mounted); `/sys/class/iommu` is empty; no sysfs attribute exposes context-bank registers, SMR/S2CR programming, page-table bases or active IOVAs. Declared stream IDs, TBU ranges, Linux IOMMU groups and group membership are established; active context/page-table/IOVA state is not. A later purpose-built read-only diagnostic is required, and Linux runtime state still cannot prove ABL's pre-Linux SMMU state.

### Framebuffer

- **No fbdev:** `/proc/fb` and `/sys/class/graphics` are empty; only DRM `/dev/dri/card0` and `renderD128` exist (`sysfs/framebuffer-extra.txt`). `card0-DSI-1` is connected/enabled at 1080x2340@60; `card0-Virtual-1` is disabled.
- **Current compositor:** Android SurfaceFlinger reports active mode 1080x2340@60 and layers in `RGBA_8888_UBWC` with 4352-byte stride and 10,313,728-byte plane size for 1080x2340 (`sysfs/framebuffer-compositor.txt`). This is current Linux/Android compositor state, not the kernel scanout framebuffer or ABL handoff.
- **Reserved splash:** live FDT declares `cont_splash_region@9c000000` with `reg = <0x0 0x9c000000 0x0 0x1700000>` (`devicetree/fdt.redacted.dts:22005-22009`) and `dfps_data_region@9d700000` size `0x100000` (`:22011-22012`). The live FDT size (`0x01700000`) differs from the static Xiaomi DTS value (`0x02300000`) recorded in Phase 0.3, and DFPS data moves from static `0x9e300000` to live `0x9d700000` (immediately after the live splash region). The selected EA panel node does not contain `qcom,cont-splash-enabled`; only other Xiaomi video-mode nodes do (`:20137`, `:20251`, `:20365`). `/proc/iomem` has no named framebuffer/splash resource; `0x9c000000` lies inside `System RAM` range `97f17000-9e3fffff` (`proc/iomem.txt:64`).
- **No other diagnostics:** current dmesg has zero matches for `simplefb`/`framebuffer`/`cont_splash`/`fb0:` (`sysfs/framebuffer-extra.txt`); the device has no `drm_info`, `modetest` or `python3`; debugfs is not mounted.
- **Result:** current Linux compositor format/stride/mode is known, but the kernel scanout framebuffer's physical/IOVA address, format, stride and ownership (and ABL's handoff) remain unestablished. The `cont_splash` carve-out cannot be assumed to be the active scanout buffer.

### Additional boundary observation

The live bootargs include `earlycon=msm_geni_serial,0x880000` (`:21748`), while the live FDT's console-capable UART is `qcom,qup_uart@0xa88000` (`compatible = "qcom,msm-geni-console"`, `status = "ok"`, IRQ `0x163`, `:9197-9210`) and `serial0` aliases to it (`:21757`). The node at `0x880000` is `i2c@0x880000` with `status = "disabled"` (`:8950-8963`). Do not treat the Linux earlycon argument as the DAVINCI UART base without resolving this conflict.

### Phase 0.5 endpoint

Read-only diagnostics are exhausted for the interfaces this kernel exposes: the panel software profile is identified, SMMU declared stream IDs/TBU ranges/IOMMU groups are identified, and active SMMU mappings plus kernel framebuffer handoff remain unavailable. No hardware support is claimed; original ABL state remains unproven. New capture files: `sysfs/panel-info.txt`, `sysfs/panel-edid-hex.txt`, `sysfs/panel-identity-extra.txt`, `sysfs/smmu-extra.txt`, `sysfs/framebuffer-extra.txt`, `sysfs/framebuffer-compositor.txt`.

## Phase 1A consumption of runtime evidence (2026-12-23)

Phase 1A used the captured runtime evidence only as provisional machine/ADT input; no new device queries were performed. The DAVINCI profile consumes:

- CPU0 `compatible = "arm,armv8"` and `reg = <0x0 0x0>` from live FDT `:18-25` (also confirmed by Xiaomi `sdmmagpie.dtsi:59-96`).
- GICD `0x17a00000`/`0x10000`, GICR `0x17a60000`/`0x100000`, and `redistributor-stride = 0x20000` from live FDT `:480-486` (source DT `sdmmagpie.dtsi:775-785`).
- ARMv8 timer `clock-frequency = 19200000` and PPI order `1/2/3/0` from live FDT `:529-532`; virtual PPI 3 -> INTID 19, matching the XNU parser's `[16,32)` PPI check.
- Live-FDT memory banks `0x80000000 + 0x80000000` and `0x100000000 + 0xfcc00000` (`:21768-21772`) and the `ramdump_fb_region@af000000` reservation (`0xaf000000 + 0x1000000`, `:22026-22029`) used to choose the provisional DAVINCI ADT ranges. The ADT records `davinci,memory-handoff = "provisional-live-fdt; abl-unverified"`.

These values remain post-boot Linux observations, not proof of original ABL state. No display, framebuffer, UFS, SMMU page-table, SMP or early-UART support was implemented in Phase 1A.
