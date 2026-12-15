#!/usr/bin/env python3
"""Tiny scriptable libretro frontend (ctypes) for testing ROMs with a core.

    from retro import Core
    c = Core("dist/sameboy_extra_buttons_libretro.so", "game.gbc")
    c.run(60)                       # 60 frames, no input
    c.press("A", frames=2)          # hold A for 2 frames, then release
    c.hold("X", "RIGHT"); c.run(30); c.release_all()
    c.screenshot("shot.png")
    c.wram(0xC000, 16)              # read memory
"""
import ctypes as C
import os

JOYPAD = {"B": 0, "Y": 1, "SELECT": 2, "START": 3, "UP": 4, "DOWN": 5, "LEFT": 6, "RIGHT": 7,
          "A": 8, "X": 9, "L": 10, "R": 11, "L2": 12, "R2": 13, "L3": 14, "R3": 15}
RETRO_DEVICE_ID_JOYPAD_MASK = 256
ENV_GET_VARIABLE = 15
ENV_SET_PIXEL_FORMAT = 10
ENV_GET_INPUT_BITMASKS = 51 | 0x10000
RETRO_MEMORY_SAVE_RAM, RETRO_MEMORY_SYSTEM_RAM = 0, 2


class retro_variable(C.Structure):
    _fields_ = [("key", C.c_char_p), ("value", C.c_char_p)]


class retro_game_info(C.Structure):
    _fields_ = [("path", C.c_char_p), ("data", C.c_void_p), ("size", C.c_size_t), ("meta", C.c_char_p)]


ENV_CB = C.CFUNCTYPE(C.c_bool, C.c_uint, C.c_void_p)
VIDEO_CB = C.CFUNCTYPE(None, C.c_void_p, C.c_uint, C.c_uint, C.c_size_t)
AUDIO_CB = C.CFUNCTYPE(None, C.c_int16, C.c_int16)
AUDIO_BATCH_CB = C.CFUNCTYPE(C.c_size_t, C.c_void_p, C.c_size_t)
POLL_CB = C.CFUNCTYPE(None)
STATE_CB = C.CFUNCTYPE(C.c_int16, C.c_uint, C.c_uint, C.c_uint, C.c_uint)


class Core:
    def __init__(self, core_path, rom_path, options=None):
        self.options = {"sameboy_model": "Auto", "sameboy_extra_buttons": "enabled"}
        self.options.update(options or {})
        self._opt_bytes = {k.encode(): v.encode() for k, v in self.options.items()}
        self.held = 0
        self.frame = None
        self.frame_count = 0
        self.audio = None  # a bytearray to collect the audio (16-bit stereo) in, or None
        self.lib = C.CDLL(os.path.abspath(core_path))
        self._cbs = [ENV_CB(self._env), VIDEO_CB(self._video), AUDIO_CB(lambda l, r: None),
                     AUDIO_BATCH_CB(self._audio), POLL_CB(lambda: None), STATE_CB(self._state)]
        lib = self.lib
        lib.retro_set_environment(self._cbs[0])
        lib.retro_init()
        lib.retro_set_video_refresh(self._cbs[1])
        lib.retro_set_audio_sample(self._cbs[2])
        lib.retro_set_audio_sample_batch(self._cbs[3])
        lib.retro_set_input_poll(self._cbs[4])
        lib.retro_set_input_state(self._cbs[5])
        self._rom = open(rom_path, "rb").read()
        self._rom_buf = C.create_string_buffer(self._rom, len(self._rom))
        info = retro_game_info(rom_path.encode(), C.cast(self._rom_buf, C.c_void_p), len(self._rom), None)
        lib.retro_load_game.restype = C.c_bool
        if not lib.retro_load_game(C.byref(info)):
            raise RuntimeError("retro_load_game failed")
        lib.retro_get_memory_data.restype = C.c_void_p
        lib.retro_get_memory_size.restype = C.c_size_t
        lib.retro_serialize_size.restype = C.c_size_t
        lib.retro_serialize.restype = C.c_bool
        lib.retro_unserialize.restype = C.c_bool

    def _env(self, cmd, data):
        if cmd == ENV_GET_VARIABLE:
            var = C.cast(data, C.POINTER(retro_variable)).contents
            val = self._opt_bytes.get(var.key)
            if val is None:
                return False
            var.value = val
            return True
        if cmd == ENV_SET_PIXEL_FORMAT:
            return True
        if cmd == ENV_GET_INPUT_BITMASKS:
            return True
        return False

    def _audio(self, data, frames):
        if self.audio is not None and data:
            self.audio += C.string_at(data, frames * 4)
        return frames

    def _video(self, data, width, height, pitch):
        if data:
            self.frame = (C.string_at(data, pitch * height), width, height, pitch)

    def _state(self, port, device, index, ident):
        if port != 0 or device != 1:
            return 0
        if ident == RETRO_DEVICE_ID_JOYPAD_MASK:
            return C.c_int16(self.held & 0xFFFF).value
        return (self.held >> ident) & 1

    # --- input ---
    def hold(self, *buttons):
        for b in buttons:
            self.held |= 1 << JOYPAD[b]

    def release(self, *buttons):
        for b in buttons:
            self.held &= ~(1 << JOYPAD[b])

    def release_all(self):
        self.held = 0

    def run(self, frames=1):
        for _ in range(frames):
            self.lib.retro_run()
            self.frame_count += 1

    def press(self, *buttons, frames=2, after=2):
        self.hold(*buttons)
        self.run(frames)
        self.release(*buttons)
        self.run(after)

    # --- inspection ---
    def screenshot(self, path, scale=2):
        from PIL import Image
        data, w, h, pitch = self.frame
        img = Image.frombuffer("RGBX", (w, h), data, "raw", "BGRX", pitch, 1).convert("RGB")
        if scale != 1:
            img = img.resize((w * scale, h * scale), Image.NEAREST)
        img.save(path)
        return path

    def memory(self, kind=RETRO_MEMORY_SYSTEM_RAM):
        ptr = self.lib.retro_get_memory_data(kind)
        size = self.lib.retro_get_memory_size(kind)
        return (C.c_ubyte * size).from_address(ptr)

    def wram(self, address, length=1):
        """Read WRAM bank 0/1 ($C000-$DFFF) as seen by the CPU (bank 1 assumed for $D000+)."""
        mem = self.memory()
        off = address - 0xC000
        return bytes(mem[off:off + length])

    def write_wram(self, address, values):
        mem = self.memory()
        off = address - 0xC000
        for i, v in enumerate(values):
            mem[off + i] = v

    def save_state(self):
        size = self.lib.retro_serialize_size()
        buf = C.create_string_buffer(size)
        assert self.lib.retro_serialize(buf, size)
        return buf.raw

    def load_state(self, state):
        buf = C.create_string_buffer(state, len(state))
        assert self.lib.retro_unserialize(buf, len(state))
