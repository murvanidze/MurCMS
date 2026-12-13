'use strict';
/* State-machine smoke test; a minimal DOM fixture, not a browser/CSS test.
 * Usage: node tests/cms-ui-menu-state.js /path/to/patched/root */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const script = fs.readFileSync(path.join(process.argv[2], 'murcms/templates/default/assets/menu.js'), 'utf8');
let checks = 0;
function check(condition, message) { assert.ok(condition, message); checks++; }
function fixture({mobile = true, direct = false, empty = false, broken = false} = {}) {
  let doc;
  class Element {
    constructor(tag, classes = [], id = '') {
      this.tag = tag; this.id = id; this.children = []; this.parentElement = null; this.attributes = {}; this.listeners = {};
      const set = new Set(classes);
      this.classList = {contains: c=>set.has(c), add:c=>set.add(c), remove:c=>set.delete(c), toggle:(c,v)=>{v??=!set.has(c);v?set.add(c):set.delete(c);return v;}};
      this.dataset = {}; this.hover = false;
    }
    add(e) { this.children.push(e);e.parentElement=this;return e; }
    setAttribute(k,v){this.attributes[k]=v;}
    getAttribute(k){return this.attributes[k]??null;}
    addEventListener(type,f){(this.listeners[type]??=[]).push(f);}
    emit(type,e){for(const f of this.listeners[type]??[])f(e);}
    matches(s){ if(s===':hover')return this.hover; const m=s.match(/^([\w-]+)?([.#][\w-]+)?$/);assert.ok(m,s);return (!m[1]||this.tag===m[1])&&(!m[2]||(m[2][0]==='.'?this.classList.contains(m[2].slice(1)):this.id===m[2].slice(1))); }
    contains(e){return !!e&&(this===e||this.children.some(c=>c.contains(e)));}
    closest(s){return this.matches(s)?this:this.parentElement?.closest(s)??null;}
    all(){return this.children.flatMap(c=>[c,...c.all()]);}
    querySelectorAll(s){
      if(s.startsWith(':scope > ')){const [first,...rest]=s.slice(9).split(/\s+>\s+/);return this.children.filter(c=>c.matches(first)).flatMap(c=>rest.length?c.querySelectorAll(':scope > '+rest.join(' > ')):[c]);}
      const parts=s.split(' ');return this.all().filter(e=>{if(!e.matches(parts.at(-1)))return false;let parent=e.parentElement;for(const part of parts.slice(0,-1).reverse()){while(parent&&parent!==this&&!parent.matches(part))parent=parent.parentElement;if(!parent||parent===this)return false;parent=parent.parentElement;}return true;});
    }
    querySelector(s){return this.querySelectorAll(s)[0]??null;}
    getClientRects(){return this.visible===false?[]:[{}];}
    getBoundingClientRect(){return {right:100};}
    focus(){const old=doc.activeElement;doc.activeElement=this;if(old===this)return;const e={target:this,relatedTarget:old};for(let p=old;p;p=p.parentElement)p.emit('focusout',{target:old,relatedTarget:this});for(let p=this;p;p=p.parentElement)p.emit('focusin',e);doc.emit('focusin',e);}
  }
  const body = new Element('body'), header=body.add(new Element('header',['site-header'])), outside=body.add(new Element('a'));
  const button=empty?null:header.add(new Element('button',['site-menu-toggle']));
  if(button){button.dataset={labelOpen:'Открыть меню',labelClose:'Закрыть меню'};button.setAttribute('aria-expanded','false');}
  const nav=header.add(new Element('nav',[],'site-nav')), root=nav.add(new Element('ul',['site-menu']));
  function submenu(container){const item=container.add(new Element('li',['has-children']));const row=item.add(new Element('div',['site-menu-row']));const link=row.add(new Element('a'));const toggle=row.add(new Element('button',['submenu-toggle']));toggle.setAttribute('aria-expanded','false');const list=item.add(new Element('ul'));return {item,link,toggle,list};}
  const a=submenu(root),b=submenu(a.list),deep=b.list.add(new Element('li')).add(new Element('a'));
  const lang=header.add(new Element(direct?'a':'button',['language-toggle']));lang.setAttribute('aria-expanded','false');
  const list=direct||broken?null:header.add(new Element('div',['language-menu-list']));const langLink=list?.add(new Element('a'));
  doc={activeElement:outside,documentElement:{clientWidth:1280},listeners:{},querySelector:s=>body.querySelector(s),addEventListener(type,f){(this.listeners[type]??=[]).push(f);},emit(type,e){for(const f of this.listeners[type]??[])f(e);}};
  const media={matches:mobile,addEventListener(type,f){this.change=f;}};
  const sandbox={document:doc,window:{matchMedia:()=>media},getComputedStyle:el=>({position:el.static?'static':'absolute'})};
  vm.runInNewContext(script,sandbox);
  const click=e=>{e.focus();e.emit('click',{target:e});};
  const key=k=>{const e={key:k,defaultPrevented:false,preventDefault(){this.defaultPrevented=true;}};doc.emit('keydown',e);return e.defaultPrevented;};
  return {header,button,nav,a,b,deep,lang,list,langLink,outside,doc,click,key,media};
}
{
  const f=fixture();check(f.header.classList.contains('is-menu-ready'),'JS initialized');
  f.click(f.lang);check(f.lang.getAttribute('aria-expanded')==='true','language opens');f.langLink.focus();check(f.key('Escape'),'language Escape handled');check(f.doc.activeElement===f.lang&&f.lang.getAttribute('aria-expanded')==='false','language focus restored');
  f.click(f.button);check(f.button.getAttribute('aria-label')==='Закрыть меню','localized open state');f.click(f.a.toggle);f.click(f.b.toggle);f.deep.focus();
  check(f.key('Escape')&&f.doc.activeElement===f.b.toggle&&f.b.toggle.getAttribute('aria-expanded')==='false','deep Escape');
  check(f.key('Escape')&&f.doc.activeElement===f.a.toggle&&f.a.toggle.getAttribute('aria-expanded')==='false','parent Escape');
  check(f.key('Escape')&&f.doc.activeElement===f.button&&f.button.getAttribute('aria-label')==='Открыть меню','mobile Escape');
  f.outside.focus();check(!f.key('Escape')&&f.doc.activeElement===f.outside,'outside Escape ignored');
  f.click(f.button);f.click(f.a.toggle);f.click(f.b.toggle);f.click(f.a.toggle);check(f.b.toggle.getAttribute('aria-expanded')==='false','descendant state reset');
  f.outside.focus();check(f.button.getAttribute('aria-expanded')==='false','focus departure closes');
  f.click(f.button);f.click(f.lang);check(f.button.getAttribute('aria-expanded')==='false'&&f.lang.getAttribute('aria-expanded')==='true','mutual exclusion');
}
{
  const f=fixture({mobile:false});f.deep.focus();check(f.key('Escape')&&f.doc.activeElement===f.b.link&&f.b.item.classList.contains('is-submenu-dismissed'),'desktop nested Escape');
  f.b.list.visible=false;check(f.key('Escape')&&f.doc.activeElement===f.a.link&&f.a.item.classList.contains('is-submenu-dismissed'),'desktop outer Escape');
  f.a.list.visible=true;check(f.key('ArrowDown')&&!f.a.item.classList.contains('is-submenu-dismissed'),'desktop reopen');
  f.outside.focus();check(!f.key('Escape'),'desktop outside Escape');
}
{
  const f=fixture({mobile:false});f.b.list.static=true;f.deep.focus();check(f.key('Escape')&&f.doc.activeElement===f.a.link,'mega static column closes owner');
}
{
  const f=fixture({direct:true});check(f.header.classList.contains('is-menu-ready'),'direct language independent');f.click(f.button);check(f.button.getAttribute('aria-expanded')==='true','menu still works');
  const e=fixture({empty:true});check(e.header.classList.contains('is-menu-ready'),'empty main independent');e.click(e.lang);check(e.lang.getAttribute('aria-expanded')==='true','language without main');
  const b=fixture({broken:true});check(!b.header.classList.contains('is-menu-ready'),'incomplete markup does not hide links');
}
console.log(`PASS: ${checks} menu state assertions (synthetic DOM; no CSS/layout)`);
