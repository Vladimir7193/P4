"""Audit harness only. Forbid external sockets; allow loopback fixture HTTP."""
import ipaddress
import socket
_original_connect = socket.socket.connect
_original_connect_ex = socket.socket.connect_ex
_original_getaddrinfo = socket.getaddrinfo
def allowed(host):
    if host == 'localhost': return True
    try: return ipaddress.ip_address(host).is_loopback
    except ValueError: return False
def connect(self, address):
    if self.family in (socket.AF_INET, socket.AF_INET6) and not allowed(address[0]):
        raise RuntimeError('AUDIT: external network forbidden')
    return _original_connect(self,address)
def connect_ex(self, address):
    if self.family in (socket.AF_INET, socket.AF_INET6) and not allowed(address[0]):
        raise RuntimeError('AUDIT: external network forbidden')
    return _original_connect_ex(self,address)
def getaddrinfo(host,*args,**kwargs):
    if not allowed(host): raise RuntimeError('AUDIT: external DNS forbidden')
    return _original_getaddrinfo(host,*args,**kwargs)
socket.socket.connect=connect
socket.socket.connect_ex=connect_ex
socket.getaddrinfo=getaddrinfo
