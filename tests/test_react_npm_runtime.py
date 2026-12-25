import base64
from copy import deepcopy
import gzip
from hashlib import sha512
from io import BytesIO
import json
import os
from pathlib import Path
import tarfile
import tempfile
import time
from unittest import TestCase,mock

from tools import browser_vendor, browser_vendor_link, offline_react as offline, react_npm_runtime as runtime


VERSIONS={'react':'19.8.31','react-dom':'19.8.31','scheduler':'0.27.7'}
DEP={'react':'^19.8.31','react-dom':'^19.8.31'}
HYPOTHETICAL_LICENSE=b'MIT License\nPermission is hereby granted, free of charge, to the tester.\n'+ b'Owned test fixture for archival limits.\n'*15


def fixtures(*,change_pkg=None,change_source=None):
    project={'name':'owned-wrapper-fixture','dependencies':dict(DEP)}
    lock={'lockfileVersion':3,'packages':{'':{'dependencies':dict(DEP)}}}
    data={}
    for name,v in VERSIONS.items():
        manifest={'name':name,'version':v,'license':'MIT'}
        if name=='react-dom':
            manifest['dependencies']={'scheduler':'^0.27.0'}
            manifest['peerDependencies']={'react':'^19.8.0'}
        if change_pkg:change_pkg(name,manifest)
        output=BytesIO()
        with tarfile.open(fileobj=output,mode='w') as t:
            members={'package/LICENSE':HYPOTHETICAL_LICENSE,'package/package.json':json.dumps(manifest).encode()}
            for k,(pkg,path,deps) in runtime.MODULES.items():
                if pkg!=name:continue
                source=''.join('const v'+str(i)+'=require('+json.dumps(d)+');\n' for i,d in enumerate(deps))
                source+=''.join('exports.'+item+'=1;\n' for item in sorted(runtime.REQUIRED[k]))
                src=source.encode('ascii')
                if change_source:src=change_source(k,src)
                members['package/'+path]=src
            for n,content in members.items():
                member=tarfile.TarInfo(n);member.size=len(content)
                t.addfile(member,BytesIO(content))
        tar=gzip.compress(output.getvalue(),mtime=0)
        data[name]=tar
        edge={'dependencies':{'scheduler':'^0.27.0'}} if name=='react-dom' else {}
        lock['packages']['node_modules/'+name]=dict(version=v,resolved=f'https://registry.npmjs.org/{name}/-/{name}-{v}.tgz',
            integrity='sha512-'+base64.b64encode(sha512(tar).digest()).decode('ascii'),**edge)
    return project,lock,data


class ExactLocalReactRuntime(TestCase):
    def test_lock_profile_is_a_common_version_contract_not_a_relaxation(self):
        proj,lock,_=fixtures()
        self.assertEqual(runtime.version_profile(lock['packages'],proj['dependencies']),VERSIONS)
        variations=(
            ('node_modules/react','version','19.8.0-next'),
            ('node_modules/react-dom','version','19.8.34'),
            ('node_modules/scheduler','version','0.30.0'),
            ('node_modules/react','link',True),
            ('node_modules/react','dev',True),
            ('node_modules/react-dom','dependencies',{'not-scheduler':'0.27.7'}),
        )
        for slot,key,value in variations:
            with self.subTest(key=key,value=value):
                once=deepcopy(lock['packages']);once[slot][key]=value
                self.assertIsNone(runtime.version_profile(once,DEP))
        once=deepcopy(lock['packages']);once['node_modules/react-dom/node_modules/scheduler']={}
        self.assertIsNone(runtime.version_profile(once,DEP))
        self.assertIsNone(runtime.version_profile(lock['packages'],dict(DEP,react='^18.2.0')))
        files={'package.json':json.dumps(proj).encode(),'package-lock.json':json.dumps(lock).encode()}
        facts,(v,home,source),_,_=offline._package('',files,files.__contains__)
        self.assertEqual(facts['runtimePackageBinding'],'exact-official-react19-runtime')
        self.assertEqual(v,VERSIONS)
        self.assertIsNone(home)
        self.assertFalse(source)
        files["yarn.lock"]=b"duplicate lock"
        with self.assertRaises(offline.Unsupported):offline._package('',files,files.__contains__)

    def test_official_exact_packages_are_rehydrated_without_network_in_capture(self):
        owned=Path(__file__).resolve().parents[1]/'workbench'/'tmp'
        proj,lock,tars=fixtures()
        pinned_asts=offline._ast_tool()
        if os.name!='nt' or not owned.is_dir() or not pinned_asts:self.skipTest('needs the trusted Windows AST tool')
        with tempfile.TemporaryDirectory(dir=owned) as folder, mock.patch.object(browser_vendor_link,'CACHE',Path(folder).resolve()), \
             mock.patch.object(browser_vendor,'fetch_official',side_effect=lambda pin:tars[pin.name]) as fetch:
            flags=dict(binary=None,deadline=time.monotonic()+40,transform=lambda _,pure,*more:pure)
            with self.assertRaisesRegex(runtime.Refused,'trusted_pin_download'):
                runtime.build(lock,proj,VERSIONS,allow_registry=False,**flags)
            self.assertEqual(fetch.call_count,0)
            made,source=runtime.build(lock,proj,VERSIONS,allow_registry=True,**flags)
            self.assertEqual(fetch.call_count,3)
            self.assertEqual(len(source['officialPackages']),3)
            self.assertFalse(source['authorInstallScriptsExecuted'])
            self.assertFalse(source['ranDependenciesOnHost'])
            self.assertIn(b'function(module,exports,require,process)',made['react-runtime.mjs'])
            self.assertIn(b'},undefined)',made['react-runtime.mjs'])
            self.assertTrue(all(b'./react-runtime.mjs' in data for key,data in made.items() if key!='react-runtime.mjs'))
            reused,second=runtime.build(lock,proj,VERSIONS,allow_registry=False,**flags)
            self.assertEqual(made,reused)
            self.assertEqual(source['sharedReactRuntimeSha256'],second['sharedReactRuntimeSha256'])
            self.assertEqual(fetch.call_count,3)
            tampered=deepcopy(lock);tampered['packages']['node_modules/react']['resolved']='https://example.invalid/react.tgz'
            with self.assertRaisesRegex(runtime.Refused,'official_npm_registry_only'):
                runtime.build(tampered,proj,VERSIONS,allow_registry=True,**flags)
            self.assertEqual(fetch.call_count,3)

    def test_verified_layout_rejects_new_or_unknown_require_before_transformation(self):
        sources={}
        for k,(pkg,p,deps) in runtime.MODULES.items():
            sources.setdefault(pkg,{})[p]=b'fixture'
        names={k:sorted(runtime.REQUIRED[k]) for k in runtime.MODULES}
        items=iter(runtime.MODULES)
        def changed(data,deadline):
            key=next(items)
            return {'requires':list(runtime.MODULES[key][2])+(['outside'] if key=='react-dom' else []),'exports':names[key]}
        minify=mock.Mock()
        with self.assertRaisesRegex(runtime.Refused,'dependencies_or_exports_changed'):
            runtime.wrap_sources(sources,{k:HYPOTHETICAL_LICENSE for k in VERSIONS},[],shape=changed,minify=minify,
                                 deadline=time.monotonic()+10)
        minify.assert_not_called()
