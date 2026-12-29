"""Exact stock CE + actual HA Core, isolated CI only, synthetic HA states."""
import json, os, pathlib, re, secrets, subprocess, sys, time, urllib.parse, urllib.request
from lab_api import api, init, ROOT, OPENER
assert os.getenv('GITHUB_ACTIONS')=='true' and os.getenv('RUNNER_OS')=='Linux'
assert re.fullmatch(r'tp819-ci-[0-9]+-[0-9]+',os.environ['TP819_PROJECT'])
assert ROOT==pathlib.Path(os.environ['RUNNER_TEMP'])/os.environ['TP819_PROJECT']/'stack'
HA='http://127.0.0.1:58188'
def mark(message): print('GATE '+message, flush=True)
def passed(message): print('PASS '+message, flush=True)
def req(method,path,body=None,token=None,form=False):
    assert path.startswith(('/api/','/auth/'))
    h={'Accept':'application/json'}
    if body is not None: h['Content-Type']='application/x-www-form-urlencoded' if form else 'application/json'
    if token: h['Authorization']='Bearer '+token
    data=None if body is None else (urllib.parse.urlencode(body) if form else json.dumps(body)).encode()
    with OPENER.open(urllib.request.Request(HA+path,method=method,headers=h,data=data),timeout=30) as r:
        return json.load(r)
def until(f,seconds=180):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        try:
            result=f()
            if result: return result
        except (AssertionError, KeyError, TypeError, ValueError, OSError, RuntimeError): pass
        time.sleep(2)
    raise RuntimeError('gate deadline')
def states(token): return req('GET','/api/states',token=token)
def setup_ha(user,pw):
    until(lambda: req('GET','/api/onboarding'),300)
    mark('HA onboarding ready')
    auth=req('POST','/api/onboarding/users',{'name':'W33 synthetic review','username':'w33-review','password':'Aa9!'+secrets.token_hex(20),'client_id':HA+'/','language':'en'})
    token=req('POST','/auth/token',{'grant_type':'authorization_code','code':auth['auth_code'],'client_id':HA+'/'},form=True)['access_token']
    config=req('GET','/api/config',token=token)
    assert config['version']=='2026.7.0'
    flow=req('POST','/api/config/config_entries/flow',{'handler':'mqtt','show_advanced_options':False},token)
    assert flow['type']=='form' and flow['step_id']=='broker'
    result=req('POST','/api/config/config_entries/flow/'+flow['flow_id'],{'broker':'127.0.0.1','port':58148,'username':user,'password':pw,'protocol':'3.1.1'},token)
    assert result.get('type')=='create_entry', 'mqtt flow not created'
    mark('HA native MQTT flow created')
    return token
def test():
    _,tenant=init();tid=api('GET','/api/v1/user/tenant/id',tenant)
    number='W33-LAB-'+secrets.token_hex(5); user='w33-'+secrets.token_hex(9);pw=secrets.token_hex(24)
    device=api('POST','/api/v1/device',tenant,{'name':'W33 CI synthetic MELCloud ATA','protocol':'MQTT','access_way':'A','device_number':number,'voucher':json.dumps({'username':user,'password':pw})})
    dev=device['id'];assert device['tenant_id']==tid
    topics=api('GET','/api/v1/device/connection/topics/'+dev,tenant)
    assert topics['available'] is True and any(x['topic']=='devices/telemetry' and x['direction']=='publish' for x in topics['items'])
    subprocess.run([sys.executable,'config/native/prepare.py','--sync-scope'],cwd=ROOT,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    mark('stock scoped device broker ready')
    token=setup_ha(user,pw)
    def auto():
        a=[x['entity_id'] for x in states(token) if x['entity_id'].startswith('automation.') and x['attributes'].get('id')=='w33_melcloud_ata_review']
        return a[0] if len(a)==1 else None
    eid=until(auto)
    def put(temp,problem,unit='°C'):
        req('POST','/api/states/sensor.melcloud_room_temperature',{'state':str(temp),'attributes':{'unit_of_measurement':unit}},token)
        req('POST','/api/states/binary_sensor.melcloud_error',{'state':problem,'attributes':{'device_class':'problem'}},token)
    def trigger():
        req('POST','/api/services/automation/trigger',{'entity_id':eid,'skip_condition':False},token)
    def current():
        rows=api('GET','/api/v1/telemetry/datas/current/'+dev,tenant)
        return {r['key']:r for r in rows if r.get('device_id')==dev and r.get('tenant_id')==tid and r.get('ts') is not None}
    def match(temp,problem):
        rows=current(); a=rows.get('room_temperature_c',{}); b=rows.get('unit_error',{})
        if type(a.get('value')) not in (float,int) or a['value']!=temp or b.get('value') is not problem:return None
        return rows
    def history(key):
        now=int(time.time());return api('GET','/api/v1/telemetry/datas/history',tenant,query={'device_id':dev,'key':key,'start_time':now-600,'end_time':now+5})
    put(21.25,'off'); mark('HA synthetic states ready')
    def first():
        trigger();return match(21.25,False)
    rows=until(first,150)
    passed('actual HA automation MQTT and stock CE tenant current values')
    first_ts=rows['room_temperature_c']['ts']
    put(0,'on')
    def second():
        trigger(); x=match(0,True);return x if x and x['room_temperature_c']['ts']!=first_ts else None
    rows=until(second,90)
    passed('actual runtime preserves numeric zero and true boolean')
    for key in ('room_temperature_c','unit_error'):
        expected=(21.25,0) if key=='room_temperature_c' else (False,True)
        def both():
            rs=history(key)
            vals=[r.get('value') for r in rs if r.get('device_id')==dev and r.get('key')==key]
            return all(any(type(v) is type(e) and v==e if type(e) is bool else type(v) in (int,float) and v==e for v in vals) for e in expected)
        until(both,90)
    passed('actual stock CE persisted both types and observations in history')
    time.sleep(12)
    baseline=current(); ts={k:baseline[k]['ts'] for k in ('room_temperature_c','unit_error')}
    for t,p,u in [('unavailable','on','°C'),(20,'unknown','°C'),(20,'off','°F'),('NaN','on','°C')]:
        put(t,p,u);trigger();time.sleep(3)
    time.sleep(8)
    assert match(0,True) and all(current()[k]['ts']==v for k,v in ts.items())
    passed('actual HA automation withheld malformed unavailable and wrong unit data')
if __name__=='__main__':
    try:test()
    except Exception as exc:
        import traceback
        frames=[f for f in traceback.extract_tb(exc.__traceback__) if pathlib.Path(f.filename).name in ('ha_acceptance.py','lab_api.py')]
        print('DIAG '+type(exc).__name__+' '+','.join(pathlib.Path(f.filename).name+':'+str(f.lineno) for f in frames),flush=True)
        raise SystemExit(1)
