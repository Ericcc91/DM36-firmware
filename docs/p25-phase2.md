<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Copyright (c) 2026 lyra XE1POC -->
# P25 Phase 2 (TDMA)

## Experimental radio build

Build from a Linux checkout with the C-SKY toolchain installed.

```sh
python3 tools/build_current.py --board dm36 --p25-phase2
```

The firmware workflow publishes the `p25-phase2-dm36` artifact and the matching `*-p25p2.bin` / `*.json`
release assets with checksums. Their manifest uses variant `p25-phase2` and feature `P25_PHASE2`.
The web flasher selects this experimental image by default; the standard Full image remains available
for M17 and DMR call replay. Release packaging does not change the firmware binary.

In the codeplug editor, create a P25 trunked system with its control frequencies and add a `P25T` channel for the
test talkgroup. Start with the system set to listen only. Select the stored channel from the radio's zone. The radio
tracks TDMA voice grants from supported FDMA and TDMA control channels and shows `P25 P2` on a Phase 2 channel.
Operation after programming runs on the radio. The DM-36 Phase 2 build omits M17 and DMR call replay to fit RAM.

The build enables Phase 2 receive by default. To enable Phase 2 transmit for RF testing, pass
`--p25-phase2-calibration FILE` with a measured profile for this board and configure an authorized system and unit
ID. The profile is a JSON object keyed by board name, with a list of entries containing `low_hz`, `high_hz`,
`power`, `gain_q12` and five ascending `drive` values starting at zero. These values come from measurements of
the uplink modulation and power envelope. The radio checks the profile against the granted frequency, power level
and factory calibration before opening the transmit path. Field interoperability remains experimental.

## Control channel is visible, but there is no voice

Receiving a NAC and showing `Control` does not prove that a Phase 2 voice channel has been acquired. The radio
must first receive a usable channel identifier, the network identity, and a grant for a group it follows. It then
tunes to the voice carrier and slot, acquires TDMA synchronization, and checks the call before opening audio.

Use a new test system to rule out a guessed channel plan without changing a working codeplug:

1. Confirm that the installed firmware version ends in `-p25p2`. The ordinary Full image does not contain this
   receiver, even though its CPS can store TDMA identifier plans.
2. Enter the site's known control channel in **Control channels**. Voice carriers belong there only when the
   site also uses them as alternate control channels.
3. Leave **Channel plan** empty and **Use only the channel plan entered here** off for the first test. Enable
   **Listen only** on the system. Create a `P25T` channel linked to it, enable **Follow every group of the system**
   on that channel, and select it on the radio.
4. Keep the radio on that channel long enough to receive the network status and identifier broadcasts. WACN and
   System ID must be learned as well as NAC; signal strength alone does not establish them.
5. Observe whether a voice grant changes the receive frequency. A retune without audio is a different failure
   from remaining on the control frequency. Record the firmware version and the screen during an active call.

An **Identifier** is a band-plan number, from 0 through 15, carried in a channel grant. It is not an arbitrary row
number for a voice frequency. Its base frequency, spacing, channel type, and slot count must match the site's
announced plan. The receiver divides a TDMA channel number by the slot count to find the carrier and uses the
remainder to select the slot. Enabling **TDMA** and setting **Slots per carrier** to `2` cannot repair a wrong
identifier or base frequency. Programmed identifier rows intentionally take precedence over received updates,
even with **Use only the channel plan entered here** off.

The control frequency and a list of voice frequencies are insufficient to reconstruct the site's identifiers.
Use a verified control-channel decode or a scanner's band-plan display when a manual plan is necessary.

### Why there is no ordinary Phase 2 simplex channel

The current radio implementation starts Phase 2 voice reception from a trunked grant. A conventional `P25`
channel selects the Phase 1 receiver. Manually tuning a voice frequency does not provide the Phase 2 receiver
with the network identity and slot it normally obtains from trunking. A standalone diagnostic receiver would
need explicit WACN, System ID, NAC, and slot settings; this build does not expose that mode.

The receive-acquisition regression tests include entering an ongoing call after its PTT header. A matching clear
Group Voice Channel User message keeps the follower on the granted channel while it waits for the complete ESS.
Audio remains muted until the existing call and encryption checks pass. Host tests exercise signaling, samples,
and audio routing; reception on a live site still requires a physical radio test.

The discriminator tap also keeps a continuous sample clock across intact receive buffers. Interrupt-latency
variation within the provider's existing time-accuracy limit does not restart Phase 2 acquisition. Missing
buffers, overruns, invalid hardware halves, and capture restarts still produce discontinuities; a timed read
does not combine samples from opposite sides of such a gap.

During acquisition the receiver checks the cadence of synchronization headers across several burst pairs.
It can lock when one S-ISCH per pair is lost. The following information-bearing header still identifies
the slot, and the voice path still checks the group and encryption state before playing audio.

## DM36 control and voice tracking in the experimental image

The DM36 `-p25p2` build accepts either discriminator polarity on FDMA control and voice channels.
If a trunking header has a matching NID but the signaling blocks fail CRC, the FDMA probe can stay
for one extra dwell, up to 1200 ms in total. More failed blocks cannot extend it further. A valid block
and the configured identity checks are still required to hold the site. After a voice call, the TDMA
control receiver gets 600 ms to reacquire its first valid LCCH. The normal loss timer then returns to 240 ms.

On a TDMA grant, a busy capture provider gets up to three retries after a successful tune. The receiver
uses the known S-ISCH symbols to update level, offset and timing. A five-tap equalizer compensates for
short echoes when its measured sync error drops by more than half and passes an absolute limit. A new
tune, discontinuity or loss of lock clears the coefficients. Slot, group and clear-call checks still apply.

The RSSI graph follows the actual control or voice frequency and clears its history when that frequency
changes. Samples within 32 ms of tuning, failed tunes and an unlocked synthesizer leave gaps. A control
channel and its voice carriers can differ substantially in strength.

In the host fixture, alternating level changes recovered 80 voice frames compared with 62 before the fix.
With a one-sample echo and a level drop, both polarities recovered all 80 frames bit-for-bit compared with
zero frames before the fix. The longer two-sample echo with a DC offset recovered all 80 with four raw
bit differences before AMBE error correction. These are simulated discriminator samples. They do not measure
RF sensitivity, establish compatibility with every simulcast site, or verify audible output on a handset.

For a field comparison, install the experimental profile with the radio's matching codec. Use an authorized
clear test call and record the **control frequency and NAC**, the **voice frequency and group**, and
whether audio plays and the radio returns to control. At 850 MHz check **RX past bands** and **PLL?**.
Compare the same control carrier at the same location with a known receiver. Extended tuning is experimental
and this change does not adjust the RF front end or the RSSI calibration.

## Initial modem assessment

Phase 2 needs these two waveforms:

| Direction | Modulation | Rate |
|---|---|---|
| Outbound (site to radio) | H-DQPSK | 6000 symbols/s |
| Inbound (radio to site) | H-CPM | 6000 symbols/s |

The HR_C7000 user guide (V2.7, local copy `research/modem/HR_C7000_Document_2.pdf`) was searched for every path the
CPU could use. Pages are the printed footers.

| Need | What the manual documents | Result |
|---|---|---|
| Demodulated or IF samples above 8 kHz | The baseband ADC feeds only the modem block (Fig. 2, p33). No register, RAM window or DMA exposes I/Q, IF or discriminator samples. The FM RX RAM runs at 8 kHz (p271). | No |
| CPU-written modulation above 8 kHz | DAC_CONTROL has no data field (p95). `rf_trans_mode` (p99, p281) selects the output format, not a source. The FM TX RAM runs at 8 kHz (p271). | No |
| A symbol rate other than 4800 | No baud or symbol-rate register exists. 4800 = `modem_clk` 9.8304 MHz / 2048 (derived from p56, p57, p63, p291). The only lever is the global APLL / `modem_clk_div_num`, which rescales the whole modem: FM clocks, 30 ms slot timers, `en_sample`. This is not a documented feature. | Not usable |
| H-DQPSK demodulation | The native demodulator is 4FSK with DMR burst framing around a 48-bit sync (p283–286, p296). It provides no raw symbol stream. | No |
| H-CPM pulse shaping on TX | No TX FIR or pulse-shape register exists. The DMR 4FSK pulse is fixed and undocumented. | No |

The experimental build uses the FM RAM at 8 kHz. The receiver recovers the outbound dibits from the discriminator
and follows the TDMA clock. The transmit path writes shaped H-CPM samples to the modem and schedules the
transmit envelope in the granted slot. The RF response of each radio still needs field measurement.

## What is built (`src/p25p2`)

Coding, framing and the voice channel's MAC follow OP25 (`p25p2_tdma.cc`, `p25p2_vf.cc`, `apps/tdma/*.py`) and
dsd-fme (`p25p2_frame.c`, `p25p2_xcch.c`, `p25p2_vpdu.c`). The code is new.

| Part | Detail |
|---|---|
| Superframe | 12 bursts × 180 dibits (360 ms). Bursts 0-9 alternate logical channels 0 and 1; burst 10 carries the SACCH of channel 1 and burst 11 that of channel 0. |
| ISCH | 20 dibits before each burst. S-ISCH sync `0x575D57F7FF` before bursts 2, 3, 6, 7, 10, 11. I-ISCH is a (40,9) code with channel, location, free and count fields; its generator comes from OP25 `isch.py` (`tools/gen_p25p2_tables.py`). Decoding corrects up to 7 bit errors. |
| DUID | (8,4) code at payload dibits 0, 37, 122, 159. Never scrambled. Corrects 1 bit error. |
| Scrambling | 44-bit LFSR seeded with WACN (20 bits), System ID (12) and NAC (12), 4320 bits per superframe. Payload dibit p of burst b uses sequence dibit 180·b + 10 + p. |
| SACCH | RS(63,35) over GF(64) (x^6+x+1, roots α^1..α^28), shortened by 5 and punctured by 6: 52 hex bits carry a 168-bit MAC PDU and CRC-12. |
| FACCH | The same code shortened by 9 and punctured by 9: 45 hex bits carry a 144-bit PDU and CRC-12. |
| CRC-12 | x^12+x^11+x^7+x^4+x^2+x+1, inverted. |
| 4V / 2V | Four (two) 72-bit voice code words. ESS-B is spread over the four 4V bursts; the 2V carries ESS-A (RS(44,16,29)): algorithm ID, key ID, MI. |
| Voice code words | AMBE+2 3600x2450 frames in DMR's exact 72-bit air form (same Golay codes, whitening and interleave). The generator stops if OP25's interleave ever differs from DMR's. A Phase 2 radio could pass frames to the DMR vocoder unchanged. |
| MAC PDUs | MAC_PTT (MI, algorithm, key, source, group), MAC_END_PTT (color code, source, group), MAC_ACTIVE / HANGTIME / IDLE with Group Voice Channel User (abbreviated, opcode 0x01), Null fill. |
| Sender (`p2_tx`) | One logical channel: MAC_PTT ×2 on FACCH, then 4V 4V 4V 4V 2V (18 frames per 360 ms) with MAC_ACTIVE on SACCH, then MAC_END_PTT ×2, MAC_HANGTIME, MAC_IDLE. Underruns are padded with the AMBE+2 silence frame. |
| Receiver (`p2_rx`) | Finds S-ISCH (up to 4 bit errors), takes the burst number from the I-ISCH, then descrambles, decodes and hands out MAC PDUs and code words with the encrypted flag. |

Encryption: MAC_PTT's algorithm ID, the ESS, or the encrypted bit of the voice channel user message marks a call
encrypted. The receiver reports it and the radio would mute it. Nothing is decrypted, and there is no key input.

### Inbound bursts (radio to site): an assumption

OP25, dsd-fme and sdrtrunk decode outbound only, and TIA-102.BBAC is not available here. The subscriber's inbound
bursts are therefore built with:
- The outbound logical structure: DUID, 4V/2V/FACCH/SACCH payload, scrambling.
- 20 zero dibits in place of the inbound physical framing (guard, ramp, sync).
- Timing in the slot's positions of the received superframe, with no offset.

The site simulator decodes them at those positions. Check the inbound burst structure and timing against
TIA-102.BBAC before any Phase 2 PHY uses this code.

## Validation (`tools/p25p2_validate.py`, results in `results/p25p2-validation.json`)

`tests/p25p2/p2_air.c` writes a voice channel's outbound stream as dibits:
- WACN BEE00, System ID 3A5, NAC 293.
- Three idle superframes.
- A call on each logical channel: TG 1234 from 0xABCDE, and TG 4321 from 777.
- 60 voice frames per call, built from known parameter bits with the radio's DMR FEC encoder.
- The ends of the calls, then idle superframes.

| Decoder | Checked | Result |
|---|---|---|
| dsd-fme `-f2 -X BEE003A5293` | Sync, ISCH, DUID, descrambling, RS + CRC-12 of SACCH/FACCH | Every PDU accepted |
| | MAC_PTT ×2 per channel with TG/SRC | Matches |
| | MAC_ACTIVE with Group Voice Channel User on the right VCH | Matches |
| | MAC_END_PTT ×2 per channel (CRC; dsd-fme prints its stored call, which matches) | Matches |
| | ESS-B algorithm 0x80 | Matches |
| | 62 AMBE frames per channel (60 + 2 silence pads) | 62/62 per channel identical to what went in, 0 Golay corrections |
| OP25 `apps/tdma` (Python) | Its own LFSR, ISCH and DUID tables, and burst types | 72 S-ISCH, 72 I-ISCH, 0 unknown; 4V/2V/SACCH/FACCH all typed |
| | Voice code words (deinterleave, Golay) | 62/62 per channel identical |

The OP25 Python modules are Python 2. The validator replaces the one incompatible function at run time
(`rs.gly23127GetSyn`, `/` to `//`); nothing else is changed.

Host tests:
- `tests/p25p2/test_p2.c`:
  - RS with errors and erasures up to the bound.
  - SACCH/FACCH with hex bit errors.
  - ESS with 14 symbol errors.
  - ISCH with 7 bit errors and DUID with 1.
  - Scrambled 4V/2V round trips.
  - A call on each channel through the stream receiver, starting in noise.
- `tests/p25t/test_su.c`:
  - Phase 2 voice channels in the simulated site.
  - Units follow a TDMA grant and make a group call in their slot, and the other unit hears it.
  - A unit without a Phase 2 transmitter refuses the grant.

## Build

`--p25-phase2` applies the Phase 2 radio overlay and its receive-acquisition fixes after the shared firmware
patches. It includes `core/p25p2`, the trunk follower integration, and the HR_C7000 discriminator tap. The build
requires P25 trunking and uses separate RAM for the Phase 1 engine while the AMBE vocoder receives Phase 2 voice.

The firmware workflow runs `p25TrunkTest`, `radioCoreTestP25T`, `phase2ReceiveGateTest`, and `hrc7000AirTest`
against this prepared Phase 2 tree before publishing its artifact. The ordinary firmware's tests alone do not
exercise the Phase 2 overlay.
