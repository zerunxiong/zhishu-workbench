import json, os, sys, urllib.request, urllib.parse
from pathlib import Path

def base_url():
    if os.getenv("ZHISHU_URL"): return os.getenv("ZHISHU_URL").rstrip("/")
    p=Path(__file__).resolve().parents[2]/"runtime_port.txt"
    try: return "http://127.0.0.1:"+p.read_text(encoding="utf-8").strip()
    except Exception: return "http://127.0.0.1:8787"

def search(q):
    url=base_url()+"/api/search?"+urllib.parse.urlencode({"q":q})
    try:
        with urllib.request.urlopen(url,timeout=3) as r: data=json.loads(r.read().decode())
        return data.get("results",data if isinstance(data,list) else [])
    except Exception: return []

def main():
    for line in sys.stdin:
        try:
            req=json.loads(line); q=req.get("parameters",{}).get("query","").strip(); items=[]
            for x in search(q):
                rid=x.get("record_id",""); title=x.get("title") or x.get("short_title") or "????"; sub="%s ? ?? %s"%(x.get("platform", ""),x.get("density_score", ""))
                items.append({"Title":title,"SubTitle":sub,"IcoPath":"Images/app.png","JsonRPCAction":{"method":"open","parameters":[base_url()+"/workbench?record_id="+urllib.parse.quote(rid)],"dontHideAfterAction":False}})
            print(json.dumps({"result":items},ensure_ascii=False),flush=True)
        except Exception: print(json.dumps({"result":[]}),flush=True)
if __name__=="__main__": main()
