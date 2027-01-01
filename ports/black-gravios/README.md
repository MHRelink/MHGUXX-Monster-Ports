# Black Gravios / 黑铠龙 v1.0-Relink

[Reservation #10](https://github.com/MHRelink/MHGUXX-Monster-Ports/pull/10) covers species 261, Tower Summit quest and icon 12000261, REM 91261. Local ABI 17 trial. Use build_port.py with local Japanese MH4G RomFS, updated ExeFS, MHGU data, NumPy and the Relink SDK. Keep retail data and generated assets local.

- Use template 5 with private em005_01, Hub 3★ list and G parameters from m10923. Convert body, tail and two diffuse textures, with GU materials and break groups. All 104 matched motions now use MH4G tracks. In 0/103 keep a stationary world track and repeat the full 433 frames with a matching private PSL. In 3/24 import the 39 source tracks including joints 130 and 131, retaining five GU-only tracks. Preserve GU event semantics and the 3/26 loop policy.
- Resolve 23 family selectors for em041. Keep GU area scripts and appended entries. The 4G G-rank decision uses group 0 script 20. No runtime forcing of AI choices.
- On MHGU 1.4.0 the before hook at +0xd2e0b4 checks species, variant, action 7/73 or 7/89 and beam phase 1. Private PSL 2/46 runs GU buildup 261 from 120 through 139, release 260 and impact 380 from 140. GU's own time crossing test at 140 gates attack 26 or 57 (state mask 4). The host executes the normal hit check. No extra projectile or filesystem changes to ordinary Gravios. Run guard_test.c with the ABI 17 SDK headers to check exclusions and both rows.
- Keep both stock PEL tables for the projectile and bind private c and u tables to slots 16 and 17. Port em040_002 emitters and two atlases. Trigger 2043, 2030, 2033, 2041 and 2032 on the private timeline. Shell 13 has a private root for 01u group 2 entries 150 and 151. The beam uses the 4G em040_202 group 6 mesh and texture with GU emitter timing and collision. Keep all shared ARC members identical to stock. Submit charge, ray, smoke and vent at 29, 100, 122 and 140. MH4G request 216 selects em038_se_smoke. Bound it to the 31 frames before 217 at −3 dB and −100 cents. This approximates the stop with a fixed envelope. No Android device or multiplayer testing.

本地试用。集会所★3 的黑铠龙（G级）使用 4G 任务参数。0/103 实测完成多轮原地动作并切换到 1/20。7/73 与 7/89 在隔离存档触发吐息和热爆。3/24 在隔离测试中分别替换 10/161 的 3/25 和 10/148 的 3/7，均在 124 帧交接。日版 1.2 铠龙表中 86 条直接选片均未引用 3/24，保留原入口。2041 另用通道 15，100 至 118 帧，不覆盖 251。完整讨伐、捕获、断尾记录见前版。试玩包不含测试辅助。

The port uses the portable Xianjue FX core with an actor-specific mouth and vent adapter. The guarded beam callback captures motion time and joints. The read-only camera after-hook uses absolute guest address 0xd8909c on GU 1.4.0. Missing scene support keeps the previous projectile and native timeline. Set MH_XIANJUE_ROOT to sdk/runtime-mod/examples/xianjue-fx in a full Relink checkout if needed. xianjue.json drives both build-time markers and the RM Tools --check-xianjue log check. Keep the upstream notice and Mulan PSL v2 in the package.


## Isolating GU shell 13

Both variants share projectile type 111. Keep the original 00 root and the manager cache intact. The GU 1.4.0 before hook at +0xd34508 checks the request and owner before binding a retained 01 root to a single projectile. Mode 0 keeps native audio. Modes 1 and 2 use 803 and 806 with the same mesh and different source alpha. Missing or unexpected resources leave the current root in place. Verify both guard_test.c and shell_guard_test.c against ABI 17.

A target outside the firing arc can cancel the launch during motion 558. Observe the native cancellation flag and launch counter before adding smoke, audio or the attack at 140. Capture both monster orders with RM Tools --pair-stage, then inspect --expect-shell 261/1, 261/2 and 5/1 across separate logs. Confirm a visible beam on the captured frames too. See [installation notes](INSTALL.md).
