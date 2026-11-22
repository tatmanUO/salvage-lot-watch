"""Bounded per-process caches with one builder per key during concurrent misses."""
from collections import OrderedDict
from threading import Condition
from time import monotonic

class Cache:
    def __init__(self,limit=128):
        self.limit=limit;self.values=OrderedDict();self.building=set();self.condition=Condition()

    def get(self,key,build,seconds=60):
        with self.condition:
            while True:
                cached=self.values.get(key)
                if cached and cached[0]>monotonic():
                    self.values.move_to_end(key);return cached[1]
                if key not in self.building:self.building.add(key);break
                self.condition.wait()
        try:
            value=build()
            with self.condition:
                self.values[key]=(monotonic()+seconds,value);self.values.move_to_end(key)
                while len(self.values)>self.limit:self.values.popitem(last=False)
            return value
        finally:
            with self.condition:self.building.discard(key);self.condition.notify_all()
