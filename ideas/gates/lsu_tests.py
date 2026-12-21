import random
import cocotb
from cocotb.triggers import Timer

SIZE = {0: 1, 1: 2, 2: 4, 4: 1, 5: 2}

@cocotb.test()
async def test_loads(dut):
    rng = random.Random(1)
    dut.mem_write.value = 0; dut.mem_read.value = 1; dut.store_data.value = 0
    for _ in range(300):
        f3 = rng.choice([0, 1, 2, 4, 5]); n = SIZE[f3]; off = rng.randrange(0, 4, n); word = rng.getrandbits(32)
        dut.funct3.value = f3; dut.addr.value = 0x1000 + off; dut.mem_rdata.value = word
        await Timer(1, "ns")
        v = (word >> 8 * off) & ((1 << 8 * n) - 1)
        if f3 < 4 and v >> (8 * n - 1): v |= 0xFFFFFFFF & ~((1 << 8 * n) - 1)
        got = dut.load_data.value.to_unsigned()
        assert got == v, f"funct3 {f3} offset {off} word {word:#010x}: load_data {got:#010x}, expected {v:#010x}"

@cocotb.test()
async def test_stores_and_alignment(dut):
    dut.mem_rdata.value = 0; dut.store_data.value = 0xA1B2C3D4
    for f3 in (0, 1, 2):
        for off in range(4):
            for wr, rd in ((1, 0), (0, 1), (0, 0)):
                dut.funct3.value = f3; dut.addr.value = off; dut.mem_write.value = wr; dut.mem_read.value = rd
                await Timer(1, "ns")
                bad = off % SIZE[f3] != 0
                assert int(dut.store_misaligned.value) == (wr and bad), (f3, off, wr)
                assert int(dut.load_misaligned.value) == (rd and bad), (f3, off, rd)
                if not wr: assert int(dut.wstrb.value) == 0
                elif not bad: assert int(dut.wstrb.value) == (((1 << SIZE[f3]) - 1) << off) & 15
