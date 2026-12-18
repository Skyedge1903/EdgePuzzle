import time
import hmac
from pathlib import Path
import pyotp
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
import hunt

def oaep():
    return padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=b"EdgePuzzle")

def enrollment_reply(state,action,signature,secret):
    from cryptography.exceptions import InvalidSignature
    sealed = state/"sealed"
    if sealed.exists() or action not in ("claim","seal"):
        return "",404
    public = serialization.load_pem_public_key(Path("enrollment.pem").read_bytes())
    try:
        public.verify(signature, ("EdgePuzzle/"+action).encode(), padding.PKCS1v15(), hashes.SHA256())
    except InvalidSignature:
        return "",403
    if action=="seal":
        hunt.atomic(sealed,"closed")
        return "",204
    return public.encrypt(secret.encode(), oaep()),200,{"Content-Type":"application/octet-stream"}

class Gate:
    def __init__(self, path):
        key = path/"totp.key"
        if not key.exists():
            hunt.atomic(key, pyotp.random_base32())
        self.otp = pyotp.TOTP(key.read_text().strip())
        self.used = path/"counter"
        self.failures = []

    def authorize(self, code):
        now = time.time()
        self.failures = [t for t in self.failures if now-t<60]
        if len(self.failures)>=6:
            return False
        counter = int(now)//30
        last = int(self.used.read_text()) if self.used.exists() else -1
        if isinstance(code,str) and code.isascii() and len(code)==6:
            for n in (counter, counter-1, counter+1):
                if n>last and hmac.compare_digest(code,self.otp.generate_otp(n)):
                    hunt.atomic(self.used,str(n))
                    self.failures.clear()
                    return True
        self.failures.append(now)
        return False
