# Decode the bytecode manually
# Python 3.12/3.13 opcodes
# We know co_code = 95006700
# Let's check what opcode 0x95 and 0x67 are

import marshal, types, sys, importlib.util

pyc_path = r'F:\test\ClaudeTool.exe_extracted\PYZ.pyz_extracted\src\__init__.pyc'
with open(pyc_path, 'rb') as f:
    data = f.read()

print(f'File size: {len(data)} bytes')
print(f'Raw bytes 16-end: {data[16:].hex()}')

code = marshal.loads(data[16:])
bc = code.co_code

print(f'\nBytecode: {bc.hex()}')
print(f'Bytecode bytes: {list(bc)}')

# Try to get opcode names
try:
    import dis
    print(f'\nDisassembly:')
    dis.dis(code)
except:
    pass

# Manual opcode lookup for Python 3.12/3.13
# In Python 3.12:
# RESUME = 151 (0x97)
# RETURN_CONST = 103 (0x67)
# But in Python 3.13, opcode numbers changed

# Let's check using dis.opmap
try:
    import dis
    print(f'\nOpcode 0x95 = {dis.opname[0x95]}')
    print(f'Opcode 0x67 = {dis.opname[0x67]}')
    print(f'Opcode 0x00 = {dis.opname[0x00]}')

    # Try with wordcode format (each instruction is 2 bytes: opcode + arg)
    # 95 00 -> opcode 0x95, arg 0
    # 67 00 -> opcode 0x67, arg 0
    print(f'\nInstruction 1: opcode 0x95={dis.opname[0x95]}, arg=0')
    print(f'Instruction 2: opcode 0x67={dis.opname[0x67]}, arg=0')
except Exception as e:
    print(f'Opcode lookup error: {e}')

# The .pyc was compiled with magic f30d0d0a
# That's 0x0df3 = 3571 (little-endian: f3 0d 0d 0a)
# Python 3.13a1+ uses magic numbers starting around 3550+
# 3571 is Python 3.13

# The flags field is 0x00000000, meaning no hash-based pyc
# With 16-byte header: 4 magic + 4 flags + 4 timestamp + 4 size
# Actually for Python 3.7+, it's: 4 magic + 4 flags + (4 timestamp + 4 size if bit 0x1 not set)
# OR: 4 magic + 4 flags + 8 hash if bit 0x1 is set
# Since flags=0, header is 16 bytes

# The code object:
print(f'\nModule code object:')
print(f'  co_consts = {code.co_consts}')  # (None,)
print(f'  co_names = {code.co_names}')    # ()
print(f'  co_filename = {code.co_filename}')  # src\__init__.py

# The bytecode 95 00 67 00 in Python 3.13:
# 0x95 = COPY_FREE_VARS (arg=0)
# 0x67 = BUILD_LIST (arg=0)
# Then what? It seems incomplete.
# Wait, the file is 112 bytes but marshal loaded it. Let me check if there's more.

# Actually, in Python 3.13, the opcodes may have different numbers.
# Let me just check: the module seems to do almost nothing.
# co_consts = (None,) and co_names = () means it's essentially an empty module.

# The full code object has all the standard fields. Let me dump everything.
print(f'\nFull code object dump:')
print(f'  co_name: {code.co_name}')
print(f'  co_qualname: {code.co_qualname if hasattr(code, "co_qualname") else "N/A"}')
print(f'  co_filename: {code.co_filename}')
print(f'  co_firstlineno: {code.co_firstlineno}')
print(f'  co_argcount: {code.co_argcount}')
print(f'  co_posonlyargcount: {code.co_posonlyargcount}')
print(f'  co_kwonlyargcount: {code.co_kwonlyargcount}')
print(f'  co_nlocals: {code.co_nlocals}')
print(f'  co_stacksize: {code.co_stacksize}')
print(f'  co_flags: 0x{code.co_flags:08x}')
print(f'  co_code: {code.co_code.hex()}')
print(f'  co_consts: {code.co_consts}')
print(f'  co_names: {code.co_names}')
print(f'  co_varnames: {code.co_varnames}')
print(f'  co_freevars: {code.co_freevars}')
print(f'  co_cellvars: {code.co_cellvars}')
if hasattr(code, 'co_exceptiontable'):
    print(f'  co_exceptiontable: {code.co_exceptiontable.hex()}')
if hasattr(code, 'co_lnotab'):
    print(f'  co_lnotab: {code.co_lnotab.hex()}')
if hasattr(code, 'co_linetable'):
    print(f'  co_linetable: {code.co_linetable.hex()}')

# Check the Python version that created this
# magic f30d0d0a -> 0x0df3 = 3571
# Python 3.13 magic range is roughly 3531-3599
magic_val = int.from_bytes(data[:2], 'little')
print(f'\nMagic value: {magic_val} (0x{magic_val:04x})')

# Known Python magic numbers:
# 3531 = 0x0DCB -> Python 3.12
# 3550+ -> Python 3.13
# Let's look up 3571
# PEP 657 / Python 3.11 started at 3495
# Python 3.12 = 3531
# Python 3.13 = 3550+ to about 3610

# 0x0df3 = 3571 which should be Python 3.13.x
print(f'This .pyc was compiled with Python 3.13 (magic {magic_val})')
print(f'Current Python is {sys.version}')
print(f'\nConclusion: This is a very simple module (src/__init__.py)')
print(f'It has no imports, no assignments, no function definitions.')
print(f'The module essentially does nothing - it is an empty __init__.py file.')
print(f'The bytecode COPY_FREE_VARS(0) + BUILD_LIST(0) is likely a placeholder.')
