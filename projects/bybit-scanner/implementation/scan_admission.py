"""Bounded latest-pending policy, NOT historical catch-up or lossless recall.

One immutable ticket per symbol; newer admission explicitly supersedes pending
work without growing memory. Oldest symbol keeps its queue position. Inflight
work retains its own ticket and must pass all original freshness/equality gates.
"""
import asyncio
from collections import OrderedDict
from dataclasses import dataclass, field
import hashlib
import json

@dataclass(frozen=True)
class Admission:
    symbol: str
    identity: str
    context: object = field(compare=False, repr=False)

    @classmethod
    def capture(cls, symbol, context, generation):
        a=context['slice'] if context else None
        material=(symbol,generation, a.trigger_close_ms if a else None,
                  a.decision_mono_ns if a else None,
                  a.minutes if a else (),a.seconds if a else (),
                  context['rules'] if context else None)
        return cls(symbol,hashlib.sha256(json.dumps(material,default=lambda c: vars(c),sort_keys=True).encode()).hexdigest(),context)

class AdmissionQueue(asyncio.Queue):
    def _init(self,maxsize):self._queue=OrderedDict()
    def _put(self,item):self._queue[item.symbol]=item
    def _get(self):return self._queue.popitem(last=False)[1]
    def admit(self,item):
        old=self._queue.get(item.symbol)
        if old is not None:
            if old.identity==item.identity:return 'duplicate'
            self._queue[item.symbol]=item
            return 'superseded_pending'
        try:self.put_nowait(item)
        except asyncio.QueueFull:return 'overload_rejected'
        return 'admitted'
