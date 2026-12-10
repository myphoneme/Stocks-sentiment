"""Tiny thread-safe TTL cache so many browser tabs don't hammer NSE / Yahoo."""
import threading
import time
from functools import wraps


def ttl_cache(seconds: int):
    def deco(fn):
        store: dict = {}
        lock = threading.Lock()

        @wraps(fn)
        def wrapper(*args):
            key = args
            hit = store.get(key)
            if hit and time.time() - hit[0] < seconds:
                return hit[1]
            with lock:  # one refresh at a time; others wait and reuse it
                hit = store.get(key)
                if hit and time.time() - hit[0] < seconds:
                    return hit[1]
                value = fn(*args)
                store[key] = (time.time(), value)
                return value

        wrapper.clear = store.clear
        return wrapper

    return deco
