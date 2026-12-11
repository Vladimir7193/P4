"""Bounded pure-module audit suite. Supply isolated ZIP+overlay directory."""
import os, sys, socket, unittest, platform
from pathlib import Path
root = Path(sys.argv[1]).resolve()
os.chdir(root)
sys.path.insert(0, str(root))
def denied(*args, **kwargs):
    raise RuntimeError('Audit runner forbids network access')
socket.socket.connect = denied
socket.socket.connect_ex = denied
socket.create_connection = denied
socket.getaddrinfo = denied
print('Python', platform.python_version(), flush=True)
print('Pure-module scope: test_engine, test_p3_assessment, test_mtf_liquidity; no scanner startup; network denied', flush=True)
suite = unittest.defaultTestLoader.loadTestsFromNames(['test_engine', 'test_p3_assessment', 'test_mtf_liquidity'])
result = unittest.TextTestRunner(verbosity=2).run(suite)
sys.exit(not result.wasSuccessful())
