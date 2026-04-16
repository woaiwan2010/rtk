import marshal, types

with open(r'F:\test\ClaudeTool.exe_extracted\PYZ.pyz_extracted\src\ipc_bridge.pyc','rb') as f:
    raw = f.read()

code = marshal.loads(raw[16:])

out_lines = []

def collect_all(code_obj, parent, results):
    for c in code_obj.co_consts:
        if isinstance(c, str):
            results.append((parent, code_obj.co_firstlineno, c))
        elif isinstance(c, types.CodeType):
            collect_all(c, c.co_name, results)

results = []
collect_all(code, '<module>', results)

# Write all strings with Chinese decoded to a UTF-8 file
out_lines.append("=== ALL STRING CONSTANTS WITH CHINESE DECODED ===")
out_lines.append("")
for name, line, s in results:
    out_lines.append(f"[{name} @ L{line}] {s}")

out_lines.append("")
out_lines.append(f"Total: {len(results)}")

with open(r'F:\test\ClaudeTool.exe_extracted\decoded_strings.txt', 'w', encoding='utf-8') as f:
    f.write('\n'.join(out_lines))

print("Done writing decoded_strings.txt")
