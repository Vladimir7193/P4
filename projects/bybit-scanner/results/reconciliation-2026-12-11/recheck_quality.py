"""Reuse reviewed diagnostic definitions, not obsolete pre-repair fallback matrix.
Only run historical-trigger and pure fresh-cross/projection cases; no app startup.
Usage: PYTHONPATH=current python recheck_quality.py original_quality_diagnostics.py
"""
import ast, asyncio, hashlib, json, pathlib, sys
source=pathlib.Path(sys.argv[1]);text=source.read_text();tree=ast.parse(text)
assert isinstance(tree.body[-1],ast.Expr) and ast.unparse(tree.body[-1])=='asyncio.run(main())'
tree.body=tree.body[:-1]
ns={'__name__':'quality_definitions'}
exec(compile(tree,str(source),'exec'),ns)
print(json.dumps({'original_diagnostic_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'pending_signal':asyncio.run(ns['stale_signal']()),'pure':ns['pure'](),'scope':'synthetic current code; reviewed definitions; obsolete pre-fix fallback matrix deliberately not run'},ensure_ascii=False,indent=2))
