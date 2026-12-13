#!/usr/bin/env python3
"""Server-side regression for CMS-02/03/04/06/07. PHP CLI + Python stdlib only.
Usage: python3 tests/cms-ui-http.py /path/to/patched/root [--apache]
"""
import http.client, os, re, shutil, socket, subprocess, sys, tempfile, time
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlencode

class Tree(HTMLParser):
    def __init__(self,body):
        super().__init__(); self.nodes=[]; self.stack=[];self.feed(body)
    def handle_starttag(self,tag,attrs):
        node={'tag':tag,'attrs':dict(attrs),'parents':self.stack[:],'text':''};self.nodes.append(node)
        if tag not in ('area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr','use'):self.stack.append(node)
    def handle_endtag(self,tag):
        for i in range(len(self.stack)-1,-1,-1):
            if self.stack[i]['tag']==tag:self.stack=self.stack[:i];break
    def handle_data(self,text):
        for n in self.stack:n['text']+=text
    def cls(self,name,tag=None):return [n for n in self.nodes if name in n['attrs'].get('class','').split() and (tag is None or tag==n['tag'])]
    def inside(self,name,tag):return [n for n in self.nodes if n['tag']==tag and any(name in p['attrs'].get('class','').split() for p in n['parents'])]
    def one(self,name,tag=None):
        nodes=self.cls(name,tag);assert len(nodes)==1,(name,len(nodes));return nodes[0]

class Suite:
    def __init__(self,r,port):
        self.r=r;self.cfg=r/'data/config';self.port=port;self.count=0;self.cookie='';self.theme=(self.cfg/'theme.php').read_text();self.lang=(self.cfg/'languages.php').read_text();self.plugins=(self.cfg/'plugins.php').read_text()
    def req(self,path,data=None,code=200,auth=False):
        c=http.client.HTTPConnection('127.0.0.1',self.port,timeout=8);headers={}
        if auth and self.cookie:headers['Cookie']=self.cookie
        if data is not None:headers['Content-Type']='application/x-www-form-urlencoded'
        c.request('GET' if data is None else 'POST',path,None if data is None else urlencode(data,doseq=True),headers);resp=c.getresponse();body=resp.read().decode('utf-8','replace');c.close()
        assert resp.status==code,(path,resp.status,code,body[:250]);assert not re.search(r'PHP (?:Fatal error|Warning|Notice)|(?:Fatal error|Warning|Notice):',body),path
        if auth and resp.getheader('Set-Cookie'):self.cookie=resp.getheader('Set-Cookie').split(';')[0]
        self.count+=1;return body
    def settings(self,direct=False,js=True,langs=('ru','ro'),theme='light'):
        (self.cfg/'theme.php').write_text(self.theme.replace("'language_switch_direct' => false",f"'language_switch_direct' => {'true' if direct else 'false'}").replace("'load_menu_js' => true",f"'load_menu_js' => {'true' if js else 'false'}").replace("'color_scheme' => 'light'",f"'color_scheme' => '{theme}'").replace("'ru' => ['footer-main']","'ru' => ['footer-main', 'menu:footer']").replace("'ro' => ['footer-main']","'ro' => ['footer-main', 'menu:footer']").replace("'footer_menu_enabled' => false","'footer_menu_enabled' => true"))
        (self.cfg/'languages.php').write_text(self.lang.replace("'enabled' => ['ru', 'ro']","'enabled' => ["+', '.join(repr(l) for l in langs)+"]"))
    def direct(self,path,target):
        t=Tree(self.req(path));a=t.one('language-direct','a');assert a['attrs']['href']==target,(path,a['attrs']);assert 'aria-expanded' not in a['attrs'] and not t.cls('language-toggle','button');return t
    def action(self,path,href=None):
        t=Tree(self.req(path));nodes=t.cls('header-actions')
        if href is None:assert not nodes;return
        assert len(nodes)==1 and any(n['tag']=='header' for n in nodes[0]['parents']);links=t.inside('header-actions','a');assert len(links)==1 and links[0]['attrs']['href']==href;assert not any(p['tag']=='a' for p in links[0]['parents'])
    def run(self):
        # Legacy configuration lacks the new key, default is unchanged.
        p=self.cfg/'theme.php';p.write_text(self.theme.replace("                'language_switch_direct' => false,\n",''))
        for path,labels in [('/ru/o-proekte',('Перейти к содержимому','Открыть меню','Закрыть меню','Главное меню','Главная')),('/ro/despre-proiect',('Sari la conținut','Deschide meniul','Închide meniul','Meniu principal','Acasă'))]:
            t=Tree(self.req(path));assert t.one('skip-link')['text']==labels[0];a=t.one('site-menu-toggle')['attrs'];assert (a['aria-label'],a['data-label-open'],a['data-label-close'])==(labels[1],labels[1],labels[2]);assert t.one('site-nav')['attrs']['aria-label']==labels[3];assert t.inside('breadcrumbs','a')[0]['text']==labels[4];assert len(t.inside('language-menu-list','a'))==2;assert not t.cls('header-actions')
        for language in ('en','uk','de'):
            if language=='de':
                (self.cfg/'languages.php').write_text(self.lang.replace("'available' => ['ru', 'ro', 'en', 'uk']","'available' => ['ru', 'ro', 'en', 'uk', 'de']").replace("'enabled' => ['ru', 'ro']", "'enabled' => ['ru','ro','de']"))
            else:self.settings(langs=('ru','ro',language))
            path=self.r/f'data/menus/{language}';path.mkdir(exist_ok=True);(path/'main.mur.md').write_text('id: main\nstatus: published\n---\n[\n/ru/ | Main\n/ro/ | Child\n]\n'); t=Tree(self.req('/'+language+'/'));assert t.one('site-menu-toggle')['attrs']['aria-label']==({'en':'Open menu','uk':'Відкрити меню','de':'Open menu'}[language]);assert len(t.cls('submenu-toggle'))>=1
        self.settings(js=False);body=self.req('/ru/o-proekte');assert not re.search(r'<script[^>]+src="[^"]*menu\.js',body);t=Tree(body);assert t.one('site-menu-toggle')['attrs']['aria-expanded']=='false';assert len(t.inside('language-menu-list','a'))==2
        # Nested footer identifiers do not collide with main, repeated controls retain valid targets.
        foot=self.r/'data/menus/ru/footer.mur.md';foot.write_text('id: footer\nstatus: published\n---\n[\npage:about | Footer\npage:history | Child\n]\n')
        t=Tree(self.req('/ru/o-proekte'));assert t.one('footer-menu')['attrs']['aria-label']=='Меню в подвале';ids=[n['attrs']['id'] for n in t.nodes if 'id' in n['attrs']];assert len(ids)==len(set(ids));assert all(ids.count(n['attrs']['aria-controls'])==1 for n in t.cls('submenu-toggle'))
        self.settings(direct=True);self.direct('/ru/o-proekte','/ro/despre-proiect');self.direct('/ro/despre-proiect','/ru/o-proekte');self.direct('/ru/category/company','/ro/');self.direct('/ru/','/ro/')
        trans=self.r/'data/content/ro/pages/about.mur.md';old=trans.read_text();trans.write_text(old.replace('status: published','status: draft'));self.direct('/ru/o-proekte','/ro/');trans.write_text(old)
        self.settings(direct=True,langs=('ru','ro','en'));assert len(Tree(self.req('/ru/')).inside('language-menu-list','a'))==3
        self.settings(direct=True,langs=('ru',));assert len(Tree(self.req('/ru/')).inside('language-menu-list','a'))==1
        self.settings(direct=True);s=self.r/'data/snippets';prefix='id: system-header-actions\ntype: html\nstatus: published\n---\n';global_=s/'system-header-actions.mur.md';ru=s/'ru/system-header-actions.mur.md';ro=s/'ro/system-header-actions.mur.md';global_.write_text(prefix+'<a href="https://example.com/contact">Global</a>');ru.write_text(prefix+'<a href="tel:14889">14889</a>');ro.write_text(prefix+'<a href="tel:14888">14888</a>');self.action('/ru/','tel:14889');self.action('/ro/','tel:14888');ro.unlink();self.action('/ro/','https://example.com/contact');global_.unlink();self.action('/ro/','tel:14889');ro.write_text(prefix.replace('published','draft')+'<a href="tel:14888">Draft</a>');self.action('/ro/');(self.cfg/'plugins.php').write_text(self.plugins.replace("        'snippets',\n",''));self.action('/ru/');(self.cfg/'plugins.php').write_text(self.plugins)
        for theme in ['light','dark','auto','memorial-elegant','memorial-gold']:
            self.settings(direct=True,theme=theme);t=self.direct('/ru/','/ro/');assert t.one('header-actions');assert any(f'ts-{theme}' in n['attrs'].get('class','').split() for n in t.nodes if n['tag']=='body')
        # Hook works without snippets plugin (explicit plugin fixture).
        plugin=self.r/'murcms/plugins/uifixture';plugin.mkdir();(plugin/'plugin.php').write_text("<?php return static function(\\Mur\\Core\\PluginContext $c): void {$c->hooks->add('layout.header_actions', static fn(string $html, array $ctx): string => $html . '<a href=\"tel:123\">123</a>');};")
        (self.cfg/'plugins.php').write_text(self.plugins.replace("        'snippets',","        'uifixture',"));self.action('/ru/','tel:123');(self.cfg/'plugins.php').write_text(self.plugins)
        # Real admin form and CSRF.
        csrf=lambda body:re.search(r'name="_csrf" value="([^"]+)"',body)[1]
        login=self.req('/admin/login',auth=True);self.req('/admin/login',{'_csrf':csrf(login),'login':'cmsui','password':'cmsui-fixture-password'},302,True)
        self.settings();form=self.req('/admin/template',auth=True);assert 'name="language_switch_direct"' in form;data={'_csrf':csrf(form),'theme_action':'settings','active':'default','color_scheme':'light','content_width':'1040','sticky_header':'1','show_breadcrumbs':'1','show_page_summary':'1','load_menu_js':'1','language_switch_direct':'1','brand_mode':'site_name','footer_menu_name':'footer'}
        self.req('/admin/template',data,auth=True);self.direct('/ru/o-proekte','/ro/despre-proiect');assert 'language_switch_direct' in (self.cfg/'theme.php').read_text();self.req('/admin/template',{**data,'_csrf':'invalid','language_switch_direct':''},auth=True);self.direct('/ru/o-proekte','/ro/despre-proiect');self.req('/admin/template',{**data,'language_switch_direct':''},auth=True);assert Tree(self.req('/ru/')).cls('language-toggle','button')
        assert 'system-header-actions' in self.req('/admin/content/snippets?tab=system&system_scope=ru',auth=True)
        main=self.r/'data/menus/ru/main.mur.md';main.unlink();t=Tree(self.req('/ru/'));assert not t.cls('site-menu-toggle') and t.cls('language-toggle','button')
        print(f'PASS: {self.count} HTTP requests (public layout, translations, snippet hook/scopes, real admin settings/CSRF)')

def main():
    with tempfile.TemporaryDirectory(prefix='murui-http-') as tmp:
        root=Path(tmp)/'root';shutil.copytree(sys.argv[1],root);cfg=root/'data/config'
        for p in cfg.glob('*.dist.php'):shutil.copyfile(p,p.with_name(p.name.replace('.dist.php','.php')))
        h=subprocess.check_output(['php','-r',"echo password_hash('cmsui-fixture-password', PASSWORD_DEFAULT);"],text=True);p=cfg/'admin.php';p.write_text(p.read_text().replace("'users' => [],","'users' => [['id'=>'cmsui','username'=>'cmsui','role'=>'admin','active'=>true,'password_hash'=>'"+h+"']],"))
        with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
        command=['php','-S',f'127.0.0.1:{port}','index.php']
        if '--apache' in sys.argv:
            import pwd
            # Optional local Debian Apache/mod_php verification, requires root.
            assert os.geteuid()==0, 'Apache test requires root'
            account=pwd.getpwnam('www-data'); os.chmod(tmp,0o755)
            for item in [root,*root.rglob('*')]: os.chown(item,account.pw_uid,account.pw_gid)
            mods={'mpm_prefork':'mod_mpm_prefork.so','authz_core':'mod_authz_core.so','authz_host':'mod_authz_host.so','dir':'mod_dir.so','mime':'mod_mime.so','rewrite':'mod_rewrite.so','headers':'mod_headers.so','expires':'mod_expires.so','filter':'mod_filter.so','deflate':'mod_deflate.so','php':'libphp8.4.so'}
            conf=Path(tmp)/'httpd.conf'
            conf.write_text(f'ServerRoot "/etc/apache2"\nServerName localhost\nListen 127.0.0.1:{port}\nPidFile {tmp}/httpd.pid\nErrorLog {tmp}/error.log\nLogLevel warn\n'+''.join(f'LoadModule {k}_module /usr/lib/apache2/modules/{v}\n' for k,v in mods.items())+f'User www-data\nGroup www-data\nTypesConfig /etc/mime.types\nDocumentRoot "{root}"\n<Directory "{root}">\nAllowOverride All\nRequire all granted\n<FilesMatch "\\.php$">\nSetHandler application/x-httpd-php\n</FilesMatch>\n</Directory>\nphp_admin_flag opcache.enable Off\n')
            command=['apache2','-f',str(conf),'-DFOREGROUND']
        with open(Path(tmp)/'server.log','w+') as log:
            proc=subprocess.Popen(command,cwd=root,stdout=log,stderr=log,start_new_session=True)
            try:
                for _ in range(50):
                    try:
                        with socket.create_connection(('127.0.0.1',port),timeout=.2):break
                    except OSError:time.sleep(.1)
                Suite(root,port).run()
            finally:
                proc.terminate();proc.wait(timeout=10);log.seek(0);errors=[l for l in log if re.search(r'PHP (?:Fatal error|Warning|Notice|Parse error)',l)]
                if '--apache' in sys.argv and (Path(tmp)/'error.log').exists():errors += [line for line in (Path(tmp)/'error.log').read_text().splitlines() if re.search(r'PHP (?:Fatal error|Warning|Notice|Parse error)',line)]
                assert not errors,errors
if __name__=='__main__':main()
