"""
Neon K-0 — ELF64 Binary Builder
Constructs a valid Linux x86_64 ELF executable from raw machine code.
No external tools required.

ELF64 Layout:
  [ELF Header]       64 bytes
  [Program Header]   56 bytes  (PT_LOAD — maps everything)
  [.text]            code bytes
  [.data]            initialized data (strings, globals)

Virtual memory layout:
  Base:   0x400000
  .text:  0x401000  (executable)
  .data:  follows .text  (readable)
"""

import struct
from typing import Dict, List, Tuple, Optional


# ─── ELF constants ───────────────────────────────────────────────────────────

ELFMAG       = b'\x7fELF'
ELFCLASS64   = 2
ELFDATA2LSB  = 1       # little-endian
ET_EXEC      = 2       # executable
EM_X86_64    = 62
EV_CURRENT   = 1

PT_LOAD      = 1
PT_NULL      = 0

PF_X  = 0x1            # execute
PF_W  = 0x2            # write
PF_R  = 0x4            # read

SHT_NULL     = 0
SHT_PROGBITS = 1
SHT_SYMTAB   = 2
SHT_STRTAB   = 3

BASE_ADDR    = 0x400000
TEXT_ALIGN   = 0x1000   # 4 KB page alignment
DATA_ALIGN   = 0x1000


class ELF64Builder:
    """
    Build a minimal, valid ELF64 executable.

    Usage:
        elf = ELF64Builder()
        elf.add_text(code_bytes, entry_offset=0)
        elf.add_data(b'Hello\\n', name='str0')
        binary = elf.build()
        open('out', 'wb').write(binary)
    """

    def __init__(self):
        self.text_bytes:  bytes             = b''
        self.data_bytes:  bytearray         = bytearray()
        self.entry_vaddr: int               = 0
        # name → virtual address
        self.data_labels: Dict[str, int]    = {}
        # (offset_in_text, label, type) — patched after layout
        self.rip_fixups:  List[Tuple]       = []

    # ─── Text section ─────────────────────────────────────────────────────────

    def set_text(self, code: bytes, entry_offset: int = 0):
        self.text_bytes   = code
        self._entry_offset = entry_offset

    # ─── Data section ─────────────────────────────────────────────────────────

    def add_data(self, data: bytes, name: str = '') -> int:
        """Append bytes to .data. Returns offset within .data."""
        offset = len(self.data_bytes)
        self.data_bytes.extend(data)
        if name:
            self.data_labels[name] = offset   # resolve to vaddr after layout
        return offset

    def data_label_vaddr(self, name: str, data_vaddr: int) -> int:
        return data_vaddr + self.data_labels[name]

    # ─── RIP-relative fixup ───────────────────────────────────────────────────

    def add_rip_fixup(self, text_offset: int, label: str, instr_end: int):
        """
        Register a RIP-relative fixup:
          text_offset: position of the 4-byte disp32 in .text
          label:       data label name
          instr_end:   position right after the disp32 (= rip value)
        """
        self.rip_fixups.append((text_offset, label, instr_end))

    # ─── Build ────────────────────────────────────────────────────────────────

    def build(self) -> bytes:
        """Assemble the final ELF binary."""

        # ── Layout ────────────────────────────────────────────────────────────
        ELF_HEADER_SIZE  = 64
        PHDR_SIZE        = 56
        PHDR_COUNT       = 2    # PT_LOAD for text+data, one more for data rw

        headers_size = ELF_HEADER_SIZE + PHDR_SIZE * PHDR_COUNT

        # Align text start to page boundary after headers
        text_file_off = self._align(headers_size, TEXT_ALIGN)
        text_vaddr    = BASE_ADDR + text_file_off
        text_size     = len(self.text_bytes)

        # Data follows text (page-aligned in file)
        data_file_off = self._align(text_file_off + text_size, DATA_ALIGN)
        data_vaddr    = BASE_ADDR + data_file_off
        data_size     = len(self.data_bytes)

        self.entry_vaddr = text_vaddr + self._entry_offset

        # Resolve data label virtual addresses
        for name in self.data_labels:
            self.data_labels[name] = data_vaddr + self.data_labels[name]

        # ── Patch RIP-relative refs in text ───────────────────────────────────
        text = bytearray(self.text_bytes)
        for (fix_off, label, instr_end) in self.rip_fixups:
            if label not in self.data_labels:
                raise ValueError(f"ELF: unknown data label '{label}'")
            target   = self.data_labels[label]
            rip      = text_vaddr + instr_end
            disp32   = target - rip
            struct.pack_into('<i', text, fix_off, disp32)

        # ── ELF header ────────────────────────────────────────────────────────
        e_phoff = ELF_HEADER_SIZE   # program headers right after elf header

        elf_header = struct.pack(
            '<4sBBBBBxxxxxxx'   # e_ident
            'HHIQQQIHHHHHH',    # rest
            ELFMAG,
            ELFCLASS64,          # EI_CLASS
            ELFDATA2LSB,         # EI_DATA
            EV_CURRENT,          # EI_VERSION
            0,                   # EI_OSABI = ELFOSABI_NONE
            0,                   # EI_ABIVERSION
            ET_EXEC,             # e_type
            EM_X86_64,           # e_machine
            EV_CURRENT,          # e_version
            self.entry_vaddr,    # e_entry
            e_phoff,             # e_phoff
            0,                   # e_shoff (no section headers)
            0,                   # e_flags
            ELF_HEADER_SIZE,     # e_ehsize
            PHDR_SIZE,           # e_phentsize
            PHDR_COUNT,          # e_phnum
            64,                  # e_shentsize
            0,                   # e_shnum
            0,                   # e_shstrndx
        )
        assert len(elf_header) == ELF_HEADER_SIZE

        # ── Program header 1: PT_LOAD — text (rx) ─────────────────────────────
        # Maps the entire file up to end of text as readable+executable
        text_segment_size = text_file_off + text_size
        phdr_text = struct.pack(
            '<IIQQQQQQ',
            PT_LOAD,                     # p_type
            PF_R | PF_X,                 # p_flags
            0,                           # p_offset (from file start)
            BASE_ADDR,                   # p_vaddr
            BASE_ADDR,                   # p_paddr
            text_segment_size,           # p_filesz
            text_segment_size,           # p_memsz
            TEXT_ALIGN,                  # p_align
        )
        assert len(phdr_text) == PHDR_SIZE

        # ── Program header 2: PT_LOAD — data (rw) ─────────────────────────────
        phdr_data = struct.pack(
            '<IIQQQQQQ',
            PT_LOAD,
            PF_R | PF_W,
            data_file_off,               # p_offset
            data_vaddr,                  # p_vaddr
            data_vaddr,                  # p_paddr
            data_size,                   # p_filesz
            data_size,                   # p_memsz
            DATA_ALIGN,                  # p_align
        ) if data_size > 0 else struct.pack(
            '<IIQQQQQQ', PT_NULL, 0, 0, 0, 0, 0, 0, 0
        )
        assert len(phdr_data) == PHDR_SIZE

        # ── Assemble file ─────────────────────────────────────────────────────
        out = bytearray()
        out.extend(elf_header)
        out.extend(phdr_text)
        out.extend(phdr_data)

        # Pad to text_file_off
        while len(out) < text_file_off:
            out.append(0)

        out.extend(text)

        if data_size > 0:
            # Pad to data_file_off
            while len(out) < data_file_off:
                out.append(0)
            out.extend(self.data_bytes)

        return bytes(out)

    @staticmethod
    def _align(offset: int, alignment: int) -> int:
        if alignment <= 1:
            return offset
        return (offset + alignment - 1) & ~(alignment - 1)

    # ─── Convenience: write to file + chmod +x ────────────────────────────────

    def write(self, path: str):
        import os
        data = self.build()
        with open(path, 'wb') as f:
            f.write(data)
        os.chmod(path, 0o755)
        return len(data)
