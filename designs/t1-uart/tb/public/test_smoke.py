"""Public smoke tests for t1-uart. Agents may read these; they are not the grade."""

import os

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge

N = int(os.environ.get("CLKS_PER_BIT", "8"))


async def reset(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    dut.rst_n.value = 0
    dut.tx_valid.value = 0
    dut.tx_data.value = 0
    dut.rx.value = 1
    await ClockCycles(dut.clk, 5)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 5)
    await FallingEdge(dut.clk)


@cocotb.test()
async def test_tx_0x15a(dut):
    """Send 0x15A and decode the tx line: start, 9 data bits LSB first, parity 1, stop 1."""
    await reset(dut)
    dut.tx_data.value = 0x15A
    dut.tx_valid.value = 1
    for _ in range(4 * N):
        await RisingEdge(dut.clk)
        accepted = int(dut.tx_ready.value) == 1
        await FallingEdge(dut.clk)
        if accepted:
            break
    else:
        assert False, "tx_ready never accepted the word"
    dut.tx_valid.value = 0
    for _ in range(2 * N):  # find the start bit, sampling on falling edges
        if int(dut.tx.value) == 0:
            break
        await FallingEdge(dut.clk)
    else:
        assert False, "no start bit within 2 bit times"
    await ClockCycles(dut.clk, N // 2, rising=False)
    bits = [int(dut.tx.value)]
    for _ in range(11):
        await ClockCycles(dut.clk, N, rising=False)
        bits.append(int(dut.tx.value))
    data = sum(b << i for i, b in enumerate(bits[1:10]))
    assert bits[0] == 0, f"start bit {bits[0]}"
    assert data == 0x15A, f"data {data:#05x}, bits {bits}"
    assert bits[10] == 1, "parity bit must be 1 (mark parity)"
    assert bits[11] == 1, "stop bit must be 1"


@cocotb.test()
async def test_rx_0x0c3(dut):
    """Drive 0x0C3 into rx as a clean frame and check rx_data with no flags."""
    await reset(dut)
    seen = []

    async def monitor():
        while True:
            await RisingEdge(dut.clk)
            if int(dut.rx_valid.value) == 1:
                seen.append((dut.rx_data.value.to_unsigned(), int(dut.rx_parity_err.value),
                             int(dut.rx_frame_err.value)))

    cocotb.start_soon(monitor())
    word = 0x0C3
    for bit in [0] + [(word >> i) & 1 for i in range(9)] + [1, 1]:
        dut.rx.value = bit
        await ClockCycles(dut.clk, N, rising=False)
    dut.rx.value = 1
    await ClockCycles(dut.clk, 3 * N)
    assert len(seen) == 1, f"expected one rx_valid pulse, saw {len(seen)}: {seen}"
    assert seen[0] == (0x0C3, 0, 0), f"got rx_data {seen[0][0]:#05x}, parity_err {seen[0][1]}, frame_err {seen[0][2]}"
