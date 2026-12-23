# HackiOS DAVINCI

Project goal:
Port the iOS 16 generation XNU kernel and
iOS 16.7.16 userland to Xiaomi Mi 9T.

Target:
- Device: Xiaomi Mi 9T
- Codename: davinci
- SoC: Qualcomm SM7150-AA
- CPU: ARM64
- GPU: Adreno 618

Upstream:
https://github.com/dipa-studio/ios-sweet

## Rules

1. Minimize token consumption.
2. Never read the entire XNU source tree.
3. Use targeted searches and relevant source files.
4. Never assume SWEET and DAVINCI hardware
   are interchangeable.
5. Never invent hardware register addresses.
6. Verify hardware claims against source code,
   device trees or technical documentation.
7. Keep DAVINCI_STATUS.md updated.
8. Keep DAVINCI_PORTING.md updated.
9. Work on one hardware subsystem at a time.
10. Preserve upstream functionality.

## Safety

- Never flash device partitions.
- Never erase userdata.
- Never run destructive fastboot commands.
- Never overwrite recovery, bootloader or modem.
- Never commit IPSW files or iOS root images.
- Never commit private partition backups.
- Never expose device-specific identifiers.
- Ask for explicit approval before any
  operation that modifies the phone.

## Workflow

Every task must finish with:
- Changed files
- Tests performed
- Results
- Known blockers
- Next smallest actionable task

Do not claim successful hardware support
without an actual test or verifiable evidence.
