"""Usage: python run_diagnostics.py /absolute/isolated/Bybit-Scanner-MANUAL-MTF
No server import/startup. Deny networking before importing diagnostic modules.
"""
import os, sys, socket, unittest, platform
from pathlib import Path
ROOT=Path(sys.argv[1]).resolve()
os.environ['SCANNER_ISOLATED_ROOT']=str(ROOT)
sys.path.insert(0,str(ROOT))
def denied(*a,**k):raise RuntimeError('G1/G2 diagnostics forbid network')
socket.socket.connect=denied;socket.socket.connect_ex=denied
socket.create_connection=denied;socket.getaddrinfo=denied
print('Python',platform.python_version(),flush=True)
print('Method-level AST harness; no server import/start; network denied',flush=True)
suite=unittest.defaultTestLoader.loadTestsFromName('test_g1g2')
result=unittest.TextTestRunner(verbosity=2).run(suite)
sys.exit(not result.wasSuccessful())
