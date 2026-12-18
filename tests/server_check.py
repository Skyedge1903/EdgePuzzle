import tempfile, os, time
from pathlib import Path
from unittest.mock import patch
with tempfile.TemporaryDirectory() as tmp:
    os.environ['EDGE_STATE']=tmp
    import app, hunt
    from verify import load
    c=app.server.test_client()
    assert c.post('/api/enrollment/claim',data=b'bad').status_code==403
    assert c.get('/state/totp.key').status_code==404
    def scores():
        return [r["B"] for r in c.get('/api/status').json["top"]]
    assert scores()==[34,34,35]
    first=hunt.leaders()[0]
    del hunt.pool[first]
    first.unlink()
    assert scores()==[34,35,35]
    hunt.save(load(app.ROOT/"records"/first.name),34,1,first)
    assert scores()==[34,34,35]
    hunt.recover()
    assert scores()==[34,34,35]
    def send(flag,code):
        return c.post('/api/compute',json=dict(enabled=flag,code=code)).status_code
    assert send(True,'bad')==403
    code=app.gate.otp.now()
    assert send(True,code)==200
    time.sleep(.5)
    assert app.child and app.child.poll() is None
    assert send(False,code)==403
    assert send(False,app.gate.otp.at(time.time()+30))==200
    assert not app.child and not app.running.is_set()
    print("Ranking, restart, invalid, start, replay, stop OK")
