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


    def test_routed_template_is_not_a_running_frontend_even_with_inline_javascript(self):
        service = ("from flask import Flask, render_template as render\n"
                   "app = Flask(__name__)\n"
                   "@app.get('/<key>')\n"
                   "def one(key):\n    return render('note.html', key=key)\n")
        template = "<title>{{ key }}</title><textarea>{{ content }}</textarea><script>void 1</script>"
        instance=scan(inventory({'app.py':service,'templates/note.html':template}))
        self.assertTrue(instance['declaresService'])
        self.assertEqual(instance['automatic'],0)
        self.assertEqual(instance['rows'][0]['reason'],'server_rendering_required_for_routed_template')
        with_static=scan(inventory({'src/app.py':service,'src/templates/note.html':template,
                                    'dist/index.html':'<button>Start the static app</button>'}))
        self.assertEqual(with_static['automatic'],1)
        self.assertEqual(with_static['rows'][0]['path'],'dist/index.html')

    def test_one_hint_alone_cannot_mislabel_an_original_static_app(self):
        fake="<h1>{{ preview }}</h1><script>void 1</script>"
        for source in ("# from flask import render_template\n"
                       "def page():\n    return render_template('index.html')",
                       "from flask import render_template\n"
                       "def page():\n    return render_template('index.html')",
                       "from flask import render_template\n"
                       "@app.route('/')\ndef page():\n    return render_template(path)",
                       "from flask import render_template\n"
                       "@app.route('/')\ndef page():\n    return render_template('separate.html')"):
            f=inventory({'app.py':source,'templates/index.html':fake})
            self.assertFalse(scan(f)['declaresService'])
            self.assertEqual(scan(f)['automatic'],1)
        self.assertEqual(scan(inventory({'index.html':fake}))['automatic'],1)

    def test_public_asset_localized_reference_is_not_a_product_start(self):
        records={
            "index.html":"<title>Workspace</title><script src='./app.js'></script>",
            "public/404.html":"<title>Page introuvable | Workspace</title><a href='../index.html'>Accueil</a>",
            "public/privacy.en.html":"<title>Privacy | Workspace</title><a href='../index.html'>Back</a>",
            "static/terms.pt-BR.html":"<title>Termos | Workspace</title><p>Terms text</p>",
            "public/terms.html":"<title>Make a document</title><textarea></textarea><button>Generate</button>",
            "public/privacy.html":"<title>Document reader</title><script>void 0</script>",
            "public/legal.html":"<h1>Our documented simple reader</h1>",
            "README.md":"Open the [reader](public/legal.html) for local use",
        }
        rows={r["path"]:r for r in scan(inventory(records))["rows"]}
        self.assertEqual(rows["public/404.html"]["reason"],"error_document_is_not_product_entry")
        for path in ("public/privacy.en.html","static/terms.pt-BR.html"):
            self.assertEqual(rows[path]["reason"],"legal_reference_is_not_product_entry")
        for path in ("index.html","public/terms.html","public/privacy.html","public/legal.html"):
            self.assertEqual(rows[path]["allow"],"automatic",path)


if __name__=="__main__":unittest.main()
