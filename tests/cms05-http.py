#!/usr/bin/env python3
"""CMS-05 raw HTTP regression test. Python stdlib + PHP CLI for local mode.
Run on a patched clean demo root: python3 tests/cms05-http.py /path/to/root
For an already configured, disposable demo instance:
  python3 tests/cms05-http.py --port 18145 --mode apache
  python3 tests/cms05-http.py --port 18146 --mode apache-no-headers
Use only disposable local demo instances, not production.
"""
import argparse
import http.client
import re
import shutil
import socket
import subprocess
import tempfile
import time
from pathlib import Path

BASE = {'X-Content-Type-Options': 'nosniff', 'X-Frame-Options': 'SAMEORIGIN',
        'Referrer-Policy': 'strict-origin-when-cross-origin'}
ADMIN = dict(BASE, **{'X-Frame-Options': 'DENY', 'Referrer-Policy': 'same-origin',
                     'Cache-Control': 'no-store, private',
                     'Content-Security-Policy': "default-src 'self'; img-src 'self' data:; style-src 'self'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'"})


def suite(port, mode):
    count = 0

    def request(path, status, policy=BASE, method='GET', headers=None, location=None):
        nonlocal count
        conn = http.client.HTTPConnection('127.0.0.1', port, timeout=8)
        try:
            conn.request(method, path, headers=headers or {})
            res = conn.getresponse()
            actual = res.getheaders()  # Do not coalesce duplicate fields.
            body = res.read()
            assert res.status == status, (path, res.status, status)
            for name, value in policy.items():
                values = [v for k, v in actual if k.lower() == name.lower()]
                assert values == ([value] if value is not None else []), (path, name, values, value)
            if location is not None:
                assert res.getheader('Location') == location, (path, res.getheader('Location'))
            assert not re.search(rb'(?:Fatal error|Warning|Notice):', body), path
            count += 1
            return res
        finally:
            conn.close()

    for path in ['/ru/', '/ro/', '/ru/uslugi', '/robots.txt', '/sitemap.xml']:
        request(path, 200)
    request('/', 302, location='/ru/')
    request('/ru', 301, location='/ru/')
    request('/ru/uslugi/?x=1&x=2', 301, location='/ru/uslugi?x=1&x=2')
    request('/ru/uslugi/', 301, method='HEAD', location='/ru/uslugi')
    request('/ru/cms05-unknown/', 404)
    request('/ru/cms05-unknown/', 404, method='HEAD')
    request('/admin/login', 200, ADMIN)
    request('/admin/login', 200, ADMIN, method='HEAD')
    request('/admin/', 302, ADMIN, location='/admin/login')
    request('/admin/logout', 302, ADMIN, location='/admin/login')
    request('/admin/cms05-unknown', 302, ADMIN, location='/admin/login')
    request('/admin/login', 200, ADMIN, method='POST')
    static = {k: None for k in BASE} if mode == 'apache-no-headers' else BASE
    asset = '/murcms/templates/default/assets/app.css'
    res = request(asset, 200, static)
    assert res.getheader('Content-Type').startswith('text/css')
    assert 'max-age=31536000' in (res.getheader('Cache-Control') or '') or mode == 'apache-no-headers'
    etag = res.getheader('ETag')
    assert etag, 'Missing ETag'
    request(asset, 304, static, headers={'If-None-Match': etag})
    request(asset, 200, static, method='HEAD')
    request('/murcms/assets/site-icon.svg', 200, static)
    if mode.startswith('apache'):
        request('/data/config/site.php', 403, static)
        request('/murcms/app/Core/Router.php', 403, static)
        request('/.htaccess', 403, static)
        request('/uploads/.htaccess', 403, static)
    print(f'PASS: {mode}: {count} raw HTTP header cases')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', nargs='?', type=Path)
    parser.add_argument('--port', type=int)
    parser.add_argument('--mode', choices=['apache', 'apache-no-headers'], default='apache')
    args = parser.parse_args()
    if args.port:
        suite(args.port, args.mode)
        return
    if not args.root:
        parser.error('provide a clean patched demo root or --port')
    with tempfile.TemporaryDirectory(prefix='murcms05-') as tmp:
        root = Path(tmp) / 'root'
        shutil.copytree(args.root, root)
        for p in (root / 'data/config').glob('*.dist.php'):
            shutil.copyfile(p, p.with_name(p.name.replace('.dist.php', '.php')))
        # Also verify the generated .htaccess uses the exact same header directives.
        code = "define('MUR_CMS_BOOTSTRAPPED', true); require 'murcms/app/Core/SeoManager.php'; echo (new ReflectionClass(Mur\\Core\\SeoManager::class))->newInstanceWithoutConstructor()->defaultHtaccess();"
        default = subprocess.check_output(['php', '-r', code], cwd=root, text=True)
        header_lines = lambda s: [line.strip() for line in s.splitlines() if line.strip().startswith('Header ')]
        assert header_lines(default) == header_lines((root / '.htaccess').read_text())
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        with open(Path(tmp) / 'php.log', 'w+') as log:
            proc = subprocess.Popen(['php', '-S', f'127.0.0.1:{port}', 'index.php'], cwd=root, stdout=log, stderr=log)
            try:
                for _ in range(50):
                    try:
                        with socket.create_connection(('127.0.0.1', port), timeout=.2):
                            break
                    except OSError:
                        time.sleep(.1)
                else:
                    raise RuntimeError('PHP server did not start')
                suite(port, 'php-cli')
            finally:
                proc.terminate()
                proc.wait(timeout=10)
                log.seek(0)
                errors = [line for line in log if re.search(r'PHP (?:Fatal error|Warning|Notice|Parse error)', line)]
                if errors:
                    raise AssertionError('PHP errors:\n' + ''.join(errors))


if __name__ == '__main__':
    main()
