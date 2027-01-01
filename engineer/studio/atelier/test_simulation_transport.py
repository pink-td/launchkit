from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import AsyncMock, Mock, patch
from location_unit import model_service
from simulation_transport import reconcile


class Corrections(TestCase):
    def test_preserve_stateful_logic_instead_of_rewritten_success(self):
        code="""def authorize(q):
    return q.get('token') == expected
def handle(method,path,q,body):
    if path=='/prefix/item/list':
        return listing(q)
    if path=='/prefix/item/update':
        return update(body)
"""
        correction="""def handle(method,path,q,body,headers=None):
    token=headers.get('X-Session')
    if path=='/status' and method=='GET':
        return summary()
    if path=='/item/list' and method=='GET':
        return []
"""
        rows=[dict(path=path,status=404,method="GET") for path in ("/status","/item/list")]
        updated=reconcile(code,[[3,3,correction]],rows,{"/item/list","/item/update"})
        self.assertIn("return listing(q)",updated)
        self.assertIn("return update(body)",updated)
        self.assertIn("return summary()",updated)
        self.assertNotIn("/prefix/",updated)
        self.assertNotIn("return []",updated)
        with self.assertRaises(ValueError):
            reconcile(code,[[2,3,correction]],rows,set())

    def test_add_headers_to_helper_and_keep_other_branches(self):
        src="""def session(q):
    return None
def handle(method,path,q,body):
    if path=='/view':
        return session(q)
"""
        edits=[[1,2,"def session(q,headers=None): return lookup(headers)"],
               [3,3,"def handle(method,path,q,body,headers=None): pass"]]
        code=reconcile(src,edits,[],set())
        self.assertIn("session(q, headers=headers)",code)
        self.assertIn("lookup(headers)",code)
        edits[0][1]=3
        with self.assertRaises(ValueError):
            reconcile(src,edits,[],set())


class ContractCache(IsolatedAsyncioTestCase):
    async def test_reuse_only_matching_source_order_and_contract(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)
            t=SimpleNamespace(path=path,info=dict(web="test"),ledger=Mock(),
                  ask=AsyncMock(return_value="contract"),text=lambda k:(path/k).read_text("utf8"),
                  store=lambda k,v:(path/k).write_text(v,"utf8"))
            crew=SimpleNamespace(snapshot=lambda k:"fact")
            with patch("location_unit.sourcepack",return_value="index"),patch("location_unit.mock",new_callable=AsyncMock):
                for task in ("first","first","changed"):
                    await model_service(t,crew,task)
                self.assertEqual(t.ask.await_count,2)
                t.store("contract.md","damaged")
                await model_service(t,crew,"changed")
                t.info["web"]="other"
                await model_service(t,crew,"changed")
                self.assertEqual(t.ask.await_count,4)

    async def test_failed_request_only_sends_transport_evidence(self):
        import json
        from simulation_transport import repair
        original="def handle(method,path,q,body):\n    if path=='/dev/books': return records(q)\n    return q.get('token')"
        response="def handle(method,path,q,body,headers=None):\n    token=headers.get('X-Session')"
        files={"service.py":original}
        t=SimpleNamespace(text=lambda k:files.get(k,""),store=files.__setitem__,ledger=Mock(),
                          files=["src/api/catalog.ts"],read=lambda _: "url: '/books'",
                          llm=AsyncMock(return_value=dict(content=json.dumps(dict(edits=[[1,1,response]])))))
        rows=[dict(method="GET",path="/books",status=404,body="never send this")]
        self.assertTrue(await repair(t,rows))
        self.assertNotIn("never send this",str(t.llm.call_args))
        self.assertIn("return records(q)",files["service.py"])
        self.assertNotIn("/dev/books",files["service.py"])
        self.assertFalse(await repair(t,rows))
        t.llm.assert_awaited_once()
