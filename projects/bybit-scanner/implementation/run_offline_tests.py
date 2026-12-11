"""Deny non-loopback networking for unittest runs. Not application code."""
import ipaddress
import socket
import sys
import unittest

original_connect = socket.socket.connect
original_connect_ex = socket.socket.connect_ex
original_resolve = socket.getaddrinfo

def allowed(address):
    if not isinstance(address, tuple): return True  # local AF_UNIX/socketpair
    host = address[0]
    if host == 'localhost': return True
    try: return ipaddress.ip_address(host).is_loopback
    except ValueError: return False

def connect(self, address):
    if not allowed(address): raise AssertionError('offline suite blocked non-loopback socket')
    return original_connect(self,address)

def connect_ex(self, address):
    if not allowed(address): raise AssertionError('offline suite blocked non-loopback socket')
    return original_connect_ex(self,address)

def resolve(host,*args,**kwargs):
    if host is not None and not allowed((host,)): raise AssertionError('offline suite blocked external DNS')
    return original_resolve(host,*args,**kwargs)

socket.socket.connect = connect
socket.socket.connect_ex = connect_ex
socket.getaddrinfo = resolve
result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.discover('.', pattern=sys.argv[1] if len(sys.argv)>1 else 'test*.py'))
sys.exit(not result.wasSuccessful())
