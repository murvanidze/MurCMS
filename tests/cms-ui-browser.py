#!/usr/bin/env python3
"""CMS-02/03/04/06/07: run on a disposable copy with PHP CLI and Playwright Chromium.
Usage: python tests/cms-ui-browser.py /path/to/patched/root [--chromium /usr/bin/chromium]
Install Playwright and its Chromium browser (or specify a local Chromium).
"""
import re, shutil, socket, subprocess, sys, tempfile, time
from pathlib import Path
from playwright.sync_api import sync_playwright

class Suite:
    def __init__(self, root, base, browser):
        self.root, self.base, self.browser = root, base, browser
        self.cfg=root/'data/config'; self.theme=(self.cfg/'theme.php').read_text(); self.lang=(self.cfg/'languages.php').read_text(); self.count=0
    def settings(self, theme='light', js=True, direct=False, langs=('ru','ro'), footer=True):
        (self.cfg/'theme.php').write_text(self.theme.replace("'color_scheme' => 'light'",f"'color_scheme' => '{theme}'").replace("'load_menu_js' => true",f"'load_menu_js' => {'true' if js else 'false'}").replace("'language_switch_direct' => false",f"'language_switch_direct' => {'true' if direct else 'false'}").replace("'footer_menu_enabled' => false",f"'footer_menu_enabled' => {'true' if footer else 'false'}").replace("'ru' => ['footer-main']","'ru' => ['footer-main', 'menu:footer']").replace("'ro' => ['footer-main']","'ro' => ['footer-main', 'menu:footer']"))
        (self.cfg/'languages.php').write_text(self.lang.replace("'enabled' => ['ru', 'ro']", "'enabled' => [" + ', '.join(repr(x) for x in langs) + "]"))
    def page(self, width=320, mode='on', path='/ru/o-proekte'):
        ctx=self.browser.new_context(viewport={'width':width,'height':800},java_script_enabled=mode!='off')
        if mode=='blocked': ctx.route('**/menu.js*',lambda route:route.abort())
        p=ctx.new_page(); errors=[];p.on('pageerror',lambda err:errors.append(str(err)))
        response=p.goto(self.base+path,wait_until='networkidle'); assert response.status==200,(path,response.status)
        self.count+=1; return ctx,p,errors
    @staticmethod
    def all_visible(p,selector):
        links=p.locator(selector); assert links.count()>0,selector
        for el in links.all(): assert el.is_visible(),(selector,el.inner_text())
    @staticmethod
    def focused(p,locator): assert locator.evaluate('(el)=>el===document.activeElement'),locator
    @staticmethod
    def no_overflow(p):
        geom=p.locator('.site-header').evaluate('(el)=>[el.scrollWidth,el.clientWidth]'); assert geom[0]<=geom[1]+1,geom
    def run(self):
        # Three-level main menu and nested footer; ensure unique IDs and no lost links.
        ru=self.root/'data/menus/ru/main.mur.md'; ru.write_text(ru.read_text().replace('page:history | История | Вложенная страница | | |','[\npage:history | История | Вложенная страница | | |\npage:contacts | Глубокая ссылка | | | |\n]'))
        footer=self.root/'data/menus/ru/footer.mur.md'; footer.write_text('id: footer\nstatus: published\n---\n[\npage:about | Подвал\npage:history | Подвал вложенный\n]\n')
        for theme in ['light','dark','auto','memorial-elegant','memorial-gold']:
            for width in [320,1280]:
                for mode in ['off','blocked','disabled','on']:
                    self.settings(theme,js=mode!='disabled')
                    ctx,p,errors=self.page(width,mode)
                    try:
                        ready=p.locator('.site-header').evaluate("e=>e.classList.contains('is-menu-ready')")
                        assert ready==(mode=='on'),(theme,width,mode,ready)
                        assert p.locator('.site-header .header-actions').count()==0
                        self.all_visible(p,'.footer-menu a'); assert not p.locator('.footer-menu .submenu-toggle').is_visible()
                        ids=p.locator('[id]').evaluate_all('els=>els.map(e=>e.id)'); assert len(ids)==len(set(ids)),ids
                        if mode!='on':
                            self.all_visible(p,'#site-nav a');self.all_visible(p,'.language-menu-list a')
                            assert not p.locator('.site-menu-toggle').is_visible(); assert not p.locator('button.language-toggle').is_visible()
                            assert not p.locator('#site-nav .submenu-toggle').first.is_visible()
                            # Tab reaches all links (not just DOM visibility).
                            want=set(p.locator('.site-header a').evaluate_all('els=>els.map(e=>e.href+"|"+e.textContent.trim())'))
                            seen=set()
                            for _ in range(35):
                                p.keyboard.press('Tab'); v=p.evaluate("()=>{const e=document.activeElement;return e?.closest('.site-header')&&e.tagName==='A'?e.href+'|'+e.textContent.trim():null}")
                                if v:seen.add(v)
                                if want<=seen:break
                            assert want<=seen,(theme,width,mode,want-seen)
                        else:
                            lang=p.locator('button.language-toggle'); lang.click(); assert lang.get_attribute('aria-expanded')=='true'
                            target=p.locator('.language-menu-list a').last; target.focus();p.keyboard.press('Escape');self.focused(p,lang);assert not target.is_visible()
                            if width==320:
                                button=p.locator('.site-menu-toggle');button.click(); assert button.get_attribute('aria-label')=='Закрыть меню'
                                a=p.locator('#site-nav .submenu-toggle').first; a.click(); b=p.locator('#site-nav .submenu-toggle').nth(1);b.click()
                                deep=p.get_by_role('link',name='Глубокая ссылка');deep.focus();p.keyboard.press('Escape');self.focused(p,b);assert b.get_attribute('aria-expanded')=='false';assert not deep.is_visible()
                                p.keyboard.press('Escape');self.focused(p,a);assert a.get_attribute('aria-expanded')=='false'
                                p.keyboard.press('Escape');self.focused(p,button);assert not p.locator('#site-nav').is_visible();assert button.get_attribute('aria-label')=='Открыть меню'
                            else:
                                owner=p.locator('#site-nav .has-children').first; parent=owner.locator(':scope > .site-menu-row > a'); parent.focus()
                                child=owner.locator(':scope > ul > li > .site-menu-row > a').first; child.focus(); p.keyboard.press('Escape');
                                # Nested desktop dropdown, if open, closes first; outer closes next.
                                if owner.locator(':scope > ul').is_visible():p.keyboard.press('Escape')
                                self.focused(p,parent);assert not owner.locator(':scope > ul').is_visible();p.keyboard.press('ArrowDown'); assert owner.locator(':scope > ul').is_visible()
                            p.locator('.skip-link').focus();p.keyboard.press('Escape');self.focused(p,p.locator('.skip-link'))
                        self.no_overflow(p); assert not errors,errors
                    finally:ctx.close()
        # New snippet position is independent from brand link; localized, responsive, available with/without JS.
        for lang,number in [('ru','14889'),('ro','14888')]:
            path=self.root/f'data/snippets/{lang}/system-header-actions.mur.md';path.write_text(f'id: system-header-actions\nstatus: published\ntype: html\n---\n<a href="tel:{number}">{number}</a>')
        for theme in ['light','dark','auto','memorial-elegant','memorial-gold']:
            for width in [320,1280]:
                for mode in ['on','off']:
                    self.settings(theme,direct=True)
                    ctx,p,errors=self.page(width,mode)
                    try:
                        action=p.locator('header.site-header .header-actions a');assert action.is_visible() and action.get_attribute('href')=='tel:14889';assert action.locator('xpath=ancestor::a').count()==0
                        direct=p.locator('a.language-direct');assert direct.is_visible() and direct.get_attribute('href')=='/ro/despre-proiect';assert 'Română' in direct.get_attribute('aria-label')
                        self.no_overflow(p);direct.click();p.wait_for_url('**/ro/despre-proiect');assert p.locator('.header-actions a').get_attribute('href')=='tel:14888';assert p.locator('a.language-direct').get_attribute('href')=='/ru/o-proekte';assert p.locator('.breadcrumbs a').first.inner_text()=='Acasă';assert not errors,errors
                    finally:ctx.close()
        # Three languages retain dropdown even with direct enabled. One language retains the legacy list.
        self.settings(direct=True,langs=('ru','ro','en'))
        ctx,p,errors=self.page();assert p.locator('button.language-toggle').count()==1;assert p.locator('.language-menu-list a').count()==3;ctx.close()
        self.settings(direct=True,langs=('ru',));ctx,p,errors=self.page();assert p.locator('.language-menu-list a').count()==1;ctx.close()
        self.settings(direct=True);ctx,p,errors=self.page(path='/ru/category/company');assert p.locator('.language-direct').get_attribute('href')=='/ro/';ctx.close()
        # The mobile toggle can lose focus as CSS hides it before the JS resize event.
        ru.write_text(ru.read_text().replace('Информация о проекте | | |', 'Информация о проекте | menu-mega | |'))
        self.settings(); ctx,p,errors=self.page(width=760)
        toggle=p.locator('.site-menu-toggle'); toggle.focus()
        p.set_viewport_size({'width':761,'height':800})
        p.wait_for_function("document.querySelector('#site-nav').contains(document.activeElement)")
        mega=p.locator('#site-nav .menu-mega')
        mega.locator(':scope > .site-menu-row > a').focus()
        panel=mega.locator(':scope > ul').bounding_box()
        assert panel and panel['x'] >= -1 and panel['x'] + panel['width'] <= 762, panel
        p.keyboard.press('Escape')
        p.set_viewport_size({'width':760,'height':800})
        p.wait_for_function("document.querySelector('.site-header').classList.contains('is-menu-open')")
        p.keyboard.press('Escape'); self.focused(p,mega.locator(':scope > .site-menu-row > .submenu-toggle'))
        p.keyboard.press('Escape'); self.focused(p,toggle); assert not errors,errors; ctx.close()
        # Missing menu still allows language dropdown.
        self.settings();ru.unlink();ctx,p,errors=self.page();assert p.locator('.site-menu-toggle').count()==0;p.locator('button.language-toggle').click();assert p.locator('.language-menu-list').is_visible();assert not errors,errors;ctx.close()
        print(f'PASS: {self.count} Chromium scenarios (5 themes; 320/1280 px; JS on/off/blocked/config off; focus, snippets, languages)')

def main():
    with tempfile.TemporaryDirectory(prefix='murui-') as tmp:
        root=Path(tmp)/'root'; shutil.copytree(sys.argv[1],root)
        for p in (root/'data/config').glob('*.dist.php'):shutil.copyfile(p,p.with_name(p.name.replace('.dist.php','.php')))
        with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
        with open(Path(tmp)/'server.log','w+') as log:
            proc=subprocess.Popen(['php','-S',f'127.0.0.1:{port}','index.php'],cwd=root,stdout=log,stderr=log)
            try:
                for _ in range(50):
                    try:
                        with socket.create_connection(('127.0.0.1',port),timeout=.2):break
                    except OSError:time.sleep(.1)
                with sync_playwright() as pw:
                    path=sys.argv[sys.argv.index('--chromium')+1] if '--chromium' in sys.argv else None
                    browser=pw.chromium.launch(executable_path=path,args=['--no-sandbox']);Suite(root,f'http://127.0.0.1:{port}',browser).run();browser.close()
            finally:
                proc.terminate();proc.wait(timeout=10);log.seek(0);errors=[l for l in log if re.search(r'PHP (?:Fatal error|Warning|Notice|Parse error)',l)];assert not errors,errors
if __name__=='__main__':main()
