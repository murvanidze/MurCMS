#!/usr/bin/env python3
"""CMS-01 regression test. Run against a COPY of the clean, patched demo distribution.
Usage: python3 tests/cms01-http.py /path/to/patched/root
Only stdlib and PHP CLI are needed; the script creates and deletes a temporary copy.
"""
import argparse
import http.client
import html
import re
import shutil
import socket
import subprocess
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urlsplit

ORIGIN = 'https://example.com'
FIXTURE = r'''<?php
return static function (\Mur\Core\PluginContext $context): void {
    $context->hooks->add('route.public', static function ($html, array $route) {
        if ($html !== null) return $html;
        if ($route['path'] === 'custom') {
            return $route['renderer']->renderVirtualPage($route['language'], 'Custom fixture', '<p>Custom fixture</p>');
        }
        if ($route['path'] === 'custom-opt-in') {
            return $route['renderer']->renderVirtualPage($route['language'], 'Custom fixture', '<p>Custom fixture</p>', '', null, '/ru/custom-opt-in/');
        }
        return $html;
    }, 20);
};
'''


def prepare(root):
    config = root / 'data/config'
    for p in config.glob('*.dist.php'):
        shutil.copyfile(p, p.with_name(p.name.replace('.dist.php', '.php')))
    services = root / 'data/content/ru/pages/services.mur.md'
    services.write_text(services.read_text().replace('list.source: children', 'list.source: children\nlist.per_page: 1'), encoding='utf-8')
    article = root / 'data/content/ru/pages/service-seo.mur.md'
    article.write_text(article.read_text().replace('---\n', 'seo.type: Article\nupdated_at: 2026-11-07\n---\n', 1), encoding='utf-8')
    (root / 'data/content/ru/pages/cms01-draft.mur.md').write_text('id: cms01-draft\nslug: cms01-draft\ntitle: Draft\nstatus: draft\n---\nDraft\n', encoding='utf-8')
    tags = config / 'tags.php'
    tags.write_text(tags.read_text().replace("'per_page' => 20", "'per_page' => 1"), encoding='utf-8')
    plugin = root / 'murcms/plugins/cms01fixture'
    plugin.mkdir(exist_ok=True)
    (plugin / 'plugin.php').write_text(FIXTURE, encoding='utf-8')
    plugins = config / 'plugins.php'
    plugins.write_text(plugins.read_text().replace("'enabled' => [", "'enabled' => [\n        'cms01fixture',", 1), encoding='utf-8')


class Suite:
    def __init__(self, port):
        self.port = port
        self.count = 0

    def get(self, path, status, location=None, canonical=None, no_seo=False, method='GET'):
        conn = http.client.HTTPConnection('127.0.0.1', self.port, timeout=8)
        try:
            conn.request(method, path)
            resp = conn.getresponse()
            body = resp.read().decode('utf-8', 'replace')
            assert resp.status == status, (path, resp.status, status)
            assert resp.getheader('Location') == location, (path, resp.getheader('Location'), location)
            if canonical is not None:
                for pat in [r'<link rel="canonical" href="([^"]+)"', r'<meta property="og:url" content="([^"]+)"']:
                    assert [html.unescape(x) for x in re.findall(pat, body)] == [ORIGIN + canonical], (path, pat, canonical)
            if no_seo:
                assert not any(k in body.split('</head>', 1)[0] for k in ['rel="canonical"', 'property="og:url"', 'hreflang=']), path
            if status == 301 and method == 'GET' and path != '/ru/kontakty/':
                assert not body.strip(), (path, 'redirect rendered HTML')
            assert not re.search(r'(?:Fatal error|Warning|Notice):', body), path
            self.count += 1
            return body
        finally:
            conn.close()

    def main(self):
        self.get('/', 302, '/ru/')
        self.get('/?gclid=a%2Bb&x=1&x=2', 302, '/ru/?gclid=a%2Bb&x=1&x=2')
        for p, dest in [('/ru','/ru/'),('/ro','/ro/'),('/ru///','/ru/'),('/ru/uslugi/','/ru/uslugi'),('/ru//uslugi//','/ru/uslugi'),('//ru/uslugi/','/ru/uslugi'),('/ru/uslugi/seo-pagespeed/','/ru/uslugi/seo-pagespeed'),('/ru/category/company/','/ru/category/company'),('/robots.txt/','/robots.txt'),('/sitemap.xml/','/sitemap.xml'),('/tag/seo/','/ru/tag/seo'),('/ru/tag/SEO','/ru/tag/seo'),('/ru/tag/seo/','/ru/tag/seo'),('/ru//tag//seo//','/ru/tag/seo')]:
            self.get(p, 301, dest)
        self.get('/ru//uslugi/?page=2&gclid=a%2Bb&x=1&x=2', 301, '/ru/uslugi?page=2&gclid=a%2Bb&x=1&x=2')
        self.get('/ru/uslugi/', 301, '/ru/uslugi', method='HEAD')
        self.get('/ru/uslugi/', 200, canonical='/ru/uslugi', method='POST')
        home = self.get('/ru/', 200, canonical='/ru/')
        assert 'hreflang="ro" href="https://example.com/ro/"' in home
        self.get('/ro/', 200, canonical='/ro/')
        listing = self.get('/ru/uslugi?utm_source=test', 200, canonical='/ru/uslugi')
        assert 'href="/ru/uslugi?page=2"' in listing
        p2 = self.get('/ru/uslugi?page=2&gclid=a', 200, canonical='/ru/uslugi?page=2')
        assert 'hreflang=' not in p2.split('</head>', 1)[0] and 'href="/ru/uslugi"' in p2
        self.get('/ru/uslugi?page=1', 200, canonical='/ru/uslugi')
        self.get('/ru/uslugi?page=99', 200, canonical='/ru/uslugi?page=2')
        article = self.get('/ru/uslugi/seo-pagespeed', 200, canonical='/ru/uslugi/seo-pagespeed')
        assert 'hreflang="ro" href="https://example.com/ro/servicii/seo-pagespeed"' in article
        assert 'application/ld+json' in article and 'https:\\/\\/example.com\\/ru\\/uslugi\\/seo-pagespeed' in article
        self.get('/ru/category/company', 200, canonical='/ru/category/company')
        for path in ['/ru/unknown', '/ru/unknown/', '/ru//unknown//', '/ru/cms01-draft/', '/ru/tag/missing/', '/ru/tag/seo/extra', '/ru/tag/seo%21', '/unknown/']:
            self.get(path, 404, no_seo=True)
        tag = self.get('/ru/tag/seo', 200, canonical='/ru/tag/seo')
        assert 'hreflang=' not in tag.split('</head>', 1)[0]
        self.get('/ru/tag/pagespeed/?page=2&gclid=a', 301, '/ru/tag/pagespeed?page=2&gclid=a')
        tag2 = self.get('/ru/tag/pagespeed?page=2', 200, canonical='/ru/tag/pagespeed?page=2')
        assert 'href="/ru/tag/pagespeed"' in tag2 and 'hreflang=' not in tag2.split('</head>', 1)[0]
        self.get('/ru/custom', 200, canonical='/ru/custom')
        self.get('/ru/custom/', 200, canonical='/ru/custom/')
        self.get('/ru/custom-opt-in', 301, '/ru/custom-opt-in/')
        self.get('/ru/custom-opt-in//', 301, '/ru/custom-opt-in/')
        self.get('/ru/custom-opt-in/', 200, canonical='/ru/custom-opt-in/')
        assert 'Sitemap: ' + ORIGIN + '/sitemap.xml' in self.get('/robots.txt', 200)
        xml = self.get('/sitemap.xml', 200)
        urls = [el.text for el in ET.fromstring(xml).iter('{http://www.sitemaps.org/schemas/sitemap/0.9}loc')]
        assert urls and len(urls) == len(set(urls))
        for url in urls:
            path = urlsplit(url).path
            self.get(path, 200, canonical=path)
        self.get('/admin/', 302, '/admin/login')
        self.get('/admin/login', 200)
        self.get('/murcms/templates/default/assets/app.css', 200)
        return len(urls)

    def redirects(self, root):
        config = root / 'data/config/redirects.php'
        config.write_text(config.read_text().replace("'rules' => '',", "'rules' => \"/ru/uslugi | /ru//uslugi | 302\\n/ru/kontakty | /ro/contacte | 301\",").replace("'not_found_rules' => '',", "'not_found_rules' => '/ru/tag/missing | /ru/ | 302',"), encoding='utf-8')
        # Apache's opcache timestamp validation may have a short delay.
        time.sleep(3)
        self.get('/ru/uslugi', 302, '/ru//uslugi')
        self.get('/ru//uslugi', 200, canonical='/ru/uslugi')
        self.get('/ru/kontakty/', 301, '/ro/contacte')
        self.get('/ro/contacte', 200, canonical='/ro/contacte')
        self.get('/ru/tag/missing/', 302, '/ru/')
        self.get('/ru/tag/seo/', 301, '/ru/tag/seo')
        shutil.copyfile(config.with_name('redirects.dist.php'), config)
        site = root / 'data/config/site.php'
        site.write_text(site.read_text().replace("'home_redirect_status' => 302", "'home_redirect_status' => 307"), encoding='utf-8')
        time.sleep(3)
        self.get('/?x=1', 307, '/ru/?x=1')
        shutil.copyfile(site.with_name('site.dist.php'), site)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='murcms01-') as tmp:
        root = Path(tmp) / 'root'
        shutil.copytree(args.root, root)
        prepare(root)
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        with open(Path(tmp)/'php.log', 'w+') as log:
            process = subprocess.Popen(['php', '-S', f'127.0.0.1:{port}', 'index.php'], cwd=root, stdout=log, stderr=log)
            try:
                for _ in range(50):
                    try:
                        with socket.create_connection(('127.0.0.1', port), timeout=.2):
                            break
                    except OSError:
                        time.sleep(.1)
                else:
                    raise RuntimeError('PHP server did not start')
                suite = Suite(port)
                urls = suite.main()
                suite.redirects(root)
                print(f'PASS: {suite.count} HTTP cases, including {urls} sitemap URLs')
            finally:
                process.terminate()
                process.wait(timeout=10)
                log.seek(0)
                errors = [line for line in log if re.search(r'PHP (?:Fatal error|Warning|Notice|Parse error)', line)]
                if errors:
                    raise AssertionError('PHP errors:\n' + ''.join(errors))


if __name__ == '__main__':
    main()
