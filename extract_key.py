import marshal, struct

f = open('ClaudeTool.exe_extracted/PYZ.pyz_extracted/src/anti_tamper.pyc', 'rb')
magic = f.read(4)
flags = struct.unpack('<I', f.read(4))[0]
f.read(4)
f.read(4)
code = marshal.load(f)
f.close()

print("=== Module constants ===")
for i, c in enumerate(code.co_consts):
    print(f"  [{i}] {repr(c)}")

print("\n=== Sub-code objects ===")
for c in code.co_consts:
    if hasattr(c, 'co_name'):
        print(f"\n  --- {c.co_name} ---")
        for j, sc in enumerate(c.co_consts):
            print(f"    [{j}] {repr(sc)}")
