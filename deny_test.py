from view import *
with sync_playwright() as pw:
 b=pw.chromium.launch()
 post('/api/control',dict(op='reset'));p=page(b,path="?view=console")
 q=page(b,path='?endpoint=1');q.get_by_text('Enable audio & authorized camera').click()
 q.get_by_text('Audio unavailable',exact=False).first.wait_for(timeout=6000)
 p.wait_for_timeout(2000);p.get_by_text('▶ Staged pair').click()
 p.wait_for_timeout(8000)
 e=next(e for e in get()['events'] if e['room']==1)
 assert e['voice']=='Audio unavailable' and not any('No response' in x[1] for x in e['log'])
 print('No browser microphone ·',e['voice'],'· no silence verdict')
 q.close();b.close()
