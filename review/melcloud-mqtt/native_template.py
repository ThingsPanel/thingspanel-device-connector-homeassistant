"""Actual stock model export/import, mock market only; never contact live market."""
import hashlib,json,pathlib,secrets,os,sys,urllib.request,urllib.error
from lab_api import api,ROOT,OPENER
HERE=pathlib.Path(__file__).parent
def request(method,path,body,token,idem=None):
    headers={'x-token':token,'Authorization':'Bearer '+token,'Content-Type':'application/json'}
    if idem:headers['Idempotency-Key']='w33-'+hashlib.sha256((idem+json.dumps(body,sort_keys=True,ensure_ascii=False)).encode()).hexdigest()
    return api(method,path,body=body,headers=headers)
def fields(d):return sorted((x['identifier'],x['kind'],x['valueType']['kind'],x['access']['read'],x['access']['write'],x['access']['observe']) for x in d['fields'])
def native_capture(admin,tenant):
    doc=json.loads((HERE/'native-create-draft.json').read_text())
    assert len(doc['model']['fields'])==2 and all(not x['access']['write'] for x in doc['model']['fields'])
    response=request('POST','/api/v2/thing-model-commands/create',doc,tenant,'create')
    mid=response['modelID']; assert mid and response['draftRevision']
    pub=request('POST','/api/v2/thing-model-commands/publish',{'modelID':mid,'expectedDraftRevision':response['draftRevision'],'expectedResourcesRevision':response['resourcesRevision'],'changelog':'Initial HA ATA telemetry read-only profile'},tenant,'publish')
    actual=request('GET',f'/api/v2/thing-models/{mid}/versions/{pub["publishedRevision"]}',None,tenant)
    assert actual['modelID']==mid and len(actual['checksum'])==64 and fields(actual['model'])==fields(doc['model'])
    original=request('POST','/api/v1/device_config',{'name':doc['model']['name'],'device_type':'1','protocol_type':'MQTT','device_conn_type':'A','voucher_type':'ACCESSTOKEN','protocol_config':'{}'},tenant)
    config_id=original if isinstance(original,str) else original['id']
    local=request('GET','/api/v1/device_config/'+config_id,None,tenant)
    request('PUT','/api/v1/device_config',{'id':config_id,'native_thing_model_id':mid,'native_thing_model_snapshot_id':actual['snapshotID'],'native_thing_model_revision':actual['publishedRevision'],'native_binding_revision':local.get('native_binding_revision',0)},tenant)
    payload={'device_config_id':config_id,'market_token':'fixture-local-only','market_name':doc['model']['name'],'brand':'Mitsubishi Electric','model':'MELCloud Home ATA（HA MQTT）','category':'default','version':'1.0.0','author':'ThingsPanel','description':'已授权 Home Assistant MELCloud Home ATA 室温与故障状态经 MQTT 直连。真实 HA Core 2026.7.0 与 CE 1.4.10 隔离合成遥测测试通过；未验证实际厂商 API、设备或控制。'}
    market=request('POST','/api/v1/device/template/market/publish',payload,tenant)
    ident=market.get('id') or market.get('data',{}).get('id'); assert ident
    with OPENER.open('http://127.0.0.1:58189/fixture/request/'+ident,timeout=15) as body: captured=json.load(body)['data']
    dep=json.loads(captured['template_definition']['native_thing_model'])
    assert dep['source_model_id']==mid and dep['source_snapshot_id']==actual['snapshotID'] and dep['source_checksum']==actual['checksum'] and captured['source_template_id']==config_id
    assert captured['device_config']['protocol_type']=='MQTT' and captured['device_config']['device_conn_type']=='A'
    # Clean second tenant uses actual stock import path. Credentials never leave lab.
    email='w33-import-'+secrets.token_hex(6)+'@example.invalid'; pw='Aa9!'+secrets.token_hex(20)
    api('POST','/api/v1/user',admin,{'name':'W33 second tenant','email':email,'password':pw,'phone_number':'2025550101','remark':'isolated native import'})
    target=api('POST','/api/v1/login',body={'email':email,'password':pw})['token']
    assert api('GET','/api/v1/user/tenant/id',target)!=api('GET','/api/v1/user/tenant/id',tenant)
    installed=request('POST','/api/v1/device/template/market/install',{'market_template_id':ident,'version':'1.0.0','market_token':'fixture-local-only'},target)
    imported=request('GET','/api/v1/device_config/'+installed['device_config_id'],None,target)
    assert imported['native_thing_model_id']!=mid
    rb=request('GET',f'/api/v2/thing-models/{imported["native_thing_model_id"]}/versions/{imported["native_thing_model_revision"]}',None,target)
    assert fields(rb['model'])==fields(doc['model'])
    assert imported['protocol_type']=='MQTT' and json.loads(imported.get('protocol_config') or '{}')==(captured['device_config']['protocol_config'] or {})
    print('PASS actual native template publication envelope and separate tenant import',flush=True)
    missing=installed.get('missing_plugins') or []; print('GATE platform reported missing dependencies '+str(len(missing)),flush=True)
    # A plain MQTT device is native. Keep the platform's actual dependency
    # classification in evidence, do not silently remove its metadata.
    export_dir=pathlib.Path(os.environ['TP819_EVIDENCE'])
    (export_dir/'template-captured.json').write_text(json.dumps(captured,ensure_ascii=False,indent=2)+'\n')
    (export_dir/'template-import-summary.json').write_text(json.dumps({'fields':fields(rb['model']),'missing_plugins':missing,'source_protocol':captured['device_config']['protocol_type'],'import_protocol':imported['protocol_type']},ensure_ascii=False,indent=2)+'\n')
    return target,installed['device_config_id']
