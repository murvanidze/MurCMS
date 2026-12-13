#!/usr/bin/env python3
"""CMS-08 integration test, PHP CLI + Python stdlib; modifies only a temporary demo copy.
Usage: python3 tests/cms08-http.py /path/to/patched/root
"""
import http.client
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlencode

class Head(HTMLParser):
    def __init__(self, body):
        super().__init__(); self.values = {}; self.active = False; self.feed(body)
    def handle_starttag(self, tag, attrs):
        if tag == 'head': self.active = True
        if self.active and tag == 'meta':
            a = dict(attrs); prop = (a.get('property') or a.get('name') or '').lower()
            if prop.startswith('og:'): self.values.setdefault(prop, []).append(a.get('content'))
    def handle_endtag(self, tag):
        if tag == 'head': self.active = False

class Suite:
    def __init__(self, root, port): self.root=root; self.port=port; self.cookie=''; self.count=0
    def request(self, path, status=200, data=None, auth=False):
        conn=http.client.HTTPConnection('127.0.0.1',self.port,timeout=8)
        headers={'Cookie':self.cookie} if auth and self.cookie else {}
        if data is not None: headers['Content-Type']='application/x-www-form-urlencoded'
        conn.request('POST' if data is not None else 'GET',path,urlencode(data,doseq=True) if data is not None else None,headers)
        res=conn.getresponse(); body=res.read().decode('utf-8','replace'); conn.close()
        assert res.status==status,(path,res.status,status,body[:200]); assert not re.search(r'(?:Fatal error|Warning|Notice):',body),path
        if auth and res.getheader('Set-Cookie'): self.cookie=res.getheader('Set-Cookie').split(';')[0]
        self.count+=1; return body
    def og(self,path,image=None,locale=None,alternate=None,status=200):
        body=self.request(path,status); v=Head(body).values
        for key,expected in [('og:image',image),('og:locale',locale),('og:locale:alternate',alternate)]:
            assert v.get(key,[])==([] if expected is None else [expected]),(path,key,v,expected)
        return v
    def csrf(self,body): return re.search(r'name="_csrf" value="([^"]+)"',body)[1]
    def run(self):
        r=self.root; cfg=r/'data/config'; site='https://example.com'; ru='ru_RU'; ro='ro_RO'; default=site+'/uploads/social.jpg'; specific=site+'/uploads/ru.jpg'; cat=site+'/uploads/category.jpg'; ext='https://cdn.example.com/cover.jpg?a=1&b=2'
        self.og('/ru/'); self.og('/ro/'); self.og('/ru/o-proekte'); self.og('/ru/tag/seo')
        # Existing installation without new config keys, then save through the real admin forms.
        login=self.request('/admin/login',auth=True); self.request('/admin/login',302,{'_csrf':self.csrf(login),'login':'cms08','password':'cms08-fixture-password'},True)
        form=self.request('/admin/seo',auth=True); assert 'name="og_image"' in form and 'name="home[ru][og_image]"' in form
        data={'_csrf':self.csrf(form),'og_image':'/uploads/social.jpg','home[ru][title]':'RU home','home[ro][title]':'RO home','home[ru][og_image]':'/uploads/ru.jpg','home[ro][og_image]':''}
        self.request('/admin/seo',data=data,auth=True); self.og('/ru/',specific); self.og('/ro/',default)
        form=self.request('/admin/settings/languages',auth=True); assert 'name="locales[ru]"' in form
        lang={'_csrf':self.csrf(form),'enabled[]':['ru','ro'],'default':'ru','structure':'flexible','labels[ru]':'RU','labels[ro]':'RO','locales[ru]':ru,'locales[ro]':ro}
        self.request('/admin/settings/languages',data=lang,auth=True)
        self.og('/ru/',specific,ru,ro); self.og('/ro/',default,ro,ru); self.og('/ru/o-proekte',default,ru,ro); self.og('/ro/despre-proiect',default,ro,ru)
        self.og('/ru/category/company',default,ru); self.og('/ru/tag/seo',default,ru); self.og('/ru/unknown/',status=404)
        # Invalid settings and CSRF must not replace the saved configuration.
        for bad in ['javascript:alert(1)','//evil.example/a.jpg','https://user@evil.example/a.jpg','/uploads/bad path.jpg']:
            self.request('/admin/seo',data={**data,'og_image':bad},auth=True); self.og('/ro/',default,ro,ru)
        self.request('/admin/seo',data={**data,'_csrf':'invalid','og_image':'/uploads/changed.jpg'},auth=True); self.og('/ro/',default,ro,ru)
        self.request('/admin/settings/languages',data={**lang,'locales[ru]':'ru-ru'},auth=True); self.og('/ru/',specific,ru,ro)
        self.request('/admin/settings/languages',data={**lang,'locales[ru]':'ro_RO'},auth=True); self.og('/ru/',specific,ru,ro)
        # Document field round trip, including blank to inherit.
        p=r/'data/content/ru/pages/about.mur.md'; original=p.read_text(); p.write_text(original.replace('---\n','og.image: /uploads/legacy.jpg\n---\n',1))
        self.og('/ru/o-proekte',site+'/uploads/legacy.jpg',ru,ro)
        form=self.request('/admin/content/pages/edit?lang=ru&id=about',auth=True); assert 'name="og.image" value="/uploads/legacy.jpg"' in form
        doc={'_csrf':self.csrf(form),'id':'about','original_id':'about','original_language':'ru','lang':'ru','title':'About','slug':'o-proekte','status':'published','translation_key':'about','template':'page','body':'Test','og.image':ext,'seo.title':'About','seo.description':'About text'}
        self.request('/admin/content/pages/edit',303,doc,True); self.og('/ru/o-proekte',ext,ru,ro)
        assert 'og.image: '+ext in p.read_text()
        self.request('/admin/content/pages/edit',data={**doc,'og.image':'javascript:bad'},auth=True); self.og('/ru/o-proekte',ext,ru,ro)
        self.request('/admin/content/pages/edit',303,{**doc,'og.image':''},True); self.og('/ru/o-proekte',default,ru,ro); assert 'og.image:' not in p.read_text()
        p.write_text(original.replace('---\n','og.image: javascript:bad\n---\n',1)); self.og('/ru/o-proekte',default,ru,ro)
        p.write_text(original.replace('---\n','og.image: uploads/legacy.jpg\n---\n',1)); self.og('/ru/o-proekte',site+'/uploads/legacy.jpg',ru,ro)
        p.write_text(original)
        translated=r/'data/content/ro/pages/about.mur.md'; translated_original=translated.read_text(); translated.write_text(translated_original.replace('status: published','status: draft')); self.og('/ru/o-proekte',default,ru); translated.write_text(translated_original)
        c=r/'data/content/ru/categories/company.mur.md'; c.write_text(c.read_text().replace('---\n','og.image: /uploads/category.jpg\n---\n',1)); self.og('/ru/category/company',cat,ru)
        services=r/'data/content/ru/pages/services.mur.md'; services.write_text(services.read_text().replace('list.source: children','list.source: children\nlist.per_page: 1')); self.og('/ru/uslugi?page=2',default,ru)
        # Real legacy system-head snippet, valid HTML, unusual attribute ordering/casing and entity.
        snippet=r/'data/snippets/ru/system-head.mur.md'; prefix='id: system-head\ntype: html\nstatus: published\n---\n'
        snippet.write_text(prefix+"<meta content='https://legacy.example/cover.jpg' PROPERTY='OG:IMAGE'>\n<meta content='ru_MD' property='og:locale'>\n<meta property='og:locale:alternate' content='ro_MD'>\n")
        self.og('/ru/o-proekte','https://legacy.example/cover.jpg','ru_MD','ro_MD')
        snippet.write_text(prefix+"<meta property='og:image:url' content='https://legacy.example/a.jpg'>\n<meta property='og:image:width' content='1200'>\n")
        v=self.og('/ru/o-proekte',None,ru,ro); assert v['og:image:url']==['https://legacy.example/a.jpg']
        snippet.write_text(prefix+"<!-- <meta property='og:image' content='fake'> -->\n<script>const test=\"<meta property='og:image'>\";</script>\n")
        self.og('/ru/o-proekte',default,ru,ro)
        snippet.write_text(prefix+"<meta property='og&#58;image' content='https://legacy.example/entity.jpg'>\n")
        self.og('/ru/o-proekte','https://legacy.example/entity.jpg',ru,ro)
        snippet.write_text(prefix+"<meta property='og:locale:alternate' content='ro_MD'>\n")
        self.og('/ru/o-proekte',default,ru,'ro_MD')
        snippet.unlink()
        self.request('/admin/settings/languages',data={**lang,'enabled[]':['ru']},auth=True); self.og('/ru/',specific,ru); self.og('/ru/o-proekte',default,ru)
        self.request('/admin/settings/languages',data=lang,auth=True); self.og('/ru/',specific,ru,ro)
        # Remove locales and global fallback via admin, home override remains.
        self.request('/admin/settings/languages',data={**lang,'locales[ru]':'','locales[ro]':''},auth=True); self.og('/ru/',specific)
        self.request('/admin/seo',data={**data,'og_image':'','home[ru][og_image]':''},auth=True); self.og('/ru/'); self.og('/ro/'); self.og('/ru/o-proekte')
        print(f'PASS: {self.count} HTTP requests (frontend + real admin saves)')

def main():
    with tempfile.TemporaryDirectory(prefix='murcms08-') as tmp:
        root=Path(tmp)/'root'; shutil.copytree(sys.argv[1],root); cfg=root/'data/config'
        for p in cfg.glob('*.dist.php'): shutil.copyfile(p,p.with_name(p.name.replace('.dist.php','.php')))
        for name, line in [('seo',"    'open_graph' => ['image' => ''],\n"),('languages',"    'locales' => [],\n")]:
            p=cfg/(name+'.php'); p.write_text(p.read_text().replace(line,''))
        password_hash=subprocess.check_output(['php','-r',"echo password_hash('cms08-fixture-password', PASSWORD_DEFAULT);"],text=True)
        p=cfg/'admin.php'; p.write_text(p.read_text().replace("'users' => [],", "'users' => [['id'=>'cms08', 'username'=>'cms08','role'=>'admin','active'=>true,'password_hash'=>'"+password_hash+"']],"))
        with socket.socket() as s: s.bind(('127.0.0.1',0)); port=s.getsockname()[1]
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
        with open(Path(tmp)/'php.log','w+') as log:
            proc=subprocess.Popen(command,cwd=root,stdout=log,stderr=log,start_new_session=True)
            try:
                for _ in range(50):
                    try:
                        with socket.create_connection(('127.0.0.1',port),timeout=.2): break
                    except OSError: time.sleep(.1)
                else: raise RuntimeError('server failed')
                Suite(root,port).run()
            finally:
                proc.terminate(); proc.wait(timeout=10); log.seek(0); errors=[line for line in log if re.search(r'PHP (?:Fatal error|Warning|Notice|Parse error)',line)]
                if '--apache' in sys.argv and (Path(tmp)/'error.log').exists(): errors += [line for line in (Path(tmp)/'error.log').read_text().splitlines() if re.search(r'PHP (?:Fatal error|Warning|Notice|Parse error)',line)]
                assert not errors, ''.join(errors)
if __name__=='__main__': main()
