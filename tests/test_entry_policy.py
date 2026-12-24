"""No remote source: distinguish auxiliary legal HTML from product content."""
from types import SimpleNamespace
import unittest
from tools.entry_gate import scan


def inventory(records):
    data={p:raw.encode() for p,raw in records.items()}
    return SimpleNamespace(files={p:SimpleNamespace(file_size=len(raw)) for p,raw in data.items()},
                           peek=lambda p,n:data[p][:n])


class EntryPolicyTest(unittest.TestCase):
    def test_plain_policy_sample_cannot_win_when_server_document_is_redirect(self):
        f=inventory({
            "app/index.html":"<meta http-equiv='refresh' content='0; url=index.php'>",
            "data/tos.example.html":"<!-- <h1>Terms of Service</h1> --><h2>Article 1</h2><p>Example text.</p>",
            "www/config/compose.yaml":"services: {}",
        })
        result=scan(f)
        self.assertEqual(result["automatic"],0)
        self.assertTrue(result["declaresService"])
        policy=next(r for r in result["rows"] if "tos" in r["path"])
        self.assertEqual((policy["allow"],policy["reason"]),("blocked","legal_reference_is_not_product_entry"))

    def test_live_policy_generator_and_generic_content_are_not_blocked(self):
        f=inventory({
            "privacy-policy.html":"<h1>Build a privacy policy</h1><textarea></textarea><button>Generate policy</button>",
            "index.html":"<h1>Terms comparison index</h1>",
            "legal-notice.html":"<h1>Standalone signed terms app</h1><script type='module' src='./terms.mjs'></script>",
            "public/terms-of-service.html":"<h1>Terms of service</h1>",
        })
        r={x["path"]:x for x in scan(f)["rows"]}
        self.assertTrue(all(r[p]["allow"]=="automatic" for p in ("index.html","privacy-policy.html","legal-notice.html")))
        self.assertEqual(r["public/terms-of-service.html"]["allow"],"blocked")


if __name__=="__main__":unittest.main()
