from hashlib import sha1
from io import BytesIO
from time import monotonic
from unittest import TestCase,main
import zlib
from tools import public_git_browser_tree as git


def pkt(data):
    return f"{len(data)+4:04x}".encode("ascii")+data


def stored_object(kind,data):
    n=len(data);first=n&15|kind<<4;n>>=4
    wire=bytes([first|(128 if n else 0)])
    while n:
        q=n&127;n>>=7
        wire+=bytes([q|(128 if n else 0)])
    return wire+zlib.compress(data)


def pack(objects):
    b=b"PACK"+(2).to_bytes(4,"big")+len(objects).to_bytes(4,"big")
    b+=b"".join(stored_object(k,d) for k,d in objects)
    return b+sha1(b).digest()


class Response(BytesIO):
    status=200
    def __init__(self,url,mime,data):
        super().__init__(data)
        self.url=url
        self.headers={"Content-Type":mime,"Content-Length":str(len(data))}
    def geturl(self):
        return self.url


class PublicBrowserTree(TestCase):
    def setUp(self):
        self.tree=b"100644 index.html\x00"+bytes.fromhex("a"*40)
        self.root=git.object_id(b"tree",self.tree)
        self.commit=b"tree "+self.root.encode()+b"\n\nExample commit\n"
        self.rev=git.object_id(b"commit",self.commit)
        self.objects=pack([(1,self.commit),(2,self.tree)])
        self.advertisement=pkt(git.HEADER)+b"0000"+pkt(b"version 2\n")+pkt(b"fetch=shallow filter\n")+pkt(b"object-format=sha1\n")+b"0000"
        self.requests=[]
    def http(self,r,timeout):
        self.requests.append(r)
        if r.method=="GET":
            return Response(r.full_url,git.ADVERTISEMENT,self.advertisement)
        parts=list(git.packets(r.data))
        self.assertEqual(parts,[b"command=fetch\n",1,b"want "+self.rev.encode()+b"\n",
                b"deepen 1\n",b"filter blob:none\n",b"no-progress\n",b"done\n",0])
        self.assertNotIn("Authorization",r.headers)
        return Response(r.full_url,git.RESULT,pkt(b"packfile\n")+pkt(b"\1"+self.objects)+b"0000")
    def test_fixed_commit_trees_only(self):
        tree,rows,endpoint,h=git.read_tree("example/web",self.rev,self.http,monotonic()+7)
        self.assertEqual(tree,self.root)
        self.assertEqual(rows,[dict(mode="100644",type="blob",path="index.html",sha="a"*40)])
        self.assertEqual(endpoint,"https://github.com/example/web.git/git-upload-pack")
        self.assertEqual(h,self.objects[-20:].hex())
        self.assertEqual([r.get_method() for r in self.requests],["GET","POST"])
    def test_no_object_request_without_advertised_filter(self):
        self.advertisement=pkt(b"version 2\n")+pkt(b"fetch=shallow\n")+b"0000"
        with self.assertRaisesRegex(git.Unavailable,"compact_git_filter_unavailable"):
            git.read_tree("example/web",self.rev,self.http,monotonic()+7)
        self.assertEqual(len(self.requests),1)
    def test_only_exact_commit_and_no_input_file_bytes_in_pack(self):
        with self.assertRaisesRegex(git.Unavailable,"compact_git_commit_identity_mismatch"):
            git.object_pack(self.objects,"b"*40)
        with self.assertRaisesRegex(git.Unavailable,"compact_git_tree_requires_plain_metadata"):
            git.object_pack(pack([(1,self.commit),(2,self.tree),(3,b"body")]),self.rev)
        with self.assertRaises(git.Unavailable):
            git.object_pack(self.objects[:-1]+b"0",self.rev)
    def test_unexpected_network_section_and_unlinked_metadata_are_not_used(self):
        bad=pkt(b"packfile-uris\n")+pkt(b"https://outside.invalid/metadata\n")+b"0000"
        with self.assertRaises(git.Unavailable):git.unpack_response(bad,self.rev)
        with self.assertRaises(git.Unavailable):git.linked_members(self.root,{self.root:self.tree,"f"*40:b""})

if __name__=="__main__":main()
