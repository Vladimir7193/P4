import argparse,pathlib,sys,tempfile,unittest,socket,json
from unittest.mock import patch
from e2e_boundary_controls import prepare,deny
p=argparse.ArgumentParser();p.add_argument('--repo',type=pathlib.Path,required=True);p.add_argument('--output',type=pathlib.Path,required=True);a=p.parse_args()
with tempfile.TemporaryDirectory(prefix='bybit-regression-') as td:
    prepare(a.repo,pathlib.Path(td));sys.path.insert(0,td)
    suite=unittest.defaultTestLoader.loadTestsFromNames(['test_reliability_delivery','test_stale_delivery','test_candle_recovery'])
    with patch.object(socket.socket,'connect',deny),patch.object(socket,'create_connection',deny),patch.object(socket,'getaddrinfo',deny):
        result=unittest.TextTestRunner(verbosity=1).run(suite)
    a.output.write_text(json.dumps({'modules':['test_reliability_delivery','test_stale_delivery','test_candle_recovery'],'tests_run':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),'skipped':len(result.skipped),'successful':result.wasSuccessful()},indent=2)+'\n')
    sys.exit(not result.wasSuccessful())
