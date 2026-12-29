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
    def entry():
        entries=req('GET','/api/config/config_entries/entry?domain=mqtt',token=token)
        if len(entries)==1 and entries[0].get('state')=='loaded': return entries[0]['entry_id']
    eid=until(entry,90)
    opt=req('POST','/api/config/config_entries/options/flow',{'handler':eid},token)
    assert opt.get('type')=='form' and opt.get('step_id')=='options'
    saved=req('POST','/api/config/config_entries/options/flow/'+opt['flow_id'],{
        'discovery':False,'discovery_prefix':'homeassistant','discovery_qos':0,
        'birth_enable':False,'will_enable':False,'birth_qos':0,'birth_retain':False,
        'will_qos':0,'will_retain':False},token)
    assert saved.get('type')=='create_entry'
    until(entry,90)
    mark('HA native MQTT discovery birth and will disabled')
    return token
def test():
    admin,source_tenant=init()
    from native_template import native_capture
    tenant, config_id=native_capture(admin,source_tenant)
    tid=api('GET','/api/v1/user/tenant/id',tenant)
    number='W33-LAB-'+secrets.token_hex(5); user='w33-'+secrets.token_hex(9);pw=secrets.token_hex(24)
    device=api('POST','/api/v1/device',tenant,{'name':'W33 CI synthetic MELCloud ATA','protocol':'MQTT','access_way':'A','device_number':number,'device_config_id':config_id,'voucher':json.dumps({'username':user,'password':pw})})
    dev=device['id'];assert device['tenant_id']==tid and device.get('device_config_id')==config_id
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
    # The guide has two related templates: developer-tool JSON output
    # and the automation variable native mapping. Check actual HA's render.
    tmpl=(pathlib.Path(__file__).parent/'ata-payload.jinja').read_text()
    # REST template endpoint returns plain text, decoded after strict size cap.
    headers={'Authorization':'Bearer '+token, 'Content-Type':'application/json'}
    def render(template):
        with OPENER.open(urllib.request.Request(HA+'/api/template',method='POST',headers=headers,data=json.dumps({'template':template}).encode()),timeout=20) as response:
            return json.loads(response.read(4096))
    assert render(tmpl)=={'room_temperature_c':21.25,'unit_error':False}
    mark('HA actual developer template JSON correct')
    def first():
        trigger();return match(21.25,False)
    try:
        rows=until(first,150)
    except RuntimeError:
        try:
            items=current()
            mark('stock current count '+str(len(items)))
            mark('numeric present '+str(int('room_temperature_c' in items)))
        except Exception:pass
        raise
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
    # Actual HA state clock semantics: same-value report advances last_reported
    # without changing last_updated. Shorten only a local developer-test copy
    # of the freshness limit; production template stays 1800 seconds.
    error_path='/api/states/binary_sensor.melcloud_error'
    temp_path='/api/states/sensor.melcloud_room_temperature'
    def report_times():
        # HA State.as_dict_json is cached; equal state writes mutate last_reported
        # in place, but GET /api/states may return its earlier cached timestamp.
        # Use the exact HA template engine's live State attributes, not stale REST serialization.
        return render("{% set s = states['binary_sensor.melcloud_error'] %}{{ {'updated': as_timestamp(s.last_updated), 'reported': as_timestamp(s.last_reported)} | to_json }}")
    put(19.75,'off'); error_before=report_times()
    time.sleep(5)
    req('POST',temp_path,{'state':'22.5','attributes':{'unit_of_measurement':'°C'}},token)
    state_short=tmpl.replace('<= 1800','<= 3')
    assert tmpl.count('<= 1800')==2 and render(state_short)=={'room_temperature_c':22.5}
    req('POST',error_path,{'state':'off','attributes':{'device_class':'problem'}},token)
    error_after=report_times()
    assert error_after['updated']==error_before['updated']
    assert error_after['reported']>error_before['reported']
    assert render(state_short)=={'room_temperature_c':22.5,'unit_error':False}
    passed('actual HA unchanged fresh report advances last_reported and expired fault does not block temperature')
    # Full runtime actions on imported model: bad point omitted, fresh one flows.
    time.sleep(8)
    put(23.5,'unavailable')
    def partial_temp():
        trigger(); v=current().get('room_temperature_c',{});return v.get('value')==23.5
    old_error_ts=current()['unit_error']['ts']
    until(partial_temp,90)
    time.sleep(3)
    assert current()['unit_error']['ts']==old_error_ts
    put('unavailable','on')
    def partial_error():
        trigger();v=current().get('unit_error',{});return v.get('value') is True and v['ts']!=old_error_ts
    last_temp_ts=current()['room_temperature_c']['ts']
    until(partial_error,90)
    time.sleep(3)
    assert current()['room_temperature_c']['ts']==last_temp_ts
    passed('actual HA runtime forwards fresh point while omitting separately unavailable point')
    time.sleep(12)
    baseline=current(); ts={k:baseline[k]['ts'] for k in ('room_temperature_c','unit_error')}
    for t,p,u in [('unavailable','unknown','°C'),(20,'unknown','°F'),('NaN','unknown','°C')]:
        put(t,p,u);trigger();time.sleep(3)
    time.sleep(8)
    assert all(current()[k]['ts']==v for k,v in ts.items())
    passed('actual HA automation withheld payload for two malformed unavailable or wrong unit points')
if __name__=='__main__':
    try:test()
    except Exception as exc:
        import traceback
        frames=[f for f in traceback.extract_tb(exc.__traceback__) if pathlib.Path(f.filename).name in ('ha_acceptance.py','lab_api.py','native_template.py')]
        print('DIAG '+type(exc).__name__+' '+','.join(pathlib.Path(f.filename).name+':'+str(f.lineno) for f in frames),flush=True)
        raise SystemExit(1)
