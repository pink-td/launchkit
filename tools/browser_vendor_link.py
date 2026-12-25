"""Offline React runtime dependency graph. Only a trusted preflight can fill it.

The browser worker merely hydrates already-pinned cached public package bytes.
No dependency installs, lifecycle scripts, package config scripts, or host ESM.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import time
from urllib.error import URLError

ROOT=Path(__file__).resolve().parents[1]
CACHE=ROOT/'workbench'/'npm-browser-cache-v1'
MAX_TAR=6*1024*1024
MAX_TARS=16
MAX_TOTAL=22*1024*1024


class LinkRejected(ValueError):
    pass


def _inside(p):
    if not p.is_absolute() or not p.is_relative_to(ROOT) or p.resolve()!=p:
        raise LinkRejected('cache_must_be_inside_the_copy')
    for q in (p,*p.parents):
        if not q.is_relative_to(ROOT):break
        if q.is_symlink() or getattr(q,'is_junction',lambda:False)():
            raise LinkRejected('cache_reparse_path_not_allowed')
    return p


def _integrity(raw):
    if not isinstance(raw,str) or not re.fullmatch(r'sha512-[A-Za-z0-9+/]{86}==',raw):
        raise LinkRejected('npm_package_must_have_sha512_lock_integrity')
    try:dec=base64.b64decode(raw[7:],validate=True)
    except binascii.Error:raise LinkRejected('invalid_npm_lock_integrity') from None
    if len(dec)!=64 or base64.b64encode(dec).decode('ascii')!=raw[7:]:
        raise LinkRejected('invalid_npm_lock_integrity')
    return dec.hex()


class BrowserLink:
    def __init__(self,raw_lock,dependencies,*,allow_registry=False,allow_cjs=False,verify_esm_comments=None):
        from tools.browser_vendor import LockedBrowserPackages
        self.allow_registry=allow_registry is True
        self.graph=LockedBrowserPackages(raw_lock,dependencies,allow_cjs=allow_cjs,verify_esm_comments=verify_esm_comments)
        self.loaded={};self.size=0

    def _load(self,pin):
        digest=_integrity(pin.integrity)
        slot=pin.slot
        if slot in self.loaded:
            if self.loaded[slot]!=digest:raise LinkRejected('inconsistent_locked_package')
            return
        if len(self.loaded)>=MAX_TARS:raise LinkRejected('browser_package_count_budget')
        file=_inside(CACHE/(digest+'.tgz'))
        if file.is_file():
            if not 0<file.stat().st_size<=MAX_TAR:raise LinkRejected('cached_browser_package_size')
            with file.open('rb') as stream:data=stream.read(MAX_TAR+1)
        elif self.allow_registry:
            from tools.browser_vendor import fetch_official
            for attempt in range(2):
                try:
                    data=fetch_official(pin);break
                except (URLError,ConnectionResetError,TimeoutError) as exc:
                    if attempt:raise LinkRejected('official_npm_connection_failed') from None
                    time.sleep(.4)
        else:
            raise LinkRejected('browser_package_requires_trusted_pin_download')
        if not isinstance(data,bytes) or not 0<len(data)<=MAX_TAR or self.size+len(data)>MAX_TOTAL:
            raise LinkRejected('browser_package_bytes_budget')
        if hashlib.sha512(data).hexdigest()!=digest:raise LinkRejected('browser_package_integrity_mismatch')
        self.graph.prime(pin,data)
        if not file.is_file() and self.allow_registry:
            _inside(CACHE).mkdir(exist_ok=True)
            tmp=_inside(CACHE/('npm-'+secrets.token_hex(12)+'.part'))
            with tmp.open('xb') as fp:
                try:fp.write(data)
                except OSError:pass
            try:
                if tmp.stat().st_size!=len(data):raise LinkRejected('browser_package_cache_write_incomplete')
                try:os.link(tmp,file)
                except FileExistsError:pass
            finally:
                if tmp.is_file():tmp.unlink()
        self.size+=len(data);self.loaded[slot]=digest

    def _react_production_archive(self,pin):
        # Only the dedicated React runtime recipe can request one of these
        # three exact official archives, including a >256 KiB DOM member.
        # Keep the ordinary package resolver's module limit unchanged.
        if (pin.name not in ("react","react-dom","scheduler") or pin.slot!="node_modules/"+pin.name or
                self.graph._pin(pin.slot,pin.name)!=pin):
            raise LinkRejected("unbound_react_runtime_package")
        self._load(pin)
        file=_inside(CACHE/(_integrity(pin.integrity)+".tgz"))
        info=file.lstat()
        if (not 0<info.st_size<=MAX_TAR or file.is_symlink() or
                getattr(info,"st_file_attributes",0)&0x400 or info.st_nlink!=1):
            raise LinkRejected("invalid_react_runtime_cache_archive")
        with file.open("rb") as f:raw=f.read(MAX_TAR+1)
        if len(raw)!=info.st_size or hashlib.sha512(raw).hexdigest()!=_integrity(pin.integrity):
            raise LinkRejected("browser_package_integrity_mismatch")
        return raw,self.graph._packages[pin.slot]

    def resolve(self,spec,importer=None):
        pin=self.graph.plan(spec,importer)
        self._load(pin)
        return self.graph.resolve(spec,importer)

    def relative(self,importer,spec):
        return self.graph.relative(importer,spec)

    def star_sources(self,importer,paths):
        return self.graph.star_sources(importer,paths)

    def declared_side_effect_free(self,importer):
        return self.graph.declared_side_effect_free(importer)

    def receipt(self):
        return self.graph.receipt()


def virtual_name(module):
    locator=str(module.pin.slot)+'\x00'+module.path+'\x00'+module.sha256
    return 'dependency-'+hashlib.sha256(locator.encode('utf8')).hexdigest()[:24]+'.mjs'
