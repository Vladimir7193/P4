"""Explicit synthetic ingestion for downstream policy tests, not A acceptance.

The setup detector is stubbed at its pure boundary in these unit fixtures;
entry_15s remains real. Runtime provenance is produced through put(), never
by manufacturing historical usability timestamps. Tests of unknown archives
must clear these observations (or use an independent Scanner).
"""
from unittest.mock import patch

def materialize(s, symbol):
    for tf, source in ((60, s.minutes), (15, s.seconds)):
        s.put(symbol, tf, list(source.get(symbol, [])))

def stub_setup(case, setup):
    mock = patch('server.setup_7m', side_effect=lambda *args: (setup(), 'fixture'))
    mock.start()
    case.addCleanup(mock.stop)
