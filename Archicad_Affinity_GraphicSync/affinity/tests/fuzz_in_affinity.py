"""Sequências ao acaso no Affinity real: python affinity/tests/fuzz_in_affinity.py <Área de Trabalho> <semente> <segundos> [cmyk]

Semente par: só mudanças do Archicad, anulações e grupos; a imagem tem de ficar igual ao PDF.
Semente ímpar: também edições do utilizador; nada dele se pode perder.
"""
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "engine")]
import run_in_affinity as T
from tests import samples


def session():
    found = T.Session(tempfile.mkdtemp(prefix="graphicsync-exp-", dir=sys.argv[1]))
    found.js(T.CLOSE_TESTS)
    # Nome novo: o Affinity às vezes julga aberto um ficheiro que já fechou (OPEN_IN_APP).
    new = T.NEW_DOCUMENT.replace('graphicsync-teste', f'graphicsync-teste-{found.root.parent.name[-8:]}')
    if "cmyk" in sys.argv:
        new = new.replace("const doc =", "options.rasterFormat = require('affinity:raster').RasterFormat.CMYKA8; const doc =")
    found.js(new)
    # Trabalho feito depois de anular em parte: sem isto abre-se a pergunta, e o teste fica à espera.
    found.state = lambda: found.js('G.finishUndo(Document.current, false); return G.readState(Document.current);')
    return found


import random,time
from graphicsync import plan as planning, views as V
seed,limit=int(sys.argv[2]),float(sys.argv[3]); rnd=random.Random(seed); began=time.time()
s=session(); FR=[{"guid":"va","name":"Planta","bounds_mm":[10,10,140,100]},{"guid":"vb","name":"Corte","bounds_mm":[150,10,287,100]},{"guid":"vc","name":"Alçado","bounds_mm":[10,110,140,200]}]
K=72/25.4; ZONE={"a":(12,12,120,80),"b":(152,12,120,80),"c":(12,112,120,80),"0":(152,112,120,80)}; count=[0]
def item(z=None):
    z=z or rnd.choice("aabbcc0"); count[0]+=1; x,y,w,h=ZONE[z]
    return dict(z=z,n=count[0],k=rnd.choice(["rect","rect","line","text","dash","alpha"]),x=x+rnd.random()*(w-25),y=y+rnd.random()*(h-15),w=8+rnd.random()*16,h=5+rnd.random()*9,c=[round(rnd.random(),2) for _ in range(3)],t=f"Texto {count[0]}")
def draw(i):
    X,Y,W,H=i['x']*K,(210-i['y']-i['h'])*K,i['w']*K,i['h']*K; c=' '.join(map(str,i['c']))
    return {"rect":f"{c} rg {X:.2f} {Y:.2f} {W:.2f} {H:.2f} re f","alpha":f"{c} rg {c} RG 2 w {X:.2f} {Y:.2f} {W:.2f} {H:.2f} re B","line":f"{c} RG 1.5 w {X:.2f} {Y:.2f} m {X+W:.2f} {Y+H:.2f} l S",
      "dash":f"q [6 3] 0 d {c} RG 2 w {X:.2f} {Y:.2f} m {X+W:.2f} {Y:.2f} l S Q","text":samples.label(i['t'],x=round(X,2),y=round(Y,2),size=9)}[i['k']]
items=sorted([item(z) for z in "aaabbbccc00"],key=lambda i:"abc0".index(i['z']))
def publish():
    data=s.publish(*[draw(i) for i in items]); p=s.project; V.update_layout(p,p.layout(s.layout),FR); p.save(); return data
def mutate():
    for _ in range(rnd.randint(1,3)):
        op=rnd.choice(["add","del","color","move","swap","text","zone"])
        i=rnd.choice(items)
        if op=="add": n=item(); at=[k for k,q in enumerate(items) if q['z']==n['z']] or [len(items)]; items.insert(rnd.choice(at)+rnd.randint(0,1),n)
        elif op=="del" and len(items)>6: items.remove(i)
        elif op=="color": i['c']=[round(rnd.random(),2) for _ in range(3)]
        elif op=="move": i['x']+=rnd.uniform(-2,2); i['y']+=rnd.uniform(-2,2)
        elif op=="swap":
            q=[k for k,o in enumerate(items) if o['z']==i['z']]
            if len(q)>1: a,b=rnd.sample(q,2); items[a],items[b]=items[b],items[a]
        elif op=="text": i['t']=f"Texto {rnd.randint(100,999)}"
        elif op=="zone":
            zs=list("abc0"); rnd.shuffle(zs); items.sort(key=lambda o:zs.index(o['z']))
    return publish()
MINE="""const builder=CurveBuilder.create(); builder.beginXY(60,60); builder.lineToXY(300,200); const poly=PolyCurve.create(); poly.addCurve(builder.createCurve());
const red=FillDescriptor.createSolid(Colour.createRGBA8({r:255,g:0,b:0,alpha:255}),BlendMode.Normal);
const put=(target,name)=>{const add=AddChildNodesCommandBuilder.create(); add.setInsertionTarget(target); const line=PolyCurveNodeDefinition.create(poly,FillDescriptor.createNone(),red,LineStyleDescriptor.createDefault(9),FillDescriptor.createNone()); line.userDescription=name; add.addNode(line); doc.executeCommand(add.createCommand(false,NodeChildType.Main));};
const names=()=>{const f=[]; const v=n=>{if(/^MEU/.test(n.userDescription)) f.push(n.userDescription); n.children?.toArray().forEach(v);}; doc.spreads.toArray().forEach(v); return f.sort().join();};
const sel=(...n)=>Selection.create(doc,n), pick=a=>a[Math.floor(R*a.length)];
const views=[...G.viewGroups(all[0].node).values()], objs=all[0].objects;"""
ACT={"undo":"const n=1+Math.floor(R*4); for(let i=0;i<n&&doc.history.canUndo;i++) doc.undo();",
 "group":"if(views.length>1){const g=addNodes(doc,[ContainerNodeDefinition.create('GRUPO')],all[0].node)[0]; const v=pick(views); doc.executeCommand(DocumentCommand.createMoveNodes(sel(g),v.node,NodeMoveType.After,NodeChildType.Main)); doc.executeCommand(DocumentCommand.createMoveNodes(sel(v.node),g,NodeMoveType.Inside,NodeChildType.Main));}",
 "ungroup":"if(views.length){const v=pick(views).node; const k=v.children.toArray(); if(k.length){doc.executeCommand(DocumentCommand.createMoveNodes(Selection.create(doc,k),v,NodeMoveType.After,NodeChildType.Main));} doc.executeCommand(DocumentCommand.createDeleteSelection(sel(v)));}",
 "page":"if(doc.spreads.toArray().length<2) doc.executeCommand(DocumentCommand.createAddPages(0,true,1)); const p=doc.spreads.toArray(); doc.executeCommand(DocumentCommand.createSetCurrentSpread(p[R<.5?0:1]));",
 "movesheet":"doc.executeCommand(DocumentCommand.createTransform(sel(all[0].node),R<.5?at(8,5):at(-8,-5)));",
 "ctrla":"doc.executeCommand(DocumentCommand.createSelectAll(false)); doc.executeCommand(DocumentCommand.createTransform(doc.selection,R<.5?at(6,4):at(-6,-4)));",
 "moveobj":"doc.executeCommand(DocumentCommand.createTransform(sel(pick(objs).node),at(3,2)));",
 "moveview":"if(views.length) doc.executeCommand(DocumentCommand.createTransform(sel(pick(views).node),at(4,3)));",
 "delobj":"doc.executeCommand(DocumentCommand.createDeleteSelection(sel(pick(objs).node)));",
 "delview":"if(views.length>1&&R<.4) doc.executeCommand(DocumentCommand.createDeleteSelection(sel(pick(views).node)));",
 "recolor":"const o=pick(objs.filter(o=>!o.node.isTextNode)); if(o) doc.executeCommand(DocumentCommand.createSetBrushFill(sel(o.node),red));",
 "opacity":"doc.executeCommand(DocumentCommand.createSetOpacity(sel(pick(objs).node),0.5));",
 "mine":"put(R<.4?all[0].node:R<.7&&views.length?pick(views).node:pick(objs).node,'MEU '+Math.floor(R*1e6));",
 "hide":"doc.executeCommand(DocumentCommand.createSetVisibility(sel(pick(objs).node),false));"}
def act(name):
    try: s.js(f"const doc0=Document.current; doc0.executeCommand(DocumentCommand.createSetCurrentSpread(doc0.spreads.toArray()[0]));"+T.NODE+f"const R={rnd.random()};"+MINE+ACT[name]); return name
    except Exception as e: return f"{name}!{str(e).splitlines()[0][:80]}"
def places(): return s.js(T.NODE+"return all.flatMap(c=>c.objects.filter(o=>!o.node.isTextNode).map(o=>[o.tag.id,matrixOf(o.node.transformInterface.transform).map(v=>Math.round(v*10)/10).join()]));")
def objs(): return {o['source_object_id']:(o['applied_hash'],set(o['changed'])) for i in s.state()['instances'] for o in i['objects']}
clean=seed%2==0; log=[]; bad=0; data=publish(); s.sync(place=[s.layout]); r=0
while time.time()-began<limit and bad<3:
    r+=1; acts=[]
    for _ in range(rnd.randint(0,2)): acts.append(act(rnd.choice(["undo","page","group","ungroup"] if clean else [k for k in ACT if k not in("undo",)])))
    if not clean and rnd.random()<.25: s.js("Object.defineProperty(Application,'confirm',{configurable:true,value:()=>true}); return null;"); 
    data=mutate() if rnd.random()<.85 else data
    log.append((r,acts)); 
    try:
        if not s.state()['instances']: s.sync(place=[s.layout]); log[-1]+=('recolocada',)
        mine=s.js(T.NODE+"const R=0;"+MINE+"return names();"); before=objs(); known={c for i in s.project.manifest['instances'] for c in i['deleted_object_ids']}
        spots=dict(places()); p=s.sync(); after=objs(); now=dict(places()); again=s.plan(); probs=[]
        if again['instances']: probs.append(f"instavel {[ (o['op'],sorted(o.get('set',{}))) for i in again['instances'] for o in i['operations']][:4]} ordem={bool(again['instances'][0]['order'])}")
        if s.js(T.NODE+"const R=0;"+MINE+"return names();")!=mine: probs.append("perdeu MEU")
        for i,(h,ch) in before.items():
            if i in after and not ch-{'transform'}<=after[i][1]: probs.append(f"perdeu alteração {i[-5:]} {ch-after[i][1]}")
        if (went:=[i for i in spots if i in now and spots[i]!=now[i]]): probs.append(f'saíram do sítio {len(went)}')
        src={o['source_object_id']:o['source_hash'] for o in s.project.objects(s.layout) if o['status']!='removed'}
        dead={c for i in s.project.manifest['instances'] for c in i['deleted_object_ids']}; conf={c['source_object_id'] for c in p['conflicts']} if p['conflicts'] and 'source_object_id' in p['conflicts'][0] else {c.get('object_id') for c in p['conflicts']}
        if set(src)-dead-set(after)-conf: probs.append(f"faltam {len(set(src)-dead-set(after)-conf)}")
        if set(after)-set(src)-conf: probs.append(f"a mais {len(set(after)-set(src)-conf)}")
        if [i for i in after if i in src and src[i]!=after[i][0] and i not in conf]: probs.append("por atualizar")
        if clean:
            s.js("const d=Document.current; d.executeCommand(DocumentCommand.createSetCurrentSpread(d.spreads.toArray()[0])); return null;")
            d=T.image_difference(data,s.image())
            if d>0.0006: probs.append(f"imagem {d:.3%}")
        if s.warnings: log[-1]+=(s.warnings,)
    except Exception as e: probs=["ERRO "+str(e)[:400]]
    if probs: bad+=1; print("PROBLEMA",seed,r,acts,probs,flush=True)
print('semente',seed,'limpo' if clean else 'editado','voltas',r,'problemas',bad, 'ações falhadas',{a for l in log for a in l[1] if '!' in a})
