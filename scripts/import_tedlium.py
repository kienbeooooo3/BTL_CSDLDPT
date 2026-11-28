"""Import selected TED-LIUM SPH/STM pairs. Run inside the API container."""
import argparse,hashlib,os,subprocess
from pathlib import Path
from sqlalchemy import create_engine,text
from fastembed import TextEmbedding
DB=os.getenv("DATABASE_URL","postgresql+psycopg://audio_user:audio_password@db:5432/audio_search");MODEL=os.getenv("EMBEDDING_MODEL","BAAI/bge-small-en-v1.5")
def read_stm(path):
    rows=[]
    for line in path.read_text(encoding="utf-8",errors="replace").splitlines():
        p=line.split(maxsplit=6)
        if len(p)>=7 and p[6] not in {"ignore_time_segment_in_scoring","<unk>"}: rows.append((p[2],float(p[3]),float(p[4]),p[6].strip()))
    return rows
def main():
    p=argparse.ArgumentParser();p.add_argument("root",type=Path);p.add_argument("--limit",type=int,default=550);a=p.parse_args();pairs=[]
    for stm in sorted(a.root.rglob("*.stm")):
        sph=next(iter(a.root.rglob(stm.stem+".sph")),None)
        if sph and read_stm(stm): pairs.append((sph,stm))
        if len(pairs)>=a.limit: break
    if not pairs: raise SystemExit("No matching .sph/.stm pairs found")
    model=TextEmbedding(model_name=MODEL);engine=create_engine(DB)
    with engine.begin() as db:
        for number,(sph,stm) in enumerate(pairs,1):
            segs=read_stm(stm);speaker=segs[0][0]
            sid=db.execute(text("INSERT INTO speakers(external_id,name) VALUES(:x,:x) ON CONFLICT(external_id) DO UPDATE SET name=EXCLUDED.name RETURNING id"),{"x":speaker}).scalar_one()
            output=Path(os.getenv("DATASET_ROOT","/app/dataset"))/"audio"/(stm.stem+".mp3");output.parent.mkdir(parents=True,exist_ok=True)
            if not output.exists(): subprocess.run(["ffmpeg","-loglevel","error","-y","-i",str(sph),"-ar","16000","-ac","1","-b:a","64k",str(output)],check=True)
            aid=db.execute(text("""INSERT INTO audio_files(external_id,title,speaker_id,relative_path,source_url,license,format,duration_seconds,sample_rate,channels,file_size,sha256) VALUES(:x,:title,:sp,:path,'https://www.openslr.org/51/','CC BY-NC-ND 3.0','mp3',:duration,16000,1,:size,:sha) ON CONFLICT(external_id) DO UPDATE SET title=EXCLUDED.title,relative_path=EXCLUDED.relative_path RETURNING id"""),{"x":stm.stem,"title":stm.stem.replace('_',' '),"sp":sid,"path":"audio/"+output.name,"duration":max(x[2] for x in segs),"size":output.stat().st_size,"sha":hashlib.sha256(output.read_bytes()).hexdigest()}).scalar_one()
            vectors=model.embed([x[3] for x in segs]);db.execute(text("DELETE FROM transcript_segments WHERE audio_id=:id"),{"id":aid})
            for i,((_,start,end,content),vector) in enumerate(zip(segs,vectors)): db.execute(text("INSERT INTO transcript_segments(audio_id,segment_index,start_time,end_time,transcript,embedding) VALUES(:a,:i,:s,:e,:t,:v)"),{"a":aid,"i":i,"s":start,"e":end,"t":content,"v":str(vector.tolist())})
            print(f"[{number}/{len(pairs)}] {stm.stem}: {len(segs)} segments")
    print(f"Imported {len(pairs)} talks")
if __name__=="__main__": main()
