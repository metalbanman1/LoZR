"""Random routes through the Wind Fish's Egg.

The egg maze (room $71 of map $08) has 4 routes; reading the last page of "Dark Secrets and Mysteries
of Koholint" (with the magnifying lens) picks one at random and shows it. Here the 4 routes get random
directions and a random length (4-16 steps), and the book shows the new routes.

Every correct step but the last loops back into the same room; the last step must be up (the way out),
and down always leaves the maze, so routes are made of left, right and up.
"""
import binascii
from assembler import ASM

DIRECTION_RIGHT, DIRECTION_LEFT, DIRECTION_UP = 0, 1, 2
ARROWS = {DIRECTION_RIGHT: 0xF3, DIRECTION_LEFT: 0xF2, DIRECTION_UP: 0xF0}
MIN_STEPS, MAX_STEPS = 4, 16
STUB_ADDR = 0x7E00  # bank 2: free after the original code (and the quick lift stub at $7D00)
ROUTE_TEXT_IDS = [0x217, 0x218, 0x219, 0x21A]  # in the order of the routes
TEXT_START = b"Round and round,the passageways of the Egg...   "
TEXT_END = b"??  ...Hmmmmmm, this book reeks of secrets...\xff"


def randomRoutes(rnd):
    routes = []
    for _ in range(4):
        length = rnd.randint(MIN_STEPS, MAX_STEPS)
        route = [rnd.choice([DIRECTION_LEFT, DIRECTION_RIGHT, DIRECTION_UP]) for _ in range(length - 1)]
        routes.append(route + [DIRECTION_UP])
    return routes


def routeText(route):
    text = TEXT_START
    for n in range(0, len(route), 8):
        line = b" ".join(bytes([ARROWS[d]]) for d in route[n:n + 8])
        text += line + b" " * (16 - len(line))
    return text + TEXT_END


def randomizeEggPath(rom, rnd):
    routes = randomRoutes(rnd)
    table = b"".join(bytes(route + [0] * (MAX_STEPS - len(route))) for route in routes)
    lengths = bytes(len(route) for route in routes)

    # c = direction. Returns z when the route is complete (go on to the next room),
    # nz to stay in the maze room (wrong step: progress back to 0). bc is kept (02:7A4C adds it to a table: b = 0).
    stub = ASM("""
        push bc
        ld   a, [$DB7C]     ; wWindFishEggMazeSequenceOffset: route * 8
        rra
        rra
        rra
        and  $03
        ld   e, a
        ld   d, $00
        ld   hl, lengths
        add  hl, de
        ld   b, [hl]
        ld   a, e
        swap a
        ld   e, a
        ld   hl, routes
        add  hl, de
        ld   a, [$C5AA]     ; wEggMazeProgress
        ld   e, a
        inc  a
        ld   [$C5AA], a
        add  hl, de
        ld   a, c
        cp   [hl]
        jr   z, correct
        xor  a
        ld   [$C5AA], a
        inc  a              ; nz
        pop  bc
        ret
    correct:
        ld   a, e
        inc  a
        cp   b
        jr   nz, done
        ld   a, $02         ; JINGLE_PUZZLE_SOLVED
        ld   [$C169], a     ; wNextJingle
        xor  a
    done:
        pop  bc
        ret
    lengths:
        db   %s
    routes:
        db   %s
    """ % (", ".join("$%02X" % b for b in lengths), ", ".join("$%02X" % b for b in table)), STUB_ADDR)
    stub = binascii.unhexlify(stub)
    start = STUB_ADDR - 0x4000
    assert all(b == 0 for b in rom.banks[0x02][start:start + len(stub)]), "bank 2 space for the egg path is not free"
    rom.banks[0x02][start:start + len(stub)] = stub

    # RoomTransitionPrepareHandler (02:7A1F-7A47): the route check, up to the "puzzle solved" jingle.
    rom.patch(0x02, 0x3A1F, "FA7CDB5F1600" "21DA7919" "FAAAC55F3CEAAAC5" "1979BE2807" "AFEAAAC5C3A57A"
              "7BFE07C2A57A" "3E02EA69C1", ASM("""
        call $%04X
        jp   nz, $7AA5
    """ % STUB_ADDR), fill_nop=True)

    for text_id, route in zip(ROUTE_TEXT_IDS, routes):
        rom.texts[text_id] = routeText(route)
    return routes


def spoilerLines(rom):
    if bytes(rom.banks[0x02][0x3A1F:0x3A20]) != b"\xCD":  # the egg path patch calls its stub here
        return []
    stub = bytes(rom.banks[0x02][STUB_ADDR - 0x4000:STUB_ADDR - 0x4000 + 0x100])
    start = stub.index(bytes.fromhex("3E02EA69C1AFC1C9")) + 8  # end of the stub code: lengths, then routes
    lengths = stub[start:start + 4]
    table = stub[start + 4:start + 4 + 4 * MAX_STEPS]
    words = {DIRECTION_RIGHT: "right", DIRECTION_LEFT: "left", DIRECTION_UP: "up"}
    routes = [list(table[n * MAX_STEPS:n * MAX_STEPS + lengths[n]]) for n in range(4)]
    return ["Egg path %d: %s" % (n + 1, ", ".join(words[d] for d in route)) for n, route in enumerate(routes)]
