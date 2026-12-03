import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

SCRIPTS = Path(__file__).resolve().parents[1]


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


central = load('central', 'publish-central.py')


class CentralTests(unittest.TestCase):
    def test_validate_bundle_then_reject_tampering(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'repo'
            artifact = root / 'ch/netplus/tv/compose/ui/ui/1.0/ui-1.0.pom'
            artifact.parent.mkdir(parents=True)
            artifact.write_text('<project/>')
            Path(str(artifact) + '.asc').write_text('-----BEGIN PGP SIGNATURE-----\ntest')
            for algorithm in ('md5', 'sha1'):
                Path(str(artifact) + '.' + algorithm).write_text(hashlib.new(algorithm, artifact.read_bytes()).hexdigest())
            self.assertEqual(Path(str(artifact) + '.sha1').read_text().strip(), hashlib.sha1(artifact.read_bytes()).hexdigest())
            def pack():
                archive = Path(tmp) / 'bundle.zip'
                with zipfile.ZipFile(archive, 'w') as z:
                    for f in root.rglob('*'):
                        if f.is_file():
                            z.write(f, f.relative_to(root))
                return archive
            central.validate_bundle(pack())
            artifact.write_text('modified after signing')
            with self.assertRaisesRegex(ValueError, 'Checksum mismatch'):
                central.validate_bundle(pack())

    def test_missing_signature_prevents_upload(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / 'bundle.zip'
            with zipfile.ZipFile(archive, 'w') as z:
                z.writestr('ch/netplus/tv/a/1/a-1.pom', '<project/>')
            with self.assertRaisesRegex(ValueError, 'Missing companion'):
                central.validate_bundle(archive)

    def test_waits_for_published_not_just_validated(self):
        states = iter(['VALIDATED', 'PUBLISHING', 'PUBLISHED'])
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / 'status.json'
            central.wait_for_publish('id', 'token', 30, report,
                request_fn=lambda *args: json.dumps({'deploymentState': next(states)}),
                sleep=lambda seconds: None)
            self.assertEqual(json.loads(report.read_text())['deploymentState'], 'PUBLISHED')

    def test_failed_deployment_is_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(RuntimeError, 'validation failed'):
                central.wait_for_publish('id', 'token', 30, Path(tmp) / 'status.json',
                    request_fn=lambda *args: '{"deploymentState":"FAILED","errors":{"pom":"invalid"}}')

    def test_credentials_only_go_to_stdin(self):
        with patch.object(central.subprocess, 'run') as run:
            run.return_value = subprocess.CompletedProcess([], 0, stdout='ok', stderr='')
            self.assertEqual(central.request('/status?id=id', 'secret-token'), 'ok')
            command = run.call_args.args[0]
            self.assertNotIn('secret-token', ' '.join(command))
            self.assertIn('secret-token', run.call_args.kwargs['input'])
            self.assertNotIn('--retry', command)

    def test_central_entrypoints_refuse_ci(self):
        import os
        env = dict(os.environ, CI='true')
        for args in ([ 'bash', str(SCRIPTS / 'release-central.sh')],
                     ['python3', str(SCRIPTS / 'publish-central.py'), '--bundle', 'unused.zip']):
            result = subprocess.run(args, env=env, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('manual only', result.stderr)


class PublishSetTests(unittest.TestCase):
    def ledger(self, tmp, extra_library, revision=0):
        libs = {k: {'jetbrainsVersion': v} for k, v in (
            ('COMPOSE', '1.12.0'), ('COMPOSE_MATERIAL3', '1.12.0-alpha03'),
            ('COMPOSE_MATERIAL3_ADAPTIVE', '1.3.0-beta02'), ('NAVIGATION', '2.10.0-alpha02'),
            ('NAVIGATION_3', '1.2.0-alpha04'), ('NAVIGATION_EVENT', '1.1.0'),
            (extra_library, '1.5.1'))}
        artifacts = [
            {'group': 'org.jetbrains.compose.runtime', 'artifact': 'runtime', 'version': '1.12.0',
             'library': 'COMPOSE', 'tvos': {'usable': [], 'advertised': []}},
            {'group': 'org.jetbrains.androidx.window', 'artifact': 'window-core', 'version': '1.5.1',
             'library': extra_library, 'tvos': {'usable': ['tvosArm64'], 'advertised': ['tvosArm64']}},
        ]
        path = Path(tmp) / 'ledger.json'
        path.write_text(json.dumps({'cmpVersion': '1.12.0', 'forkRevision': revision,
                                    'libraries': libs, 'artifacts': artifacts}))
        return path

    def run_publish_set(self, ledger):
        return subprocess.run(
            ['python3', str(SCRIPTS / 'publish_set.py'), '--ledger', str(ledger), '--format', 'json',
             '--repo-root', str(SCRIPTS.parent)],
            capture_output=True, text=True)

    def test_ledger_library_left_to_upstream_is_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self.run_publish_set(self.ledger(tmp, 'WINDOW'))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('skipping ledger libraries left to upstream: WINDOW', result.stderr)
            out = json.loads(result.stdout)
            self.assertNotIn('WINDOW', out['versions'])
            self.assertFalse(any('WINDOW' in a for a in out['gradleVersionArgs']))
            reasons = {e['artifact']: e['reason'] for e in out['excluded']}
            self.assertEqual(reasons['window-core'], 'library left to upstream')
            self.assertEqual(reasons['runtime'], 'upstream artifact (upstreamTvosModules)')
            self.assertEqual(out['publish'], [])

    def test_fork_revision_is_published_and_upstream_versions_stay(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self.run_publish_set(self.ledger(tmp, 'WINDOW', revision=2))
            self.assertEqual(result.returncode, 0, result.stderr)
            out = json.loads(result.stdout)
            self.assertEqual(out['versions']['COMPOSE'], '1.12.0')
            self.assertEqual(out['forkVersions']['COMPOSE'], '1.12.0.2')
            self.assertEqual(out['forkVersions']['COMPOSE_MATERIAL3'], '1.12.0-alpha03.2')
            self.assertIn('-Pjetbrains.publication.version.COMPOSE=1.12.0.2', out['gradleVersionArgs'])

    def test_no_fork_revision_publishes_the_upstream_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = json.loads(self.run_publish_set(self.ledger(tmp, 'WINDOW')).stdout)
            self.assertIn('-Pjetbrains.publication.version.COMPOSE=1.12.0', out['gradleVersionArgs'])

    def test_unknown_ledger_library_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self.run_publish_set(self.ledger(tmp, 'FOO'))
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('ledger library FOO is not a key this build registers', result.stderr)


class VersionMappingTests(unittest.TestCase):
    PLUGIN_TABLE = (SCRIPTS.parent / 'tvos' / 'gradle-plugin' / 'src' / 'main' / 'resources' /
                    'ch' / 'netplus' / 'tv' / 'compose' / 'tvos' / 'fork-versions.json')

    def test_only_groups_the_fork_builds_are_mapped(self):
        sys.path.insert(0, str(SCRIPTS))
        import ledger
        table = ledger.version_mappings([{'forkRevision': 3, 'artifacts': [
            {'group': 'org.jetbrains.compose.ui', 'artifact': 'ui', 'version': '1.13.0',
             'tvos': {'usable': []}},
            {'group': 'org.jetbrains.compose.runtime', 'artifact': 'runtime', 'version': '1.13.0',
             'tvos': {'usable': ['tvosArm64']}},
        ]}])
        self.assertEqual(table['mappings'], {'org.jetbrains.compose.ui:1.13.0': '1.13.0.3'})

    def test_plugin_table_matches_the_ledgers(self):
        ledgers = sorted(str(p) for p in (SCRIPTS / 'release-ledger').glob('*.json'))
        result = subprocess.run(
            ['python3', str(SCRIPTS / 'ledger.py'), 'mappings', *ledgers,
             '--out', str(self.PLUGIN_TABLE), '--check'], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)


POM = ('<project><name>n</name><description>d</description><url>u</url><licenses></licenses>'
       '<developers></developers><scm></scm>%s</project>')


class CentralBundleTests(unittest.TestCase):
    def repo(self, tmp):
        """A repository with a klib component, a plugin marker and a snapshot-free layout."""
        repo = Path(tmp) / 'repo'
        lib = repo / 'ch/netplus/tv/compose/ui/ui-tvosarm64/9.9.9-test'
        lib.mkdir(parents=True)
        (lib / 'ui-tvosarm64-9.9.9-test.pom').write_text(POM % '<packaging>klib</packaging>')
        (lib / 'ui-tvosarm64-9.9.9-test.klib').write_bytes(b'klib')
        (lib / 'ui-tvosarm64-9.9.9-test-sources.jar').write_bytes(b'sources')
        (lib / 'maven-metadata-local.xml').write_text('<metadata/>')
        marker = repo / 'ch/netplus/tv/compose-tvos/ch.netplus.tv.compose-tvos.gradle.plugin/9.9.9-test'
        marker.mkdir(parents=True)
        (marker / 'ch.netplus.tv.compose-tvos.gradle.plugin-9.9.9-test.pom').write_text(
            POM % '<packaging>pom</packaging>')
        return repo

    def run_bundle(self, tmp, repo, *extra):
        # A stand-in gpg: the test checks the bundle layout, not a real signature.
        fake_bin = Path(tmp) / 'bin'
        fake_bin.mkdir(exist_ok=True)
        gpg = fake_bin / 'gpg'
        gpg.write_text('#!/bin/sh\nwhile [ $# -gt 2 ]; do [ "$1" = --output ] && out="$2"; shift; done\n'
                       'echo "-----BEGIN PGP SIGNATURE-----" > "$out"\n')
        gpg.chmod(0o755)
        import os
        env = dict(os.environ, PATH='%s:%s' % (fake_bin, os.environ['PATH']), CI='false')
        env.pop('GITHUB_ACTIONS', None)
        return subprocess.run(
            ['python3', str(SCRIPTS / 'central_bundle.py'), '--repo', str(repo),
             '--out', str(Path(tmp) / 'out' / 'bundle.zip'), '--include-published', *extra],
            env=env, capture_output=True, text=True)

    def test_bundle_is_complete_and_accepted_by_the_uploader(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self.run_bundle(tmp, self.repo(tmp))
            self.assertEqual(result.returncode, 0, result.stderr)
            bundle = Path(tmp) / 'out' / 'bundle.zip'
            central.validate_bundle(bundle)
            names = set(zipfile.ZipFile(bundle).namelist())
            base = 'ch/netplus/tv/compose/ui/ui-tvosarm64/9.9.9-test/ui-tvosarm64-9.9.9-test'
            for suffix in ('.pom', '.klib', '-sources.jar', '-javadoc.jar'):
                for side in ('', '.asc', '.md5', '.sha1'):
                    self.assertIn(base + suffix + side, names)
            marker = ('ch/netplus/tv/compose-tvos/ch.netplus.tv.compose-tvos.gradle.plugin/9.9.9-test/'
                      'ch.netplus.tv.compose-tvos.gradle.plugin-9.9.9-test')
            self.assertIn(marker + '.pom.asc', names)
            self.assertNotIn(marker + '-javadoc.jar', names)
            self.assertFalse(any('maven-metadata' in n for n in names))

    def test_incomplete_pom_and_dev_version_are_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = self.repo(tmp)
            bad = repo / 'ch/netplus/tv/koin/koin-compose/1.0.0-dev.1'
            bad.mkdir(parents=True)
            (bad / 'koin-compose-1.0.0-dev.1.pom').write_text('<project/>')
            lib = repo / 'ch/netplus/tv/compose/ui/ui-tvosarm64/9.9.9-test'
            (lib / 'ui-tvosarm64-9.9.9-test.pom').write_text('<project><name>n</name></project>')
            result = self.run_bundle(tmp, repo)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('koin-compose:1.0.0-dev.1: not a release version', result.stderr)
            self.assertIn('ui-tvosarm64:9.9.9-test: POM lacks description', result.stderr)
            self.assertFalse((Path(tmp) / 'out' / 'bundle.zip').exists())

    def test_check_only_signs_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self.run_bundle(tmp, self.repo(tmp), '--check-only')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('2 component(s) to bundle', result.stdout)
            self.assertFalse((Path(tmp) / 'out').exists())


if __name__ == '__main__':
    unittest.main()
