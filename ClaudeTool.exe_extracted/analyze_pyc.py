import marshal, types

with open(r'F:\test\ClaudeTool.exe_extracted\PYZ.pyz_extracted\src\ipc_bridge.pyc','rb') as f:
    raw = f.read()

code = marshal.loads(raw[16:])

results = []

results.append(f'Magic: {raw[:4].hex()} (Python 3.13)')
results.append(f'Flags: {raw[4:8].hex()}')
results.append(f'Rest of header: {raw[8:16].hex()}')
results.append(f'File size: {len(raw)} bytes')
results.append('')
results.append('=== MODULE LEVEL ===')
results.append(f'co_name: {code.co_name}')
results.append(f'co_filename: {code.co_filename}')
results.append(f'co_firstlineno: {code.co_firstlineno}')
results.append(f'co_argcount: {code.co_argcount}')
results.append(f'co_kwonlyargcount: {code.co_kwonlyargcount}')
results.append(f'co_flags: {code.co_flags} (0x{code.co_flags:x})')
results.append(f'co_stacksize: {code.co_stacksize}')
results.append(f'co_nlocals: {code.co_nlocals}')
results.append(f'co_varnames: {code.co_varnames}')
results.append(f'co_names: {code.co_names}')
results.append(f'co_freevars: {code.co_freevars}')
results.append(f'co_cellvars: {code.co_cellvars}')
results.append(f'co_consts ({len(code.co_consts)}):')
for i,c in enumerate(code.co_consts):
    if isinstance(c, types.CodeType):
        results.append(f'  [{i}] CODE: {c.co_name}')
    else:
        results.append(f'  [{i}] {repr(c)}')

# Nested code objects
def dump_nested(code_obj, indent=0):
    p = '  ' * indent
    nested = [c for c in code_obj.co_consts if isinstance(c, types.CodeType)]
    for nc in nested:
        results.append('')
        results.append(f'{p}=== {"CLASS" if "__static_attributes__" in nc.co_names else "FUNCTION"}: {nc.co_name} ===')
        results.append(f'{p}  file={nc.co_filename} line={nc.co_firstlineno}')
        results.append(f'{p}  args={nc.co_argcount} kw={nc.co_kwonlyargcount} flags={nc.co_flags}')
        results.append(f'{p}  stacksize={nc.co_stacksize}')
        results.append(f'{p}  varnames={nc.co_varnames}')
        results.append(f'{p}  names={nc.co_names}')
        results.append(f'{p}  freevars={nc.co_freevars}')
        results.append(f'{p}  cellvars={nc.co_cellvars}')
        results.append(f'{p}  consts ({len(nc.co_consts)}):')
        for i,c in enumerate(nc.co_consts):
            if isinstance(c, types.CodeType):
                results.append(f'{p}    [{i}] CODE: {c.co_name}')
            elif isinstance(c, str) and len(c)>500:
                results.append(f'{p}    [{i}] str({len(c)}): {repr(c[:500])}...')
            else:
                results.append(f'{p}    [{i}] {repr(c)}')
        dump_nested(nc, indent+1)

dump_nested(code)

# Summary: code object tree
results.append('')
results.append('=' * 60)
results.append('=== CODE OBJECT TREE ===')
def list_tree(code_obj, indent=0):
    p = '  ' * indent
    kind = 'module' if indent == 0 else ('class' if '__static_attributes__' in code_obj.co_names else 'function')
    args_str = ', '.join(code_obj.co_varnames[:code_obj.co_argcount])
    results.append(f'{p}{code.co_name}({args_str}) [{kind}] @ line {code_obj.co_firstlineno}')
    for c in code_obj.co_consts:
        if isinstance(c, types.CodeType):
            list_tree(c, indent+1)

list_tree(code)

# Flat list of ALL string constants
results.append('')
results.append('=' * 60)
results.append('=== ALL STRING CONSTANTS (flattened) ===')
def collect_strings(code_obj, parent_name, res):
    for c in code_obj.co_consts:
        if isinstance(c, str):
            res.append((parent_name, code_obj.co_firstlineno, c))
        elif isinstance(c, types.CodeType):
            collect_strings(c, c.co_name, res)

all_strings = []
collect_strings(code, '<module>', all_strings)
for name, line, s in all_strings:
    # Try to fix encoding
    decoded = s
    if any(ord(ch) > 127 for ch in s):
        try:
            as_bytes = bytes([ord(ch) for ch in s])
            decoded = as_bytes.decode('utf-8')
        except:
            try:
                as_bytes = bytes([ord(ch) for ch in s])
                decoded = as_bytes.decode('gbk')
            except:
                pass
    results.append(f'  L{line:3d} [{name:25s}] {repr(decoded)[:200]}')
results.append(f'Total string constants: {len(all_strings)}')

# Flat list of ALL numeric constants
results.append('')
results.append('=== ALL NUMERIC CONSTANTS (flattened) ===')
def collect_nums(code_obj, parent_name, res):
    for c in code_obj.co_consts:
        if isinstance(c, (int, float)) and not isinstance(c, bool):
            res.append((parent_name, code_obj.co_firstlineno, c))
        elif isinstance(c, types.CodeType):
            collect_nums(c, c.co_name, res)

all_nums = []
collect_nums(code, '<module>', all_nums)
for name, line, n in all_nums:
    results.append(f'  L{line:3d} [{name:25s}] {n}')
results.append(f'Total numeric constants: {len(all_nums)}')

# Flat list of ALL tuple constants
results.append('')
results.append('=== ALL TUPLE CONSTANTS (flattened) ===')
def collect_tuples(code_obj, parent_name, res):
    for c in code_obj.co_consts:
        if isinstance(c, tuple) and not isinstance(c, types.CodeType):
            res.append((parent_name, code_obj.co_firstlineno, c))
        elif isinstance(c, types.CodeType):
            collect_tuples(c, c.co_name, res)

all_tuples = []
collect_tuples(code, '<module>', all_tuples)
for name, line, t in all_tuples:
    results.append(f'  L{line:3d} [{name:25s}] {repr(t)[:300]}')
results.append(f'Total tuple constants: {len(all_tuples)}')

with open(r'F:\test\ClaudeTool.exe_extracted\pyc_analysis_ipc_bridge.txt','w') as out:
    out.write(chr(10).join(results))
print(f'Done. Wrote {len(results)} lines to pyc_analysis_ipc_bridge.txt')
