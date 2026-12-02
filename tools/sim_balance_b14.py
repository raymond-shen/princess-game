"""Batch 14 balance sim: a frame-by-frame port of js/battle.js combat (60 fps step), calibrated against the real
Chromium measurements in tests_p0/b14_measure_before*.json. Reads the live BALANCE from js/balance.js via node.
Usage: python3 tools/sim_balance_b14.py [--legacy-b13 FILE.json] [--json out.json]"""
import json,math,random,subprocess,sys,pathlib,statistics
ROOT=pathlib.Path(__file__).resolve().parents[1]
def load_balance(path=None):
    js="const B=require('./js/balance.js');const o=JSON.parse(JSON.stringify(B));if(typeof B.monsterStats==='function'){o.__stats={};for(let s=1;s<=5;s++){o.__stats[s]={};for(let w=1;w<=3;w++){o.__stats[s][w]=B.monsterStats(s,w,false);}o.__stats[s].boss=B.monsterStats(s,3,true);}}console.log(JSON.stringify(o));"
    out=subprocess.run(['node','-e',js],cwd=ROOT,capture_output=True,text=True,check=True).stdout
    return json.loads(out)
B=None
def mstat(stage,wave,boss=False):
    if B.get('__stats'):
        return B['__stats'][str(stage)]['boss' if boss else str(wave)]
    M=B['monster'];hpN=min(stage,M['hpStageCap']);spN=min(stage,M['speedStageCap'])
    if boss:return {'hp':M['bossHP'],'speed':M['bossSpeed']}
    return {'hp':M['hpBase']+(hpN-1)*M['hpPerStage'],'speed':M['speedBase']+(spN-1)*M['speedPerStage']}
HERO={'warrior':dict(rng=200,dmg=2,rate=1300,kind='melee'),'archer':dict(rng=480,dmg=1,rate=850,kind='arrow'),'magician':dict(rng=340,dmg=1,rate=1500,kind='chain',chain=3,chainR=170)}
DT=1000/60
class Sim:
    def __init__(s,stage,hero='warrior',slots_plan=None,answer_ms=3000,p_ok=0.8,think_ms=1200,hero_on=True,targeting=None,seed=1,max_towers=4,types=('flower','star','bubble'),first_tap_ms=2500,fails=0,upgrades=True):
        s.stage=stage;s.hero=hero;s.hero_on=hero_on;s.rng=random.Random(seed);s.P=B['path'];s.slots=B['slots']
        s.targeting=targeting or B.get('targeting','nearest')
        s.segs=[math.dist(s.P[i-1],s.P[i]) for i in range(1,len(s.P))];s.pathLen=sum(s.segs)
        s.nw=B['waves'];s.goal=sum(s.waveSize(w) for w in range(1,s.nw+1))
        s.wave=1;s.waveSpawned=0;s.killed=0;s.passed=0;s.spawned=0;s.mons=[];s.towers={};s.hearts=B['hearts']
        mercy=fails>=B['assist']['afterDefeats'];s.coins=B['coins']['start']+(B['assist']['coins'] if mercy else 0);s.speedMul=B['assist']['speedMul'] if mercy else 1
        s.t=0;s.busy_until=None;s.breaking=False;s.done=False;s.defeated=False;s.events=[];s.proj=[];s.delayed=[]
        s.spawnDelay=max(B['spawnMinMs'],B['spawnStartMs']-(min(stage,B['spawnStageCap'])-1)*B['spawnStepMs']);s.timerAt=s.spawnDelay
        s.heroCd=800;s.heroBusyUntil=-1;s.coinLog=[];s.killLog=[];s.leakLog=[];s.buildLog=[]
        s.player={'state':'idle','until':0};s.answer_ms=answer_ms;s.p_ok=p_ok;s.think_ms=think_ms;s.max_towers=max_towers;s.upgrades=upgrades;s.types=list(types);s.first_tap=first_tap_ms;s.plan=slots_plan or [0,1,3,2,4,5]
        s.qopen=False;s.picking=False;s.hitStop=0;s.rangeMs={}
        G=B.get('grace');s.grace=G;s.started=not G   # b14: monsters wait for the first tower (or grace.maxMs)
        if s.started:s.spawn()
        else:s.timerAt=1e18
    def waveSize(s,w):return min(B['waveCountCap'],B['waveBaseCount']+(s.stage-1)+(w-1))
    @property
    def busy(s):return s.qopen or s.picking
    def posAt(s,d):
        d=max(0,min(d,s.pathLen))
        for i,g in enumerate(s.segs):
            if d<=g:
                f=d/g;a,b=s.P[i],s.P[i+1];return (a[0]+(b[0]-a[0])*f,a[1]+(b[1]-a[1])*f)
            d-=g
        return tuple(s.P[-1])
    def spawn(s):
        if s.done or s.busy or s.breaking:return
        alive=sum(1 for m in s.mons if m['alive'])
        if s.spawned>=s.goal or s.waveSpawned>=s.waveSize(s.wave) or alive>=B['maxAlive']:return
        last=s.stage==5 and s.spawned==s.goal-1
        st=mstat(s.stage,s.wave,last);s.spawned+=1;s.waveSpawned+=1
        m={'id':s.spawned,'d':0.0,'hp':st['hp'],'hpMax':st['hp'],'speed':st['speed']*s.speedMul,'slowT':0,'slowMul':1,'alive':True,'boss':last,'wave':s.wave,'x':s.P[0][0],'y':s.P[0][1],'t0':s.t,'hits':0}
        s.mons.append(m)
    def after(s,ms,fn):s.delayed.append((s.t+ms,fn))
    def coin(s,n):s.coins+=n;s.coinLog.append((round(s.t),n,s.coins))
    def hit(s,m,dmg,knock=14,slowMs=0,slowMul=1):
        if not m['alive'] or s.done:return
        m['hp']-=dmg;m['hits']+=1;m['d']=max(0,m['d']-knock)
        if slowMs:m['slowT']=max(m['slowT'],slowMs);m['slowMul']=slowMul
        if m['hp']<=0:
            m['alive']=False;s.killed+=1;pay=B['coins']['boss'] if m['boss'] else B['coins']['kill']+(s.stage-1)*B['coins'].get('killStageBonus',0);s.coin(pay);s.killLog.append((round(s.t),m['id'],m['wave']));s.checkEnd()
    def nearest(s,x,y,r=None):
        best=None;bd=r if r else 1e9
        for m in s.mons:
            if not m['alive']:continue
            d=math.dist((x,y),(m['x'],m['y']))
            if d<bd:bd=d;best=m
        return best
    def target(s,x,y,r):
        if s.targeting=='nearest':return s.nearest(x,y,r)
        c=[m for m in s.mons if m['alive'] and math.dist((x,y),(m['x'],m['y']))<=r]
        if not c:return None
        return max(c,key=lambda m:(m['d'],-m['hp']))   # lead monster (closest to the castle), focus fire
    def checkEnd(s):
        if s.done or s.hearts<=0:return
        waveDone=s.waveSpawned>=s.waveSize(s.wave) and not any(m['alive'] and m['wave']==s.wave for m in s.mons)
        if waveDone and not s.breaking:
            if s.wave>=s.nw and s.killed+s.passed>=s.goal:
                s.after(600,s.win);return
            if s.wave<s.nw:s.startBreak()
        elif s.killed+s.passed>=s.goal:s.after(600,s.win)
    def win(s):
        if not s.done:s.done=True;s.events.append(('win',round(s.t)))
    def startBreak(s):
        s.breaking=True
        def nxt():
            if s.done:return
            s.wave+=1;s.waveSpawned=0;s.breaking=False;s.spawn()
        s.after(B['breakMs'],nxt)
    def reach(s,m):
        m['alive']=False;s.passed+=1;s.hearts=max(0,s.hearts-(B['bossLeak'] if m['boss'] else B['leak']));s.leakLog.append((round(s.t),m['id'],m['wave'],round(m['hp'],1)))
        if s.hearts<=0:s.done=True;s.defeated=True;s.events.append(('defeat',round(s.t)))
        else:s.checkEnd()
    def tower_stat(s,tw):return B['towers'][tw['type']]['lv'][tw['lv']-1]
    def fire(s,k,m):
        tw=s.towers[k];st=s.tower_stat(tw);ty=tw['type']
        def land():
            if ty=='flower':s.hit(m,st['dmg'],knock=6,slowMs=st['slowMs'],slowMul=st['slowMul'])
            elif ty=='star':s.hit(m,st['dmg'],knock=18)
            else:
                cx,cy=m['x'],m['y']
                for o in [o for o in s.mons if o['alive'] and math.dist((cx,cy),(o['x'],o['y']))<=st['splash']]:s.hit(o,st['dmg'],knock=8)
        s.after(220,land)
    def hero_attack(s,m,power):
        J=HERO[s.hero];dmg=J['dmg']+(2 if power else 0)
        if power:s.after(220,lambda:s.hit(m,dmg,knock=30));return
        s.heroBusyUntil=s.t+9e9
        if J['kind']=='melee':
            def h():s.hit(m,dmg,knock=26)
            s.after(140,h);s.after(140+90+260,lambda:setattr(s,'heroBusyUntil',-1))
        elif J['kind']=='arrow':
            def h():s.hit(m,dmg,knock=16);s.heroBusyUntil=-1
            s.after(180,h)
        else:
            tg=[m]
            for o in s.mons:
                if len(tg)>=J['chain']:break
                if o['alive'] and o not in tg and math.dist((m['x'],m['y']),(o['x'],o['y']))<=J['chainR']:tg.append(o)
            for i,o in enumerate(tg):s.after(i*70,lambda o=o:s.hit(o,dmg,knock=12))
            s.after(250,lambda:setattr(s,'heroBusyUntil',-1))
    # ---- player bot: build order flower->star->bubble..., then upgrades ----
    def start_clock(s,delay):
        if s.started:return
        s.started=True
        def go():
            s.timerAt=s.t+s.spawnDelay;s.spawn()
        s.after(delay,go)
    def player_step(s):
        P=s.player
        if s.done:return
        if P['state']=='idle' and s.t>=P['until'] and not s.busy and s.t>=s.first_tap:
            free=[i for i in s.plan if i not in s.towers]
            if free and len(s.towers)<s.max_towers and s.coins>=B['coins']['build']:
                P.update(state='pick',slot=free[0],kind='build',type=s.types[len(s.towers)%len(s.types)],until=s.t+s.think_ms);return
            ups=[k for k,tw in s.towers.items() if tw['lv']<2]
            if s.upgrades and ups and s.coins>=B['coins']['upgrade'] and (len(s.towers)>=s.max_towers or not free):
                P.update(state='pick',slot=ups[0],kind='up',type=s.towers[ups[0]]['type'],until=s.t+s.think_ms);return
        if P['state']=='pick' and s.t>=P['until']:
            s.picking=P['kind']=='build';s.qopen=P['kind']=='up';P.update(state='picked',until=s.t)
        if P['state']=='picked' and s.t>=P['until']:
            s.picking=False;s.qopen=True;ans=s.answer_ms
            while s.rng.random()>s.p_ok:ans+=s.answer_ms*0.8
            P.update(state='answering',until=s.t+ans)
        if P['state']=='answering' and s.t>=P['until']:
            s.coin(B['coins']['correct']);P.update(state='closing',until=s.t+450)
        if P['state']=='closing' and s.t>=P['until']:
            s.qopen=False
            if P['kind']=='build' and P['slot'] not in s.towers:
                s.coins-=B['coins']['build'];s.towers[P['slot']]={'type':P['type'],'lv':1,'cd':300};s.buildLog.append((round(s.t),P['slot'],P['type'],s.coins))
                if s.grace:s.start_clock(s.grace['afterBuildMs'])
            elif P['kind']=='up' and P['slot'] in s.towers and s.towers[P['slot']]['lv']<2:
                s.coins-=B['coins']['upgrade'];tw=s.towers[P['slot']];tw['lv']=2;tw['cd']=0;s.buildLog.append((round(s.t),P['slot'],'up',s.coins))
            if s.hero_on:
                m=s.nearest(*B['heroPos']);
                if m:s.hero_attack(m,True)
            P.update(state='idle',until=s.t+400)
    def step(s):
        s.t+=DT
        for at,fn in list(s.delayed):
            if at<=s.t:s.delayed.remove((at,fn));fn()
        if s.done:return
        if not s.started and s.grace and s.t>=s.grace['maxMs']:s.start_clock(0)
        s.player_step()
        if s.t>=s.timerAt:s.timerAt+=s.spawnDelay;s.spawn()
        f=B['quizSlow'] if s.busy else 1;sdt=DT*f
        for m in s.mons:
            if not m['alive']:continue
            sp=m['speed']
            if m['slowT']>0:m['slowT']-=sdt;sp*=m['slowMul']
            m['d']+=sp*sdt/1000
            if m['d']>=s.pathLen:s.reach(m);continue
            m['x'],m['y']=s.posAt(m['d'])
            for k,tw in s.towers.items():
                if math.dist(s.slots[k],(m['x'],m['y']))<=s.tower_stat(tw)['range']:s.rangeMs[(m['id'],k)]=s.rangeMs.get((m['id'],k),0)+DT
        if s.done:return
        for k,tw in s.towers.items():
            tw['cd']-=sdt
            if tw['cd']>0:continue
            st=s.tower_stat(tw);m=s.target(*s.slots[k],st['range'])
            if m:s.fire(k,m);tw['cd']=st['rate']
            else:tw['cd']=0
        if s.hero_on and s.t>s.heroBusyUntil>=0 or (s.hero_on and s.heroBusyUntil<0):
            J=HERO[s.hero];s.heroCd-=sdt
            if s.heroCd<=0:
                m=s.nearest(B['heroPos'][0],B['heroPos'][1]-60,J['rng'])
                if m:s.hero_attack(m,False);s.heroCd=J['rate']
                else:s.heroCd=0
    def run(s,max_ms=240000):
        while not s.done and s.t<max_ms:s.step()
        return s
def run_one(stage,**kw):
    s=Sim(stage,**kw).run()
    w1=[m for m in s.mons if m['wave']==1]
    second=[b for b in s.buildLog if b[2]!='up'][1:2]
    tower2_t=second[0][0] if second else None
    # first time coins>=build after first build
    first_build=s.buildLog[0][0] if s.buildLog else None
    t20=None
    if first_build is not None:
        for t,n,tot in s.coinLog:
            if t>first_build and tot>=B['coins']['build']:t20=t;break
    return {'win':bool(s.events and s.events[-1][0]=='win'),'defeat':s.defeated,'hearts':s.hearts,'killed':s.killed,'passed':s.passed,'goal':s.goal,
            'w1_killed':sum(1 for m in w1 if not m['alive'] and m['hp']<=0),'w1_n':len(w1),'w1_leaks':sum(1 for l in s.leakLog if l[2]==1),'t_first_build':first_build,'t_coins20':t20,'t_second_build':tower2_t,
            'builds':s.buildLog,'coins_end':s.coins,'timeMs':round(s.t)}
def main():
    global B
    B=load_balance()
    print('BALANCE',B['version'],'targeting',B.get('targeting','nearest'))
    out={'version':B['version'],'runs':{}}
    # 1) wave-1 isolation: one tower at slot 0 / any slot, no upgrades, no hero
    for sl in range(6):
        r=[run_one(1,hero_on=False,max_towers=1,slots_plan=[sl]+[i for i in range(6) if i!=sl],types=('flower',),seed=sd) for sd in range(10)]
        out['runs'][f'stage1_one_tower_slot{sl}']={'wave1_all_killed_pct':100*sum(1 for x in r if x['w1_killed']==x['w1_n'])/len(r),'avg_w1_killed':statistics.mean(x['w1_killed'] for x in r),'win_pct':100*sum(x['win'] for x in r)/len(r),'avg_hearts':statistics.mean(x['hearts'] for x in r)}
    for hero in HERO:
        for st in range(1,6):
            for pok in (0.8,0.5):
                r=[run_one(st,hero=hero,p_ok=pok,seed=sd) for sd in range(30)]
                out['runs'][f's{st}_{hero}_p{int(pok*100)}']={'win_pct':100*sum(x['win'] for x in r)/len(r),'avg_hearts':round(statistics.mean(x['hearts'] for x in r),2),'min_hearts':min(x['hearts'] for x in r),
                  't_second_build_s':round(statistics.mean(x['t_second_build'] for x in r if x['t_second_build'])/1000,1) if any(x['t_second_build'] for x in r) else None,
                  'w1_all_killed_pct':100*sum(1 for x in r if x['w1_killed']==x['w1_n'])/len(r)}
    path=None
    if '--json' in sys.argv:path=sys.argv[sys.argv.index('--json')+1]
    print(json.dumps(out,ensure_ascii=False,indent=1))
    if path:pathlib.Path(path).write_text(json.dumps(out,ensure_ascii=False,indent=1))
if __name__=='__main__':main()
