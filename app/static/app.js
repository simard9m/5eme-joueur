'use strict';
let state = null, busy = false;
const $ = id => document.getElementById(id);
const colors = ['#92b4d5', '#c8a0c9', '#dfaa78', '#91bba3'];
function element(tag, text, cls) {
  const e = document.createElement(tag); if (text !== undefined) e.textContent = text; if (cls) e.className = cls; return e;
}
function status(text, error=false) { $('status').textContent=text; $('status').classList.toggle('error',error); }
function setBusy(value) { busy=value; document.querySelectorAll('button[data-action],#setup').forEach(b=>b.disabled=value); updateUndo(); }
function updateUndo(){ const reversed=new Set(state?.events.filter(e=>e.reverses_id!==null).map(e=>e.reverses_id)??[]); const visibleChange=state?.events.some(e=>e.kind==='life_changed'&&!reversed.has(e.id)); $('undo').disabled=busy||!state||(!visibleChange&&state.events.length<30); }
async function api(url, options) {
  const response=await fetch(url, options); const body=await response.json();
  if(!response.ok) throw new Error(typeof body.detail==='string'?body.detail:'Données invalides ou erreur du serveur.');
  return body;
}
async function mutate(url, payload) {
  if(busy)return; setBusy(true);
  try {state=await api(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});render();status('État enregistré');return true;}
  catch(err){status(err.message,true);return false;}
  finally{setBusy(false);}
}
function render(){
  $('game-id').textContent=`Partie #${state.game_id} · ${state.players.length} joueurs`;
  $('players').dataset.count=String(state.players.length);
  const panels=state.players.map(p=>{
    const panel=element('article',undefined,'player');panel.style.setProperty('--player',colors[p.seat-1]);
    panel.append(element('h2',p.name),element('p',[p.deck_name,p.commander].filter(Boolean).filter((v,i,a)=>a.indexOf(v)===i).join(' · ')||'Commandant non renseigné','commander'),element('div',p.life,'life'+(p.life<=10?' low':'')));
    const controls=element('div',undefined,'controls');
    for(const delta of [-5,-1,1,5]){const b=element('button',delta>0?`+${delta}`:String(delta));b.dataset.action='life';b.setAttribute('aria-label',`${p.name} : ${delta>0?'ajouter':'retirer'} ${Math.abs(delta)} points de vie`);b.disabled=busy;b.onclick=()=>mutate(`/api/players/${p.seat}/life`,{game_id:state.game_id,delta});controls.append(b);}
    panel.append(controls);return panel;
  });$('players').replaceChildren(...panels);
  $('events').replaceChildren(...state.events.map(e=>{const row=element('li');const t=element('time',new Date(e.created_at).toLocaleTimeString('fr-CA'));const p=e.payload;const label=e.kind==='game_started'?`Début de partie · ${p.player_count??p.players.length} joueurs · ${p.starting_life} PV par joueur`:`${e.kind==='life_corrected'?'Correction · ':''}${p.player} : ${p.before} → ${p.after} PV (${p.delta>0?'+':''}${p.delta})`;row.append(t,element('span',label));return row;}));updateUndo();
}
$('undo').onclick=()=>mutate('/api/game/undo',{game_id:state.game_id});
let draftPlayers=[], catalog={profiles:[],decks:[]}, setupLoading=false;
function option(value,text){const o=element('option',text);o.value=String(value);return o;}
function labeled(label,control){const l=element('label',label);l.append(control);return l;}
function renderFields(){
  const count=Number($('player-count').value);
  $('fields').replaceChildren(...draftPlayers.slice(0,count).map((p,i)=>{
    const r=element('fieldset',undefined,'seat-form');r.append(element('legend',`Place ${i+1}`));
    const profile=element('select');profile.append(option('','Invité / saisie manuelle'));
    for(const candidate of catalog.profiles){if(!draftPlayers.slice(0,count).some((other,j)=>j!==i&&other.profile_id===candidate.id))profile.append(option(candidate.id,candidate.name));}
    profile.value=p.profile_id??'';
    profile.onchange=()=>{p.profile_id=profile.value?Number(profile.value):null;p.deck_id=null;p.name=p.profile_id?catalog.profiles.find(x=>x.id===p.profile_id).name:`Joueur ${i+1}`;p.commander='';renderFields();};
    r.append(labeled('Joueur',profile));
    const deck=element('select');deck.append(option('','Sans deck enregistré'));
    for(const d of catalog.decks.filter(d=>d.profile_id===p.profile_id))deck.append(option(d.id,d.name+(d.commander&&d.commander!==d.name?` · ${d.commander}`:'')));
    deck.value=p.deck_id??'';deck.disabled=!p.profile_id;deck.onchange=()=>{p.deck_id=deck.value?Number(deck.value):null;p.commander=p.deck_id?catalog.decks.find(x=>x.id===p.deck_id).commander:'';renderFields();};r.append(labeled('Deck',deck));
    if(!p.profile_id){const name=element('input');name.required=true;name.maxLength=60;name.value=p.name;name.oninput=()=>p.name=name.value;r.append(labeled('Nom de l’invité',name));}
    if(!p.deck_id){const commander=element('input');commander.maxLength=120;commander.value=p.commander;commander.oninput=()=>p.commander=commander.value;r.append(labeled('Commandant (facultatif)',commander));}
    return r;
  }));
}
$('setup').onclick=async()=>{
  if(!state||busy||setupLoading)return;setupLoading=true;$('setup').disabled=true;
  try{catalog=await api('/api/catalog',{cache:'no-store'});
    draftPlayers=Array.from({length:4},(_,i)=>{const prev=state.players[i];const profile_id=catalog.profiles.some(p=>p.id===prev?.profile_id)?prev.profile_id:null;const deck_id=catalog.decks.some(d=>d.id===prev?.deck_id&&d.profile_id===profile_id)?prev.deck_id:null;return {profile_id,deck_id,name:prev?.name??`Joueur ${i+1}`,commander:prev?.commander??''};});
    $('player-count').value=String(state.players.length);$('setup-status').textContent=catalog.profiles.length?'Choisis un joueur, puis un de ses decks.':'Aucun profil enregistré : le mode invité reste disponible. Ajoute les profils dans l’administration sur l’ordinateur.';renderFields();$('dialog').showModal();
  }catch(e){status(e.message,true);}finally{setupLoading=false;$('setup').disabled=busy;}
};
$('player-count').onchange=()=>{const seen=new Set();for(const p of draftPlayers.slice(0,Number($('player-count').value))){if(p.profile_id&&seen.has(p.profile_id)){p.profile_id=null;p.deck_id=null;}if(p.profile_id)seen.add(p.profile_id);}renderFields();};
$('cancel').onclick=()=>$('dialog').close();
$('setup-form').onsubmit=async e=>{
  e.preventDefault();if(busy)return;const players=draftPlayers.slice(0,Number($('player-count').value)).map(p=>({profile_id:p.profile_id,deck_id:p.deck_id,name:p.name.trim()||null,commander:p.commander.trim()}));
  if(players.some(p=>!p.profile_id&&!p.name)){alert('Chaque invité doit avoir un nom.');return;}
  if(await mutate('/api/game',{players}))$('dialog').close();else $('setup-status').textContent=$('status').textContent;
};
(async()=>{setBusy(true);try{state=await api('/api/game');render();status('Serveur local connecté');}catch(e){status('Connexion impossible. Vérifiez le serveur puis rechargez.',true);}finally{setBusy(false);}})();
