"""BPS patches (the format of beat/Flips): apply, and create.

The Oracles base game is shipped as a BPS patch from the player's own ROMs (the two European ROMs, joined), so
LoZR never carries the games themselves.
"""
import zlib


class BPSError(Exception):
    pass


def _readNumber(data, pos):
    value, shift = 0, 1
    while True:
        x = data[pos]
        pos += 1
        value += (x & 0x7F) * shift
        if x & 0x80:
            return value, pos
        shift <<= 7
        value += shift


def _writeNumber(out, value):
    while True:
        x = value & 0x7F
        value >>= 7
        if value == 0:
            out.append(0x80 | x)
            return
        out.append(x)
        value -= 1


def apply(source, patch):
    """Returns the target of the patch. Checks the source, target and patch checksums."""
    source, patch = bytes(source), bytes(patch)
    if patch[:4] != b"BPS1":
        raise BPSError("not a BPS patch")
    if zlib.crc32(patch[:-4]) != int.from_bytes(patch[-4:], "little"):
        raise BPSError("the patch is damaged")
    if zlib.crc32(source) != int.from_bytes(patch[-12:-8], "little"):
        raise BPSError("the patch is for a different file")
    pos = 4
    source_size, pos = _readNumber(patch, pos)
    target_size, pos = _readNumber(patch, pos)
    metadata_size, pos = _readNumber(patch, pos)
    pos += metadata_size
    if source_size != len(source):
        raise BPSError("the patch is for a file of a different size")
    target = bytearray()
    source_offset = target_offset = 0
    end = len(patch) - 12
    while pos < end:
        number, pos = _readNumber(patch, pos)
        mode, length = number & 3, (number >> 2) + 1
        if mode == 0:  # SourceRead
            start = len(target)
            target += source[start:start + length]
        elif mode == 1:  # TargetRead
            target += patch[pos:pos + length]
            pos += length
        else:
            offset, pos = _readNumber(patch, pos)
            offset = -(offset >> 1) if offset & 1 else offset >> 1
            if mode == 2:  # SourceCopy
                source_offset += offset
                target += source[source_offset:source_offset + length]
                source_offset += length
            else:  # TargetCopy (may overlap what it is writing)
                target_offset += offset
                for _ in range(length):
                    target.append(target[target_offset])
                    target_offset += 1
    if len(target) != target_size or zlib.crc32(target) != int.from_bytes(patch[-8:-4], "little"):
        raise BPSError("the result does not match the patch")
    return bytes(target)


def _matchLength(a, a_pos, b, b_pos, limit):
    """How many bytes a[a_pos:] and b[b_pos:] have in common (at most limit)."""
    length = 0
    step = 4096
    while length < limit:
        n = min(step, limit - length)
        if a[a_pos + length:a_pos + length + n] == b[b_pos + length:b_pos + length + n]:
            length += n
        elif step > 1:
            step //= 8 if step > 8 else step
        else:
            break
    return length


KEY = 8          # bytes that must match to look for a copy
MIN_COPY = 12    # shorter matches are cheaper as literal bytes


def create(source, target):
    """A BPS patch from source to target: copies from the source (in place or moved) and from what is already
    written, literal bytes otherwise."""
    source, target = memoryview(bytes(source)), memoryview(bytes(target))
    src, tgt = bytes(source), bytes(target)

    # Every KEY bytes of the source by content: the first and the last place it is found
    source_first, source_last = {}, {}
    for pos in range(0, len(src) - KEY + 1):
        key = src[pos:pos + KEY]
        source_first.setdefault(key, pos)
        source_last[key] = pos
    target_index = {}

    out = bytearray(b"BPS1")
    _writeNumber(out, len(src))
    _writeNumber(out, len(tgt))
    _writeNumber(out, 0)
    literal = bytearray()
    source_offset = target_offset = 0

    def flushLiteral():
        if literal:
            _writeNumber(out, ((len(literal) - 1) << 2) | 1)
            out.extend(literal)
            literal.clear()

    def writeOffset(delta):
        _writeNumber(out, (abs(delta) << 1) | (1 if delta < 0 else 0))

    pos = 0
    indexed = 0  # target positions below this are in target_index
    while pos < len(tgt):
        limit = len(tgt) - pos
        best_len, best_mode, best_at = 0, None, 0
        # In place (SourceRead)
        if pos < len(src):
            n = _matchLength(tgt, pos, src, pos, min(limit, len(src) - pos))
            if n >= MIN_COPY:
                best_len, best_mode = n, 0
        key = tgt[pos:pos + KEY]
        if len(key) == KEY and best_len < limit:
            for at in {source_first.get(key), source_last.get(key)} - {None}:
                n = _matchLength(tgt, pos, src, at, min(limit, len(src) - at))
                if n > best_len + 4:
                    best_len, best_mode, best_at = n, 2, at
            at = target_index.get(key)
            if at is not None:
                n = _matchLength(tgt, pos, tgt, at, limit)
                if n > best_len + 4:
                    best_len, best_mode, best_at = n, 3, at
        if best_len >= MIN_COPY:
            flushLiteral()
            _writeNumber(out, ((best_len - 1) << 2) | best_mode)
            if best_mode == 2:
                writeOffset(best_at - source_offset)
                source_offset = best_at + best_len
            elif best_mode == 3:
                writeOffset(best_at - target_offset)
                target_offset = best_at + best_len
            pos += best_len
        else:
            literal.append(tgt[pos])
            pos += 1
        # Index what has been written, for later TargetCopy (every 4th position keeps it small)
        while indexed + KEY <= pos:
            if indexed % 4 == 0:
                target_index[tgt[indexed:indexed + KEY]] = indexed
            indexed += 1
    flushLiteral()
    out += zlib.crc32(src).to_bytes(4, "little")
    out += zlib.crc32(tgt).to_bytes(4, "little")
    out += zlib.crc32(out).to_bytes(4, "little")
    return bytes(out)
