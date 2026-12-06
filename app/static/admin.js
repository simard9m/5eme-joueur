'use strict';
const $=id=>document.getElementById(id);
let catalog={profiles:[],decks:[]}, editingProfile=null, editingDeck=null, busy=false;
const el=(tag,text)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=text;return e;};
// Notifications indépendantes : le résultat remplace le message de progression.
const toasts = new Map();
let analyzingDeckId = null;
function notify(text, type='success', key='general') {
    const previous = toasts.get(key);
    if (previous) previous.close();
    const toast = el('div');
    toast.className = `toast ${type}`;
    toast.setAttribute('role', type === 'failure' ? 'alert' : 'status');
    const content = el('div');
    const titles = {success:'Terminé', warning:'Analyse partielle', failure:'Erreur', progress:'Traitement en cours'};
    const title = el('div', titles[type]);
    title.className = 'toast-title';
    const message = el('p', text);
    message.className = 'toast-message';
    content.append(title, message);
    const close = el('button', '×');
    close.type = 'button';
    close.className = 'toast-close';
    close.setAttribute('aria-label', 'Fermer la notification');
    let timer;
    const remove = () => {
        clearTimeout(timer);
        toast.remove();
        if (toasts.get(key)?.close === remove) toasts.delete(key);
    };
    close.onclick = remove;
    toast.append(content, close);
    $('admin-status').append(toast);
    toasts.set(key, {close: remove});
    // Les avertissements et erreurs restent visibles jusqu'à leur fermeture.
    if (type === 'success') timer = setTimeout(remove, 6500);
}
function status(text,error=false){notify(text,error?'failure':'success');}
async function api(url,method='GET',body){const r=await fetch(url,{method,cache:'no-store',...(body?{headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{})});const data=await r.json();if(!r.ok)throw Error(typeof data.detail==='string'?data.detail:'Données invalides.');return data;}
function option(value,text){const o=el('option',text);o.value=String(value);return o;}
function entry(title, detail, edit) {
    const row = el('div');
    row.className = 'library-entry';
    const info = el('div');
    info.className = 'library-info';
    info.append(el('strong', title), el('small', detail));
    const actions = el('div');
    actions.className = 'library-actions';
    const button = el('button', 'Modifier');
    button.type = 'button';
    button.className = 'secondary';
    button.onclick = edit;
    actions.append(button);
    row.append(info, actions);
    return row;
}
function analysisStatus(deck) {
    const state = el('small');
    state.className = 'analysis-state';
    const a = deck.analysis_status;
    if (analyzingDeckId === deck.id) {
        state.classList.add('running');
        state.textContent = 'Analyse en cours…';
    } else if (a === 'stale') {
        state.classList.add('stale');
        state.textContent = 'Analyse obsolète — à réanalyser';
    } else if (a === 'valid') {
        const partial = deck.analysis_found !== deck.analysis_expected || deck.analysis_warnings > 0;
        state.classList.add(partial ? 'partial' : 'complete');
        state.textContent = `${partial ? 'Analyse partielle' : 'Analysé'} · ${deck.analysis_found}/${deck.analysis_expected} cartes`;
        if (deck.analysis_warnings) state.textContent += ` · ${deck.analysis_warnings} avertissement(s)`;
    } else if (a === 'never') {
        state.textContent = 'Non analysé';
    } else {
        state.textContent = 'Statut indisponible';
    }
    return state;
}
async function analyzeDeck(deck) {
    if (analyzingDeckId !== null) return;
    analyzingDeckId = deck.id;
    renderDecks();
    notify(`Analyse du deck ${deck.name}…`, 'progress', 'analysis');
    try {
        const result = await api(`/api/admin/decks/${deck.id}/analyze`, 'POST');
        const missing = result.missing.map(card => card.name).join(', ');
        const warningCount = result.warnings.length;
        let message = `${deck.name} : ${result.total_found}/${result.total_expected} cartes reconnues et sauvegardées.`;
        if (missing) message += ` Cartes manquantes : ${missing}.`;
        if (warningCount) message += ` ${warningCount} avertissement(s) du parseur.`;
        // Rafraîchir le catalogue pour lire l'état réellement sauvegardé.
        try { await reload(); }
        catch (e) { notify(`Analyse sauvegardée, mais actualisation impossible : ${e.message}`, 'failure'); }
        notify(message, result.total_found !== result.total_expected || warningCount ? 'warning' : 'success', 'analysis');
    } catch (error) {
        notify(`${deck.name} : ${error.message}`, 'failure', 'analysis');
    } finally {
        analyzingDeckId = null;
        renderDecks();
    }
}
function renderDecks() {
    $('deck-library').replaceChildren(...catalog.decks.map(d => {
        const row = entry(d.name, `${catalog.profiles.find(p => p.id === d.profile_id)?.name || '?'} · ${d.commander || 'Sans commandant'}${d.archived ? ' · Archivé' : ''}`, () => editDeck(d));
        row.querySelector('.library-info').append(analysisStatus(d));
        const button = el('button', 'Analyser');
        button.type = 'button';
        button.className = 'secondary';
        button.disabled = analyzingDeckId !== null;
        button.onclick = () => analyzeDeck(d);
        row.querySelector('.library-actions').append(button);
        return row;
    }));
    if (!catalog.decks.length) $('deck-library').append(el('p', 'Aucun deck enregistré.'));
}
function render(){
 const active=catalog.profiles.filter(p=>!p.archived);$('profile-count').textContent=active.length;$('deck-count').textContent=catalog.decks.filter(d=>!d.archived&&active.some(p=>p.id===d.profile_id)).length;
 const owner=$('deck-owner').value;$('deck-owner').replaceChildren(option('','Choisir un joueur'),...catalog.profiles.map(p=>option(p.id,p.name+(p.archived?' (archivé)':''))));$('deck-owner').value=owner;
 $('profile-list').replaceChildren(...catalog.profiles.map(p=>entry(p.name,p.archived?'Archivé':`${catalog.decks.filter(d=>d.profile_id===p.id&&!d.archived).length} deck(s) actif(s)`,()=>editProfile(p))));
 renderDecks();
 if(!catalog.profiles.length)$('profile-list').append(el('p','Aucun profil enregistré.'));
 $('save-deck').disabled=!catalog.profiles.length||busy;
}
function editProfile(p){editingProfile=p?.id??null;$('profile-name').value=p?.name??'';$('profile-archived').checked=!!p?.archived;$('cancel-profile').hidden=!p;$('save-profile').textContent=p?'Enregistrer les modifications':'Ajouter le joueur';$('profile-name').focus();}
function editDeck(d){editingDeck=d?.id??null;$('deck-owner').value=d?String(d.profile_id):'';$('deck-name').value=d?.name??'';$('deck-commander').value=d?.commander??'';$('deck-list').value=d?.decklist??'';$('deck-archived').checked=!!d?.archived;$('deck-file').value='';$('cancel-deck').hidden=!d;$('save-deck').textContent=d?'Enregistrer les modifications':'Enregistrer le deck';$('deck-name').focus();}
async function reload(){catalog=await api('/api/admin/catalog');render();}
async function save(url,ident,data,reset){if(busy)return;busy=true;$('save-profile').disabled=true;$('save-deck').disabled=true;try{await api(url+(ident?`/${ident}`:''),ident?'PUT':'POST',data);reset(null);await reload();status('Enregistré dans la bibliothèque.');}catch(e){status(e.message,true);}finally{busy=false;$('save-profile').disabled=false;$('save-deck').disabled=!catalog.profiles.length;}}
$('profile-form').onsubmit=e=>{e.preventDefault();save('/api/admin/profiles',editingProfile,{name:$('profile-name').value,archived:$('profile-archived').checked},editProfile);};
$('deck-form').onsubmit=e=>{e.preventDefault();save('/api/admin/decks',editingDeck,{profile_id:Number($('deck-owner').value),name:$('deck-name').value,commander:$('deck-commander').value,decklist:$('deck-list').value,archived:$('deck-archived').checked},editDeck);};
$('cancel-profile').onclick=()=>editProfile(null);$('cancel-deck').onclick=()=>editDeck(null);
$('deck-file').onchange=async()=>{const f=$('deck-file').files[0];if(!f)return;try{if(f.size>400000)throw Error('Fichier trop volumineux.');const text=await f.text();if(text.length>100000)throw Error('Decklist trop longue.');$('deck-list').value=text;status('Fichier chargé. Vérifie le texte avant de sauvegarder.');}catch(e){status(e.message,true);}};
(async()=>{try{await reload();const g=await api('/api/game');$('active-game').textContent=`#${g.game_id}`;}catch(e){status(e.message,true);}})();
