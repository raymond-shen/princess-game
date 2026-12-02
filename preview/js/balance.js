// Batch 13/14: all tunable economy/wave/combat values live here; no saved-currency migration.
// b14: per-stage/per-wave monster HP+speed tables, lead-monster targeting, opening grace until the first tower, kill gold 7.
const BALANCE={version:'b14',coins:{start:20,build:20,upgrade:30,kill:7,killStageBonus:1,boss:30,correct:3},grace:{maxMs:20000,afterBuildMs:1200},targeting:'lead',hearts:10,waves:3,waveBaseCount:4,waveCountCap:6,spawnStartMs:3200,spawnStepMs:200,spawnMinMs:2200,spawnStageCap:4,maxAlive:5,breakMs:6000,quizSlow:.25,leak:1,bossLeak:3,assist:{afterDefeats:2,coins:20,speedMul:.85},monster:{hp:[[3,4,5],[4,6,8],[5,8,11],[6,10,14],[7,12,17]],speed:[[36,38,41],[38,42,45],[40,44,48],[42,47,51],[44,50,54]],bossHP:40,bossSpeed:36},path:[[0,250],[200,250],[260,420],[480,440],[540,250],[760,250],[800,470],[900,520]],slots:[[180,370],[380,330],[420,560],[640,360],[700,560],[900,360]],heroPos:[800,665],towers:{
 flower:{e:'🌸',name:'花花塔',desc:'變慢',color:0xff9ec4,lv:[{dmg:1,rate:1300,range:230,slowMul:0.45,slowMs:1500},{dmg:2,rate:1050,range:270,slowMul:0.3,slowMs:2200}]},
 star:{e:'⭐',name:'星星塔',desc:'超痛',color:0xffd54f,lv:[{dmg:2,rate:1500,range:260},{dmg:4,rate:1200,range:310}]},
 bubble:{e:'🫧',name:'泡泡塔',desc:'一群',color:0x80deea,lv:[{dmg:1,rate:1300,range:230,splash:95},{dmg:2,rate:1100,range:270,splash:130}]}},heroes:{
 warrior:{icon:'⚔️',range:200,dmg:2,rate:1300,kind:'melee'},
 archer:{icon:'🏹',range:480,dmg:1,rate:850,kind:'arrow'},
 magician:{icon:'⭐',range:340,dmg:1,rate:1500,kind:'chain',chain:3,chainR:170}}};
BALANCE.killGold=function(stage,boss){return boss?this.coins.boss:this.coins.kill+(Math.max(1,stage)-1)*(this.coins.killStageBonus||0);};
BALANCE.monsterStats=function(stage,wave,boss){const M=this.monster;if(boss)return{hp:M.bossHP,speed:M.bossSpeed};const si=Math.max(0,Math.min(M.hp.length,stage)-1),wi=Math.max(0,Math.min(M.hp[si].length,wave)-1);return{hp:M.hp[si][wi],speed:M.speed[si][wi]};};
if(typeof module!=='undefined')module.exports=BALANCE;
