# This script avoids importing struct/dis which may be corrupted
import sys
import marshal
import types
import importlib.util

pyc_path = r'F:\test\ClaudeTool.exe_extracted\PYZ.pyz_extracted\src\__init__.pyc'

with open(pyc_path, 'rb') as f:
    data = f.read()

print(f'File size: {len(data)} bytes')
print(f'Python version: {sys.version}')
print(f'Expected magic: {importlib.util.MAGIC_NUMBER.hex()}')

# Print raw hex dump
print('\nRaw hex dump:')
for i in range(0, min(len(data), 256), 16):
    hex_part = ' '.join(f'{b:02x}' for b in data[i:i+16])
    ascii_part = ''.join(chr(b) if 32 <= b < 127 else '.' for b in data[i:i+16])
    print(f'  {i:04x}: {hex_part:<48s} {ascii_part}')

print()
print(f'First 4 bytes (magic): {data[:4].hex()}')
print(f'Bytes 4-8 (flags): {data[4:8].hex()}')

# magic f30d0d0a -> 0x0df3 = 3571
# Python 3.13 magic numbers: 3250+ range
# Let's check: 3531 (0xDCB) is Python 3.12
# 3571 (0x0DF3) would be... let me just try

# Try marshal with different offsets
import importlib.util
actual_magic = importlib.util.MAGIC_NUMBER
print(f'\nThis Python expects magic: {actual_magic.hex()}')
print(f'File has magic: {data[:4].hex()}')
print(f'Match: {data[:4] == actual_magic}')

# The magic f30d0d0a = little-endian 0x0a0d0df3
# Python 3.13 uses magic 3531+ (0xDCB+)
# f30d = 0x0df3 = 3571 -> this IS a valid Python 3.13 magic

# Since we're on Python 3.12, marshal may not handle 3.13 format
# Let's try anyway
for offset in [16, 12, 8, 4]:
    try:
        code = marshal.loads(data[offset:])
        print(f'\noffset={offset}: Successfully loaded code object!')
        print(f'  co_name: {code.co_name}')
        print(f'  co_filename: {code.co_filename}')
        print(f'  co_consts: {code.co_consts}')
        print(f'  co_names: {code.co_names}')
        print(f'  co_varnames: {code.co_varnames}')
        print(f'  co_code len: {len(code.co_code)}')

        # Recursively dump
        def dump(co, indent=0):
            p = '  ' * indent
            print(f'{p}=== {co.co_name} ===')
            print(f'{p}  file={co.co_filename} line={co.co_firstlineno}')
            print(f'{p}  args={co.co_argcount} kw={co.co_kwonlyargcount} flags=0x{co.co_flags:x}')
            print(f'{p}  varnames={co.co_varnames}')
            print(f'{p}  names={co.co_names}')
            print(f'{p}  freevars={co.co_freevars}')
            print(f'{p}  cellvars={co.co_cellvars}')
            print(f'{p}  consts ({len(co.co_consts)}):')
            for i,c in enumerate(co.co_consts):
                if isinstance(c, types.CodeType):
                    print(f'{p}    [{i}] <code: {c.co_name}>')
                elif isinstance(c, str) and len(c)>500:
                    print(f'{p}    [{i}] str({len(c)}): {repr(c[:500])}...')
                else:
                    print(f'{p}    [{i}] {repr(c)}')
            # bytecode as hex
            print(f'{p}  bytecode hex: {co.co_code.hex()}')
            # try to show instructions manually
            code_obj = co.co_code
            print(f'{p}  bytecode len: {len(code_obj)} bytes')
            for c in co.co_consts:
                if isinstance(c, types.CodeType):
                    dump(c, indent+1)
        dump(code)
        break
    except Exception as e:
        print(f'offset={offset}: Error: {e}')
