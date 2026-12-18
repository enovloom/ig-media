import hashlib,json,sys,tempfile,unittest
from pathlib import Path
from datetime import datetime
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from inventory_check import FONT, FONT_DIGESTS, inventory

class InventoryTest(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.r=Path(self.tmp.name)
  self.write('brain/settings.json',dict(postsPerDay=4,slots=['12:00','18:00','21:00','22:00'],bufferDays=3,minHoursBeforePublish=2))
  self.now=datetime.fromisoformat('2026-12-12T08:00:00+09:00')
 def tearDown(self):self.tmp.cleanup()
 def write(self,name,data):
  p=self.r/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(data))
 def post(self,root='auto/queue',ident='one',approved=True):
  self.write(f'{root}/{ident}/post.json',dict(publishAt='2026-12-12T12:00:00+09:00',approved=approved,autoApprove=True,media=['video.mp4'],captionFile='caption.txt'))
  (self.r/root/ident/'caption.txt').write_text('例')
  media='auto/media' if root=='auto/queue' else 'media';p=self.r/media/ident/'video.mp4';p.parent.mkdir(parents=True);p.write_bytes(b'test')
 def test_empty_has_twelve_slots(self):
  x=inventory(self.r,self.now);self.assertEqual(x['missingCount'],12);self.assertEqual(x['slots'][-1]['publishAt'],'2026-12-14T22:00:00+09:00')
 def test_manual_occupies_and_duplicate_fails(self):
  self.post('queue');x=inventory(self.r,self.now);self.assertEqual(x['readyCount'],1);self.assertFalse(x['slots'][0]['canCreate'])
  self.post(ident='two');x=inventory(self.r,self.now);self.assertFalse(x['queueCheck']['ok']);self.assertFalse(x['slots'][0]['ready'])
 def test_held_and_failed_not_ready(self):
  self.post();self.write('queue/state.json',{'one':{'status':'failed'}});x=inventory(self.r,self.now);self.assertEqual(x['readyCount'],0);self.assertFalse(x['slots'][0]['missing'])
  self.write('auto/hold.json',{'hold':['one']});x=inventory(self.r,self.now);self.assertTrue(x['slots'][0]['missing'])
 def test_no_approval_or_stale_render_not_ready(self):
  self.post(approved=False);self.assertEqual(inventory(self.r,self.now)['readyCount'],0)
  self.write('auto/queue/one/scenes.json',{'visualFormat':'prepared_v1','prepared':{'sha256':'wrong'}})
  p=self.r/'studio/render-prepared.mjs';p.parent.mkdir();p.write_text('renderer')
  self.write('auto/queue/one/render.json',{'hash':'stale'})
  self.assertEqual(inventory(self.r,self.now)['readyCount'],0)
 def test_lead_time_and_publishing_do_not_duplicate(self):
  x=inventory(self.r,datetime.fromisoformat('2026-12-12T11:00:00+09:00'));self.assertFalse(x['slots'][0]['canCreate'])
  self.post();self.write('queue/state.json',{'one':{'status':'publishing'}});x=inventory(self.r,self.now);self.assertFalse(x['slots'][0]['missing']);self.assertFalse(x['slots'][0]['ready'])

 def test_partial_checkout_needs_matching_font_and_media_proof(self):
  self.post()
  ident='auto/queue/one'
  self.write(ident+'/scenes.json',dict(visualFormat='scenepalette_v1'))
  for f in ['render-scenepalette.mjs','scenepalette-spec.mjs','assets/scenepalette/clinic-scenes.png','assets/scenepalette/lantern.png']:
   p=self.r/'studio'/f;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'fixture')
  blob,digest=next(iter(FONT_DIGESTS.items()))
  engine='fixture\nfixture'+hashlib.sha256(b'fixture').hexdigest()*2+digest
  source=(self.r/ident/'scenes.json').read_text()
  record=dict(hash=hashlib.sha256((source+engine).encode()).hexdigest()[:16],
              assetHashes={FONT:digest},files={'video.mp4':hashlib.sha256(b'test').hexdigest()})
  self.write(ident+'/render.json',record)
  def count(pin=blob):
   return inventory(self.r,self.now,font_blob=pin)['readyCount']
  self.assertEqual(count(None),0)
  self.assertEqual(count('unknown'),0)
  self.assertEqual(count(),1)
  for field in ('assetHashes','files'):
   self.write(ident+'/render.json',{**record,field:{}})
   self.assertEqual(count(),0)
  self.write(ident+'/render.json',record)
  font=self.r/'studio'/FONT
  font.parent.mkdir(parents=True,exist_ok=True)
  font.write_bytes(b'wrong')
  self.assertEqual(count(),0)
  font.unlink()
  (self.r/'auto/media/one/video.mp4').write_bytes(b'corrupt')
  self.assertEqual(count(),0)
 def test_two_daily_carousel_inventory_rejects_corrupt_image(self):
  self.write('brain/settings.json',dict(postsPerDay=2,slots=['18:00','22:00'],bufferDays=3,minHoursBeforePublish=2))
  for f in ['render-scenepalette.mjs','scenepalette-spec.mjs','assets/scenepalette/clinic-scenes.png','assets/scenepalette/lantern.png','fonts/NotoSansJP.ttf']:
   p=self.r/'studio'/f;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'fixture')
  engine='fixture\nfixture'+hashlib.sha256(b'fixture').hexdigest()*3
  for day in [12,13,14]:
   for hour in [18,22]:
    ident=f'{day}-{hour}';q=f'auto/queue/{ident}'
    self.write(q+'/post.json',dict(type='carousel',publishAt=f'2026-12-{day}T{hour}:00:00+09:00',approved=True,media=['1.jpg','2.jpg'],captionFile='caption.txt'))
    (self.r/q/'caption.txt').write_text('例')
    self.write(q+'/scenes.json',dict(visualFormat='scenepalette_v1'))
    source=(self.r/q/'scenes.json').read_text()
    self.write(q+'/render.json',dict(hash=hashlib.sha256((source+engine).encode()).hexdigest()[:16],files={f:hashlib.sha256(b'valid').hexdigest() for f in ['1.jpg','2.jpg']}))
    for f in ['1.jpg','2.jpg']:
     p=self.r/'auto/media'/ident/f;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'valid')
  x=inventory(self.r,self.now);self.assertTrue(x['ok']);self.assertEqual(x['target'],6);self.assertEqual(x['readyCount'],6)
  (self.r/'auto/media/12-18/2.jpg').write_bytes(b'corrupt')
  x=inventory(self.r,self.now);self.assertFalse(x['ok']);self.assertEqual(x['readyCount'],5)

if __name__=='__main__':unittest.main()
