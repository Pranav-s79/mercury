# t1-uart: 9-bit UART with mark parity
Full-duplex UART. Not a stock 8N1 UART: read the frame format carefully.

## Parameters
- CLKS_PER_BIT (int, >= 8, even): clock cycles per bit. Tested at 8 and 16.

## Ports (names, widths and directions are fixed). Top module: uart
| port | dir | width | notes |
| clk | in | 1 | rising edge |
| rst_n | in | 1 | asynchronous assert, active low |
| tx_data | in | 9 | word to send |
| tx_valid | in | 1 | |
| tx_ready | out | 1 | high when the transmitter is idle |
| tx | out | 1 | serial out, idles high |
| rx | in | 1 | serial in, asynchronous to clk, idles high |
| rx_data | out | 9 | received word |
| rx_valid | out | 1 | one-cycle pulse per received frame |
| rx_parity_err | out | 1 | valid in the rx_valid cycle |
| rx_frame_err | out | 1 | valid in the rx_valid cycle |

## Frame (12 bits, each CLKS_PER_BIT cycles)
start (0), data bit 0 ... data bit 8 (LSB first), parity, stop (1).
Parity is mark parity: the parity bit is always 1, whatever the data.

## Transmitter
- A word is accepted on a rising edge where tx_valid && tx_ready.
- The start bit begins on the cycle right after the accepting edge. Each bit holds for exactly CLKS_PER_BIT cycles.
- tx_ready is low from the accepting edge until the stop bit has been driven for its full CLKS_PER_BIT cycles, then high.
- With tx_valid held high, frames go back to back with no idle gap.
- tx is 1 whenever idle and while in reset.

## Receiver
- rx must pass through a 2-flop synchronizer before any use.
- A start is a high-to-low transition while idle. The receiver checks rx again at the middle of the start bit; if it is high, the start is a glitch and the receiver returns to idle without a frame.
- Each later bit is sampled once at its middle.
- After sampling the stop bit, the receiver pulses rx_valid for one cycle with rx_data = data bits, rx_parity_err = (parity bit != 1), rx_frame_err = (stop bit != 1). rx_data is presented even if a flag is set.
- After a frame error, the receiver ignores rx until it has seen rx high for one full bit time (CLKS_PER_BIT consecutive cycles). Only then can a new start be detected.
- No frame produces more than one rx_valid pulse.

## Reset
While rst_n is low: tx = 1, rx_valid = 0; tx_ready = 1 after release. Reset mid-frame aborts both directions cleanly; the next frame after release must work.
