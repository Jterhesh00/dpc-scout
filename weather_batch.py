"""Bounded in-process cache for public weather inputs and parallel independent I/O.

No Streamlit calls occur on worker threads. Successful data is cached by the
source, location and period; failed requests are not cached. Each caller
receives a copy, so session edits cannot change cached data.
"""
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor,as_completed
from copy import deepcopy
from threading import Lock
from time import monotonic
import logging
from weather import WeatherError

class WeatherCache:
    def __init__(self,max_entries=128,clock=monotonic):
        self.max_entries=max_entries
        self.clock=clock
        self._items=OrderedDict()
        self._lock=Lock()

    def get(self,key,ttl,fetch,*args):
        with self._lock:
            now=self.clock()
            item=self._items.get(key)
            if item is not None and item[0]>now:
                self._items.move_to_end(key)
                return deepcopy(item[1])
            self._items.pop(key,None)
        value=fetch(*args)
        with self._lock:
            self._items[key]=(self.clock()+ttl,deepcopy(value))
            self._items.move_to_end(key)
            while len(self._items)>self.max_entries:
                self._items.popitem(last=False)
        return value

    def batch(self,jobs):
        """Return independent values and error strings, never mix locations.

        Each mapping value is (cache_key, TTL seconds, plain function, args).
        A failed source does not discard other available sources.
        """
        values,errors={},{}
        if not jobs:return values,errors
        with ThreadPoolExecutor(max_workers=min(4,len(jobs))) as pool:
            futures={pool.submit(self.get,k,ttl,fetch,*args):name
                     for name,(k,ttl,fetch,args) in jobs.items()}
            for future in as_completed(futures):
                name=futures[future]
                try:values[name]=future.result()
                except WeatherError as exc:errors[name]=str(exc)
                except Exception:
                    logging.exception("DPC Scout weather source %s failed",name)
                    errors[name]=f"{name} source could not be loaded. Try again later."
        return values,errors
