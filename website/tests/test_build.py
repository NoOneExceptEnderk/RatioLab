"""Portable website integration checks: canonical sources, privacy and release failure safety."""
import contextlib
import copy
import hashlib
import io
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urlsplit
from urllib.response import addinfourl
from xml.etree import ElementTree as ET

from markdown_it import MarkdownIt

WEBSITE = Path(__file__).resolve().parents[1]
REPO = WEBSITE.parent
sys.path.insert(0, str(WEBSITE))
import build
import webapp_build
from seo import HOME_DESCRIPTION, HOME_TITLE, IMAGE, IMAGE_ALT, ORIGIN, canonical, json_script, metadata
from releases import REPOSITORY, asset_names, cache_document, fetch_latest, load_cache, validate_release
from render_docs import BY_SOURCE, DOCUMENTS, render_markdown, rewrite_url

FIXTURE = json.loads((WEBSITE / 'tests/fixtures/github-release.json').read_text())


class Content(HTMLParser):
    def __init__(self, source):
        super().__init__(convert_charrefs=True)
        self.tags, self.pre, self.tables = [], [], 0
        self.current = None
        self.feed(source)
    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))
        if tag == 'pre':
            self.current = []
        if tag == 'table':
            self.tables += 1
    def handle_data(self, value):
        if self.current is not None:
            self.current.append(value)
    def handle_endtag(self, tag):
        if tag == 'pre':
            self.pre.append(''.join(self.current))
            self.current = None


def hashes(directory):
    return {p.relative_to(directory).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in directory.rglob('*') if p.is_file()}


def asset_versions(directory):
    """Assert every native local CSS/JS URL matches its actual output bytes."""
    references = {}
    for path in directory.rglob('*.html'):
        if path.is_relative_to(directory / 'app'):
            continue
        for tag, attrs in Content(path.read_text()).tags:
            url = attrs.get('src') if tag == 'script' else attrs.get('href') if tag == 'link' else None
            if not url:
                continue
            parsed = urlsplit(url)
            if parsed.scheme or parsed.netloc or Path(parsed.path).suffix not in ('.css', '.js'):
                continue
            target = (directory / unquote(parsed.path).lstrip('/') if parsed.path.startswith('/') else path.parent / unquote(parsed.path)).resolve()
            expected = 'v=' + hashlib.sha256(target.read_bytes()).hexdigest()[:16]
            if parsed.query != expected:
                raise AssertionError(f'{path}: {url} does not match {expected}')
            references[(path.relative_to(directory).as_posix(), parsed.path)] = parsed.query
    return references


class RenderingTests(unittest.TestCase):
    def test_only_strict_standalone_alias_before_heading_is_rendered_as_html(self):
        markdown = ('<a id="vecchio-titolo"></a>\n\n# New title\n\n'
                    '<script>alert(1)</script>\n\n<a id="bad" onclick="alert(1)"></a>\n\n'
                    '<a id="not-before-heading"></a>\n\nA paragraph.\n\n'
                    '[bad](javascript:alert%281%29)\n\n'
                    '```html\n<a id="inside-code"></a>\n```\n')
        body, headings = render_markdown(markdown, 'user-guide.md', 'docs/user-guide/index.html')
        page = Content(body)
        self.assertIn(('span', {'class': 'anchor-alias', 'aria-hidden': 'true', 'id': 'vecchio-titolo'}), page.tags)
        self.assertFalse(any(tag == 'script' or 'onclick' in attrs for tag, attrs in page.tags))
        ids = [attrs['id'] for _, attrs in page.tags if 'id' in attrs]
        self.assertNotIn('bad', ids)
        self.assertNotIn('not-before-heading', ids)
        self.assertNotIn('inside-code', ids)
        self.assertEqual(page.pre, ['<a id="inside-code"></a>\n'])
        self.assertIn('&lt;script&gt;', body)
        self.assertEqual(headings[0][2], 'new-title')
        for bad in ('javascript:alert(1)', 'JaVaScRiPt%3aalert(1)', 'data:text/html,evil', '//evil.example', '\\evil.example'):
            self.assertEqual(rewrite_url(bad, 'mcp.md', 'docs/mcp/index.html'), '#')

    def test_duplicate_ids_and_copy_targets_remain_unique(self):
        source = '<a id="same"></a>\n\n# Same\n\n## Same\n\n## ratiolab-code-1\n\n```sh\necho hello\n```\n'
        body, _ = render_markdown(source, 'mcp.md', 'docs/mcp/index.html')
        page = Content(body)
        ids = [attrs['id'] for _, attrs in page.tags if 'id' in attrs]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertIn('same-1', ids)
        self.assertIn('same-2', ids)
        for _, attrs in page.tags:
            if 'data-copy-target' in attrs:
                self.assertIn(attrs['data-copy-target'], ids)
        with self.assertRaises(ValueError):
            render_markdown('<a id="same"></a>\n\n# A\n\n<a id="same"></a>\n\n# B', 'mcp.md', 'docs/mcp/index.html')

    def test_all_canonical_code_tables_and_legacy_anchors_survive(self):
        parser = MarkdownIt('commonmark', {'html': False}).enable('table')
        aliases = 0
        for document in DOCUMENTS:
            source = (REPO / 'docs' / document.source).read_text()
            body, _ = render_markdown(source, document.source, document.route)
            tokens, page = parser.parse(source), Content(body)
            self.assertEqual(page.pre, [t.content for t in tokens if t.type in ('fence', 'code_block')], document.source)
            self.assertEqual(page.tables, sum(t.type == 'table_open' for t in tokens), document.source)
            for anchor in re.findall(r'^<a id="([\w-]+)"></a>$', source, re.M):
                self.assertTrue(any(attrs.get('id') == anchor for _, attrs in page.tags), anchor)
                self.assertNotIn('&lt;a id=', body)
                aliases += 1
        self.assertGreaterEqual(aliases, 28)
        self.assertEqual(len(DOCUMENTS), 24)

    def test_source_links_follow_verified_revision_and_docs_stay_relative(self):
        revision = 'a' * 40
        self.assertEqual(rewrite_url('../../examples/example.config.json', 'technical/worm.md', 'docs/technical/worm/index.html', revision), REPOSITORY + '/blob/' + revision + '/examples/example.config.json')
        self.assertEqual(rewrite_url('../mcp.md#start-the-server', 'technical/worm.md', 'docs/technical/worm/index.html'), '../../mcp/index.html#start-the-server')
        self.assertEqual(rewrite_url(REPOSITORY + '/blob/main/docs/technical/strain-wave.md', 'user-guide.md', 'docs/user-guide/index.html'), '../technical/strain-wave/index.html')

    def test_tutorial_images_resolve_in_repository_and_on_site(self):
        parser = MarkdownIt('commonmark', {'html': False}).enable('table')
        for family, slug in [('planetary', 'planetary-gear-generator'), ('cycloidal', 'cycloidal-drive-generator')]:
            with self.subTest(family=family):
                document = BY_SOURCE[f'tutorials/{slug}.md']
                path = REPO / 'docs' / document.source
                source = path.read_text(encoding='utf-8')
                image = family + '-guide.svg'
                repo = Content(parser.render(source))
                targets = [(path.parent / attrs['src']).resolve() for tag, attrs in repo.tags if tag == 'img']
                self.assertEqual(targets, [WEBSITE / 'assets' / image])
                self.assertTrue(targets[0].is_file())
                self.assertIn(image, build.STATIC_ASSETS)

                body, _ = render_markdown(source, document.source, document.route)
                site = Content(body)
                self.assertEqual([a['src'] for tag, a in site.tags if tag == 'img'], ['../../../assets/' + image])
                project = family + '-browser-guide.config.json'
                downloads = [(a['href'], a['download']) for tag, a in site.tags if tag == 'a' and 'download' in a]
                self.assertEqual(downloads, [('../../../examples/' + project, project)])

    def test_only_allowlisted_tutorial_images_are_localized_from_website_assets(self):
        doc = BY_SOURCE['tutorials/planetary-gear-generator.md']
        for name, expected in [('planetary-guide.svg', '../../../assets/planetary-guide.svg'),
                               ('other-guide.svg', REPOSITORY + '/blob/main/website/assets/other-guide.svg')]:
            url = '../../website/assets/' + name + '?v=2#profile'
            self.assertEqual(rewrite_url(url, doc.source, doc.route), expected + '?v=2#profile')


class ReleaseTests(unittest.TestCase):
    def test_public_stable_assets_are_taken_from_api_not_inferred_links(self):
        payload = copy.deepcopy(FIXTURE)
        payload['assets'].append({'name': 'build-evidence.json'})
        release = validate_release(payload)
        self.assertEqual(release.version, '0.1.3')
        self.assertEqual(set(release.downloads), set(asset_names(release.version)))
        self.assertEqual(set(release.downloads.values()), {a['browser_download_url'] for a in FIXTURE['assets']})
        self.assertEqual(len(release.payload['assets']), 7)
        self.assertNotIn('build-evidence.json', json.dumps(release.payload))

    def test_partial_wrong_repository_and_unpublished_assets_are_rejected(self):
        mutations = [lambda p: p.update(draft=True), lambda p: p.update(prerelease=True),
                     lambda p: p.update(tag_name='v0.1.3-preview.1'), lambda p: p.update(published_at=None),
                     lambda p: p.update(html_url='https://github.com/elsewhere/RatioLab/releases/tag/v0.1.3'),
                     lambda p: p['assets'].pop(), lambda p: p['assets'][0].update(state='new'),
                     lambda p: p['assets'][0].update(size=0), lambda p: p['assets'][0].update(size=True),
                     lambda p: p['assets'][0].update(browser_download_url='https://evil.example/installer.exe'),
                     lambda p: p['assets'].append(copy.deepcopy(p['assets'][0]))]
        for mutate in mutations:
            payload = copy.deepcopy(FIXTURE)
            mutate(payload)
            with self.assertRaises(ValueError):
                validate_release(payload)

    def test_offline_requires_validated_cache_envelope_and_rechecks_assets(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'release.json'
            path.write_text(json.dumps(FIXTURE))
            with self.assertRaises(ValueError):
                load_cache(path)
            cached = cache_document(validate_release(FIXTURE))
            path.write_text(json.dumps(cached))
            self.assertEqual(load_cache(path).tag, 'v0.1.3')
            cached['release']['assets'][0]['size'] = -1
            path.write_text(json.dumps(cached))
            with self.assertRaises(ValueError):
                load_cache(path)

    def test_api_client_is_public_bounded_and_injectable(self):
        class Response(io.BytesIO):
            status = 200
        def opener(request, timeout):
            self.assertEqual(request.full_url, 'https://api.github.com/repos/NoOneExceptEnderk/RatioLab/releases/latest')
            self.assertNotIn('Authorization', request.headers)
            self.assertEqual(timeout, 30)
            return Response(json.dumps(FIXTURE).encode())
        self.assertEqual(fetch_latest(opener), FIXTURE)
        with self.assertRaises(ValueError):
            fetch_latest(lambda *_args, **_kwargs: Response(b' ' * 2_000_001))

    def test_metadata_redirect_is_rejected_without_forwarding_ci_token(self):
        requests = []

        def redirect(request):
            requests.append(request)
            response = addinfourl(io.BytesIO(), {'Location': 'https://example.org/other'}, request.full_url, 302)
            response.msg = 'Found'
            return response

        with patch('urllib.request.HTTPSHandler.https_open', side_effect=redirect), \
                self.assertRaises(HTTPError) as error:
            fetch_latest(token='fixture')
        error.exception.close()
        self.assertEqual(error.exception.code, 302)
        self.assertEqual(len(requests), 1)
        self.assertEqual(requests[0].get_header('Authorization'), 'Bearer fixture')
        self.assertNotIn('Authorization', requests[0].headers)


class ComposedSiteFixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Small runtime bytes keep site tests offline and fast. The real canonical
        # builder, engine source closure and publication validator still run.
        cls.temporary = tempfile.TemporaryDirectory()
        cls.web_root = Path(cls.temporary.name) / 'browser-source'
        cls.web_root.mkdir()
        shutil.copytree(REPO / 'webapp', cls.web_root / 'webapp')
        (cls.web_root / 'packaging').symlink_to(REPO / 'packaging', target_is_directory=True)
        (cls.web_root / 'src').symlink_to(REPO / 'src', target_is_directory=True)
        (cls.web_root / 'scripts').mkdir()
        for name in ('build-rust-engine.py', 'build-webapp.py', 'sync-web-settings.py', 'fetch-web-runtime.py',
                     'serve-webapp.py', 'generate-web-help.py', 'prototype-curved-cad.py',
                     'verify-curved-cad.py', 'validate-cylindrical-mesh.py', 'cad-recipe.py'):
            shutil.copyfile(REPO / 'scripts' / name, cls.web_root / 'scripts' / name)
        (cls.web_root / 'docs').mkdir()
        shutil.copyfile(REPO / 'docs/web-app.md', cls.web_root / 'docs/web-app.md')
        (cls.web_root / 'docs/technical').mkdir()
        for name in ('rust-kernel.md', 'curved-cad-prototype.md', 'curved-cylindrical-cad.md',
                     'mathematical-cad-contract.md', 'cad-recipe.schema.json', 'parallel.md',
                     'rack.md', 'bevel-pair.md', 'hypoid.md', 'face-gears.md',
                     'rust-new-families.md', 'variants.md', 'stage-chain.md'):
            shutil.copyfile(REPO / 'docs/technical' / name, cls.web_root / 'docs/technical' / name)
        (cls.web_root / 'rust').symlink_to(REPO / 'rust', target_is_directory=True)
        # Exercise the actual prebuilt Wasm and locked notice inventory while
        # retaining tiny fake Pyodide files for these publication-boundary tests.
        (cls.web_root / 'target').symlink_to(REPO / 'target', target_is_directory=True)
        for name in ('LICENSE', 'COPYRIGHT', 'Cargo.toml', 'Cargo.lock', 'rust-toolchain.toml'):
            shutil.copyfile(REPO / name, cls.web_root / name)
        cls.runtime = cls.web_root / 'work/webapp-runtime'
        cls.runtime.mkdir(parents=True)
        config = json.loads((cls.web_root / 'webapp/runtime.json').read_text())
        for name in config['files']:
            data = ('test-only pinned runtime: ' + name).encode()
            (cls.runtime / name).write_bytes(data)
            config['files'][name] = dict(size=len(data), sha256=hashlib.sha256(data).hexdigest())
        (cls.web_root / 'webapp/runtime.json').write_text(json.dumps(config))
        cls.root_patch = patch('webapp_build.ROOT', cls.web_root)
        cls.root_patch.start()

    @classmethod
    def tearDownClass(cls):
        cls.root_patch.stop()
        cls.temporary.cleanup()


class BuildTests(ComposedSiteFixture):
    def test_ci_build_uses_step_token_only_for_release_lookup(self):
        key = 'RATIOLAB_CI_GITHUB_TOKEN'
        token = 'temporary-site-test-value'

        def github(request):
            self.assertEqual(request.full_url, 'https://api.github.com/repos/NoOneExceptEnderk/RatioLab/releases/latest')
            if request.get_header('Authorization') != 'Bearer ' + token:
                raise HTTPError(request.full_url, 403, 'rate limit exceeded', {}, None)
            self.assertNotIn(key, os.environ)
            response = addinfourl(io.BytesIO(json.dumps(FIXTURE).encode()), {}, request.full_url, 200)
            response.msg = 'OK'
            return response

        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {key: token}), \
                patch('urllib.request.HTTPSHandler.https_open', side_effect=github) as transport, \
                patch('build.atomic_text') as write, contextlib.redirect_stdout(io.StringIO()) as log:
            output = Path(directory) / 'site'
            with patch.object(sys, 'argv', ['build.py', '--output', str(output)]):
                build.main()
            transport.assert_called_once()
            self.assertNotIn(key, os.environ)
            self.assertEqual(json.loads(log.getvalue())['version'], '0.1.3')
            self.assertEqual(json.loads(write.call_args.args[1])['release'], validate_release(FIXTURE).payload)
            self.assertNotIn(token, log.getvalue() + write.call_args.args[1])
            self.assertFalse(any(token.encode() in p.read_bytes() for p in output.rglob('*') if p.is_file()))

    def test_offline_site_allowlist_links_search_and_static_asset_integrity(self):
        before = hashes(WEBSITE / 'assets')
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'site'
            result = build.build(offline=True, output=output)
            self.assertEqual(result['files'], len(build.public_files()))
            for name in ('preferences.js', 'help-illustrations.json'):
                self.assertTrue((output/'app'/name).is_file())
            self.assertEqual(result['pages'], len(DOCUMENTS) + 4)
            self.assertEqual(set(hashes(output)), set(build.public_files()))
            build.validate_output(output)
            for name in build.STATIC_ASSETS:
                self.assertEqual((output / 'assets' / name).read_bytes(), (WEBSITE / 'assets' / name).read_bytes())
            forbidden = ('.py', '.md', '.zip')
            self.assertFalse(any(p.endswith(forbidden) or '/work/' in p or 'docs-source' in p for p in hashes(output) if not p.startswith('app/')))
            index = json.loads((output / 'assets/search-index.js').read_text().removeprefix('window.RATIOLAB_SEARCH_INDEX=').removesuffix(';\n'))
            self.assertEqual({e['page'] for e in index}, {'Documentation', *(d.title for d in DOCUMENTS)})
            self.assertTrue(any('budget_exceeded' in e['text'] for e in index))
            self.assertTrue(any('two independent' in e['text'].lower() for e in index))
            for entry in index:
                route, _, fragment = entry['url'].partition('#')
                page = build.Page((output / route / 'index.html').read_text())
                if fragment:
                    self.assertIn(fragment, page.ids)
            home = Content((output / 'index.html').read_text())
            downloads = {attrs['href'] for tag, attrs in home.tags if tag == 'a' and 'data-download' in attrs}
            release = load_cache(WEBSITE / 'release.json')
            self.assertEqual(downloads, {url for key, url in release.downloads.items() if key != 'checksums'})
        self.assertEqual(before, hashes(WEBSITE / 'assets'))

    def test_canonical_metadata_sitemap_and_schema_match_published_pages_and_release(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'site'
            build.build(offline=True, output=output)
            routes = ['index.html', 'docs/index.html', *(d.route for d in DOCUMENTS)]
            namespace = {'s': 'http://www.sitemaps.org/schemas/sitemap/0.9'}
            sitemap = ET.parse(output / 'sitemap.xml')
            self.assertEqual([item.text for item in sitemap.findall('s:url/s:loc', namespace)], [canonical(r) for r in [*routes, 'app/index.html']])
            self.assertEqual({node.tag.rsplit('}', 1)[-1] for node in sitemap.iter()}, {'urlset', 'url', 'loc'})
            self.assertEqual((output / 'robots.txt').read_text(), 'User-agent: *\nAllow: /\n\nSitemap: https://ratiolab.dev/sitemap.xml\n')
            titles, descriptions = [], []
            for route in routes:
                source = (output / route).read_text()
                page = Content(source)
                metas = {attrs.get('name', attrs.get('property')): attrs.get('content') for tag, attrs in page.tags if tag == 'meta'}
                canonicals = [attrs['href'] for tag, attrs in page.tags if tag == 'link' and attrs.get('rel') == 'canonical']
                self.assertEqual(canonicals, [canonical(route)])
                self.assertTrue(canonicals[0].startswith(ORIGIN + '/'))
                self.assertTrue(canonicals[0].endswith('/'))
                self.assertNotIn('robots', metas)
                title = re.search(r'<title>(.*?)</title>', source).group(1)
                titles.append(title)
                descriptions.append(metas['description'])
                for prefix in ('og:', 'twitter:'):
                    self.assertEqual(metas[prefix + 'image'], IMAGE)
                    self.assertEqual(metas[prefix + 'image:alt'], IMAGE_ALT)
                    self.assertEqual(metas[prefix + 'description'], metas['description'])
                self.assertEqual(metas['og:url'], canonical(route))
                self.assertEqual(metas['twitter:card'], 'summary_large_image')
                self.assertNotIn('twitter:site', metas)
                for tag, attrs in page.tags:
                    href = attrs.get('href', '')
                    if tag == 'a' and not urlsplit(href).scheme:
                        self.assertFalse(urlsplit(href).path.endswith('index.html'), href)
                structured = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', source, re.S).group(1))
                if route == 'index.html':
                    self.assertEqual(title, HOME_TITLE)
                    self.assertEqual(metas['description'], HOME_DESCRIPTION)
                    graph = {node['@type']: node for node in structured['@graph']}
                    self.assertEqual(set(graph), {'WebSite', 'SoftwareApplication', 'WebApplication'})
                    software = graph['SoftwareApplication']
                    release = load_cache(WEBSITE / 'release.json')
                    self.assertEqual(software['softwareVersion'], release.version)
                    self.assertEqual(set(software['downloadUrl']), {url for key, url in release.downloads.items() if key != 'checksums'})
                    self.assertEqual(software['offers']['price'], '0')
                    self.assertTrue(software['isAccessibleForFree'])
                    self.assertTrue(software['license'].endswith('/LICENSE'))
                    self.assertNotIn('aggregateRating', software)
                    self.assertNotIn('review', software)
                elif route == 'docs/index.html':
                    self.assertEqual(structured['@type'], 'CollectionPage')
                    self.assertEqual(structured['name'], 'Documentation')
                    self.assertEqual(structured['url'], canonical(route))
                    self.assertEqual(structured['isPartOf'], {'@id': ORIGIN + '/#website'})
                else:
                    self.assertEqual(structured['@type'], 'BreadcrumbList')
                    crumbs = structured['itemListElement']
                    self.assertEqual(len(crumbs), 2)
                    self.assertEqual(crumbs[0]['item'], ORIGIN + '/docs/')
                    self.assertEqual(crumbs[-1]['item'], canonical(route))
                    self.assertEqual([c['position'] for c in crumbs], list(range(1, len(crumbs) + 1)))
            self.assertEqual(len(set(titles)), len(routes))
            self.assertEqual(len(set(descriptions)), len(routes))

    def test_404_is_noindex_uses_root_assets_and_upgrades_old_output_safely(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'site'
            build.build(offline=True, output=output)
            for relative in ('404.html', 'sitemap.xml', 'robots.txt'):
                (output / relative).unlink()
            self.assertEqual(len(hashes(output)), len(build.public_files()) - 3)
            build.build(offline=True, output=output)
            page = Content((output / '404.html').read_text())
            metas = {a.get('name'): a.get('content') for tag, a in page.tags if tag == 'meta'}
            self.assertEqual(metas['robots'], 'noindex, follow')
            self.assertFalse(any(tag == 'link' and a.get('rel') == 'canonical' for tag, a in page.tags))
            for tag, attrs in page.tags:
                for key in ('src', 'href'):
                    if key in attrs:
                        self.assertTrue(attrs[key].startswith('/'), (tag, attrs[key]))
            self.assertEqual(len(hashes(output)), len(build.public_files()))
            asset_versions(output)
            previous = hashes(output)
            build.build(offline=True, output=output)
            self.assertEqual(previous, hashes(output))
            (output / 'private.txt').write_text('keep')
            with self.assertRaises(ValueError):
                build.build(offline=True, output=output)
            self.assertEqual((output / 'private.txt').read_text(), 'keep')

    def test_metadata_escapes_attributes_and_structured_data_script_boundaries(self):
        unsafe = '</script><script>alert("x")</script> & \"quoted\" \u2028'
        source = metadata('index.html', unsafe, unsafe, schema={'name': unsafe})
        page = Content(source)
        scripts = [(tag, attrs) for tag, attrs in page.tags if tag == 'script']
        self.assertEqual(scripts, [('script', {'type': 'application/ld+json'})])
        self.assertNotIn('<title></script>', source)
        self.assertIn('&lt;/script&gt;', source)
        encoded = re.search(r'<script type="application/ld\+json">(.*?)</script>', source, re.S).group(1)
        self.assertEqual(json.loads(encoded), {'name': unsafe})
        self.assertNotIn('<', encoded)
        self.assertNotIn('\u2028', encoded)
        self.assertEqual(json.loads(json_script({'x': unsafe}).split('>', 1)[1].rsplit('</script>', 1)[0]), {'x': unsafe})

    def test_asset_urls_are_deterministic_and_only_changed_content_is_invalidated(self):
        with tempfile.TemporaryDirectory() as directory:
            website = Path(directory) / 'website'
            shutil.copytree(WEBSITE, website)
            output = Path(directory) / 'site'
            with patch('build.WEBSITE', website):
                build.build(offline=True, output=output)
                before = hashes(output)
                versions = asset_versions(output)
                self.assertTrue(versions)
                css_pages = {route for route, url in versions if Path(url).name == 'site.css'}
                self.assertEqual(css_pages, {'index.html', '404.html', 'docs/index.html', *(d.route for d in DOCUMENTS)})
                build.version_assets(output)
                self.assertEqual(before, hashes(output), 'Finalization must be idempotent')
                build.build(offline=True, output=output)
                self.assertEqual(before, hashes(output), 'Identical offline builds must be deterministic')
                source = website / 'assets/site.css'
                source.write_text(source.read_text() + '\n/* cache freshness probe */\n')
                build.build(offline=True, output=output)
                changed = asset_versions(output)
                self.assertEqual(versions.keys(), changed.keys())
                for key, previous in versions.items():
                    if key[1].endswith('/site.css'):
                        self.assertNotEqual(previous, changed[key], key)
                    else:
                        self.assertEqual(previous, changed[key], key)
                self.assertEqual(set(hashes(output)), set(build.public_files()))
                for name in build.STATIC_ASSETS:
                    self.assertEqual((output / 'assets' / name).read_bytes(), (website / 'assets' / name).read_bytes())

    def test_asset_finalization_leaves_external_urls_and_non_asset_content_unchanged(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'site'
            build.build(offline=True, output=output)
            page = output / 'docs/index.html'
            untouched = ('<a href="../assets/site.js">Source link</a>'
                         '<script src="https://example.com/assets/site.js"></script>'
                         '<script src="//example.com/assets/site.js"></script>'
                         '<script>const sample = \'<script src="assets/site.js">\';</script>'
                         '<pre>&lt;script src="assets/site.js"&gt;</pre>'
                         '<link rel="icon" href="../assets/site.css">'
                         '<script src="../assets/not-allowlisted.js"></script>')
            page.write_text(page.read_text() + untouched +
                            '<script src="../assets/site.js?old=1#probe"></script>')
            build.version_assets(output)
            rewritten = page.read_text()
            self.assertIn(untouched, rewritten)
            digest = hashlib.sha256((output / 'assets/site.js').read_bytes()).hexdigest()[:16]
            self.assertIn(f'<script src="../assets/site.js?v={digest}#probe"></script>', rewritten)
            build.version_assets(output)
            self.assertEqual(rewritten, page.read_text())

    def test_canonical_edit_refreshes_html_and_search_on_every_build(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory) / 'repository'
            shutil.copytree(REPO / 'docs', repo / 'docs')
            (repo / 'examples').mkdir()
            for name in build.EXAMPLE_PROJECTS:
                shutil.copyfile(REPO / 'examples' / name, repo / 'examples' / name)
            doc = repo / 'docs/user-guide.md'
            first = 'Canonical freshness firstmarker'
            second = 'Canonical freshness secondmarker'
            doc.write_text(doc.read_text() + '\n## Freshness probe\n\n' + first + '\n')
            output = repo / '_site'
            build.build(offline=True, repository_root=repo)
            for relative in ('docs/user-guide/index.html', 'assets/search-index.js'):
                self.assertIn(first, (output / relative).read_text())
            before_versions = asset_versions(output)
            doc.write_text(doc.read_text().replace(first, second))
            build.build(offline=True, repository_root=repo)
            for relative in ('docs/user-guide/index.html', 'assets/search-index.js'):
                self.assertIn(second, (output / relative).read_text())
                self.assertNotIn(first, (output / relative).read_text())
            after_versions = asset_versions(output)
            for key, previous in before_versions.items():
                if key[1].endswith('/search-index.js'):
                    self.assertNotEqual(previous, after_versions[key], key)
                else:
                    self.assertEqual(previous, after_versions[key], key)

    def test_api_failure_or_missing_canonical_source_preserves_prior_output(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory) / 'repository'
            shutil.copytree(REPO / 'docs', repo / 'docs')
            (repo / 'examples').mkdir()
            for name in build.EXAMPLE_PROJECTS:
                shutil.copyfile(REPO / 'examples' / name, repo / 'examples' / name)
            output = repo / '_site'
            build.build(offline=True, repository_root=repo)
            previous, cache = hashes(output), (WEBSITE / 'release.json').read_bytes()
            invalid = copy.deepcopy(FIXTURE)
            invalid['assets'].pop()
            for fetcher in (lambda: invalid, lambda: (_ for _ in ()).throw(URLError('offline'))):
                with self.assertRaises((ValueError, OSError)):
                    build.build(repository_root=repo, release_fetcher=fetcher)
                self.assertEqual(previous, hashes(output))
                self.assertEqual(cache, (WEBSITE / 'release.json').read_bytes())
            (repo / 'docs/mcp.md').unlink()
            with self.assertRaises(OSError):
                build.build(offline=True, repository_root=repo)
            self.assertEqual(previous, hashes(output))

    def test_normal_build_refreshes_only_validated_public_cache(self):
        with tempfile.TemporaryDirectory() as directory, patch('build.atomic_text') as write:
            output = Path(directory) / 'site'
            result = build.build(output=output, release_fetcher=lambda: copy.deepcopy(FIXTURE))
            self.assertEqual(result['version'], '0.1.3')
            cached = json.loads(write.call_args.args[1])
            self.assertEqual(cached['release'], validate_release(FIXTURE).payload)
            self.assertEqual(len(cached['release']['assets']), 7)
            self.assertEqual(set(hashes(output)), set(build.public_files()))

    def test_output_never_replaces_sources_arbitrary_files_or_symlinks(self):
        for destination in (REPO, REPO / 'docs', WEBSITE, WEBSITE / 'assets', REPO / 'tests'):
            with self.assertRaises(ValueError):
                build.build(offline=True, output=destination)
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / 'existing'
            target.mkdir()
            private = target / 'important.txt'
            private.write_text('keep this')
            with self.assertRaises(ValueError):
                build.build(offline=True, output=target)
            self.assertEqual(private.read_text(), 'keep this')
            link = Path(directory) / 'symlink'
            link.symlink_to(target, target_is_directory=True)
            with self.assertRaises(ValueError):
                build.build(offline=True, output=link)
            self.assertEqual(private.read_text(), 'keep this')

    def test_provenance_uses_commit_only_for_verified_clean_canonical_docs(self):
        revision = 'a' * 40
        def runner(args, **_kwargs):
            return SimpleNamespace(stdout=revision if 'rev-parse' in args else '')
        with patch('build.subprocess.run', side_effect=runner):
            self.assertEqual(build.source_provenance(REPO, {})[0], revision)
            self.assertEqual(build.source_provenance(REPO, {'GITHUB_SHA': 'b' * 40})[0], 'main')
        def dirty(args, **_kwargs):
            return SimpleNamespace(stdout=revision if 'rev-parse' in args else ' M docs/user-guide.md' if 'status' in args else '')
        with patch('build.subprocess.run', side_effect=dirty):
            self.assertEqual(build.source_provenance(REPO, {})[0], 'main')
        with patch('build.subprocess.run', side_effect=OSError('no git')):
            self.assertEqual(build.source_provenance(REPO, {})[0], 'main')

    def test_worked_examples_are_local_downloads_and_match_canonical_projects(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'site'
            build.build(offline=True, output=output)
            home = (output / 'index.html').read_text()
            for family, tutorial in [('planetary', 'planetary-gear-generator'), ('cycloidal', 'cycloidal-drive-generator')]:
                name = family + '-browser-guide.config.json'
                self.assertEqual((output / 'examples' / name).read_bytes(), (REPO / 'examples' / name).read_bytes())
                project = json.loads((output / 'examples' / name).read_text())
                self.assertEqual(project['family'], family)
                self.assertEqual(project['format'], 'solidcraft-riduttori/1')
                self.assertEqual(project['parameters']['input_rpm'], 60)
                page = Content((output / 'docs/tutorials' / tutorial / 'index.html').read_text())
                downloads = [attrs for tag, attrs in page.tags if tag == 'a' and 'download' in attrs]
                self.assertEqual(len(downloads), 1)
                self.assertEqual(downloads[0]['download'], name)
                self.assertIn('docs/tutorials/' + tutorial + '/', home)
                self.assertEqual((output / 'assets' / (family + '-guide.svg')).read_bytes(), (WEBSITE / 'assets' / (family + '-guide.svg')).read_bytes())
            self.assertIn('Free, <strong>open-source gear and reducer generator.', home)
            self.assertIn('Set dimensions, preview motion and export STEP or STL.', home)
            build.validate_output(output)

    def test_home_and_browser_social_previews_match_workspace_png(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'site'
            build.build(offline=True, output=output, web_runtime_dir=self.runtime)
            png = (output / 'assets/workspace.png').read_bytes()
            self.assertEqual(png[12:16], b'IHDR')
            width, height = struct.unpack_from('>II', png, 16)
            self.assertEqual(IMAGE, ORIGIN + '/assets/workspace.png?v=' + hashlib.sha256(png).hexdigest()[:16])
            expected = (
                ('property', 'og:image', IMAGE),
                ('property', 'og:image:alt', IMAGE_ALT),
                ('property', 'og:image:width', str(width)),
                ('property', 'og:image:height', str(height)),
                ('name', 'twitter:image', IMAGE),
                ('name', 'twitter:image:alt', IMAGE_ALT),
            )
            for route in ('index.html', 'app/index.html'):
                page = Content((output / route).read_text(encoding='utf-8'))
                for attr, key, value in expected:
                    with self.subTest(route=route, meta=key):
                        contents = [a.get('content') for tag, a in page.tags if tag == 'meta' and a.get(attr) == key]
                        self.assertEqual(contents, [value])

    def test_browser_metadata_keeps_source_version_separate_from_desktop_release(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'site'
            with patch.object(build, 'load_cache', return_value=validate_release(FIXTURE)):
                build.build(offline=True, output=output)
            self.assertEqual((output / 'app/index.html').read_bytes(), (REPO / 'webapp/index.html').read_bytes())
            app = Content((output / 'app/index.html').read_text())
            canonical_links = [a['href'] for tag, a in app.tags if tag == 'link' and a.get('rel') == 'canonical']
            self.assertEqual(canonical_links, ['https://ratiolab.dev/app/'])
            home = (output / 'index.html').read_text()
            graph = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', home, re.S)[1])['@graph']
            kinds = {item['@type']: item for item in graph}
            self.assertEqual(kinds['SoftwareApplication']['softwareVersion'], '0.1.3')
            source_version = json.loads((REPO / 'src/ratiolab_resources/version.json').read_text())['release']
            self.assertEqual(kinds['WebApplication']['softwareVersion'], source_version)
            self.assertNotEqual(source_version, '0.1.3')



class WebAppBuildTests(ComposedSiteFixture):
    def test_real_builder_composes_exact_nested_bundle_without_rewriting_hashes(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'site'
            build.build(offline=True, output=output, web_runtime_dir=self.runtime)
            manifest = webapp_build.validate_bundle(output / 'app')
            self.assertEqual(manifest['runtime_mode'], 'selfhost')
            self.assertEqual(set(manifest['files']), set(webapp_build.APP_FILES) - {'bundle-manifest.json'})
            self.assertEqual((output / 'app/index.html').read_bytes(), (self.web_root / 'webapp/index.html').read_bytes())
            self.assertEqual((output / '_headers').read_text(), webapp_build.HEADERS)
            self.assertIn('/app/*\n  Cache-Control: no-store', webapp_build.HEADERS)
            self.assertIn('Content-Type: application/wasm', webapp_build.HEADERS)
            build.validate_output(output)  # Includes nested app styles, imports' entry point and fragments.
            for name in ('app.js', 'engine-client.js', 'worker.js'):
                source = (output / 'app' / name).read_text()
                for relative in re.findall(r"(?:from |import\(|new URL\()['\"](\./[^'\"]+)['\"]", source):
                    self.assertTrue((output / 'app' / relative).exists(), relative)
            archive = Path(directory) / 'site.zip'
            build.package_site(output, archive)
            from zipfile import ZipFile
            with ZipFile(archive) as package:
                self.assertEqual(set(package.namelist()), set(build.public_files()))
                self.assertEqual(package.read('app/bundle-manifest.json'), (output / 'app/bundle-manifest.json').read_bytes())

    def test_offline_missing_corrupt_and_symlink_runtime_preserve_output_and_cache(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'site'
            build.build(offline=True, output=output)
            previous = hashes(output)
            cache = Path(directory) / 'runtime'
            shutil.copytree(self.runtime, cache)
            target = cache / 'pyodide.mjs'
            original = target.read_bytes()
            with patch('urllib.request.build_opener', side_effect=AssertionError('offline must not fetch')):
                for state in ('missing', 'corrupt', 'symlink'):
                    target.unlink()
                    if state == 'corrupt':
                        target.write_bytes(b'edited')
                    elif state == 'symlink':
                        target.symlink_to(self.runtime / target.name)
                    with self.assertRaises(ValueError):
                        build.build(offline=True, output=output, web_runtime_dir=cache)
                    self.assertEqual(hashes(output), previous)
                    if target.is_symlink():
                        self.assertTrue(target.is_symlink())
                    elif state == 'corrupt':
                        self.assertEqual(target.read_bytes(), b'edited')
                    if target.exists() or target.is_symlink():
                        target.unlink()
                    target.write_bytes(original)
                with self.assertRaises(ValueError):
                    build.build(offline=True, output=output, web_runtime_dir=Path(directory) / 'absent')
            self.assertFalse((Path(directory) / 'absent').exists())

    def test_normal_default_cache_fetches_pins_and_explicit_cache_never_downloads(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'site'
            expected = hashes(self.runtime)
            target = self.runtime / 'pyodide.mjs'
            data = target.read_bytes()
            target.unlink()
            class Response(io.BytesIO):
                pass
            class Opener:
                def open(inner, url, timeout):
                    self.assertEqual(url, 'https://cdn.jsdelivr.net/pyodide/v314.0.7/full/pyodide.mjs')
                    return Response(data)
            try:
                with patch('urllib.request.build_opener', return_value=Opener()) as opener, patch('build.atomic_text'):
                    build.build(output=output, release_fetcher=lambda: FIXTURE)
                    self.assertEqual(opener.call_count, 1)
                self.assertEqual(hashes(self.runtime), expected)
                target.unlink()
                with patch('urllib.request.build_opener', side_effect=AssertionError('explicit cache must not fetch')):
                    with self.assertRaises(ValueError):
                        build.build(offline=True, output=output)
                    with patch('build.atomic_text'), self.assertRaises(ValueError):
                        build.build(output=output, release_fetcher=lambda: FIXTURE, web_runtime_dir=self.runtime)
            finally:
                target.write_bytes(data)

    def test_corrupt_manifest_unknown_app_files_symlinks_and_directories_are_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            baseline = Path(directory) / 'baseline'
            build.build(offline=True, output=baseline)
            for mutation in ('file', 'directory', 'symlink', 'edited', 'hash', 'missing', 'extra-manifest', 'runtime-forged-hash'):
                output = Path(directory) / mutation
                shutil.copytree(baseline, output)
                if mutation == 'file':
                    (output / 'app/private.txt').write_text('keep')
                elif mutation == 'directory':
                    (output / 'app/private').mkdir()
                elif mutation == 'symlink':
                    (output / 'app/app.css').unlink()
                    (output / 'app/app.css').symlink_to(baseline / 'app/app.css')
                elif mutation == 'edited':
                    (output / 'app/app.css').write_text('edited')
                elif mutation == 'missing':
                    (output / 'app/runtime/pyodide.mjs').unlink()
                elif mutation == 'runtime-forged-hash':
                    path = output / 'app/runtime/pyodide.mjs'
                    path.write_bytes(b'wrong runtime')
                    manifest_path = output / 'app/bundle-manifest.json'
                    manifest = json.loads(manifest_path.read_text())
                    manifest['files']['runtime/pyodide.mjs'] = dict(size=path.stat().st_size, sha256=hashlib.sha256(path.read_bytes()).hexdigest())
                    manifest_path.write_text(json.dumps(manifest))
                else:
                    path = output / 'app/bundle-manifest.json'
                    manifest = json.loads(path.read_text())
                    manifest['files']['app.js' if mutation == 'hash' else '../private'] = dict(size=0, sha256='0' * 64)
                    path.write_text(json.dumps(manifest))
                before = hashes(output)
                with self.assertRaises(ValueError):
                    build.build(offline=True, output=output)
                self.assertEqual(hashes(output), before)

    @unittest.skipUnless(hasattr(os, 'mkfifo'), 'FIFO files require POSIX')
    def test_nonregular_website_entry_is_rejected_without_removing_it(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'site'
            build.build(offline=True, output=output)
            fifo = output / 'private-pipe'
            os.mkfifo(fifo)
            previous = hashes(output)
            with self.assertRaises(ValueError):
                build.validate_output(output)
            with self.assertRaises(ValueError):
                build.build(offline=True, output=output)
            self.assertTrue(fifo.exists())
            self.assertFalse(fifo.is_file())
            self.assertEqual(hashes(output), previous)

    def test_failed_composition_preserves_previous_site_and_release_cache(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'site'
            build.build(offline=True, output=output)
            before, cache = hashes(output), (WEBSITE / 'release.json').read_bytes()
            with patch('build.compose_app', side_effect=ValueError('composition failed')):
                with self.assertRaises(ValueError):
                    build.build(output=output, release_fetcher=lambda: FIXTURE)
            self.assertEqual(hashes(output), before)
            self.assertEqual((WEBSITE / 'release.json').read_bytes(), cache)
            self.assertEqual({p.name for p in Path(directory).iterdir()}, {'site'})

    def test_legacy_site_without_app_upgrades_and_parent_symlink_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'site'
            build.build(offline=True, output=output)
            shutil.rmtree(output / 'app')
            (output / '_headers').unlink()
            build.build(offline=True, output=output)
            webapp_build.validate_bundle(output / 'app')
            link = Path(directory) / 'parent-link'
            link.symlink_to(Path(directory), target_is_directory=True)
            with self.assertRaises(ValueError):
                build.build(offline=True, output=link / 'site')


if __name__ == '__main__':
    unittest.main()
