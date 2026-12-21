import json,hashlib,re
from pathlib import Path
from collections import Counter
from qgis.PyQt.QtCore import QStandardPaths,QEventLoop,QTimer,QUrl,QSaveFile,QIODevice
from qgis.PyQt.QtNetwork import QNetworkRequest,QNetworkAccessManager,QNetworkReply
BASE='https://169.58.20.31/designer/v1/'
catalog=json.loads(Path(__file__).with_name('catalog.json').read_text())
cache=Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation))/'linkgeo_designer'/'assets05'
class LicenseError(ValueError):pass

def diagnosis(code,raw,error):
 if not code:
  if error==QNetworkReply.NetworkError.SslHandshakeFailedError:return 'TLS error · check certificate and PC clock.'
  if error in (QNetworkReply.NetworkError.OperationCanceledError,QNetworkReply.NetworkError.TimeoutError):return 'Timeout · Designer did not respond.'
  return 'Network error %d · cannot reach Designer.'%int(error)
 try:detail=json.loads(raw).get('detail')
 except Exception:detail=None
 if code==403:
  if detail in ('Forbidden','Check your Designer license.'):return '403 · Designer rejected the license. Check product and expiry.'
  return '403 · access blocked. Check Nginx IP rules or proxy.'
 if code==503 and detail=='Polar unavailable':return '503 · Designer could not validate with Polar. Try again later.'
 return {401:'401 · license missing or invalid.',404:'404 · Designer endpoint not found.',429:'429 · too many requests. Try later.',502:'502 · Designer service unreachable.',504:'504 · gateway timeout.'}.get(code,'Designer returned HTTP %s.'%code)

def call(panel,path,data):
 key=panel.keyfield.text().strip()
 if not key or not key.isascii() or any(c.isspace() for c in key) or key.startswith('sk-'):raise LicenseError('Enter your Designer license from Polar.')
 req=QNetworkRequest(QUrl(BASE+path))
 req.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,QNetworkRequest.RedirectPolicy.ManualRedirectPolicy)
 req.setRawHeader(b'Content-Type',b'application/json')
 if path!='asset':req.setRawHeader(b'Authorization',b'Bearer '+key.encode())
 manager=QNetworkAccessManager()
 reply=manager.post(req,json.dumps(data).encode())
 loop=QEventLoop()
 reply.finished.connect(loop.quit)
 timer=QTimer()
 timer.setSingleShot(True)
 timer.timeout.connect(reply.abort)
 timer.start(415000 if path=='images/edit' else 90000 if path=='asset' else 25000)
 if not reply.isFinished():loop.exec(QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)
 code=reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
 raw=bytes(reply.readAll())
 if code!=200:
  if path=='status':raise LicenseError(diagnosis(code,raw,reply.error()))
  try:message=json.loads(raw)['detail']
  except Exception:message=None
  raise ValueError(message if isinstance(message,str) else 'Designer unavailable. Check your connection and license.')
 return raw if path in ('asset','grass-asset') else json.loads(raw)
def display_usage(p,d=None,message='Check license in Settings'):
 if hasattr(p,'license_box') and hasattr(p,'agent_lock') and (d is not None or not message.startswith('Usage unavailable')):
  from .agents import set_plan
  set_plan(p,d.get('plan') if d else None)
 if d is None:
  p.balance.setText(message)
  p.header_balance.setText(message)
 else:
  summary=str(d.get('images','–'))+(' image' if d.get('images')==1 else ' images')
  summary+=' · '+str(d.get('ai','–'))+' AI Catalog tasks · '+str(d.get('manual','–'))+' manual imports'
  p.balance.setText(('Free' if d['plan']=='Trial' else d['plan'])+' · '+summary)
  p.header_balance.setText(summary)

def check(p):
 try:
  d=call(p,'status',{})
  display_usage(p,d)
 except Exception as exc:
  display_usage(p,message='Check Settings')
  p.balance.setWordWrap(True)
  p.balance.setText(str(exc) if isinstance(exc,LicenseError) else 'Unexpected response from Designer.')
  raise

def finish(p,apply):
 t=getattr(p,'ticket',None)
 if not t:return
 try:result=call(p,'finish',dict(ticket=t,apply=apply))
 except Exception:
  display_usage(p,message='Usage unavailable · refresh')
  if apply:raise
  p.ticket=None
  return
 p.ticket=None
 try:
  if isinstance(result,dict) and isinstance(result.get('usage'),dict):
   display_usage(p,result['usage'])
  else:check(p)
 except Exception:
  display_usage(p,message='Usage unavailable · refresh')
paired=json.loads(Path(__file__).with_name('pairs90.json').read_text())
def pair(k,part='view'):
 if k not in paired:return None
 folder=cache/'paired90'
 a=folder/('view_'+k+'.png');b=folder/('base_'+k+'.png')
 if a.is_file() and b.is_file():return a if part=='view' else b
 return None

def prepare(p,rows):
 finish(p,False)
 previous=Counter(k for k,*_ in p.read(p.current))
 new=sorted(k for k in (Counter(k for k,*_ in rows)-previous) if not k.startswith('ground_') and k!='verde')
 if not new:return
 d=call(p,'reserve',dict(kind=getattr(p,'channel','ai'),items=[("pair90_"+k if k in paired else k) for k in new]))
 p.ticket=d['ticket']
 cache.mkdir(parents=True,exist_ok=True)
 folder=cache/'paired90'
 folder.mkdir(exist_ok=True)
 pending={}
 for f in d['files']:
  match=re.fullmatch(r'(view|base)90_([A-Za-z0-9_]+)_([a-f0-9]{64})[.]png',f)
  if match:
   part,k,digest=match.groups()
   if k not in new or k not in paired:raise ValueError('Unexpected design material.')
   out=folder/(part+'_'+k+'.png')
   pending.setdefault(k,set()).add(part)
  else:
   if f not in catalog['files']:raise ValueError('Update Designer to match the server.')
   digest=catalog['files'][f][0]
   out=cache/f
  if out.exists() and hashlib.sha256(out.read_bytes()).hexdigest()==digest:continue
  raw=call(p,'asset',dict(ticket=p.ticket,file=f))
  if hashlib.sha256(raw).hexdigest()!=digest:raise ValueError('Catalog mismatch. Update Designer.')
  tmp=QSaveFile(str(out))
  if not tmp.open(QIODevice.OpenModeFlag.WriteOnly) or tmp.write(raw)!=len(raw) or not tmp.commit():raise ValueError('Cannot cache material.')

 for k in new:
  if k in paired and pending.get(k)!=set(('base','view')):raise ValueError('Missing paired images. Check Designer 0.9 server update.')

def grass_path(panel,filename):
 if filename not in catalog.get('surfaces',[]) and filename not in ('park_grass_natural.png','park_grass_meadow.png','park_grass_mown.png'):
  raise ValueError('Unknown grass texture.')
 cache.mkdir(parents=True,exist_ok=True)
 out=cache/filename
 digest=catalog['files'][filename][0]
 if out.is_file() and hashlib.sha256(out.read_bytes()).hexdigest()==digest:return str(out)
 raw=call(panel,'grass-asset',dict(file=filename))
 if hashlib.sha256(raw).hexdigest()!=digest:raise ValueError('Grass texture mismatch. Update Designer.')
 tmp=QSaveFile(str(out))
 if not tmp.open(QIODevice.OpenModeFlag.WriteOnly) or tmp.write(raw)!=len(raw) or not tmp.commit():raise ValueError('Cannot cache grass texture.')
 return str(out)
