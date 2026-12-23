import unittest
from tools.documented_browser_entry import recognize


DOC=b"""# Spectrum Mixer

[Open Spectrum Mixer](https://Alice.github.io/SpectrumMixer/).

Open docs/index.html directly in your browser.

Deploy the GitHub Pages site using the /docs folder.
"""

APP=b"""<!doctype html>
<head><title>Spectrum Mixer</title>
<link rel="stylesheet" href="https://static.invalid/style.css">
</head><body><h1>Spectrum Mixer</h1>
<input type="range" aria-label="Color count">
<button type="button">Generate colors</button>
<script src="./scripts/app.js" type="module"></script></body>
"""


class DocsEvidenceTest(unittest.TestCase):
    def test_deployed_path_is_not_runtime_admission(self):
        asked=[]
        def read(path):
            asked.append(path)
            return {'docs/index.html':APP,'docs/scripts/app.js':b'export const app=1;'}[path]
        r=recognize('Alice/SpectrumMixer',DOC,['docs/index.html'],read)
        self.assertFalse(r['docs/index.html']['runtimeReadinessProved'])
        self.assertEqual(asked,['docs/index.html','docs/scripts/app.js'])
        self.assertEqual(r['docs/index.html']['nativeControlCount'],2)

    def test_mismatch_shell_and_library_demo_selector(self):
        demos=b"\n## Examples\n[Demo One](examples/a)\n[Demo Two](examples/b)\n[Demo Three](examples/c)\n"
        cases=(
            ('Bob/SpectrumMixer',DOC,APP,b'function demo(){}'),
            ('Alice/SpectrumMixer',DOC.replace(b'github.io/',b'github.io.evil/'),APP,b'x'),
            ('Alice/SpectrumMixer',DOC.replace(b'Open docs/index.html',b'Do not open docs/index.html'),APP,b'x'),
            ('Alice/SpectrumMixer',DOC.replace(b'/docs folder',b'other folder'),APP,b'x'),
            ('Alice/SpectrumMixer',DOC+demos,APP,b'x'),
            ('Alice/SpectrumMixer',DOC,APP.replace(b'<title>Spectrum Mixer',b'<title>API Reference'),b'x'),
            ('Alice/SpectrumMixer',DOC,APP.replace(b'<title>Spectrum Mixer',b'<title>Vite App'),b'x'),
            ('Alice/SpectrumMixer',DOC,APP.replace(b'<input type="range"',b'<input type="password"'),b'x'),
            ('Alice/SpectrumMixer',DOC,APP,None),
            ('Alice/SpectrumMixer',DOC,APP.replace(b'<button type',b'<template><button type').replace(b'</button>',b'</button></template>'),b'x'),
        )
        for repo,readme,html,module in cases:
            with self.subTest(repo=repo,readme=readme[:50],html=html[:60],module=module):
                p={'docs/index.html':html,'docs/scripts/app.js':module}
                self.assertEqual(recognize(repo,readme,['docs/index.html'],p.get),{})
