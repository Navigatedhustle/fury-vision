from view import *
import time,json,wave
with wave.open('state/silent.wav','wb') as f:
 f.setparams((1,2,16000,0,'NONE',''));f.writeframes(bytes(16000*2*50))
with sync_playwright() as pw:
 b=pw.chromium.launch(args=['--use-fake-device-for-media-stream','--use-fake-ui-for-media-stream','--use-file-for-fake-audio-capture='+str(Path('state/silent.wav').resolve())])
 post('/api/control',dict(op='reset'))
 p=page(b,path="?view=console");a=page(b,'audience')
 q=page(b,path='?endpoint=1');q.get_by_text('Enable audio & authorized camera').click();q.wait_for_timeout(2200)
 assert get()['rooms'][0]['paired']
 p.get_by_text('▶ Staged pair').click()
 t=time.monotonic();seen=set()
 while time.monotonic()-t<42:
  q.wait_for_timeout(200);s=get();e=next((e for e in s['events']if e['room']==1),None)
  if e:
   if e['prompt']!=None:seen.add(e['prompt'])
   if e['voice']in ('No response','Audio unavailable','Help requested','Unclear'):break
 if e:
  print(e['voice'],e['log'],seen,flush=True)
  Path('runs/silent.json').write_text(json.dumps({k:e[k] for k in ['voice','log','models','kind','room','seq']},indent=2))
 assert e and e['voice']=='No response' and seen=={0,1,2}
 q.close();b.close()
