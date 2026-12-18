"""Run init locally before building. Claim only the encrypted production seed."""
import sys, subprocess, html
from pathlib import Path
import qrcode, pyotp
from qrcode.image.svg import SvgPathImage
from cryptography.hazmat.primitives import serialization as s
from cryptography.hazmat.primitives.asymmetric import rsa
from auth import oaep
from hunt import atomic

folder = Path("state")
folder.mkdir(exist_ok=True)
private = folder/"enrollment.key"
if sys.argv[1]=="init":
    if private.exists() or Path("enrollment.pem").exists():
        raise SystemExit("Key already exists")
    key = rsa.generate_private_key(public_exponent=65537,key_size=3072)
    atomic(private,key.private_bytes(s.Encoding.PEM,s.PrivateFormat.PKCS8,s.NoEncryption()).decode())
    atomic(Path("enrollment.pem"),key.public_key().public_bytes(s.Encoding.PEM,s.PublicFormat.SubjectPublicKeyInfo).decode())
elif sys.argv[1]=="claim":
    key = s.load_pem_private_key(private.read_bytes(),None)
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding
    def signed(action):
        signature=key.sign(("EdgePuzzle/"+action).encode(),padding.PKCS1v15(),hashes.SHA256())
        return subprocess.check_output(["curl.exe","-fsS","--max-time","20","-H","Content-Type: application/octet-stream","--data-binary","@-","https://eternity.518.fr/api/enrollment/"+action],input=signature)
    payload = signed("claim")
    seed = key.decrypt(payload,oaep()).decode()
    uri = pyotp.TOTP(seed).provisioning_uri("EdgePuzzle",issuer_name="518.fr")
    svg = qrcode.make(uri,image_factory=SvgPathImage).to_string().decode()
    atomic(folder/"Google-Authenticator.html",f"""<!doctype html><meta charset=utf-8>
<title>EdgePuzzle · Google Authenticator</title>
<style>body{{text-align:center;font:18px system-ui}}svg{{width:370px;height:auto}}code{{user-select:all}}</style>
<h1>EdgePuzzle · 518.fr</h1>Google Authenticator · Scanner un code QR<br>
{svg}<p>Clé temporelle à saisir manuellement</p><code>{seed}</code>
<p><code>{html.escape(uri)}</code></p>Confidentiel · Conserver hors ligne""")
    signed("seal")
