import sqlite3, unittest
from khub.semantic_search import hybrid_search, index_records
class SemanticSearchTests(unittest.TestCase):
 def setUp(self):
  self.db=sqlite3.connect(':memory:'); self.db.row_factory=sqlite3.Row
  self.db.execute('create table records(record_id text primary key,platform text,title text,author text,category text,one_liner text,summary text,key_points_json text,tags_json text,extra_json text,density_score int)')
  self.db.execute("insert into records values ('r1','douyin','?????????','a','??','????????','???????','','','','90')"); self.db.commit()
 def test_offline_fuzzy(self): self.assertEqual(hybrid_search(self.db,'??? ???')[0]['record_id'],'r1')
 def test_filters(self): self.assertEqual(hybrid_search(self.db,'???',platform='douyin')[0]['record_id'],'r1'); self.assertEqual(hybrid_search(self.db,'???',platform='x'),[])
 def test_index_idempotent(self):
  a=index_records(self.db); b=index_records(self.db); self.assertEqual(a['indexed'],0); self.assertEqual(b['indexed'],0)
if __name__=='__main__': unittest.main()
