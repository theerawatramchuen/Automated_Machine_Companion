import argparse, io, json, logging, os, time, uuid
from pathlib import Path
import cv2
import numpy as np
import requests
import yaml

LOG=logging.getLogger('alarmbot')

def load_config(path):
    cfg=yaml.safe_load(Path(path).read_text())
    if not isinstance(cfg,dict): raise ValueError('config must be a mapping')
    if cfg.get('mode') not in ('monitor','execute'): raise ValueError('mode must be monitor or execute')
    if not 0 < float(cfg['poll_seconds']) <= 60: raise ValueError('invalid poll_seconds')
    if int(cfg['confirm_frames']) < 2: raise ValueError('confirm_frames must be >=2')
    if len(cfg['roi']) != 4 or any(not 0 <= float(x) <= 1 for x in cfg['roi']): raise ValueError('invalid ROI')
    if cfg['roi'][2] <= 0 or cfg['roi'][3] <= 0 or cfg['roi'][0]+cfg['roi'][2]>1 or cfg['roi'][1]+cfg['roi'][3]>1: raise ValueError('ROI outside frame')
    return cfg

def decode_frame(data):
    frame=cv2.imdecode(np.frombuffer(data,dtype=np.uint8),cv2.IMREAD_COLOR)
    if frame is None: raise ValueError('invalid screenshot image')
    return frame

def crop(frame,roi):
    h,w=frame.shape[:2]; x,y,rw,rh=roi
    return frame[int(y*h):max(int(y*h)+1,int((y+rh)*h)),int(x*w):max(int(x*w)+1,int((x+rw)*w))]

def score(frame,templ,roi):
    patch=crop(frame,roi)
    if patch.shape[0]<templ.shape[0] or patch.shape[1]<templ.shape[1]: raise ValueError('template larger than ROI')
    return float(cv2.matchTemplate(cv2.cvtColor(patch,cv2.COLOR_BGR2GRAY),cv2.cvtColor(templ,cv2.COLOR_BGR2GRAY),cv2.TM_CCOEFF_NORMED).max())

class Client:
    def __init__(self,cfg):
        self.cfg=cfg; self.session=requests.Session()
        token=os.environ.get('BLIKVM_TOKEN')
        if not token: raise RuntimeError('BLIKVM_TOKEN missing')
        self.session.headers.update({'Authorization':'Bearer '+token})
        self.verify=cfg['ca_bundle']
        if not Path(self.verify).is_file(): raise RuntimeError('CA bundle not found')
    def snapshot(self):
        response=self.session.get(self.cfg['blikvm_url'].rstrip('/')+'/api/v1/video/snapshot',timeout=self.cfg['snapshot_timeout'],verify=self.verify)
        response.raise_for_status(); return response.content
    def hid(self,action):
        # API payload depends on installed firmware; deliberately disabled until bench validation.
        raise RuntimeError('HID adapter not validated for this firmware: no action sent')

def emit(cfg,record):
    path=Path(cfg['log_file']);path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('a') as f: f.write(json.dumps(record,sort_keys=True)+'\n')
    LOG.info('%s',json.dumps(record))

def ask_ai(cfg, event, full, roi_jpg):
    token=os.environ.get('AI_SERVER_TOKEN')
    if not token: raise RuntimeError('AI_SERVER_TOKEN missing')
    files={'full_frame':('full.jpg',full,'image/jpeg'),'roi_crop':('roi.jpg',roi_jpg,'image/jpeg')}
    resp=requests.post(cfg['ai_url'],headers={'Authorization':'Bearer '+token},data={'event':json.dumps(event)},files=files,timeout=cfg['ai_timeout'],verify=cfg['ca_bundle'])
    resp.raise_for_status(); return resp.json()

def guard(cfg,decision,event):
    if not isinstance(decision,dict): return 'invalid JSON object'
    if decision.get('event_id')!=event['event_id'] or decision.get('machine_id')!=event['machine_id'] or decision.get('alarm_mode')!=event['alarm_mode']: return 'identity mismatch'
    if decision.get('decision') not in ('execute','sop','escalate'): return 'invalid decision'
    if decision.get('decision')!='execute': return 'non-execution decision'
    if decision.get('requires_approval') is not False: return 'approval required or unspecified'
    if cfg['mode']!='execute': return 'monitor mode'
    if not isinstance(decision.get('actions'),list) or not decision['actions']: return 'missing actions'
    if not all(a in cfg['allowed_actions'] for a in decision['actions']): return 'action not whitelisted'
    return 'HID disabled until firmware-specific pre/post-screen checks and takeover are implemented'

def run(cfg, once=False, replay=None):
    base=Path(cfg['_config_path']).parent
    templ=cv2.imread(str(base/cfg['template']))
    if templ is None: raise RuntimeError('template image missing; see setup guide')
    client=None if replay else Client(cfg)
    hits=0; last=0
    while True:
        try:
            raw=Path(replay).read_bytes() if replay else client.snapshot()
            frame=decode_frame(raw); match=score(frame,templ,cfg['roi'])
            hits=hits+1 if match>=cfg['match_threshold'] else 0
            if hits>=cfg['confirm_frames'] and time.monotonic()-last>=cfg['cooldown_seconds']:
                last=time.monotonic();hits=0
                eid=str(uuid.uuid4()); event={'event_id':eid,'machine_id':cfg['machine_id'],'alarm_mode':cfg['alarm_mode'],'match_score':match,'time_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())}
                emit(cfg,{'kind':'alarm_confirmed',**event})
                ok,jpg=cv2.imencode('.jpg',crop(frame,cfg['roi']))
                if not ok: raise RuntimeError('ROI JPEG encoding failed')
                if replay: emit(cfg,{'kind':'replay_no_ai','event_id':eid})
                else:
                    try:
                        decision=ask_ai(cfg,event,raw,jpg.tobytes())
                        emit(cfg,{'kind':'ai_decision','event_id':eid,'decision':decision.get('decision') if isinstance(decision,dict) else 'invalid','guard':guard(cfg,decision,event)})
                    except Exception as exc: emit(cfg,{'kind':'escalate','event_id':eid,'reason':str(exc)})
            if once: break
        except Exception as exc:
            emit(cfg,{'kind':'capture_error','reason':str(exc),'time_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())})
            if once: raise
        time.sleep(cfg['poll_seconds'])

def main():
    p=argparse.ArgumentParser();p.add_argument('--config',default='config/pilot.yaml');p.add_argument('--once',action='store_true');p.add_argument('--replay');a=p.parse_args()
    logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(message)s')
    cfg=load_config(a.config);cfg['_config_path']=str(Path(a.config).resolve());run(cfg,a.once,a.replay)
if __name__=='__main__':main()
