import json,sys,tempfile,unittest
from pathlib import Path
from datetime import datetime
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from inventory_check import inventory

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

if __name__=='__main__':unittest.main()
