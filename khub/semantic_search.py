"""Hybrid fuzzy/vector semantic search for Knowledge Hub."""
import base64, hashlib, json, math, re, sqlite3, struct, time, urllib.request
try:
 import numpy as np
except Exception: np=None

def _con(store):
    if hasattr(store, "con"): return store.con
    if isinstance(store, sqlite3.Connection): return store
    return sqlite3.connect(str(store))

def ensure_embedding_table(store):
    con=_con(store); con.execute("CREATE TABLE IF NOT EXISTS record_embeddings (record_id TEXT PRIMARY KEY, model TEXT, dim INTEGER, vec_blob BLOB, content_hash TEXT, updated_at REAL)"); con.commit(); return con

def _http(url, payload, headers):
    req=urllib.request.Request(url, data=json.dumps(payload).encode(), headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=20) as r: return json.loads(r.read().decode())

def embed_texts(texts, *, settings=None, http_post=None):
    s=settings or {}; key=s.get("api_key") or s.get("openai_api_key") or s.get("key")
    if not key or not texts: return None
    url=(s.get("base_url") or s.get("embedding_url") or "https://api.openai.com/v1").rstrip("/")
    if not url.endswith("/embeddings"): url += "/embeddings"
    payload={"model":s.get("embedding_model") or s.get("model") or "text-embedding-3-small", "input":texts}
    try:
        fn=http_post or _http
        out=fn(url,payload,{"Authorization":"Bearer "+key,"Content-Type":"application/json"})
        data=out.get("data",out) if isinstance(out,dict) else out
        return [x.get("embedding",x) for x in sorted(data,key=lambda x:x.get("index",0))] if data else None
    except Exception: return None

def _text(row):
    vals=[row["title"] or "",row["one_liner"] or "",row["summary"] or "",row["key_points_json"] or "",row["tags_json"] or ""]
    try:
        ex=json.loads(row["extra_json"] or "{}")
        ui=ex.get("user_intent") or {}
        vals.append(str(ui.get("latest", ui) if isinstance(ui, dict) else ui))
        vals.append(str(ex.get("short_title") or ""))
        for ct in (ex.get("comments_threads") or ex.get("comment_threads") or [])[:5]:
            if isinstance(ct, dict):
                vals.append(str(ct.get("text") or ""))
    except Exception: pass
    return " ".join(v for v in vals if v)

def _hash(s): return hashlib.sha256(s.encode("utf-8")).hexdigest()
def _tokens(s):
    s=s.lower(); out=[]
    for w in re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]",s):
        out.append(w)
    compact="".join(out)
    out += [compact[i:i+2] for i in range(max(0,len(compact)-1))]
    return out

def index_records(store, *, limit=50, settings=None, http_post=None):
    con=ensure_embedding_table(store); rows=con.execute("SELECT * FROM records ORDER BY updated_at DESC LIMIT ?",(limit,)).fetchall(); todo=[]; hashes={}
    for r in rows:
        txt=_text(r); h=_hash(txt); hashes[r["record_id"]]=h; old=con.execute("SELECT content_hash FROM record_embeddings WHERE record_id=?",(r["record_id"],)).fetchone()
        if not old or old[0]!=h: todo.append((r["record_id"],txt,h))
    vecs=embed_texts([x[1] for x in todo],settings=settings,http_post=http_post) if todo else None; n=0
    if vecs:
        model=(settings or {}).get("embedding_model") or (settings or {}).get("model") or ""
        for (rid,_,h),v in zip(todo,vecs):
            blob=struct.pack("<%sf"%len(v),*map(float,v)); con.execute("INSERT OR REPLACE INTO record_embeddings VALUES (?,?,?,?,?,?)",(rid,model,len(v),blob,h,time.time())); n+=1
        con.commit()
    return {"scanned":len(rows),"indexed":n,"skipped":len(rows)-len(todo)}

def _cos(a,b):
    d=sum(x*y for x,y in zip(a,b)); na=math.sqrt(sum(x*x for x in a)); nb=math.sqrt(sum(y*y for y in b)); return d/(na*nb) if na and nb else 0

def hybrid_search(store, query, *, platform="", category="", limit=20, settings=None, http_post=None):
    con=ensure_embedding_table(store); where=[]; args=[]
    if platform: where.append("platform=?"); args.append(platform)
    if category: where.append("category=?"); args.append(category)
    sql="SELECT * FROM records"+(" WHERE "+" AND ".join(where) if where else "")+" LIMIT 2000"
    rows=con.execute(sql,args).fetchall(); qtok=set(_tokens(query)); fuzzy=[]
    for r in rows:
        txt=_text(r); toks=_tokens(txt); overlap=sum(1 for t in qtok if t in toks); title_tokens=set(_tokens((r["title"] or "")+" "+(r["one_liner"] or ""))); score=overlap+sum(1 for t in qtok if t in title_tokens)*1.5
        if score>0: fuzzy.append((score,r))
    fuzzy.sort(key=lambda x:(x[0],x[1]["density_score"] or 0),reverse=True); fr={r["record_id"]:(i+1,s,r) for i,(s,r) in enumerate(fuzzy)}
    qv=(embed_texts([query],settings=settings,http_post=http_post) or [None])[0]; vr=[]
    if qv:
        for r in rows:
            rec=con.execute("SELECT vec_blob,dim FROM record_embeddings WHERE record_id=?",(r["record_id"],)).fetchone()
            if rec:
                try: vr.append((_cos(qv,struct.unpack("<%sf"%rec[1],rec[0])),r))
                except Exception: pass
    vr.sort(key=lambda x:x[0],reverse=True); vpos={r["record_id"]:i+1 for i,(_,r) in enumerate(vr)}
    ids=set(fr)|set(vpos); out=[]
    for rid in ids:
        r=(fr.get(rid) or (0,0,next(x for x in rows if x["record_id"]==rid)))[2]; rr=1/(60+(fr[rid][0] if rid in fr else 999))+ (1/(60+vpos[rid]) if rid in vpos else 0); mode="hybrid" if rid in vpos else "fuzzy"
        out.append({"record_id":rid,"title":r["title"] or "","short_title":(r["title"] or "")[:60],"platform":r["platform"] or "","author":r["author"] or "","category":r["category"] or "","density_score":r["density_score"] or 0,"score":rr,"match_mode":mode,"snippet":r["one_liner"] or r["summary"] or ""})
    out.sort(key=lambda x:x["score"],reverse=True); return out[:limit]
