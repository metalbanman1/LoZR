"use strict";
// A small Game Boy CPU (SM83) for the tracker. It runs the game's own bingo checks (patches/bingo.py goalcheck_N, in
// bank $0D) on the memory the tracker reads, so a square counts exactly as it does in the game.
//   bank: bank $0D (mapped at $4000-$7FFF), start: the check's address, read(address): a byte or undefined.
// Gives true when the check is done (it returns with Z set), false when not, null when it needed memory the
// tracker does not read or code outside bank $0D.
function runBankCheck(bank, start, read) {
    let a = 0, b = 0, c = 0, d = 0, e = 0, h = 0, l = 0, sp = 0xDFF0, pc = start;
    let fz = false, fn = false, fh = false, fc = false;
    let missing = false;
    const writes = new Map();
    const END = 0xFFFF;

    function rd(address) {
        address &= 0xFFFF;
        if (writes.has(address)) return writes.get(address);
        if (address >= 0x4000 && address < 0x8000) return bank[address - 0x4000];
        const value = read(address);
        if (value === undefined || value === null) { missing = true; return 0; }
        return value;
    }
    function wr(address, value) { writes.set(address & 0xFFFF, value & 0xFF); }
    function next() { const value = rd(pc); pc = (pc + 1) & 0xFFFF; return value; }
    function next16() { const low = next(); return low | next() << 8; }
    function signed(value) { return value < 0x80 ? value : value - 0x100; }
    function push(value) { sp = (sp - 2) & 0xFFFF; wr(sp, value); wr(sp + 1, value >> 8); }
    function pop() { const value = rd(sp) | rd(sp + 1) << 8; sp = (sp + 2) & 0xFFFF; return value; }
    function hl() { return h << 8 | l; }
    function setHl(value) { h = value >> 8 & 0xFF; l = value & 0xFF; }
    function flags() { return (fz ? 0x80 : 0) | (fn ? 0x40 : 0) | (fh ? 0x20 : 0) | (fc ? 0x10 : 0); }
    function setFlags(value) { fz = !!(value & 0x80); fn = !!(value & 0x40); fh = !!(value & 0x20); fc = !!(value & 0x10); }
    function reg(index) {
        switch (index) {
            case 0: return b; case 1: return c; case 2: return d; case 3: return e;
            case 4: return h; case 5: return l; case 6: return rd(hl()); default: return a;
        }
    }
    function setReg(index, value) {
        value &= 0xFF;
        switch (index) {
            case 0: b = value; break; case 1: c = value; break; case 2: d = value; break; case 3: e = value; break;
            case 4: h = value; break; case 5: l = value; break; case 6: wr(hl(), value); break; default: a = value;
        }
    }
    function pair(index) {  // BC, DE, HL, SP
        switch (index) { case 0: return b << 8 | c; case 1: return d << 8 | e; case 2: return hl(); default: return sp; }
    }
    function setPair(index, value) {
        value &= 0xFFFF;
        switch (index) {
            case 0: b = value >> 8; c = value & 0xFF; break;
            case 1: d = value >> 8; e = value & 0xFF; break;
            case 2: setHl(value); break;
            default: sp = value;
        }
    }
    function condition(index) { return [!fz, fz, !fc, fc][index]; }
    function alu(op, value) {
        let result;
        const carry = fc ? 1 : 0;
        switch (op) {
            case 0: result = a + value; fh = (a & 15) + (value & 15) > 15; fc = result > 255; fn = false; a = result & 255; fz = a === 0; break;
            case 1: result = a + value + carry; fh = (a & 15) + (value & 15) + carry > 15; fc = result > 255; fn = false; a = result & 255; fz = a === 0; break;
            case 2: result = a - value; fh = (a & 15) < (value & 15); fc = result < 0; fn = true; a = result & 255; fz = a === 0; break;
            case 3: result = a - value - carry; fh = (a & 15) < (value & 15) + carry; fc = result < 0; fn = true; a = result & 255; fz = a === 0; break;
            case 4: a &= value; fz = a === 0; fn = false; fh = true; fc = false; break;
            case 5: a ^= value; fz = a === 0; fn = fh = fc = false; break;
            case 6: a |= value; fz = a === 0; fn = fh = fc = false; break;
            default: result = a - value; fz = (result & 255) === 0; fh = (a & 15) < (value & 15); fc = result < 0; fn = true;
        }
    }
    function prefixed() {
        const op = next(), index = op & 7, bit = op >> 3 & 7;
        let value = reg(index);
        switch (op >> 6) {
            case 0: {
                let carry;
                switch (bit) {
                    case 0: carry = value >> 7; value = value << 1 | carry; break;               // rlc
                    case 1: carry = value & 1; value = value >> 1 | carry << 7; break;           // rrc
                    case 2: carry = value >> 7; value = value << 1 | (fc ? 1 : 0); break;        // rl
                    case 3: carry = value & 1; value = value >> 1 | (fc ? 0x80 : 0); break;      // rr
                    case 4: carry = value >> 7; value = value << 1; break;                       // sla
                    case 5: carry = value & 1; value = value >> 1 | (value & 0x80); break;       // sra
                    case 6: carry = 0; value = (value >> 4 | value << 4) & 0xFF; break;          // swap
                    default: carry = value & 1; value = value >> 1;                              // srl
                }
                value &= 0xFF;
                fz = value === 0; fn = fh = false; fc = !!carry;
                setReg(index, value);
                break;
            }
            case 1: fz = !(value >> bit & 1); fn = false; fh = true; break;
            case 2: setReg(index, value & ~(1 << bit)); break;
            default: setReg(index, value | 1 << bit);
        }
    }

    push(END);
    for (let step = 0; step < 50000; step++) {
        if (pc === END) return missing ? null : fz;
        if (pc < 0x4000 || pc >= 0x8000) return null;
        const op = next();
        if (op >= 0x40 && op < 0x80) {
            if (op === 0x76) return null;  // halt
            setReg(op >> 3 & 7, reg(op & 7));
            continue;
        }
        if (op >= 0x80 && op < 0xC0) { alu(op >> 3 & 7, reg(op & 7)); continue; }
        if ((op & 0xC7) === 0x06) { setReg(op >> 3 & 7, next()); continue; }
        if ((op & 0xC7) === 0x04) { const i = op >> 3 & 7, v = (reg(i) + 1) & 255; fh = (v & 15) === 0; fz = v === 0; fn = false; setReg(i, v); continue; }
        if ((op & 0xC7) === 0x05) { const i = op >> 3 & 7, v = (reg(i) - 1) & 255; fh = (v & 15) === 15; fz = v === 0; fn = true; setReg(i, v); continue; }
        if ((op & 0xCF) === 0x01) { setPair(op >> 4, next16()); continue; }
        if ((op & 0xCF) === 0x03) { setPair(op >> 4, pair(op >> 4) + 1); continue; }
        if ((op & 0xCF) === 0x0B) { setPair(op >> 4, pair(op >> 4) - 1); continue; }
        if ((op & 0xCF) === 0x09) {
            const v = pair(op >> 4), r = hl() + v;
            fh = (hl() & 0xFFF) + (v & 0xFFF) > 0xFFF; fc = r > 0xFFFF; fn = false; setHl(r & 0xFFFF);
            continue;
        }
        if ((op & 0xC7) === 0xC6) { alu(op >> 3 & 7, next()); continue; }
        if ((op & 0xCF) === 0xC5) { const i = op >> 4 & 3; push(i === 3 ? a << 8 | flags() : pair(i)); continue; }
        if ((op & 0xCF) === 0xC1) {
            const i = op >> 4 & 3, v = pop();
            if (i === 3) { a = v >> 8; setFlags(v & 0xF0); } else setPair(i, v);
            continue;
        }
        switch (op) {
            case 0x00: case 0xF3: case 0xFB: break;
            case 0x02: wr(pair(0), a); break;
            case 0x12: wr(pair(1), a); break;
            case 0x0A: a = rd(pair(0)); break;
            case 0x1A: a = rd(pair(1)); break;
            case 0x22: wr(hl(), a); setHl((hl() + 1) & 0xFFFF); break;
            case 0x2A: a = rd(hl()); setHl((hl() + 1) & 0xFFFF); break;
            case 0x32: wr(hl(), a); setHl((hl() - 1) & 0xFFFF); break;
            case 0x3A: a = rd(hl()); setHl((hl() - 1) & 0xFFFF); break;
            case 0x07: fc = !!(a >> 7); a = (a << 1 | a >> 7) & 255; fz = fn = fh = false; break;
            case 0x0F: fc = !!(a & 1); a = (a >> 1 | a << 7) & 255; fz = fn = fh = false; break;
            case 0x17: { const carry = fc ? 1 : 0; fc = !!(a >> 7); a = (a << 1 | carry) & 255; fz = fn = fh = false; break; }
            case 0x1F: { const carry = fc ? 0x80 : 0; fc = !!(a & 1); a = a >> 1 | carry; fz = fn = fh = false; break; }
            case 0x27: {
                let adjust = 0, carry = false;
                if (fh || (!fn && (a & 15) > 9)) adjust |= 0x06;
                if (fc || (!fn && a > 0x99)) { adjust |= 0x60; carry = true; }
                a = (fn ? a - adjust : a + adjust) & 255;
                fz = a === 0; fh = false; fc = carry;
                break;
            }
            case 0x2F: a ^= 255; fn = fh = true; break;
            case 0x37: fc = true; fn = fh = false; break;
            case 0x3F: fc = !fc; fn = fh = false; break;
            case 0x18: { const offset = signed(next()); pc = (pc + offset) & 0xFFFF; break; }
            case 0x20: case 0x28: case 0x30: case 0x38: { const offset = signed(next()); if (condition(op >> 3 & 3)) pc = (pc + offset) & 0xFFFF; break; }
            case 0xC3: pc = next16(); break;
            case 0xC2: case 0xCA: case 0xD2: case 0xDA: { const target = next16(); if (condition(op >> 3 & 3)) pc = target; break; }
            case 0xE9: pc = hl(); break;
            case 0xCD: { const target = next16(); push(pc); pc = target; break; }
            case 0xC4: case 0xCC: case 0xD4: case 0xDC: { const target = next16(); if (condition(op >> 3 & 3)) { push(pc); pc = target; } break; }
            case 0xC9: case 0xD9: pc = pop(); break;
            case 0xC0: case 0xC8: case 0xD0: case 0xD8: if (condition(op >> 3 & 3)) pc = pop(); break;
            case 0xEA: wr(next16(), a); break;
            case 0xFA: a = rd(next16()); break;
            case 0xE0: wr(0xFF00 | next(), a); break;
            case 0xF0: a = rd(0xFF00 | next()); break;
            case 0xE2: wr(0xFF00 | c, a); break;
            case 0xF2: a = rd(0xFF00 | c); break;
            case 0x08: { const address = next16(); wr(address, sp); wr(address + 1, sp >> 8); break; }
            case 0xF9: sp = hl(); break;
            case 0xF8: case 0xE8: {
                const offset = signed(next()), r = (sp + offset) & 0xFFFF;
                fz = fn = false; fh = (sp & 15) + (offset & 15) > 15; fc = (sp & 0xFF) + (offset & 0xFF) > 0xFF;
                if (op === 0xF8) setHl(r); else sp = r;
                break;
            }
            case 0xCB: prefixed(); break;
            default: return null;  // rst, stop and the unused opcodes: not in a check
        }
    }
    return null;
}
