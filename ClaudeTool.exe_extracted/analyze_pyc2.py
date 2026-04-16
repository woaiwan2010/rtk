import struct, sys

pyc_path = r'F:\test\ClaudeTool.exe_extracted\PYZ.pyz_extracted\src\__init__.pyc'

with open(pyc_path, 'rb') as f:
    data = f.read()

print(f'File size: {len(data)} bytes')
print(f'Python version: {sys.version}')
print(f'Python bytecode magic: {sys.implementation}')
print()

# Print raw hex dump
print('Raw hex dump:')
for i in range(0, min(len(data), 256), 16):
    hex_part = ' '.join(f'{b:02x}' for b in data[i:i+16])
    ascii_part = ''.join(chr(b) if 32 <= b < 127 else '.' for b in data[i:i+16])
    print(f'  {i:04x}: {hex_part:<48s} {ascii_part}')

print()
print(f'First 4 bytes (magic): {data[:4].hex()}')
print(f'Bytes 4-8 (flags): {data[4:8].hex()}')
print(f'Bytes 8-16 (timestamp/size): {data[8:16].hex()}')
print(f'Bytes 16+: {data[16:].hex()}')
print(f'Total data after header: {len(data)-16} bytes')

# Python 3.13 magic number is 3531 (0xDCB) -> bytes: cb0d0d0a
# f30d0d0a = magic 0x0df3 = 3571 -> Python 3.13?
import importlib.util
print(f'\nExpected magic for this Python: {importlib.util.MAGIC_NUMBER.hex()}')

# Try different header sizes
for hdr_size in [16, 12, 8, 4]:
    print(f'\n--- Trying header size {hdr_size} ---')
    import marshal, types, dis, io
    try:
        code = marshal.loads(data[hdr_size:])
        print(f'  Success! co_name={code.co_name}')
        print(f'  co_consts ({len(code.co_consts)}):')
        for i,c in enumerate(code.co_consts):
            if isinstance(c, types.CodeType):
                print(f'    [{i}] CODE: {c.co_name}')
            elif isinstance(c, str) and len(c) > 500:
                print(f'    [{i}] str({len(c)}): {repr(c[:500])}...')
            else:
                print(f'    [{i}] {repr(c)}')
        print(f'  co_names: {code.co_names}')
        print(f'  co_varnames: {code.co_varnames}')
        print(f'  co_code len: {len(code.co_code)}')
        print(f'  co_code hex: {code.co_code.hex()}')
        print(f'  INSTRUCTIONS:')
        for instr in dis.Bytecode(code):
            print(f'    offset={instr.offset} {instr.opname} arg={instr.arg} argval={instr.argval!r}')

        # Nested
        def dump(nc, depth=0):
            p = '  ' * (depth+1)
            print(f'{p}=== {nc.co_name} ===')
            print(f'{p}  line={nc.co_firstlineno} args={nc.co_argcount} flags={nc.co_flags}')
            print(f'{p}  varnames={nc.co_varnames}')
            print(f'{p}  names={nc.co_names}')
            print(f'{p}  freevars={nc.co_freevars} cellvars={nc.co_cellvars}')
            print(f'{p}  consts ({len(nc.co_consts)}):')
            for i,c in enumerate(nc.co_consts):
                if isinstance(c, types.CodeType):
                    print(f'{p}    [{i}] CODE: {c.co_name}')
                elif isinstance(c, str) and len(c) > 500:
                    print(f'{p}    [{i}] str({len(c)}): {repr(c[:500])}...')
                else:
                    print(f'{p}    [{i}] {repr(c)}')
            print(f'{p}  INSTRUCTIONS:')
            for instr in dis.Bytecode(nc):
                print(f'{p}    offset={instr.offset} {instr.opname} arg={instr.arg} argval={instr.argval!r}')
            for c in nc.co_consts:
                if isinstance(c, types.CodeType):
                    dump(c, depth+1)

        for c in code.co_consts:
            if isinstance(c, types.CodeType):
                dump(c, 0)
    except Exception as e:
        print(f'  Error: {e}')
