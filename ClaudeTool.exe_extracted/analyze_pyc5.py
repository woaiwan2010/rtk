# The bytecode is only 4 bytes: 95 00 67 00
# But Python 3.13 uses "wordcode" (2-byte instructions)
# Let's look at this with Python 3.13 opcode mapping
#
# In Python 3.13:
#   RESUME = 149 (0x95) -- wait, no
#   Actually the opcode numbers differ between 3.12 and 3.13
#
# Python 3.12 dis shows:
#   0x95 = COPY_FREE_VARS
#   0x67 = BUILD_LIST
#
# But in Python 3.13 (where this was compiled):
#   0x95 might be something else entirely
#   0x67 might be something else
#
# Actually, wait - the dis module on 3.12 is interpreting the bytecode
# using 3.12's opcode table. But this bytecode was compiled with 3.13.
# So the opcode numbers might map to DIFFERENT operations.
#
# However, looking at the code object:
#   co_consts = (None,)
#   co_names = ()
#   co_varnames = ()
#   co_freevars = ()
#   co_cellvars = ()
#
# This is definitively an empty module. The only constant is None.
# No names are referenced. No variables. No nested code objects.
# Stack size is 1 (just needs to push None for implicit return).

# Let me look at what the raw marshal bytes tell us:
import marshal, types

pyc_path = r'F:\test\ClaudeTool.exe_extracted\PYZ.pyz_extracted\src\__init__.pyc'
with open(pyc_path, 'rb') as f:
    data = f.read()

code = marshal.loads(data[16:])

print("=" * 60)
print("ANALYSIS OF src/__init__.pyc")
print("=" * 60)
print()
print(f"Compiled with: Python 3.13 (magic number 3571 = 0x0df3)")
print(f"File size: {len(data)} bytes")
print(f"Header: 16 bytes (magic + flags + timestamp + size)")
print(f"Marshal payload: {len(data)-16} bytes")
print()
print("Code object details:")
print(f"  Name: {code.co_name}")
print(f"  Qualname: {code.co_qualname}")
print(f"  Source file: {code.co_filename}")
print(f"  First line: {code.co_firstlineno}")
print()
print("Constants (co_consts):")
for i, c in enumerate(code.co_consts):
    print(f"  [{i}] {type(c).__name__}: {repr(c)}")
print()
print("Names (co_names): [] (empty)")
print("Variables (co_varnames): [] (empty)")
print("Free variables: [] (empty)")
print("Cell variables: [] (empty)")
print(f"Flags: 0x{code.co_flags:08x}")
print(f"Stack size: {code.co_stacksize}")
print()
print("Bytecode: 4 bytes")
print(f"  Raw: {code.co_code.hex()}")
print()
print("Line table: ", code.co_linetable.hex() if hasattr(code, 'co_linetable') else 'N/A')
print("Exception table: ", code.co_exceptiontable.hex() if hasattr(code, 'co_exceptiontable') else 'N/A')
print()
print("=" * 60)
print("CONCLUSION")
print("=" * 60)
print()
print("This is an EMPTY __init__.py file.")
print("It contains no code, no imports, no variables, no functions,")
print("no classes, and no nested code objects.")
print("The only constant is None (the implicit module return value).")
print()
print("The equivalent Python source code is simply:")
print()
print("    # (empty file or just whitespace/comments)")
print()
print("Or equivalently:")
print()
print("    # src/__init__.py")
print()
print("This file exists solely to make 'src' a Python package.")
